"""Atomic persistent multilateral PAPER settlement and reciprocal recovery."""

import json
from dataclasses import asdict
from datetime import timedelta

from ..domain.decision_contracts import digest_ref, identifier
from ..domain.market_models import fields, instant
from ..domain.model import iso, now_utc, parse_observation_time
from ..domain.paper_clearing_lifecycle import (
    PENDING,
    SCHEMA,
    TERMINAL,
    clearing_step,
    match_statement,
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
from .paper_account_verification import verified_account_snapshot, verify_account_state
from .paper_history_policy import require_revision_capacity
from .persistent_paper_snapshots import account_scope
from .trading.account_twin import risk_bounds

RECORD = "PAPER_CLEARING_RESULT"
LEG = "PAPER_CLEARING_LEG"


def _ref(registry):
    return digest(str((registry.root / "experiments.sqlite3").resolve()))


def _scope(packet):
    if type(packet) is not dict or packet.get("schema") != SCHEMA:
        raise ValueError("explicit versioned PAPER clearing instruction required")
    operation = packet.get("operation")
    if operation == "INITIATE":
        fields(packet, "schema operation plan settlement_due_at")
        request = packet["plan"]
        if type(request) is not dict:
            raise ValueError("clearing initiation requires a plan")
    elif operation == "READ":
        fields(packet, "schema operation owner_id mandate_id clearing_id")
        request = packet
    elif operation in ("RECONCILE", "MARK_OVERDUE"):
        fields(packet, "schema operation request_id owner_id mandate_id clearing_id as_of expires_at"
               + (" statement signature" if operation == "RECONCILE" else ""))
        request = packet
    else:
        raise ValueError("unsupported clearing lifecycle operation")
    for key in ("owner_id", "mandate_id", "clearing_id"):
        identifier(request.get(key), key)
    if operation != "READ":
        identifier(request.get("request_id"), "clearing request")
    return request


def _member_map(body):
    return {(row["journal_ref"], row["account_id"]): row["state_id"] for row in body["members"]}


def _validate_receipt(registry, record):
    body = record["clearing"]
    origin, packet = body["origin"], body["packet"]
    request, guard = _scope(packet), origin["plan"]["portfolio_guard"]
    members = {(guard["journal_refs"][row["journal_index"]], row["account_id"]) for row in guard["members"]}
    anchors, legs = _member_map(body), body["legs"]
    participants = {row["account_id"] for row in origin["plan"]["participants"]}
    if (body["schema"] != SCHEMA or record.get("funded_authority") is not False
            or record["clearing_receipt_sha256"] != digest(body) or body["origin_sha256"] != digest(origin)
            or body["request_sha256"] != digest({"request": packet, "store": registry.store})
            or body["status"] not in PENDING | TERMINAL or _ref(registry) not in body["journal_refs"]
            or body["journal_refs"] != guard["journal_refs"] or set(anchors) != members
            or len(anchors) != len(body["members"]) or len(legs) != len(participants)
            or {row["account_id"] for row in legs} != participants
            or any(anchors.get((row["journal_ref"], row["account_id"])) != row["state_id"] for row in legs)
            or any(body[key] != request[key] or body[key] != origin["plan"][key]
                   for key in ("owner_id", "mandate_id", "clearing_id")) or body["request_id"] != request["request_id"]):
        raise ValueError("invalid reciprocal clearing receipt binding")
    return body


def _local_receipt(registry, *, owner=None, mandate=None, clearing_id=None, request_id=None,
                   account_id=None, before_seq=None):
    sql = ("SELECT seq,id,body FROM {events} WHERE json_extract(body,'$.family')=? "
           "AND json_extract(body,'$.record_type')=? AND json_extract(body,'$.store')=?")
    params = (FAMILY, RECORD, registry.store)
    for key, value in (("owner_id", owner), ("mandate_id", mandate), ("clearing_id", clearing_id), ("request_id", request_id)):
        if value is not None:
            sql += " AND json_extract(body,?)=?"
            params += ("$.clearing." + key, value)
    if account_id is not None:
        sql += (" AND EXISTS(SELECT 1 FROM json_each(body,'$.clearing.members') m "
                "WHERE json_extract(m.value,'$.account_id')=? AND json_extract(m.value,'$.journal_ref')=?)")
        params += (account_id, _ref(registry))
    if before_seq is not None:
        sql += " AND seq<?"
        params += (before_seq,)
    rows = registry.event_query(sql + " ORDER BY seq DESC LIMIT 2", params).fetchall()
    if not rows:
        return None
    if request_id is not None and len(rows) != 1:
        raise ValueError("duplicate clearing request identity")
    seq, key, encoded = rows[0]
    return seq, _validate_receipt(registry, registry.read_record(key, encoded))


def _reciprocal(registries, request, **lookup):
    rows = [_local_receipt(registry, owner=request["owner_id"], mandate=request["mandate_id"], **lookup)
            for registry in registries.values()]
    if all(row is None for row in rows):
        return None
    if any(row is None for row in rows) or any(row[1] != rows[0][1] for row in rows):
        raise ValueError("clearing receipt counterpart is missing or disagrees")
    return rows[0][1]


def _account_clearing_at(registry, account_id, through_seq):
    return _local_receipt(registry, account_id=account_id,
                          before_seq=None if through_seq is None else through_seq + 1)


def clearing_checkpoint(registry, account_id, *, through_seq=None):
    """Return the most recent local clearing receipt binding at an inclusive cutoff."""
    row = _account_clearing_at(registry, account_id, through_seq)
    return digest(row[1]) if row is not None else None


def pending_clearings(registry, account_id, *, through_seq=None):
    row = _account_clearing_at(registry, account_id, through_seq)
    return [digest(row[1])] if row is not None and row[1]["status"] in PENDING else []


def require_unused_clearing_ids(registry, identities):
    for key in identities:
        row = registry.event_query("SELECT 1 FROM {events} WHERE json_extract(body,'$.family')=? "
            "AND json_extract(body,'$.record_type')=? AND json_extract(body,'$.store')=? "
            "AND json_extract(body,'$.clearing.packet.operation')='INITIATE' "
            "AND (json_extract(body,'$.clearing.clearing_id')=? OR EXISTS(SELECT 1 "
            "FROM json_each(body,'$.clearing.origin.plan.obligations') o WHERE json_extract(o.value,'$.transfer_id')=?)) LIMIT 1",
            (FAMILY, RECORD, registry.store, key, key)).fetchone()
        if row:
            raise ValueError("clearing or obligation identity has already been consumed")


def _require_unused_obligations(registries, request):
    from .paper_account_transfer_records import find_batches

    identities = (request["clearing_id"], *(row["transfer_id"] for row in request["obligations"]))
    for registry in registries.values():
        require_unused_clearing_ids(registry, identities)
        for key in identities:
            movement = registry.event_query("SELECT 1 FROM {events} WHERE json_extract(body,'$.family')=? "
                "AND json_extract(body,'$.record_type')='TREASURY_ACTION' AND json_extract(body,'$.store')=? "
                "AND json_extract(body,'$.request.operation.movement_id')=? LIMIT 1", (FAMILY, registry.store, key)).fetchone()
            if movement or find_batches(registry, "transfer_id", key):
                raise ValueError("clearing obligation identity was used by an existing cash movement")


def _require_unused_statement(registries, statement):
    for registry in registries.values():
        if registry.event_query("SELECT 1 FROM {events} WHERE json_extract(body,'$.family')=? "
                "AND json_extract(body,'$.record_type')=? AND json_extract(body,'$.store')=? "
                "AND json_extract(body,'$.clearing.packet.statement.venue_id')=? "
                "AND json_extract(body,'$.clearing.packet.statement.statement_id')=? LIMIT 1",
                (FAMILY, RECORD, registry.store, statement["venue_id"], statement["statement_id"])).fetchone():
            raise ValueError("venue statement identity has already been consumed")


def _summary(body):
    reconciliation = body["reconciliation"] or {}
    return {"clearing_id": body["clearing_id"], "origin_sha256": body["origin_sha256"],
            "request_sha256": body["request_sha256"], "status": body["status"],
            "venue_signature_verified": reconciliation.get("venue_signature_verified", False),
            "statement_matches": reconciliation.get("statement_matches", False), "external_settlement_verified": False}


def _require_anchors(registries, body, member_states):
    anchors = _member_map(body)
    if set(body["journal_refs"]) != set(registries) or set(anchors) != set(member_states):
        raise ValueError("clearing receipt counterpart requires its original enrolled group")
    if any(state not in member_states[key] for key, state in anchors.items()):
        raise ValueError("clearing receipt counterpart history omits a recorded member state")
    for leg in body["legs"]:
        registry = registries[leg["journal_ref"]]
        row = registry.event_query("SELECT id,body FROM {events} WHERE id=?", (leg["state_id"],)).fetchone()
        state = registry.read_record(*row) if row else None
        if state is None or state["parent"] != leg["registration_id"] or state["report"].get("clearing") != _summary(body):
            raise ValueError("clearing receipt counterpart lacks its native leg")


def verified_clearing_anchors(registries, request, member_states):
    """Check reciprocal lineage without requiring the obligation to be closed."""
    body = _reciprocal(registries, request)
    if body is not None:
        _require_anchors(registries, body, member_states)
    return body


def validate_clearing_anchors(registries, request, member_states):
    body = verified_clearing_anchors(registries, request, member_states)
    if body is not None and body["status"] in PENDING:
        raise ValueError("enrolled portfolio has an unresolved multilateral clearing")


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


def _validate_deadline(origin, consumed, *, historical=False):
    clock = instant if historical else parse_observation_time
    due = clock(origin["settlement_due_at"])
    plan = origin["plan"]
    if not consumed < due <= consumed + timedelta(days=30) or due >= instant(plan["agreement"]["expires_at"]):
        raise ValueError("settlement deadline must be future, bounded and covered by the agreement")
    if any(row["facts"]["access_expires_at"] is not None and due >= instant(row["facts"]["access_expires_at"])
           for row in plan["participants"]):
        raise ValueError("declared participant access must cover the settlement deadline")
    digest_ref(origin["venue_public_key"], "pinned venue public key")


def _risk_scenarios(assessment, origin):
    from ..domain.paper_account_transfers import project_clearing_cash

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


def _phase(origin, prior, packet, consumed, *, historical=False):
    clock = instant if historical else parse_observation_time
    at, expires = clock(packet["as_of"]), clock(packet["expires_at"])
    if not at <= consumed < expires or not timedelta(0) < expires - at <= timedelta(days=1):
        raise ValueError("clearing recovery instruction is future, expired or unbounded")
    if not historical and at < instant(prior["consumed_at"]):
        raise ValueError("clearing recovery cutoff precedes its preceding clearing receipt")
    if prior["status"] not in PENDING:
        raise ValueError("clearing is already closed")
    if packet["operation"] == "MARK_OVERDUE":
        if prior["status"] != "PENDING" or at < instant(origin["settlement_due_at"]):
            raise ValueError("local overdue quarantine requires an outstanding clearing past its deadline")
        return {"status": "SUSPENSE", "statement_matches": False, "differences": [],
                "reason": "DEADLINE_EXPIRED_NO_STATEMENT", "venue_signature_verified": False,
                "external_settlement_verified": False}
    return match_statement(origin, prior["status"], prior["packet"].get("statement"), packet["statement"],
                           packet["signature"], at, consumed,
                           prior_distribution=(prior["reconciliation"] or {}).get("distribution"), historical=historical)


def _body(packet, request, origin, previous, consumed, *, store, reconciliation, enrollment, bounds):
    return {"schema": SCHEMA, **{key: request[key] for key in ("owner_id", "mandate_id", "clearing_id", "request_id")},
            "packet": packet, "request_sha256": digest({"request": packet, "store": store}),
            "origin": origin, "origin_sha256": digest(origin), "journal_refs": origin["plan"]["portfolio_guard"]["journal_refs"],
            "previous_receipt_sha256": digest(previous) if previous is not None else None,
            "consumed_at": iso(consumed), "status": reconciliation["status"] if reconciliation is not None else "PENDING",
            "reconciliation": reconciliation, "enrollment_sha256": enrollment, "risk_bounds": bounds,
            "members": [], "legs": []}


def _guard_proof(body, artifact):
    guard = body["origin"]["plan"]["portfolio_guard"]
    return {"guard_sha256": digest(guard), "journal_refs": guard["journal_refs"], "members": guard["members"],
            "enrollment_sha256": body["enrollment_sha256"], "allowed": True, "financial_head": artifact["head"],
            "bounds": body["risk_bounds"], "atomic_local_publication": True, "funded_authority": False,
            "complete_portfolio_membership_verified": False, "marks_authenticity_verified": False}


def _native_registration(body, account):
    return {"account_id": account, "request": {"operation": body["packet"]}, "consumed_at": body["consumed_at"],
            "request_id": body["request_id"], "request_sha256": digest({"clearing_request": body["request_sha256"], "account_id": account})}


def _publish_leg(registry, body, previous, current, steps):
    from .paper_treasury_actions import simulate_treasury_steps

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
    from .paper_workspace import prepare_clearing_plan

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
    from .paper_account_transfers import atomic_paper_journals
    from .paper_workspace import _assessment_paths, read_paper_journals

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


def _historical_phase(registry, body, receipt_seq):
    from ..domain.paper_account_transfers import validate_clearing_plan
    from ..domain.paper_order_actions import validate_portfolio_guard

    origin, packet = body["origin"], body["packet"]
    request = dict(origin["plan"])
    guard = request.pop("portfolio_guard")
    initiated = instant(origin["initiated_at"])
    # Verify existing receipts under the clock semantics used when they were written.
    members, positions, _, _ = validate_clearing_plan(request, consumed_at=initiated, historical=True)
    validate_portfolio_guard(guard, next(iter(members)))
    _validate_deadline(origin, initiated, historical=True)
    if origin["positions"] != [asdict(row) for row in positions]:
        raise ValueError("clearing receipt net positions differ from original obligations")
    prior_row = _local_receipt(registry, owner=body["owner_id"], mandate=body["mandate_id"], before_seq=receipt_seq)
    prior = prior_row[1] if prior_row else None
    if body["previous_receipt_sha256"] != (digest(prior) if prior else None):
        raise ValueError("clearing receipt chain omits its preceding group receipt")
    consumed = instant(body["consumed_at"])
    if packet["operation"] == "INITIATE":
        if (packet["plan"] != origin["plan"] or packet["settlement_due_at"] != origin["settlement_due_at"]
                or consumed != initiated or body["status"] != "PENDING" or body["reconciliation"] is not None
                or body["risk_bounds"].keys() != {"PENDING", "SETTLED", "RETURNED", "WRITTEN_OFF"}
                or prior is not None and prior["status"] in PENDING):
            raise ValueError("clearing initiation receipt differs from its original plan")
        return None
    if (prior is None or prior["origin"] != origin or prior["enrollment_sha256"] != body["enrollment_sha256"]
            or body["risk_bounds"] or instant(prior["consumed_at"]) > instant(packet["as_of"])):
        raise ValueError("clearing recovery receipt differs from its original outstanding obligation")
    result = _phase(origin, prior, packet, consumed, historical=True)
    if body["reconciliation"] != result or body["status"] != result["status"]:
        raise ValueError("clearing receipt differs from its verified venue evidence")
    return prior


def _historical_leg_plan(registry, body, prior, previous, registration_seq, native):
    from ..domain.paper_account_transfers import _clearing_predecessor
    from ..domain.paper_treasury_transition import plan_reciprocal_cash
    from .paper_portfolio_enrollment import verify_historical_enrollment

    origin, key = body["origin"], previous["account_id"]
    position = next(row for row in origin["positions"] if row["node_id"] == key)
    scale = cash_scale(origin["plan"]["asset"])
    if prior is None:
        request = origin["plan"]
        member = next(row for row in request["participants"] if row["account_id"] == key)
        _clearing_predecessor(previous, request, member, scale, instant(request["as_of"]))
        verify_historical_enrollment(registry, request, body, instant(body["consumed_at"]), before_seq=registration_seq)
        guard = request["portfolio_guard"]
        if not any(row["account_id"] == key and row["expected_state_id"] == previous["id"]
                   and guard["journal_refs"][row["journal_index"]] == _ref(registry) for row in guard["members"]):
            raise ValueError("clearing leg differs from its enrolled predecessor")
        current, _ = plan_reciprocal_cash(previous, {**request, "facts": member["facts"], "operation": {"type": "NET_SETTLE"}},
            scale, position["net_payable_quanta"] - position["net_receivable_quanta"], position["fee_quanta"])
        before = "NEW"
    else:
        if _member_map(prior).get((_ref(registry), key)) != previous["id"]:
            raise ValueError("clearing recovery leg lost its preceding custody state")
        current, before = treasury_state(previous), prior["status"]
    return current, clearing_step(scale, position, body["origin_sha256"], before, body["status"], native.balances,
                                  prior_distribution=(prior["reconciliation"] or {}).get("distribution") if prior else None,
                                  distribution=(body["reconciliation"] or {}).get("distribution"))


def _verify_native_posting(record, body, step):
    from contextlib import closing
    from hashlib import sha256
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from ..adapters.sqlite_access import open_readonly_sqlite
    from .persistent_paper_snapshots import restore_journal

    head = record["financial_journal_snapshot"]["head"]
    registration = _native_registration(body, record["account_id"])
    key = "treasury:" + registration["request_sha256"] + ":0"
    postings = [[row.account.scale.asset, row.account.account_class.value, row.account.sub_key,
                 row.account.scale.atomic_exponent, str(row.delta_quanta)] for row in step.postings]
    raw = json.dumps(registration["request"]["operation"], sort_keys=True, separators=(",", ":")).encode()
    expected = {"event_kind": step.kind, "idempotency_key": key, "decision_id": body["request_id"],
                "origin_frame_id": registration["request_sha256"], "postings": postings,
                "command_class": "OBSERVED_FACT" if step.acknowledged else "PROPOSAL_ADMISSION",
                "observation": [key, sha256(raw).hexdigest()] if step.acknowledged else None}
    with TemporaryDirectory(prefix="tradinggym-clearing-lineage-") as temporary:
        path = Path(temporary) / "financial.sqlite3"
        restore_journal(record["financial_journal_snapshot"], record["account_id"], path)
        with closing(open_readonly_sqlite(path)) as database:
            stamp, payload = database.execute("SELECT ts_committed,payload_json FROM ledger_transactions WHERE seq=?", (head["seq"],)).fetchone()
        actual = json.loads(payload)
    if instant(stamp) != instant(body["consumed_at"]) or any(actual.get(name) != value for name, value in expected.items()):
        raise ValueError("clearing native posting differs from its exact instruction or evidence")
    return {"kind": step.kind, "seq": head["seq"], "tx_sha256": head["tx_sha256"],
            "evidence_class": "DECLARED_ACKNOWLEDGEMENT" if step.acknowledged else "EXPLICIT_INSTRUCTION"}


def verify_clearing_lineage(registry, record, previous, registration):
    """A completion marker cannot stand in for the actual canonical native leg."""
    from ..domain.paper_account_transfers import project_clearing_cash

    if previous is None or registration is None or registration.get("record_type") != LEG:
        raise ValueError("clearing account state lacks its native registration")
    row = _local_receipt(registry, owner=registration["owner_id"], mandate=registration["mandate_id"],
                         request_id=registration["request_id"])
    if row is None:
        raise ValueError("clearing leg lacks its atomic completion receipt")
    receipt_seq, body = row
    prior = _historical_phase(registry, body, receipt_seq)
    key, report = record["account_id"], record["report"]
    seq = registry.event_query("SELECT seq FROM {events} WHERE id=?", (registration["id"],)).fetchone()[0]
    state_seq = registry.event_query("SELECT seq FROM {events} WHERE id=?", (record["id"],)).fetchone()[0]
    request = _scope(body["packet"])
    binding = {"journal_ref": _ref(registry), "account_id": key, "registration_id": registration["id"], "state_id": record["id"]}
    if (binding not in body["legs"] or registration.get("family") != FAMILY
            or any(registration.get(name) != body[name] for name in ("owner_id", "mandate_id", "clearing_id", "request_id", "request_sha256", "origin_sha256"))
            or any(previous["opening_declaration"][name] != body[name] for name in ("owner_id", "mandate_id"))
            or registration["account_id"] != key or registration["parent"] != previous["id"]
            or registration["previous_state_id"] != previous["id"] or registration["previous_revision"] != previous["revision"]
            or record["parent"] != registration["id"] or record["request_id"] != body["request_id"]
            or not seq < state_seq < receipt_seq or instant(request["as_of"]) < account_predecessor_cutoff(previous)
            or instant(record["decision_as_of"]) != instant(request["as_of"])
            or not instant(body["consumed_at"]) <= instant(registration["recorded_at"]) <= instant(record["recorded_at"])
            or report.get("clearing") != _summary(body) or report.get("request_sha256") != body["request_sha256"]
            or report.get("consumed_at") != body["consumed_at"] or report.get("as_of") != request["as_of"]
            or any(report.get(name) is not False for name in ("funded_authority", "facts_authenticity_verified", "order_submitted", "treasury_payments_executed", "external_settlement_verified"))):
        raise ValueError("clearing account state differs from its registered leg or receipt")
    _, native = verified_account_snapshot(previous, registry=registry)
    current, steps = _historical_leg_plan(registry, body, prior, previous, seq, native)
    prior_head, head = previous["financial_journal_snapshot"]["head"], record["financial_journal_snapshot"]["head"]
    _, actual = verified_account_snapshot(record, ancestor_heads=[prior_head], registry=registry)
    projected = project_clearing_cash(account_scope(key), native.balances, steps)
    before, after = previous["report"]["account"], report["account"]
    immutable = (before.keys() | after.keys()) - {"balances", "head", "scope_seq", "journal_through"}
    if (dict(projected) != dict(actual.balances) or treasury_state(record) != current
            or any(before.get(name) != after.get(name) for name in immutable)
            or head["seq"] != prior_head["seq"] + len(steps) or (not steps and head != prior_head)
            or report.get("financial_account_updated") != bool(steps)
            or report.get("portfolio_guard") != (_guard_proof(body, record["financial_journal_snapshot"]) if prior is None else None)):
        raise ValueError("clearing leg differs from its canonical cash and custody transition")
    if report.get("cash_legs") != [_verify_native_posting(record, body, step) for step in steps]:
        raise ValueError("clearing native receipt differs from its posting")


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
