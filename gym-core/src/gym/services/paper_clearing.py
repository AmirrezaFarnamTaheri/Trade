"""Atomic persistent multilateral PAPER settlement and reciprocal recovery."""

import json
from dataclasses import asdict
from datetime import timedelta

from ..domain.decision_contracts import digest_ref
from ..domain.market_models import instant
from ..domain.model import iso, now_utc
from ..domain.paper_account_transfers import project_clearing_cash
from ..domain.paper_clearing_lifecycle import (
    PENDING,
    SCHEMA,
    clearing_step,
)
from ..domain.paper_instruments import cash_scale
from ..domain.persistent_paper import FAMILY, account_predecessor_cutoff
from ..domain.persistent_paper_treasury import reserved_quanta, treasury_state
from ..domain.strategy import digest
from .paper_account_history import (
    append_account_state,
    pending_account_operations,
    read_account_history,
)
from .paper_account_transfer_records import find_batches
from .paper_account_verification import verified_account_snapshot, verify_account_state
from .paper_clearing_records import (
    LEG as LEG,
)
from .paper_clearing_records import (
    RECORD as RECORD,
)
from .paper_clearing_records import (
    _guard_proof,
    _member_map,
    _native_registration,
    _phase,
    _reciprocal,
    _require_anchors,
    _require_unused_statement,
    _scope,
    _summary,
    _validate_deadline,
)
from .paper_clearing_records import (
    clearing_checkpoint as clearing_checkpoint,
)
from .paper_clearing_records import (
    pending_clearings as pending_clearings,
)
from .paper_clearing_records import (
    require_unused_clearing_ids as require_unused_clearing_ids,
)
from .paper_clearing_records import (
    validate_clearing_anchors as validate_clearing_anchors,
)
from .paper_clearing_records import (
    verified_clearing_anchors as verified_clearing_anchors,
)
from .paper_clearing_records import (
    verify_clearing_lineage as verify_clearing_lineage,
)
from .paper_guards import prepare_clearing_plan
from .paper_history_policy import require_revision_capacity
from .paper_journals import (
    _assessment_paths,
    atomic_paper_journals,
    read_paper_journals,
    simulate_treasury_steps,
)
from .persistent_paper_snapshots import account_scope
from .trading.account_twin import risk_bounds


def _require_unused_obligations(registries, request):
    identities = (request["clearing_id"], *(row["transfer_id"] for row in request["obligations"]))
    for registry in registries.values():
        require_unused_clearing_ids(registry, identities)
        for key in identities:
            movement = registry.event_query("SELECT 1 FROM {events} WHERE json_extract(body,'$.family')=? "
                "AND json_extract(body,'$.record_type')='TREASURY_ACTION' AND json_extract(body,'$.store')=? "
                "AND json_extract(body,'$.request.operation.movement_id')=? LIMIT 1", (FAMILY, registry.store, key)).fetchone()
            if movement or find_batches(registry, "transfer_id", key):
                raise ValueError("clearing obligation identity was used by an existing cash movement")


def _histories(registries, body):
    if set(body["journal_refs"]) != set(registries):
        raise ValueError("clearing recovery requires all original counterpart journals")
    histories = {(ref, account): read_account_history(registries[ref], account)
                 for ref, account in _member_map(body)}
    _require_anchors(registries, body, {key: set(history.identities) for key, history in histories.items()})
    return histories


def _response(registries, body, latest):
    histories = _histories(registries, latest)
    _require_anchors(registries, body, {key: set(history.identities) for key, history in histories.items()})
    states = {}
    for leg in body["legs"]:
        history = histories[leg["journal_ref"], leg["account_id"]]
        index = history.identities.index(leg["state_id"])
        states[leg["account_id"]] = verify_account_state(history[index], ancestor_heads=[
            row["financial_journal_snapshot"]["head"] for row in history[:index]])
    return {"schema": SCHEMA, "status": body["status"], "receipt_sha256": digest(body),
            "clearing_sha256": body["origin_sha256"], "receipt": body, "states": states,
            "counterpart_native_histories_verified": True, "external_settlement_verified": False, "funded_authority": False}


def _risk_scenarios(assessment, origin):
    risk, _, inputs, _, _ = assessment
    scale, identity = cash_scale(origin["plan"]["asset"]), digest(origin)
    scenarios = {status: {} for status in ("PENDING", "SETTLED", "RETURNED", "WRITTEN_OFF")}
    initial_steps = {}
    for position in origin["positions"]:
        key = position["node_id"]
        scope = account_scope(key)
        balances, orders = inputs[scope]
        steps = clearing_step(scale, position, identity, "NEW", "PENDING", balances)
        initial_steps[key] = steps
        pending = project_clearing_cash(scope, balances, steps)
        scenarios["PENDING"][scope] = pending, orders
        for status in ("SETTLED", "RETURNED"):
            steps = clearing_step(scale, position, identity, "PENDING", status, pending)
            scenarios[status][scope] = project_clearing_cash(scope, pending, steps), orders
        steps = clearing_step(scale, position, identity, "PENDING", "DEFAULTED", pending)
        defaulted = project_clearing_cash(scope, pending, steps)
        steps = clearing_step(scale, position, identity, "DEFAULTED", "WRITTEN_OFF", defaulted)
        scenarios["WRITTEN_OFF"][scope] = project_clearing_cash(scope, defaulted, steps), orders
    bounds = {}
    for status, projected in scenarios.items():
        report = risk.policy.assess_cash_batch(inputs, projected)
        if not report.allowed:
            raise ValueError(f"{status} clearing risk outcome: {report.reason}")
        bounds[status] = risk_bounds(report)
    return initial_steps, bounds


def _body(packet, request, origin, previous, consumed, *, store, reconciliation, enrollment, bounds):
    return {"schema": SCHEMA, **{key: request[key] for key in ("owner_id", "mandate_id", "clearing_id", "request_id")},
            "packet": packet, "request_sha256": digest({"request": packet, "store": store}),
            "origin": origin, "origin_sha256": digest(origin), "journal_refs": origin["plan"]["portfolio_guard"]["journal_refs"],
            "previous_receipt_sha256": digest(previous) if previous is not None else None,
            "consumed_at": iso(consumed), "status": reconciliation["status"] if reconciliation is not None else "PENDING",
            "reconciliation": reconciliation, "enrollment_sha256": enrollment, "risk_bounds": bounds,
            "members": [], "legs": []}


def _publish_leg(registry, body, previous, current, steps):
    key = previous["account_id"]
    registration = registry.append("EXPERIMENT", previous["id"], {"family": FAMILY, "record_type": LEG,
        "account_id": key, "previous_state_id": previous["id"], "previous_revision": previous["revision"],
        **{name: body[name] for name in ("owner_id", "mandate_id", "clearing_id", "request_id", "request_sha256", "origin_sha256")}})
    current, artifact, account, receipts = simulate_treasury_steps(previous, current, steps, _native_registration(body, key))
    request = _scope(body["packet"])
    report = {"status": "PAPER_CLEARING_" + body["status"], "effect_scope": "PERSISTENT_CANONICAL_PAPER_ACCOUNT",
        "clearing": _summary(body), "account": account, "financial_head": artifact["head"],
        "financial_journal": {name: value for name, value in artifact.items() if name != "base64"},
        "financial_account_updated": artifact["head"] != previous["financial_journal_snapshot"]["head"],
        "current_treasury": current, "treasury_reserve_quanta": reserved_quanta(current), "cash_legs": receipts,
        "as_of": request["as_of"], "consumed_at": body["consumed_at"], "request_sha256": body["request_sha256"],
        "funded_authority": False, "facts_authenticity_verified": False, "order_submitted": False,
        "treasury_payments_executed": False, "external_settlement_verified": False}
    if body["packet"]["operation"] == "INITIATE":
        report["portfolio_guard"] = _guard_proof(body, artifact)
    state = append_account_state(registry, registration["id"], previous["opening_declaration"], previous, report,
        artifact, body["request_id"], decision_as_of=request["as_of"], current_treasury=current)
    return registration, state


def _publish(registries, body, previous, plans):
    anchors = {key: state["id"] for key, state in previous.items()}
    for (ref, key), state in sorted(previous.items()):
        if key not in plans:
            continue
        registration, result = _publish_leg(registries[ref], body, state, *plans[key])
        anchors[ref, key] = result["id"]
        body["legs"].append({"journal_ref": ref, "account_id": key, "registration_id": registration["id"], "state_id": result["id"]})
    body["members"] = [{"journal_ref": ref, "account_id": key, "state_id": state}
                       for (ref, key), state in sorted(anchors.items())]
    for registry in registries.values():
        registry.append("RESULT", None, {"family": FAMILY, "record_type": RECORD, "clearing": body,
            "clearing_receipt_sha256": digest(body), "funded_authority": False})
    return _response(registries, body, body)


def _initiate(registries, refs, packet, latest, consumed, key, store):
    if type(key) is not bytes or len(key) != 32:
        raise ValueError("new clearing requires a separately supplied trusted venue public key")
    if latest is not None and latest["status"] in PENDING:
        raise ValueError("enrolled group has unresolved clearing")
    request = dict(packet["plan"])
    guard = request.pop("portfolio_guard", None)
    assessment, positions, plans = prepare_clearing_plan(registries, refs, request, guard, consumed, additional=4)
    _require_unused_obligations(registries, request)
    origin = {"plan": packet["plan"], "positions": [asdict(row) for row in positions], "venue_public_key": key.hex(),
              "initiated_at": iso(consumed), "settlement_due_at": packet["settlement_due_at"]}
    _validate_deadline(origin, consumed)
    steps, bounds = _risk_scenarios(assessment, origin)
    _, histories, _, enrollment, _ = assessment
    previous = {(ref, history[-1]["account_id"]): history[-1] for ref, history in histories}
    body = _body(packet, request, origin, latest, consumed, store=store, reconciliation=None, enrollment=enrollment, bounds=bounds)
    return _publish(registries, body, previous, {account: (current, steps[account]) for account, (current, _) in plans.items()})


def _recover(registries, packet, latest, consumed, store):
    if latest is None or latest["clearing_id"] != packet["clearing_id"]:
        raise ValueError("clearing recovery requires its latest original group receipt")
    origin = latest["origin"]
    result = _phase(origin, latest, packet, consumed)
    if packet["operation"] == "RECONCILE":
        _require_unused_statement(registries, packet["statement"])
    histories = _histories(registries, latest)
    previous, plans = {}, {}
    positions = {row["node_id"]: row for row in origin["positions"]}
    scale = cash_scale(origin["plan"]["asset"])
    for (ref, key), history in histories.items():
        state = history[-1]
        registry = registries[ref]
        if state["id"] != _member_map(latest)[ref, key] or instant(packet["as_of"]) < account_predecessor_cutoff(state):
            raise ValueError("clearing recovery member state or clock changed")
        if set(pending_account_operations(registry, key)) - {digest(latest)}:
            raise ValueError("clearing recovery member has another unfinished instruction")
        previous[ref, key] = state
        if key in positions:
            require_revision_capacity(registry, state, additional={"SUSPENSE": 3, "DEFAULTED": 2}.get(result["status"], 1))
            _, native = verified_account_snapshot(state, registry=registry)
            steps = clearing_step(scale, positions[key], latest["origin_sha256"], latest["status"], result["status"], native.balances,
                                  prior_distribution=(latest["reconciliation"] or {}).get("distribution"),
                                  distribution=result.get("distribution"))
            plans[key] = treasury_state(state), steps
    body = _body(packet, packet, origin, latest, consumed, store=store, reconciliation=result,
                 enrollment=latest["enrollment_sha256"], bounds={})
    return _publish(registries, body, previous, plans)


def apply_paper_clearing(root, packet, *, peer_roots=(), store="demo", trusted_venue_public_key=None, expected_group_head=None):
    """Publish every local leg and reciprocal receipt together, or publish none."""
    packet = json.loads(json.dumps(packet, allow_nan=False))
    request = _scope(packet)
    if expected_group_head is not None:
        digest_ref(expected_group_head, "external clearing group head")
    if trusted_venue_public_key is not None and (type(trusted_venue_public_key) is not bytes or len(trusted_venue_public_key) != 32):
        raise ValueError("trusted venue public key must be exactly 32 raw bytes")
    if len(json.dumps(packet, allow_nan=False).encode()) > 512 * 1024:
        raise ValueError("bounded clearing instruction required")
    paths = _assessment_paths(root, peer_roots)
    refs = [digest(str(path)) for path in paths]
    reader = packet["operation"] == "READ"
    transaction = read_paper_journals if reader else atomic_paper_journals
    with transaction(dict(zip(refs, paths, strict=True)), store=store) as registries:
        latest = _reciprocal(registries, request)
        if expected_group_head is not None and (latest is None or digest(latest) != expected_group_head):
            raise ValueError("external clearing group head differs from current reciprocal receipt")
        if reader:
            saved = _reciprocal(registries, request, clearing_id=request["clearing_id"])
        else:
            saved = _reciprocal(registries, request, request_id=request["request_id"])
        if saved is not None:
            if not reader and saved["packet"] != packet:
                raise ValueError("clearing request identity is bound to different inputs")
            if trusted_venue_public_key is not None and trusted_venue_public_key.hex() != saved["origin"]["venue_public_key"]:
                raise ValueError("clearing retry cannot change its pinned venue key")
            return _response(registries, saved, latest)
        if reader:
            raise ValueError("unknown clearing identity")
        consumed = now_utc()
        if packet["operation"] == "INITIATE":
            return _initiate(registries, refs, packet, latest, consumed, trusted_venue_public_key, store)
        if trusted_venue_public_key is not None:
            raise ValueError("clearing recovery cannot replace its pinned venue key")
        return _recover(registries, packet, latest, consumed, store)


def _candidate_packet(request, envelope, consumed):
    identity = digest({"evidence": envelope, "at": iso(consumed)})
    return {**request, **envelope, "operation": "RECONCILE", "request_id": "venue-read:" + identity,
            "as_of": iso(consumed), "expires_at": iso(consumed + timedelta(minutes=5))}


async def read_reconciliation_candidate(root, request, *, session, endpoint, peer_roots=(), store="demo",
                                        expected_group_head=None):
    """Verify a read-only feed against the pinned origin; return an explicit candidate, not an admission."""
    from ..adapters.clearing_statements import fetch_clearing_statement

    request = json.loads(json.dumps(request, allow_nan=False))
    _scope(request)
    if request["operation"] != "READ":
        raise ValueError("statement retrieval requires a read-only clearing request")
    saved = apply_paper_clearing(root, request, peer_roots=peer_roots, store=store,
                                 expected_group_head=expected_group_head)
    prior = saved["receipt"]
    if prior["status"] not in PENDING:
        raise ValueError("clearing is already closed")
    envelope = await fetch_clearing_statement(session, endpoint, saved["clearing_sha256"])
    consumed = now_utc()
    packet = _candidate_packet(request, envelope, consumed)
    reconciliation = _phase(prior["origin"], prior, packet, consumed)
    # No journal lock is held during network I/O; recheck the complete group before returning.
    apply_paper_clearing(root, request, peer_roots=peer_roots, store=store,
                         expected_group_head=saved["receipt_sha256"])
    return {"packet": packet, "expected_group_head": saved["receipt_sha256"], "reconciliation": reconciliation,
            "read_only": True, "funded_authority": False, "external_settlement_verified": False}
