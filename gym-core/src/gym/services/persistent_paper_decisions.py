"""Frozen decisions and atomic canonical snapshot promotion for paper accounts."""

import json
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from ..domain.decision_workflow import validate_simulation_instruments
from ..domain.market_models import instant
from ..domain.paper_financial_actions import require_spot_financial_controls
from ..domain.paper_instruments import (
    MULTI_QUOTE_ACCOUNT_SCHEMA,
    declared_quote,
    instrument_set,
    other_quote_assets,
    require_decision_instruments,
)
from ..domain.persistent_paper import (
    FAMILY,
    account_predecessor_cutoff,
    validate_decision,
)
from ..domain.persistent_paper_treasury import (
    pending_movements,
    require_trading_access,
    reserved_quanta,
    treasury_state,
)
from ..domain.research_arithmetic import research_decimal_context
from ..domain.strategy import digest
from ._journal_lock import journal_lock
from .decision_workflow_simulation import PaperDecisionSimulation
from .decision_workflow_sources import capture_sources
from .experiment_registry import ExperimentRegistry
from .paper_account_history import (
    append_account_state,
    pending_account_operations,
    read_account_history,
    require_journal_portfolio_members,
)
from .paper_account_verification import verify_account_state
from .paper_history_policy import require_revision_capacity, require_snapshot_headroom
from .paper_snapshot_pages import bind_state
from .persistent_paper_snapshots import (
    capture_journal,
    require_history_prefix,
    restore_journal,
)
from .trading.reproducibility import compute_reproducibility_manifest


def _engine_identity():
    package = Path(__file__).resolve().parents[1]
    return compute_reproducibility_manifest(package, ("gym.services.persistent_paper", "gym.services.autonomous_paper_bridge"),
                                            lockfile=package.parents[1] / "uv.lock")


def _saved(registry, registration):
    rows = registry.conn.execute("SELECT id,body FROM events WHERE parent=? AND json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='ACCOUNT_STATE' AND json_extract(body,'$.store')=? LIMIT 2",
        (registration["id"], FAMILY, registry.store)).fetchall()
    if len(rows) > 1:
        raise ValueError("duplicate persistent paper terminal states")
    return bind_state(registry, registry.read_record(*rows[0])) if rows else None


def _account_preflight(registry, request, consumed_at):
    account_id = request["mandate"]["account_id"]
    history = read_account_history(registry, account_id)
    if not history:
        raise ValueError("paper account is not initialized")
    previous = history[-1]
    require_revision_capacity(registry, previous)
    require_snapshot_headroom(registry, previous)
    if request["expected_account_revision"] != previous["revision"]:
        raise ValueError("stale expected account revision")
    opening = previous["opening_declaration"]
    multi = opening["schema"] == MULTI_QUOTE_ACCOUNT_SCHEMA
    if multi:
        require_decision_instruments(opening, request)
    elif request.get("instruments") != opening.get("instruments"):
        raise ValueError("decision must retain the account's immutable instrument contracts")
    if "instruments" in request:
        instrument_set(request["instruments"], consumed_at, quote_scale=declared_quote(request))
    scope_keys = ("owner_id", "mandate_id", "account_id", "venue_id")
    if not multi:
        scope_keys += ("quote_asset",)
    if any(request["mandate"][key] != opening[key] for key in scope_keys):
        raise ValueError("decision mandate cannot cross its initialized paper account scope")
    account = verify_account_state(previous, ancestor_heads=[row["financial_journal_snapshot"]["head"]
                                for row in history[:-1]])["report"]["account"]
    foreign_cash = require_spot_financial_controls(account, opening, instant(request["as_of"]),
                                                   consumed_at, markets=request["markets"])
    if account["reconciliation_breaks"] or any(row["state"] != "CLOSED" for row in account["orders"]):
        raise ValueError("unresolved native orders or reconciliation require explicit order continuation before trading")
    if pending_movements(treasury_state(previous)):
        raise ValueError("unsettled treasury movements require explicit acknowledgement before trading")
    require_trading_access(treasury_state(previous), consumed_at)
    through = account_predecessor_cutoff(previous)
    if min(instant(request["as_of"]), consumed_at) < through:
        raise ValueError("decision clock precedes authoritative account history")
    symbols = {row["symbol"] for row in request["markets"]}
    quote_asset = declared_quote(request).asset
    excluded = set(foreign_cash)
    if multi:
        excluded = other_quote_assets(opening, quote_asset, {*foreign_cash, opening["quote_asset"]})
    if any(row["class"] == "ASSET_AVAILABLE" and row["asset"] != quote_asset and int(row["quanta"])
           and row["asset"] not in excluded
           and row["asset"] + quote_asset not in symbols for row in account["balances"]):
        raise ValueError("every existing position requires its supported current decision quote")
    return previous


def _register(registry, request, evidence_root, consumed_at, source_context):
    source_path = str(Path(evidence_root).resolve())
    binding = {"request": request, "evidence_root": source_path, "store": registry.store}
    if source_context is not None:
        binding["automation_source"] = source_context
    identity = digest(binding)
    account_id = request["mandate"]["account_id"]
    rows = registry.conn.execute("SELECT id,body FROM events WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='DECISION' AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.account_id')=? AND json_extract(body,'$.request_id')=? LIMIT 2",
        (FAMILY, registry.store, account_id, request["request_id"])).fetchall()
    if len(rows) > 1:
        raise ValueError("duplicate persistent paper registration")
    if rows:
        registration = registry.read_record(*rows[0])
        if registration["request_sha256"] != identity:
            raise ValueError("persistent request identity is bound to different inputs")
        return registration
    previous = _account_preflight(registry, request, consumed_at)
    opening = previous["opening_declaration"]
    require_journal_portfolio_members(registry, opening["owner_id"], opening["mandate_id"], (account_id,))
    if source_context is not None:
        _match_automation(treasury_state(previous)["contract"], source_context, consumed_at)
    pending = pending_account_operations(registry, account_id)
    if pending:
        raise ValueError("paper account has an unfinished registered decision or treasury action; retry that exact request")
    if any(consumed_at - instant(row["observed_at"]) > timedelta(seconds=request["mandate"]["max_quote_age_seconds"])
           for row in request["markets"]):
        raise ValueError("declared quotes are stale at native consumption time")
    validate_simulation_instruments(request)
    pinned = capture_sources(request, source_path, registry.store, consumed_at)
    if len(json.dumps(pinned, allow_nan=False).encode()) > 512 * 1024:
        raise ValueError("persistent paper evidence exceeds 512 KiB")
    return registry.append("EXPERIMENT", previous["id"], {"family": FAMILY, "record_type": "DECISION",
        "account_id": account_id, "request_id": request["request_id"], "request": request,
        "request_sha256": identity, "evidence_root": source_path, "pinned_sources": pinned,
        "inputs_sha256": digest(pinned), "previous_state_id": previous["id"], "previous_revision": previous["revision"],
        "source_identity": _engine_identity(), "automation_source": source_context, "funded_authority": False})


def _match_automation(contract, source_context, consumed_at):
    from .autonomous_paper_bridge_sources import canonical_treasury

    if canonical_treasury(contract) != source_context["treasury"]:
        raise ValueError("canonical account must retain the exact autonomous buffer and declared liabilities")
    age = consumed_at - instant(source_context["selected_target"]["at"])
    if age > timedelta(seconds=source_context["max_target_age_seconds"]):
        raise ValueError("autonomous allocation is stale at native consumption time")
    expires = source_context["access_expires_at"]
    if expires is not None and consumed_at >= instant(expires):
        raise ValueError("autonomous access declaration expired at native consumption time")


def _simulate(registration, previous):
    request, pinned = registration["request"], registration["pinned_sources"]
    unavailable = [row for row in pinned["sources"] if row["status"] != "AVAILABLE_DECLARED"]
    if unavailable:
        artifact = previous["financial_journal_snapshot"]
        return {"status": "ABSTAIN", "reason": "REQUIRED_EVIDENCE_UNAVAILABLE", "source_failures": unavailable,
                "orders": [], "account": verify_account_state(previous)["report"]["account"],
                "financial_head": artifact["head"]}, artifact
    with TemporaryDirectory(prefix="tradinggym-account-decision-") as temporary:
        directory = Path(temporary)
        path = directory / "financial.sqlite3"
        restore_journal(previous["financial_journal_snapshot"], previous["account_id"], path)
        simulation = PaperDecisionSimulation(path, request, pinned, existing_account=True,
            protected_quote_quanta=reserved_quanta(treasury_state(previous)),
            account_opening=(previous["opening_declaration"]
                             if previous["opening_declaration"]["schema"] == MULTI_QUOTE_ACCOUNT_SCHEMA else None))
        report = simulation.run()
        require_history_prefix(path, [previous["financial_journal_snapshot"]["head"]])
        artifact = capture_journal(simulation.store, simulation.scope, directory / "snapshot.sqlite3")
        return report, artifact


def _publish(registry, registration):
    previous = read_account_history(registry, registration["account_id"])[-1]
    if (previous["id"] != registration["previous_state_id"]
            or previous["revision"] != registration["previous_revision"]):
        raise ValueError("registered decision predecessor is no longer authoritative")
    if digest(registration["pinned_sources"]) != registration["inputs_sha256"]:
        raise ValueError("persistent paper frozen evidence identity mismatch")
    if _engine_identity() != registration["source_identity"]:
        raise ValueError("unfinished persistent replay requires its registered source and runtime")
    opening = previous["opening_declaration"]
    require_journal_portfolio_members(registry, opening["owner_id"], opening["mandate_id"], (registration["account_id"],))
    report, artifact = _simulate(registration, previous)
    report.update(effect_scope="PERSISTENT_CANONICAL_PAPER_ACCOUNT", funded_authority=False,
        financial_account_updated=artifact["head"] != previous["financial_journal_snapshot"]["head"],
        order_submitted=False, promotion_authority=False, owner_authenticated=False,
        rights_verified=False, source_authenticity_verified=False, prospective_efficacy="NOT_ESTABLISHED",
        proposal_basis="DECLARED_TARGETS_NO_RETURN_INFERENCE", accounting="CANONICAL_FINANCIAL_QUANTA",
        recovery_scope="ATOMIC_PRIVATE_PAPER_REPLAY_NOT_EXTERNAL_ORDER_SAGA",
        freshness_scope="AT_REGISTRATION_ONLY_RETRIES_ARE_HISTORICAL",
        treasury_reserve_quanta=reserved_quanta(treasury_state(previous)), treasury_payments_executed=False,
        inputs_sha256=registration["inputs_sha256"], request_sha256=registration["request_sha256"],
        source_manifest_sha256=registration["source_identity"]["manifest_sha256"],
        consumed_at=registration["pinned_sources"]["consumed_at"],
        financial_journal={key: value for key, value in artifact.items() if key != "base64"})
    if previous["opening_declaration"]["schema"] == MULTI_QUOTE_ACCOUNT_SCHEMA:
        quote = declared_quote(registration["request"])
        report["principal_quote"] = {"asset": quote.asset, "atomic_exponent": quote.atomic_exponent}
    if registration.get("automation_source") is not None:
        report.update(proposal_basis="AUTONOMOUS_POLICY_ALLOCATION_NOT_COPIED_ORDER_SIGNALS",
                      automation_source=registration["automation_source"])
    return append_account_state(registry, registration["id"], previous["opening_declaration"], previous,
                         report, artifact, registration["request_id"], decision_as_of=registration["request"]["as_of"])


def _decision_response(record, registration):
    if (record["account_id"] != registration["account_id"] or record["request_id"] != registration["request_id"]
            or record["previous_state_id"] != registration["previous_state_id"]
            or record["revision"] != registration["previous_revision"] + 1
            or record["report"]["request_sha256"] != registration["request_sha256"]
            or record["report"]["inputs_sha256"] != registration["inputs_sha256"]):
        raise ValueError("saved persistent result does not match its registration")
    return verify_account_state(record)


def _failure(registry, registration, error):
    try:
        registry.conn.execute("BEGIN IMMEDIATE")
        if _saved(registry, registration) is None:
            registry.append("RESEARCH_NOTES", registration["id"], {"family": FAMILY, "record_type": "FAILED_ATTEMPT",
                "account_id": registration["account_id"], "request_id": registration["request_id"],
                "failure_class": type(error).__name__, "authoritative_account_unchanged": True,
                "previous_state_id": registration["previous_state_id"]})
        registry.conn.commit()
    except BaseException:
        registry.conn.rollback()


def continue_paper_account(root, request, *, evidence_root, store, consumed_at, source_context=None):
    request = json.loads(json.dumps(request, allow_nan=False))
    with research_decimal_context(160):
        validate_decision(request)
    journal = Path(root) / "experiments.sqlite3"
    if not journal.is_file() or journal.is_symlink():
        raise ValueError("an existing regular paper account journal is required")
    with (research_decimal_context(160), journal_lock(Path(root) / "persistent-paper"),
          ExperimentRegistry(root, store=store) as registry):
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            registration = _register(registry, request, evidence_root, consumed_at, source_context)
            registry.conn.commit()
        except BaseException:
            registry.conn.rollback()
            raise
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            record = _saved(registry, registration)
            if record is None and consumed_at < instant(registration["pinned_sources"]["consumed_at"]):
                raise ValueError("unfinished persistent replay cannot precede its registered receipt cutoff")
            result = _decision_response(record if record is not None else _publish(registry, registration), registration)
            registry.conn.commit()
            return result
        except BaseException as error:
            registry.conn.rollback()
            _failure(registry, registration, error)
            raise
