"""Bind persistent financial instructions to one verified native journal event."""

import json
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from ..adapters.sqlite_access import open_readonly_sqlite
from ..domain.accounting.cash_fx import CashFXEvent, CashFXPhase
from ..domain.market_models import instant
from ..domain.paper_financial_actions import (
    REGISTER_RISK,
    SCHEMA,
    require_account_risk_policy,
    validate_consumption,
    validate_request,
)
from ..domain.persistent_paper import FAMILY, account_predecessor_cutoff
from ..domain.persistent_paper_treasury import treasury_state
from ..domain.spot_risk import SpotAdmissionRisk
from ..domain.strategy import digest
from .persistent_paper_snapshots import require_history_prefix, restore_journal

RECORD_TYPE = "FINANCIAL_ACTION"


def instruction_identity(request, store):
    return digest({"request": request, "store": store})


def require_unused_quote(registry, request, *, before_seq=2**63 - 1):
    if request["operation"]["type"] != CashFXPhase.EXECUTE.value:
        return
    rows = registry.event_query("SELECT id,body FROM {events} WHERE seq<? AND json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')=? AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.request.operation.type')=? "
        "AND json_extract(body,'$.request.operation.terms.quote_evidence_ref')=? LIMIT 1",
        (before_seq, FAMILY, RECORD_TYPE, registry.store, CashFXPhase.EXECUTE.value,
         request["operation"]["terms"]["quote_evidence_ref"])).fetchall()
    if rows:
        registry.read_record(*rows[0])
        raise ValueError("FX quote already consumed in this persistent PAPER store")


def _verify_cash_guard(registry, registration, previous, report, before_seq):
    guard = registration["request"].get("portfolio_guard")
    proof = registration.get("portfolio_guard")
    if guard is None:
        if proof is not None or "portfolio_guard" in report:
            raise ValueError("unguarded FX cannot invent portfolio authorization")
        return
    if (type(proof) is not dict or report.get("portfolio_guard") != proof
            or proof.get("guard_sha256") != digest(guard) or proof.get("allowed") is not True
            or proof.get("atomic_local_publication") is not True or proof.get("funded_authority") is not False
            or proof.get("journal_refs") != guard["journal_refs"] or proof.get("members") != guard["members"]
            or proof.get("financial_head") != report["financial_head"]
            or not any(row["journal_index"] == 0 and row["account_id"] == previous["account_id"]
                       and row["expected_state_id"] == previous["id"] for row in guard["members"])):
        raise ValueError("FX portfolio guard proof differs from its registered action")
    opening = previous["opening_declaration"]
    row = registry.event_query("SELECT id,body FROM {events} WHERE seq<? AND json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='PORTFOLIO_ENROLLMENT' AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.enrollment.owner_id')=? AND json_extract(body,'$.enrollment.mandate_id')=? "
        "ORDER BY seq DESC LIMIT 1", (before_seq, FAMILY, registry.store, opening["owner_id"], opening["mandate_id"])).fetchone()
    if row is None:
        raise ValueError("FX portfolio guard lacks its preceding local enrollment")
    enrolled = registry.read_record(*row)
    body, at = enrolled["enrollment"], instant(registration["request"]["as_of"])
    terms = body["terms"]
    members = {(guard["journal_refs"][member["journal_index"]], member["account_id"]) for member in guard["members"]}
    if (enrolled.get("enrollment_sha256") != digest(body) or proof.get("enrollment_sha256") != digest(body)
            or enrolled.get("funded_authority") is not False
            or members != {(member["journal_ref"], member["account_id"]) for member in body["members"]}
            or SpotAdmissionRisk.from_body(guard["risk"]).body() != {**terms["policy"], "minimum_quote_proceeds": "0"}
            or instant(enrolled["recorded_at"]) > at
            or not instant(terms["valid_from"]) <= at <= instant(registration["consumed_at"]) < instant(terms["expires_at"])):
        raise ValueError("FX portfolio guard differs from its historical enrolled policy")


def verify_financial_lineage(registry, record, previous):
    row = registry.event_query("SELECT seq,id,body FROM {events} WHERE id=?", (record["parent"],)).fetchone()
    registration = registry.read_record(row[1], row[2]) if row else None
    is_action = registration is not None and registration.get("record_type") == RECORD_TYPE
    report = record["report"]
    if not is_action and report.get("financial_action_schema") != SCHEMA:
        return
    if not is_action or registration.get("family") != FAMILY or previous is None:
        raise ValueError("financial action lacks its canonical registration")
    request = registration["request"]
    terms = validate_request(request)
    validate_consumption(request, terms, instant(registration["consumed_at"]))
    opening = previous["opening_declaration"]
    identity = instruction_identity(request, registry.store)
    prior_head = previous["financial_journal_snapshot"]["head"]
    head = record["financial_journal_snapshot"]["head"]
    bindings = ((registration["parent"], previous["id"]), (registration["previous_state_id"], previous["id"]),
        (registration["previous_revision"], previous["revision"]), (registration["previous_financial_head"], prior_head),
        (request["expected_account_revision"], previous["revision"]), (registration["account_id"], opening["account_id"]),
        (record["account_id"], opening["account_id"]), (registration["request_id"], request["request_id"]),
        (record["request_id"], request["request_id"]), (registration["request_sha256"], identity),
        (report.get("request_sha256"), identity), (report.get("operation"), request["operation"]),
        (report.get("consumed_at"), registration["consumed_at"]), (report.get("as_of"), request["as_of"]),
        (report.get("financial_action_schema"), SCHEMA), (report.get("native_receipt"), head),
        (report.get("status"), "FINANCIAL_ACTION_APPLIED"),
        (report.get("effect_scope"), "PERSISTENT_CANONICAL_PAPER_ACCOUNT"),
        (report.get("financial_account_updated"), True),
        (report.get("financial_head"), head), (head["seq"], prior_head["seq"] + 1),
        (record["treasury_state_sha256"], digest(treasury_state(previous))))
    if (any(actual != expected for actual, expected in bindings)
            or any(request[key] != opening[key] for key in ("owner_id", "mandate_id", "account_id"))
            or registration.get("funded_authority") is not False
            or any(report.get(key) is not False for key in ("funded_authority", "facts_authenticity_verified",
                                                           "order_submitted", "treasury_payments_executed"))
            or not instant(registration["consumed_at"]) <= instant(registration["recorded_at"]) <= instant(record["recorded_at"])
            or instant(request["as_of"]) < account_predecessor_cutoff(previous)
            or instant(record["decision_as_of"]) != instant(request["as_of"])):
        raise ValueError("financial action scope, chronology or native event binding differs")
    _verify_cash_guard(registry, registration, previous, report, row[0])
    require_unused_quote(registry, request, before_seq=row[0])
    with TemporaryDirectory(prefix="tradinggym-financial-action-verify-") as temporary:
        path = Path(temporary) / "financial.sqlite3"
        native = restore_journal(record["financial_journal_snapshot"], record["account_id"], path)
        require_history_prefix(path, [prior_head])
        with closing(open_readonly_sqlite(path)) as database:
            stamp, payload = database.execute("SELECT ts_committed,payload_json FROM ledger_transactions WHERE seq=?",
                                              (head["seq"],)).fetchone()
        body = json.loads(payload)
        if instant(stamp) != instant(request["as_of"]) or native.scope_seq != head["seq"]:
            raise ValueError("financial action native clock or scope differs")
        operation = request["operation"]["type"]
        if operation == REGISTER_RISK:
            require_account_risk_policy(opening, terms.policy)
            expected = {"terms": terms.body(), "scope_revisions": [["paper", "paper", record["account_id"], prior_head["seq"]]]}
            if body.get("portfolio_mandate") != expected or body.get("event_kind") != "PORTFOLIO_RISK_MANDATE":
                raise ValueError("financial action does not bind its native risk mandate")
        else:
            event = CashFXEvent(CashFXPhase(operation), terms)
            expected_origin = identity if event.phase == CashFXPhase.EXECUTE else None
            if (body.get("fx_event") != event.body() or body.get("idempotency_key") != event.key
                    or body.get("origin_frame_id") != expected_origin or body.get("event_kind") != operation):
                raise ValueError("financial action does not bind its native FX terms")
