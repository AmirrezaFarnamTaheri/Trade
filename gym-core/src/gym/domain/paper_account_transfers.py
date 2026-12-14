"""Declared same-owner PAPER transfers with paired account publication."""

import json
from dataclasses import dataclass, replace
from datetime import timedelta

from .accounting.double_entry_ledger import AccountingTransaction, DoubleEntryLedger
from .decision_contracts import aware, digest_ref, identifier
from .decision_workflow import QUOTE, integer
from .instruments.quanta import AssetScaleSpec
from .market_models import fields, instant
from .model import parse_observation_time
from .paper_financial_actions import pending_cash_fx
from .paper_instruments import (
    CASH_SCALES,
    account_instruments,
    cash_scale,
)
from .paper_order_actions import validate_portfolio_guard
from .paper_treasury_actions import SCHEMA as TREASURY_SCHEMA
from .paper_treasury_actions import quanta, validate_facts
from .paper_treasury_transition import (
    plan_pending_reciprocal_cash,
    plan_reciprocal_cash,
)
from .persistent_paper import MAX_REVISIONS, account_predecessor_cutoff
from .persistent_paper_treasury import movement_scale, pending_movements, treasury_state

SCHEMA = "tradinggym-paper-account-transfer/1"
MULTICURRENCY_SCHEMA = "tradinggym-paper-account-transfer/2"
NETTING_SCHEMA = "tradinggym-paper-account-transfer/3"
CROSS_JOURNAL_SCHEMA = "tradinggym-paper-account-transfer/4"
PENDING_NET_SCHEMA = "tradinggym-paper-account-transfer/5"
BATCH_NET_SCHEMA = "tradinggym-paper-account-transfer/6"
CLEARING_PLAN_SCHEMA = "tradinggym-paper-clearing-plan/1"
PENDING_SCHEMAS = (PENDING_NET_SCHEMA, BATCH_NET_SCHEMA)
NET_SCHEMAS = (NETTING_SCHEMA, CROSS_JOURNAL_SCHEMA, *PENDING_SCHEMAS)
NET_SETTLE = "NET_SETTLE"
NET_PENDING = "NET_PENDING"
NET_OPERATIONS = (NET_SETTLE, NET_PENDING)
SIDES = ("source", "destination")


def transfer_scale(request):
    asset = request["asset"]
    if request["schema"] == SCHEMA and asset == QUOTE.asset:
        return QUOTE
    if (type(asset) is str and asset in CASH_SCALES
            and (request["schema"] in NET_SCHEMAS or
             (request["schema"] == MULTICURRENCY_SCHEMA and asset != QUOTE.asset))):
        return AssetScaleSpec(asset, CASH_SCALES[asset])
    raise ValueError("paired transfer requires an explicit supported denomination and schema")


def is_cross_journal(request):
    return (request["schema"] == CROSS_JOURNAL_SCHEMA or
            (request["schema"] in PENDING_SCHEMAS and request["journal_scope"] == "CROSS_JOURNAL"))


def validate_request(value):
    pending = type(value) is dict and value.get("schema") in PENDING_SCHEMAS
    guarded = type(value) is dict and "portfolio_guard" in value
    fields(value, "schema request_id transfer_id owner_id asset source destination as_of expires_at "
           "max_fact_age_seconds source_facts destination_facts operation" + (" journal_scope" if pending else "")
           + (" portfolio_guard" if guarded else ""))
    if pending and value["journal_scope"] not in ("SAME_JOURNAL", "CROSS_JOURNAL"):
        raise ValueError("pending reciprocal settlement requires an explicit journal scope")
    if len(json.dumps(value, allow_nan=False).encode()) > 65536:
        raise ValueError("a bounded paired paper transfer request is required")
    for key in ("request_id", "transfer_id", "owner_id"):
        identifier(value[key], key)
    scale = transfer_scale(value)
    for side in SIDES:
        account = value[side]
        fields(account, "account_id mandate_id expected_account_revision")
        identifier(account["account_id"], side + " account")
        identifier(account["mandate_id"], side + " mandate")
        integer(account["expected_account_revision"], "account revision", 1, MAX_REVISIONS - 1)
    if value["source"]["account_id"] == value["destination"]["account_id"]:
        raise ValueError("paired transfers require two distinct initialized accounts")
    integer(value["max_fact_age_seconds"], "fact age", 1, 86400)
    at, expires = instant(value["as_of"]), instant(value["expires_at"])
    if not timedelta(0) < expires - at <= timedelta(days=1):
        raise ValueError("paired transfer expiry must follow its cutoff within one day")
    for side in SIDES:
        validate_facts(value[side + "_facts"], at, value["max_fact_age_seconds"])
    operation = value["operation"]
    if guarded:
        _validate_transfer_guard(value)
    if value["schema"] in NET_SCHEMAS:
        _validate_netting(operation, at, scale, one_way=value["schema"] == CROSS_JOURNAL_SCHEMA, pending=pending,
                          batch=value["schema"] == BATCH_NET_SCHEMA)
    else:
        _validate_operation(operation, at, scale)


def _validate_transfer_guard(value):
    if (value["schema"] not in (NETTING_SCHEMA, CROSS_JOURNAL_SCHEMA)
            or value["source"]["mandate_id"] != value["destination"]["mandate_id"]):
        raise ValueError("guarded transfers require immediate net settlement within one declared mandate")
    guard = value["portfolio_guard"]
    validate_portfolio_guard(guard, value["source"]["account_id"])
    destination_index = 1 if is_cross_journal(value) else 0
    if not any(row["account_id"] == value["destination"]["account_id"]
               and row["journal_index"] == destination_index for row in guard["members"]):
        raise ValueError("portfolio guard requires its exact destination journal and account")


def _validate_netting(operation, at, scale, *, one_way=False, pending=False, batch=False):
    movement_fields = " source_movement_ids destination_movement_ids" if batch else " source_movement_id destination_movement_id"
    fields(operation, "type amount fee reverse_amount reverse_fee agreement" + (movement_fields if pending else ""))
    if operation["type"] != (NET_PENDING if pending else NET_SETTLE):
        raise ValueError("netting schema requires explicit reciprocal settlement")
    if pending:
        for side in SIDES:
            ids = operation[side + "_movement_ids"] if batch else [operation[side + "_movement_id"]]
            if type(ids) is not list or not 1 <= len(ids) <= 32:
                raise ValueError("pending reciprocal settlement requires one to 32 movement IDs per participant")
            for key in ids:
                identifier(key, "pending reciprocal movement ID")
            if len(set(ids)) != len(ids):
                raise ValueError("pending reciprocal settlement requires unique movement IDs per participant")
    quanta(operation["amount"], "amount", positive=True, scale=scale)
    quanta(operation["reverse_amount"], "reverse_amount", positive=not one_way, scale=scale)
    for key in ("fee", "reverse_fee"):
        quanta(operation[key], key, scale=scale)
    agreement = operation["agreement"]
    fields(agreement, "evidence_ref observed_at known_at expires_at")
    identifier(agreement["evidence_ref"], "netting agreement evidence")
    if not (instant(agreement["observed_at"]) <= instant(agreement["known_at"]) <= at
            < instant(agreement["expires_at"])):
        raise ValueError("netting agreement must be known and unexpired at the cutoff")


def net_settlement_amounts(request, side):
    """Signed principal payable by this participant; fee never nets."""
    operation, scale = request["operation"], transfer_scale(request)
    principal = (quanta(operation["amount"], "forward principal", positive=True, scale=scale)
                 - quanta(operation["reverse_amount"], "reverse principal",
                          positive=request["schema"] != CROSS_JOURNAL_SCHEMA, scale=scale))
    fee = quanta(operation["fee" if side == "source" else "reverse_fee"], "fee", scale=scale)
    return (principal if side == "source" else -principal), fee


def _require_settled_orders_and_fx(previous):
    account = previous["report"]["account"]
    if pending_cash_fx(account["balances"]) or any(row["state"] != "CLOSED" for row in account["orders"]):
        raise ValueError("paired initiation requires settled native orders, FX and treasury movements")


def require_settled_account(previous):
    _require_settled_orders_and_fx(previous)
    if pending_movements(treasury_state(previous)):
        raise ValueError("paired initiation requires settled native orders, FX and treasury movements")


def pending_net_amounts(request, side):
    operation, scale = request["operation"], transfer_scale(request)
    own = "amount" if side == "source" else "reverse_amount"
    peer = "reverse_amount" if side == "source" else "amount"
    return (quanta(operation[own], "pending principal", positive=True, scale=scale),
            quanta(operation[peer], "pending counterpart principal", positive=True, scale=scale))


def pending_movement_ids(request, side):
    operation = request["operation"]
    if request["schema"] == BATCH_NET_SCHEMA:
        return operation[side + "_movement_ids"]
    return [operation[side + "_movement_id"]]


def pending_net_movements(previous, request, side, scale):
    _require_settled_orders_and_fx(previous)
    pending = {row["movement_id"]: row for row in pending_movements(treasury_state(previous))}
    ids = pending_movement_ids(request, side)
    principal, _ = pending_net_amounts(request, side)
    _, fee = net_settlement_amounts(request, side)
    peer = "destination" if side == "source" else "source"
    observed = instant(request["operation"]["agreement"]["observed_at"])
    if set(pending) != set(ids):
        raise ValueError("pending reciprocal settlement requires the exact existing in-transit obligations")
    selected = [pending[key] for key in ids]
    if (any(row["kind"] != "TRANSFER" or row["destination_ref"] != request[peer]["account_id"]
            or movement_scale(row) != scale or observed < instant(row["initiated_at"]) for row in selected)
            or sum(row["amount_quanta"] for row in selected) != principal
            or sum(row["fee_quanta"] for row in selected) != fee):
        raise ValueError("pending reciprocal settlement requires the exact existing in-transit obligations and original fees")
    return selected


def plan_net_settlement(previous, request, side):
    """Plan an immediate local reciprocal settlement, not external payment confirmation."""
    scale = transfer_scale(request)
    local = {**request, "facts": request[side + "_facts"]}
    if request["operation"]["type"] == NET_PENDING:
        movements = pending_net_movements(previous, request, side, scale)
        _, incoming = pending_net_amounts(request, side)
        return plan_pending_reciprocal_cash(previous, local, scale, movements, incoming)
    require_settled_account(previous)
    principal, fee = net_settlement_amounts(request, side)
    return plan_reciprocal_cash(previous, local, scale, principal, fee)


def _validate_operation(operation, at, scale):
    if type(operation) is not dict or operation.get("type") not in ("INITIATE", "ACKNOWLEDGE"):
        raise ValueError("explicit paired initiation or acknowledgement required")
    if operation["type"] == "INITIATE":
        fields(operation, "type amount fee")
        quanta(operation["amount"], "transfer principal", positive=True, scale=scale)
        quanta(operation["fee"], "transfer fee", scale=scale)
        return
    fields(operation, "type outcome acknowledgement")
    if operation["outcome"] not in ("SETTLED", "RETURNED"):
        raise ValueError("paired transfer requires a declared settled or returned outcome")
    ack = operation["acknowledgement"]
    fields(ack, "observed_at known_at evidence_ref amount")
    identifier(ack["evidence_ref"], "transfer settlement evidence")
    quanta(ack["amount"], "acknowledged transfer principal", positive=True, scale=scale)
    if not instant(ack["observed_at"]) <= instant(ack["known_at"]) <= at:
        raise ValueError("paired settlement evidence is future or has inverted clocks")


def validate_consumption(value, consumed_at):
    if not instant(value["as_of"]) <= consumed_at < instant(value["expires_at"]):
        raise ValueError("a new paired transfer cannot be future or expired")
    for side in SIDES:
        facts = value[side + "_facts"]
        if consumed_at - instant(facts["observed_at"]) > timedelta(seconds=value["max_fact_age_seconds"]):
            raise ValueError("paired transfer access facts are stale at native consumption")
    operation = value["operation"]
    if operation["type"] in NET_OPERATIONS:
        if consumed_at >= instant(operation["agreement"]["expires_at"]):
            raise ValueError("netting agreement expired at native consumption")
    if operation["type"] in ("INITIATE", *NET_OPERATIONS):
        _active(value["source_facts"], consumed_at)
    if operation["type"] in ("INITIATE", *NET_OPERATIONS) or operation["outcome"] == "SETTLED":
        _active(value["destination_facts"], consumed_at)


def _active(facts, at):
    expiry = facts["access_expires_at"]
    if facts["status"] != "ACTIVE" or (expiry is not None and at >= instant(expiry)):
        raise ValueError("new paired outflow and destination credit require declared active unexpired access")


def source_request(request):
    operation = request["operation"]
    if operation["type"] in NET_OPERATIONS:
        raise ValueError("reciprocal settlement has no single-account treasury action")
    if operation["type"] == "INITIATE":
        action = {"type": "TRANSFER_INITIATE", "movement_id": request["transfer_id"],
                  "amount": operation["amount"], "fee": operation["fee"],
                  "destination_ref": request["destination"]["account_id"]}
    else:
        action = {"type": "TRANSFER_ACKNOWLEDGE", "movement_id": request["transfer_id"],
                  "outcome": operation["outcome"], "acknowledgement": operation["acknowledgement"]}
    return {"schema": TREASURY_SCHEMA, "request_id": request["request_id"], "owner_id": request["owner_id"],
            **request["source"], "as_of": request["as_of"], "expires_at": request["expires_at"],
            "max_fact_age_seconds": request["max_fact_age_seconds"],
            "facts": request["source_facts"], "operation": action}


def transfer_binding(request):
    return {"transfer_id": request["transfer_id"], "owner_id": request["owner_id"], "asset": request["asset"],
            **{side: {key: value for key, value in request[side].items() if key != "expected_account_revision"}
               for side in SIDES}}


@dataclass(frozen=True, slots=True)
class ClearingPosition:
    node_id: str
    gross_outgoing_quanta: int
    gross_incoming_quanta: int
    fee_quanta: int
    net_payable_quanta: int
    net_receivable_quanta: int

    @property
    def prefund_quanta(self):
        return self.net_payable_quanta + self.fee_quanta


def clearing_positions(participants, obligations):
    """Compute exact net principal and non-netted fees from normalized obligations."""
    if (type(participants) is not tuple or not 3 <= len(participants) <= 8
            or any(type(key) is not str or not key for key in participants)
            or len(set(participants)) != len(participants)):
        raise ValueError("clearing requires three to eight distinct participants")
    if type(obligations) is not tuple or not 3 <= len(obligations) <= 32:
        raise ValueError("clearing requires three to 32 obligations")
    amounts = {key: [0, 0, 0] for key in sorted(participants)}
    endpoints = set()
    for source, destination, amount, fee in obligations:
        if source not in amounts or destination not in amounts or source == destination:
            raise ValueError("clearing obligation endpoints must be distinct declared participants")
        if type(amount) is not int or amount <= 0 or type(fee) is not int or fee < 0:
            raise ValueError("clearing requires positive principal and nonnegative integer fees")
        endpoints.update((source, destination))
        amounts[source][0] += amount
        amounts[source][2] += fee
        amounts[destination][1] += amount
    if endpoints != amounts.keys():
        raise ValueError("clearing participants must exactly match all transfer endpoints")
    return tuple(ClearingPosition(key, outgoing, incoming, fee, max(outgoing - incoming, 0),
                                  max(incoming - outgoing, 0))
                 for key, (outgoing, incoming, fee) in amounts.items())


def _clearing_participants(request, at, consumed, *, clock):
    members = request["participants"]
    if type(members) is not list or not 3 <= len(members) <= 8:
        raise ValueError("clearing requires three to eight distinct participants")
    result = {}
    for member in members:
        fields(member, "account_id expected_account_revision expected_state_id facts")
        key = identifier(member["account_id"], "clearing participant")
        if key in result:
            raise ValueError("clearing requires distinct participants")
        integer(member["expected_account_revision"], "account revision", 1, MAX_REVISIONS - 1)
        digest_ref(member["expected_state_id"], "clearing predecessor")
        facts = member["facts"]
        validate_facts(facts, at, request["max_fact_age_seconds"], parse_time=clock)
        if consumed - clock(facts["observed_at"]) > timedelta(seconds=request["max_fact_age_seconds"]):
            raise ValueError("clearing access facts are stale at native consumption")
        _active(facts, consumed)
        result[key] = member
    return result


def _clearing_obligations(request, scale):
    rows = request["obligations"]
    if type(rows) is not list or not 3 <= len(rows) <= 32:
        raise ValueError("clearing requires three to 32 obligations")
    seen, normalized = {request["clearing_id"]}, []
    for row in rows:
        fields(row, "transfer_id source_account_id destination_account_id amount fee")
        key = identifier(row["transfer_id"], "clearing obligation identity")
        if key in seen:
            raise ValueError("duplicate clearing obligation identity")
        seen.add(key)
        source = identifier(row["source_account_id"], "clearing source")
        destination = identifier(row["destination_account_id"], "clearing destination")
        normalized.append((source, destination, quanta(row["amount"], "principal", positive=True, scale=scale),
                           quanta(row["fee"], "fee", scale=scale)))
    return tuple(normalized)


def _clearing_predecessor(previous, request, member, scale, at):
    opening = previous["opening_declaration"]
    if (opening["venue_id"] != "paper" or opening["account_id"] != member["account_id"]
            or previous["account_id"] != member["account_id"]
            or any(opening[key] != request[key] for key in ("owner_id", "mandate_id"))):
        raise ValueError("clearing cannot cross the declared PAPER owner, account or mandate")
    if (previous["id"] != member["expected_state_id"]
            or previous["revision"] != member["expected_account_revision"]):
        raise ValueError("clearing predecessor state or revision changed")
    if at < account_predecessor_cutoff(previous):
        raise ValueError("clearing clock precedes authoritative account availability")
    account = previous["report"]["account"]
    if account["reconciliation_breaks"]:
        raise ValueError("clearing requires reconciled native accounts")
    if ("instruments" in opening and any(bundle.base.asset == scale.asset for bundle in
            account_instruments(opening).values())):
        raise ValueError("clearing denomination cannot be a declared spot base asset")
    if any(row["asset"] == scale.asset and row["atomic_exponent"] != scale.atomic_exponent
           for row in account["balances"]):
        raise ValueError("clearing denomination conflicts with native account scale")
    require_settled_account(previous)


def validate_clearing_plan(request, *, consumed_at, historical=False):
    """Validate declared obligations, evidence and clocks without reading account state."""
    fields(request, "schema request_id clearing_id clearing_venue_id owner_id mandate_id asset as_of expires_at "
           "max_fact_age_seconds participants obligations agreement")
    if request["schema"] != CLEARING_PLAN_SCHEMA or len(json.dumps(request, allow_nan=False).encode()) > 128 * 1024:
        raise ValueError("a bounded multilateral PAPER clearing plan is required")
    for key in ("request_id", "clearing_id", "clearing_venue_id", "owner_id", "mandate_id"):
        identifier(request[key], key)
    scale = cash_scale(request["asset"])
    integer(request["max_fact_age_seconds"], "fact age", 1, 86400)
    clock = instant if historical else parse_observation_time
    at, expires, consumed = clock(request["as_of"]), clock(request["expires_at"]), aware(consumed_at)
    if not timedelta(0) < expires - at <= timedelta(days=1) or not at <= consumed < expires:
        raise ValueError("clearing instruction clock is future, expired or unbounded")
    agreement = request["agreement"]
    fields(agreement, "evidence_ref observed_at known_at expires_at")
    identifier(agreement["evidence_ref"], "clearing agreement evidence")
    if not (clock(agreement["observed_at"]) <= clock(agreement["known_at"]) <= at
            <= consumed < clock(agreement["expires_at"])):
        raise ValueError("clearing agreement must be known and unexpired at native consumption")
    members = _clearing_participants(request, at, consumed, clock=clock)
    positions = clearing_positions(tuple(members), _clearing_obligations(request, scale))
    return members, positions, scale, at


def plan_multilateral_net_settlement(previous_states, request, *, consumed_at):
    """Prepare all native legs for a new immediate local PAPER clearing instruction.

    This is a pure plan for verified predecessor records. It does not publish
    anything, authorize the group, or establish external settlement. A writer
    must still verify reciprocal enrollment, risk, and durable atomic completion.
    """
    members, positions, scale, at = validate_clearing_plan(request, consumed_at=consumed_at)
    if type(previous_states) is not dict or previous_states.keys() != members.keys():
        raise ValueError("clearing requires the exact declared participant predecessor states")
    plans = {}
    for position in positions:
        key = position.node_id
        previous, member = previous_states[key], members[key]
        _clearing_predecessor(previous, request, member, scale, at)
        local = {**request, "facts": member["facts"], "operation": {"type": NET_SETTLE}}
        principal = position.net_payable_quanta - position.net_receivable_quanta
        current, steps = plan_reciprocal_cash(previous, local, scale, principal, position.fee_quanta)
        plans[key] = current, [replace(step, kind="MULTILATERAL_PAPER_NET_SETTLEMENT") for step in steps]
    return positions, plans


def project_clearing_cash(scope, balances, steps):
    """Use canonical double-entry validation to preview a native leg without posting it."""
    projected = dict(balances)
    for ordinal, step in enumerate(steps):
        transaction = AccountingTransaction(scope, f"clearing-preview:{ordinal}", step.kind, step.postings)
        projected.update(DoubleEntryLedger.apply(transaction, projected))
    return tuple((account, amount) for account, amount in projected.items() if amount)
