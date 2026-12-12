"""Revision-bound canonical PAPER order lifecycles with exact historical recovery."""

import json
import sqlite3
from contextlib import ExitStack, closing
from datetime import timedelta
from pathlib import Path

from ..domain.market_models import instant
from ..domain.model import iso, now_utc
from ..domain.paper_financial_actions import require_spot_financial_controls
from ..domain.paper_instruments import (
    MULTI_QUOTE_ACCOUNT_SCHEMA,
    require_decision_instruments,
)
from ..domain.paper_order_actions import (
    SCHEMA,
    admission_instruction,
    require_guard_continuity,
    validate_consumption,
    validate_request,
)
from ..domain.persistent_paper import FAMILY, MAX_REVISIONS, account_predecessor_cutoff
from ..domain.persistent_paper_treasury import (
    pending_movements,
    require_trading_access,
    reserved_quanta,
    treasury_state,
)
from ..domain.research_arithmetic import research_decimal_context
from ..domain.strategy import digest
from ._journal_lock import journal_lock
from .decision_workflow_sources import capture_sources
from .experiment_registry import ExperimentRegistry, RegistryEventView
from .experiment_registry_schema import verify_schema
from .paper_account_history import (
    append_account_state,
    pending_account_operations,
    read_account_history,
    require_journal_portfolio_members,
)
from .paper_account_verification import verify_account_state
from .paper_history_policy import (
    account_revision_limit,
    require_revision_capacity,
    require_snapshot_headroom,
)
from .paper_order_records import (
    action_identity,
    order_origin,
    verify_order_lineage,
)
from .paper_order_replay import replay_order_action
from .persistent_paper_decisions import _failure, _saved
from .trading.reproducibility import compute_reproducibility_manifest


def _engine_identity():
    package = Path(__file__).resolve().parents[1]
    return compute_reproducibility_manifest(package, ("gym.services.paper_order_actions",),
                                            lockfile=package.parents[1] / "uv.lock")


def _fresh_decision(decision, consumed_at):
    if not instant(decision["as_of"]) <= consumed_at < instant(decision["expires_at"]):
        raise ValueError("native order admission decision is future or expired")
    if any(consumed_at - instant(row["observed_at"]) > timedelta(seconds=decision["mandate"]["max_quote_age_seconds"])
           for row in decision["markets"]):
        raise ValueError("native order admission quotes are stale at consumption")


def _sources(decision, evidence_root, store, consumed_at):
    _fresh_decision(decision, consumed_at)
    pinned = capture_sources(decision, evidence_root, store, consumed_at)
    if len(json.dumps(pinned, allow_nan=False).encode()) > 512 * 1024:
        raise ValueError("order admission evidence exceeds 512 KiB")
    if any(row["status"] != "AVAILABLE_DECLARED" for row in pinned["sources"]):
        raise ValueError("order admission requires every native evidence source to be available and permitted")
    return pinned


def _preflight(registry, request, consumed_at):
    history = read_account_history(registry, request["account_id"])
    if not history:
        raise ValueError("paper account is not initialized")
    previous = history[-1]
    if request["operation"]["type"] == "ADMIT":
        require_decision_instruments(previous["opening_declaration"], request["operation"]["decision"])
    require_revision_capacity(registry, previous)
    if previous["revision"] != request["expected_account_revision"]:
        raise ValueError("stale expected account revision")
    if any(request[key] != previous["opening_declaration"][key] for key in ("owner_id", "mandate_id", "account_id")):
        raise ValueError("order action cannot cross its initialized account mandate")
    current = verify_account_state(previous, ancestor_heads=[row["financial_journal_snapshot"]["head"] for row in history[:-1]])
    validate_consumption(request, consumed_at)
    if instant(request["as_of"]) < account_predecessor_cutoff(previous):
        raise ValueError("order action cutoff precedes authoritative account history")
    if pending_account_operations(registry, request["account_id"]):
        raise ValueError("paper account has an unfinished registered operation; retry that exact request")
    if admission_instruction(request):
        require_snapshot_headroom(registry, previous)
        require_trading_access(treasury_state(previous), consumed_at)
        account = current["report"]["account"]
        require_spot_financial_controls(account, previous["opening_declaration"], instant(request["as_of"]), consumed_at,
                                         markets=request["operation"].get("decision", {}).get("markets", ()))
        if pending_movements(treasury_state(previous)) or current["report"]["account"]["reconciliation_breaks"]:
            raise ValueError("pending treasury or quarantined native account forbids order admission")
    if request["operation"]["type"] == "ADMIT" and current["pending_order_ids"]:
        opening = previous["opening_declaration"]
        instrument = request["operation"]["decision"]["proposals"][0]["instrument_id"]
        if opening["schema"] != MULTI_QUOTE_ACCOUNT_SCHEMA or any(
                row["instrument_id"] == instrument for row in current["order_continuity"]["orders"]
                if row["order_id"] in current["pending_order_ids"]):
            raise ValueError("existing native orders on this instrument require explicit settlement before new admission or replacement")
    return previous


def _existing(registry, request):
    rows = registry.conn.execute("SELECT id,body FROM events WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='ORDER_ACTION' AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.account_id')=? AND json_extract(body,'$.request_id')=? LIMIT 2",
        (FAMILY, registry.store, request["account_id"], request["request_id"])).fetchall()
    if len(rows) > 1:
        raise ValueError("duplicate canonical order action registration")
    return registry.read_record(*rows[0]) if rows else None


def _unique_observation(registry, request):
    row = registry.conn.execute("SELECT id FROM events WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='ORDER_ACTION' AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.account_id')=? AND json_extract(body,'$.request.evidence.observation_id')=? LIMIT 1",
        (FAMILY, registry.store, request["account_id"], request["evidence"]["observation_id"])).fetchone()
    if row:
        raise ValueError("order observation identity already belongs to a different canonical request")


def _register(registry, request, evidence_root, consumed_at, *, portfolio=None):
    supplied = str(Path(evidence_root).resolve()) if evidence_root is not None else None
    admission = request["operation"]["type"] == "ADMIT"
    registered = _existing(registry, request)
    if registered is not None:
        source = (registered["evidence_root"] if supplied is None else supplied) if admission else None
        if registered["request"] != request or registered["request_sha256"] != action_identity(request, source, registry.store):
            raise ValueError("order action identity is bound to different immutable inputs")
        return registered
    previous = _preflight(registry, request, consumed_at)
    if admission_instruction(request) and "portfolio_guard" not in request:
        require_journal_portfolio_members(registry, request["owner_id"], request["mandate_id"], (request["account_id"],))
    _unique_observation(registry, request)
    source, contract, origin_id = supplied if admission else None, None, None
    if admission:
        if source is None:
            raise ValueError("new order admission requires its native evidence root")
        pinned = _sources(request["operation"]["decision"], source, registry.store, consumed_at)
    else:
        origin = order_origin(registry, request["account_id"], request["operation"]["order_id"])
        require_guard_continuity(origin["request"], request)
        contract, origin_id = origin["order_contract"], origin["id"]
        pinned = {"kind": "DECLARED_PAPER_SCENARIO", "consumed_at": iso(consumed_at),
                  "evidence": request["evidence"], "origin_registration_id": origin_id}
        if admission_instruction(request):
            pinned["admission_sources"] = _sources(origin["request"]["operation"]["decision"],
                                                   origin["evidence_root"], registry.store, consumed_at)
    body = {"family": FAMILY, "record_type": "ORDER_ACTION", "account_id": request["account_id"],
        "request_id": request["request_id"], "request": request,
        "request_sha256": action_identity(request, source, registry.store), "evidence_root": source,
        "pinned_sources": pinned, "inputs_sha256": digest(pinned), "consumed_at": iso(consumed_at),
        "previous_state_id": previous["id"], "previous_revision": previous["revision"],
        "previous_financial_head": previous["financial_journal_snapshot"]["head"],
        "treasury_state_sha256": digest(treasury_state(previous)), "order_contract": contract,
        "origin_registration_id": origin_id, "transition_version": 1,
        "source_identity": _engine_identity(), "funded_authority": False}
    contract, planned, artifact = replay_order_action(body, previous)
    if portfolio is not None:
        from .paper_workspace import assess_order_guard

        pinned["portfolio_guard"] = assess_order_guard(*portfolio, request, contract, artifact)
        body["inputs_sha256"] = digest(pinned)
    _closure_headroom(previous, request, planned, limit=account_revision_limit(registry, previous["account_id"]))
    body.update(order_contract=contract, planned_transition_sha256=digest(planned))
    return registry.append("EXPERIMENT", previous["id"], body)


def _closure_headroom(previous, request, planned, *, limit=MAX_REVISIONS):
    remaining = min(MAX_REVISIONS, limit) - previous["revision"] - 1
    needed = 0
    for order in planned["order_continuity"]["orders"]:
        if order["lifecycle"] == "CLOSED":
            continue
        terminal = order["terminal_reported_quanta"]
        steps = (1 + int(order["filled_quanta"] < terminal)) if terminal is not None else 2
        needed += steps
    if request["operation"]["type"] == "ADMIT":
        needed += 1
    if remaining < needed:
        raise ValueError("account revision budget must retain room for native fill, terminal and settlement closure")


def _publish(registry, registration):
    history = read_account_history(registry, registration["account_id"])
    previous = history[-1]
    if (previous["id"] != registration["previous_state_id"]
            or previous["revision"] != registration["previous_revision"]):
        raise ValueError("registered order predecessor is no longer authoritative")
    request = registration["request"]
    if admission_instruction(request) and "portfolio_guard" not in request:
        require_journal_portfolio_members(registry, request["owner_id"], request["mandate_id"], (request["account_id"],))
    verify_account_state(previous, ancestor_heads=[row["financial_journal_snapshot"]["head"] for row in history[:-1]])
    if (registration["transition_version"] != 1 or _engine_identity() != registration["source_identity"]
            or digest(registration["pinned_sources"]) != registration["inputs_sha256"]):
        raise ValueError("unfinished order replay requires its registered source, inputs and runtime")
    contract, transition, artifact = replay_order_action(registration, previous)
    if contract != registration["order_contract"] or digest(transition) != registration["planned_transition_sha256"]:
        raise ValueError("native order replay differs from its frozen registered transition")
    report = {**transition, "order_action_schema": SCHEMA, "operation": request["operation"],
        "order_contract": contract, "order_transition": transition,
        "transition_sha256": registration["planned_transition_sha256"],
        "effect_scope": "PERSISTENT_CANONICAL_PAPER_ACCOUNT", "funded_authority": False,
        "financial_account_updated": artifact["sha256"] != previous["financial_journal_snapshot"]["sha256"],
        "order_submitted": False, "owner_authenticated": False, "source_authenticity_verified": False,
        "observation_basis": "DECLARED_PAPER_SCENARIO_NOT_EXTERNAL_VENUE_EVIDENCE",
        "execution_assumptions": {"price": "PINNED_ADMITTED_LIMIT", "principal_rounding": "CUMULATIVE_BUY_CEILING_SELL_FLOOR",
                                  "fee_rounding": "PER_FILL_CEILING", "empirical_fill_model": False},
        "context_timing_scope": "PLANNED_SERVICE_WINDOWS_NOT_FILL_OR_SETTLEMENT_GUARANTEES",
        "recovery_scope": "ATOMIC_NATIVE_ORDER_STEP_WITH_PERSISTENT_PENDING_STATE",
        "freshness_scope": "NEW_ACTION_ADMISSION_ONLY_EXACT_RETRIES_ARE_HISTORICAL",
        "treasury_reserve_quanta": reserved_quanta(treasury_state(previous)), "treasury_payments_executed": False,
        "request_sha256": registration["request_sha256"], "inputs_sha256": registration["inputs_sha256"],
        "as_of": request["as_of"], "consumed_at": registration["consumed_at"],
        "source_manifest_sha256": registration["source_identity"]["manifest_sha256"],
        "financial_journal": {key: value for key, value in artifact.items() if key != "base64"}}
    if "portfolio_guard" in registration["request"]:
        proof = registration["pinned_sources"]["portfolio_guard"]
        if proof["financial_head"] != artifact["head"]:
            raise ValueError("guarded native replay differs from its assessed journal")
        report["portfolio_guard"] = proof
    return append_account_state(registry, registration["id"], previous["opening_declaration"], previous,
                         report, artifact, registration["request_id"], decision_as_of=request["as_of"])


def _response(registry, record, registration):
    previous = registry.read(registration["previous_state_id"])
    if (record["parent"] != registration["id"] or record["previous_state_id"] != previous["id"]
            or record["revision"] != previous["revision"] + 1):
        raise ValueError("saved order action result has a different predecessor or revision")
    verify_order_lineage(registry, record, previous, historical=True)
    return verify_account_state(record, ancestor_heads=[previous["financial_journal_snapshot"]["head"]])


def _apply_guarded_order(root, request, evidence_root, store, peer_roots):
    from .paper_workspace import _assessment_paths

    paths = _assessment_paths(root, peer_roots)
    refs = [digest(str(path)) for path in paths]
    if refs != request["portfolio_guard"]["journal_refs"]:
        raise ValueError("portfolio guard journal path binding differs")
    with research_decimal_context(160), ExitStack() as stack:
        for path in sorted(paths):
            stack.enter_context(journal_lock(path.parent / "persistent-paper"))
        registries = {}
        for path in sorted(paths):
            conn = stack.enter_context(closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True,
                                                               timeout=5, isolation_level=None)))
            # Lock every writer, including those not using the cooperative file lock.
            conn.execute("PRAGMA synchronous=FULL")
            conn.execute("BEGIN IMMEDIATE")
            stack.callback(conn.rollback)
            verify_schema(conn)
            if conn.execute("PRAGMA journal_mode").fetchone()[0] not in ("wal", "delete", "truncate", "persist"):
                raise ValueError("portfolio guard requires durable journal mode")
            registries[digest(str(path))] = RegistryEventView(conn, path.parent, store=store, schema="main")
        registry = registries[refs[0]]
        existing = _existing(registry, request)
        registration = _register(registry, request, evidence_root, now_utc(), portfolio=(registries, refs))
        record = _saved(registry, registration)
        if record is None and existing is not None:
            raise ValueError("guarded order has no atomic result; investigate journal integrity")
        result = _response(registry, record if record is not None else _publish(registry, registration), registration)
        # Only the target journal writes. Peer transactions remain locked until this commit succeeds.
        registry.conn.commit()
        return result


def apply_paper_order_action(root, request, *, evidence_root=None, store="demo", peer_roots=()):
    """Apply one explicit native PAPER order step once, retaining pending holds across revisions."""
    request = json.loads(json.dumps(request, allow_nan=False))
    with research_decimal_context(160):
        validate_request(request)
    if "portfolio_guard" in request:
        return _apply_guarded_order(root, request, evidence_root, store, peer_roots)
    if peer_roots:
        raise ValueError("peer journals require an explicit portfolio guard")
    journal = Path(root) / "experiments.sqlite3"
    if not journal.is_file() or journal.is_symlink():
        raise ValueError("an existing regular paper account journal is required")
    with (research_decimal_context(160), journal_lock(Path(root) / "persistent-paper"),
          ExperimentRegistry(root, store=store) as registry):
        consumed_at = now_utc()
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            registration = _register(registry, request, evidence_root, consumed_at)
            registry.conn.commit()
        except BaseException:
            registry.conn.rollback()
            raise
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            record = _saved(registry, registration)
            if record is None and consumed_at < instant(registration["consumed_at"]):
                raise ValueError("unfinished order replay cannot precede its original consumption")
            result = _response(registry, record if record is not None else _publish(registry, registration), registration)
            registry.conn.commit()
            return result
        except BaseException as error:
            registry.conn.rollback()
            _failure(registry, registration, error)
            raise
