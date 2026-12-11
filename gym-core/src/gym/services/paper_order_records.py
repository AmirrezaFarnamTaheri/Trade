"""Scope, predecessor and frozen-transition verification for native order actions."""

from dataclasses import asdict

from ..domain.market_models import instant
from ..domain.paper_instruments import (
    MULTI_QUOTE_ACCOUNT_SCHEMA,
    account_instruments,
    require_decision_instruments,
)
from ..domain.paper_order_actions import (
    SCHEMA,
    require_guard_continuity,
    validate_consumption,
    validate_request,
)
from ..domain.persistent_paper import FAMILY, account_predecessor_cutoff
from ..domain.persistent_paper_treasury import treasury_state
from ..domain.strategy import digest

# Preserve the legacy callable without duplicating chronology.
predecessor_cutoff = account_predecessor_cutoff

def action_identity(request, evidence_root, store):
    return digest({"request": request, "evidence_root": evidence_root, "store": store})


def verify_order_lineage(registry, record, previous, *, historical=False):
    """Verify native lineage; saved responses use their committed journal boundary."""
    parent = registry.read(record["parent"]) if record["parent"] is not None else None
    is_action = parent is not None and parent.get("record_type") == "ORDER_ACTION"
    if not is_action and record["report"].get("order_action_schema") != SCHEMA:
        return
    if not is_action or parent.get("family") != FAMILY or parent.get("store") != registry.store:
        raise ValueError("paper order state lacks its registered canonical action")
    request = parent["request"]
    validate_request(request)
    opening = previous["opening_declaration"]
    if opening["schema"] == MULTI_QUOTE_ACCOUNT_SCHEMA and request["operation"]["type"] == "ADMIT":
        require_decision_instruments(opening, request["operation"]["decision"])
    bindings = ((parent["parent"], previous["id"]), (parent["previous_state_id"], previous["id"]),
                (parent["previous_revision"], previous["revision"]),
                (request["expected_account_revision"], previous["revision"]),
                (parent["account_id"], opening["account_id"]), (record["account_id"], opening["account_id"]),
                (parent["request_id"], request["request_id"]), (record["request_id"], request["request_id"]),
                (parent["request_sha256"], action_identity(request, parent["evidence_root"], registry.store)),
                (parent["inputs_sha256"], digest(parent["pinned_sources"])),
                (parent["treasury_state_sha256"], digest(treasury_state(previous))),
                (parent["previous_financial_head"], previous["financial_journal_snapshot"]["head"]))
    if (any(actual != expected for actual, expected in bindings)
            or any(request[key] != opening[key] for key in ("owner_id", "mandate_id", "account_id"))):
        raise ValueError("order action crosses its mandate, account, operation or predecessor scope")
    consumed = instant(parent["consumed_at"])
    validate_consumption(request, consumed)
    report = record["report"]
    if (instant(request["as_of"]) < account_predecessor_cutoff(previous)
            or instant(record["decision_as_of"]) != instant(request["as_of"])
            or parent["transition_version"] != 1 or report.get("order_action_schema") != SCHEMA
            or report.get("operation") != request["operation"] or report.get("as_of") != request["as_of"]
            or report.get("consumed_at") != parent["consumed_at"]
            or parent["pinned_sources"].get("consumed_at") != parent["consumed_at"]
            or report.get("request_sha256") != parent["request_sha256"]
            or report.get("inputs_sha256") != parent["inputs_sha256"]
            or report.get("transition_sha256") != parent["planned_transition_sha256"]
            or digest(report.get("order_transition")) != parent["planned_transition_sha256"]
            or report.get("order_contract") != parent["order_contract"]
            or any(report.get(key) != report["order_transition"].get(key)
                   for key in ("account", "financial_head", "orders", "order_continuity", "status"))):
        raise ValueError("order action report differs from its frozen native transition or chronology")
    _verify_guard(parent, previous, report)
    _verify_contract(registry, parent, previous, report,
                     through_state_id=record["id"] if historical else None)
    from .paper_order_lineage import verify_native_transition

    verify_native_transition(registry, parent, previous, report)


def _verify_guard(parent, previous, report):
    guard = parent["request"].get("portfolio_guard")
    proof = parent["pinned_sources"].get("portfolio_guard")
    if guard is None:
        if proof is not None or "portfolio_guard" in report:
            raise ValueError("unguarded order cannot invent portfolio authorization")
        return
    if (type(proof) is not dict or report.get("portfolio_guard") != proof
            or proof.get("guard_sha256") != digest(guard) or proof.get("allowed") is not True
            or proof.get("atomic_local_publication") is not True or proof.get("funded_authority") is not False
            or proof.get("journal_refs") != guard["journal_refs"] or proof.get("members") != guard["members"]
            or proof.get("order_id") != parent["order_contract"]["order_id"]
            or proof.get("financial_head") != report["financial_head"]
            or not any(row["journal_index"] == 0 and row["account_id"] == previous["account_id"]
                       and row["expected_state_id"] == previous["id"] for row in guard["members"])):
        raise ValueError("order portfolio guard proof differs from its registered action")


def _verify_contract(registry, parent, previous, report, *, through_state_id=None):
    operation, contract = parent["request"]["operation"], parent["order_contract"]
    orders = [row for row in report["order_continuity"]["orders"] if row["order_id"] == contract["order_id"]]
    if len(orders) != 1 or (orders[0]["instrument_id"], orders[0]["side"]) != ("paper:" + contract["symbol"], contract["side"]):
        raise ValueError("order contract differs from its native instrument or side")
    if operation["type"] == "ADMIT":
        _verify_admission_contract(parent, contract)
    else:
        origin = order_origin(registry, parent["account_id"], operation["order_id"],
                              through_state_id=through_state_id)
        require_guard_continuity(origin["request"], parent["request"])
        if (parent["origin_registration_id"] != origin["id"] or contract != origin["order_contract"]
                or origin["previous_revision"] >= previous["revision"]
                or instant(origin["consumed_at"]) > instant(parent["consumed_at"])):
            raise ValueError("order continuation is not bound to its original native admission")
    transition = report["order_transition"]
    opening = previous["opening_declaration"]
    if opening["schema"] == MULTI_QUOTE_ACCOUNT_SCHEMA:
        instrument = account_instruments(opening).get(contract["symbol"])
        if (instrument is None or orders[0]["base"] != asdict(instrument.base)
                or orders[0]["quote"] != asdict(instrument.quote)
                or transition.get("principal_quote") != orders[0]["quote"]
                or report.get("principal_quote") != transition["principal_quote"]):
            raise ValueError("native order principal differs from its immutable quote denomination")
    expected_count = int(operation["type"] == "ADMIT")
    principal = sum(fill["fill"]["quote_quanta"] for order in transition["orders"] for fill in order.get("fills", []))
    if (transition["admitted_decisions"] != expected_count or transition["new_principal_quote_quanta"] != principal
            or (operation["type"] != "FILL" and principal)):
        raise ValueError("order action cannot invent or duplicate native decision and principal charges")


def _verify_admission_contract(parent, contract):
    from decimal import Decimal

    operation = parent["request"]["operation"]
    decision = operation["decision"]
    proposal = decision["proposals"][0]
    symbol = proposal["instrument_id"].partition(":")[2]
    market = next(row for row in decision["markets"] if row["symbol"] == symbol)
    key = digest(decision)[:32] + "-0"
    expected = {"order_id": "paper-order-" + key, "symbol": symbol, "side": contract["side"],
        "proposal_id": proposal["proposal_id"], "lease_id": "paper-lease-" + key,
        "fee_rate": str(Decimal(market["fee_rate"])), "max_fill_events": operation["max_fill_events"],
        "admitted_at": parent["consumed_at"], "replaces_order_id": operation["replaces_order_id"],
        "decision_sha256": digest(decision)}
    if contract != expected or parent["origin_registration_id"] is not None:
        raise ValueError("native order terms differ from the immutable admission request")


def order_origin(registry, account_id, order_id, *, through_state_id=None):
    """Find one admission, optionally as of an immutable account-state event.

    Live inspection deliberately searches the full journal to detect conflicting
    admissions. Historical retrieval cannot depend on records appended after its
    committed result. An absent or foreign cutoff fails closed.
    """
    cutoff = 2**63 - 1
    if through_state_id is not None:
        row = registry.event_query(
            "SELECT seq,id,body FROM {events} WHERE id=? AND json_extract(body,'$.family')=? "
            "AND json_extract(body,'$.record_type')='ACCOUNT_STATE' AND json_extract(body,'$.store')=? "
            "AND json_extract(body,'$.account_id')=?",
            (through_state_id, FAMILY, registry.store, account_id)).fetchone()
        if row is None:
            raise ValueError("order continuation requires one native explicit admission in this account")
        registry.read_record(row[1], row[2])
        cutoff = row[0]
    rows = registry.event_query("SELECT id,body FROM {events} WHERE seq<=? AND json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='ORDER_ACTION' AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.account_id')=? AND json_extract(body,'$.request.operation.type')='ADMIT' "
        "AND json_extract(body,'$.order_contract.order_id')=? LIMIT 2",
        (cutoff, FAMILY, registry.store, account_id, order_id)).fetchall()
    if len(rows) != 1:
        raise ValueError("order continuation requires one native explicit admission in this account")
    return registry.read_record(*rows[0])
