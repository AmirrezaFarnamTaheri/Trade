"""Tier 1 read-only PAPER clearing receipt, anchor, and lineage verification."""

import json
from contextlib import closing
from dataclasses import asdict
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from ..adapters.sqlite_access import open_readonly_sqlite
from ..domain.decision_contracts import digest_ref, identifier
from ..domain.market_models import fields, instant
from ..domain.model import parse_observation_time
from ..domain.paper_account_transfers import (
    _clearing_predecessor,
    project_clearing_cash,
    validate_clearing_plan,
)
from ..domain.paper_clearing_lifecycle import (
    PENDING,
    SCHEMA,
    TERMINAL,
    clearing_step,
    match_statement,
)
from ..domain.paper_instruments import cash_scale
from ..domain.paper_order_actions import validate_portfolio_guard
from ..domain.paper_treasury_transition import plan_reciprocal_cash
from ..domain.persistent_paper import FAMILY, account_predecessor_cutoff
from ..domain.persistent_paper_treasury import treasury_state
from ..domain.strategy import digest
from .paper_account_verification import verified_account_snapshot
from .paper_enrollment_records import verify_historical_enrollment
from .persistent_paper_snapshots import account_scope, restore_journal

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


def _guard_proof(body, artifact):
    guard = body["origin"]["plan"]["portfolio_guard"]
    return {"guard_sha256": digest(guard), "journal_refs": guard["journal_refs"], "members": guard["members"],
            "enrollment_sha256": body["enrollment_sha256"], "allowed": True, "financial_head": artifact["head"],
            "bounds": body["risk_bounds"], "atomic_local_publication": True, "funded_authority": False,
            "complete_portfolio_membership_verified": False, "marks_authenticity_verified": False}


def _native_registration(body, account):
    return {"account_id": account, "request": {"operation": body["packet"]}, "consumed_at": body["consumed_at"],
            "request_id": body["request_id"], "request_sha256": digest({"clearing_request": body["request_sha256"], "account_id": account})}


def _historical_phase(registry, body, receipt_seq):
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
