"""Bounded explicit PAPER order admission and declared lifecycle observations."""

import json
from datetime import timedelta

from .decision_contracts import identifier
from .decision_workflow import integer
from .market_models import fields, instant
from .paper_instruments import MAX_ASSET_QUANTA
from .persistent_paper import MAX_REVISIONS, validate_decision

SCHEMA = "tradinggym-paper-order-action/1"
OBSERVATIONS = frozenset({"WORKING", "DELIVERY_UNKNOWN", "NOT_SENT", "BEGIN_SEND", "BEGIN_CANCEL",
                          "CANCEL_NOT_SENT", "CANCEL_UNKNOWN", "CANCEL_ACK", "TERMINAL", "REJECTED"})


def validate_request(value):
    fields(value, "schema request_id owner_id mandate_id account_id expected_account_revision as_of expires_at "
           "max_observation_age_seconds evidence operation")
    if value["schema"] != SCHEMA or len(json.dumps(value, allow_nan=False).encode()) > 256 * 1024:
        raise ValueError("a bounded explicit PAPER order action is required")
    for key in ("request_id", "owner_id", "mandate_id", "account_id"):
        identifier(value[key], key)
    integer(value["expected_account_revision"], "expected account revision", 1, MAX_REVISIONS - 1)
    integer(value["max_observation_age_seconds"], "observation age", 1, 86400)
    at, expires = instant(value["as_of"]), instant(value["expires_at"])
    if not timedelta(0) < expires - at <= timedelta(days=1):
        raise ValueError("order action expiry must follow its cutoff and be within one day")
    evidence = value["evidence"]
    fields(evidence, "basis observation_id observed_at known_at source_ref")
    if evidence["basis"] != "DECLARED_PAPER_SCENARIO":
        raise ValueError("order continuity accepts explicitly declared PAPER observations only")
    for key in ("observation_id", "source_ref"):
        identifier(evidence[key], key)
    if not instant(evidence["observed_at"]) <= instant(evidence["known_at"]) <= at:
        raise ValueError("order evidence clocks must be causal at the action cutoff")
    operation = value["operation"]
    if type(operation) is not dict or type(operation.get("type")) is not str:
        raise ValueError("typed order operation required")
    if operation["type"] == "ADMIT":
        _admission(value)
    else:
        _continuation(operation)


def _admission(request):
    operation = request["operation"]
    fields(operation, "type decision replaces_order_id lease_seconds max_fill_events")
    integer(operation["lease_seconds"], "order capital lease", 1, 86400)
    integer(operation["max_fill_events"], "maximum fill events", 1, 32)
    if operation["replaces_order_id"] is not None:
        identifier(operation["replaces_order_id"], "replaced order ID")
    decision = operation["decision"]
    validate_decision(decision)
    if decision["simulation"] != "FULL_FILL_AT_SUPPLIED_BOOK" or len(decision["proposals"]) != 1:
        raise ValueError("order admission requires one native proposal and the declared book-limit model")
    keys = ("request_id", "expected_account_revision", "as_of", "expires_at")
    if (any(decision[key] != request[key] for key in keys)
            or any(decision["mandate"][key] != request[key] for key in ("owner_id", "mandate_id", "account_id"))):
        raise ValueError("admission decision must match its order action identity, scope and clocks")


def _continuation(operation):
    kind = operation["type"]
    if kind == "OBSERVE":
        fields(operation, "type order_id event quantity_quanta")
        if type(operation["event"]) is not str or operation["event"] not in OBSERVATIONS:
            raise ValueError("unsupported PAPER order observation")
        if operation["event"] == "TERMINAL":
            integer(operation["quantity_quanta"], "terminal filled quantity", 0, MAX_ASSET_QUANTA)
        elif operation["quantity_quanta"] is not None:
            raise ValueError("only terminal observations carry a quantity")
    elif kind == "FILL":
        fields(operation, "type order_id quantity_quanta")
        integer(operation["quantity_quanta"], "partial fill quantity", 1, MAX_ASSET_QUANTA)
    elif kind == "SETTLE":
        fields(operation, "type order_id filled_quanta residual_holds")
        integer(operation["filled_quanta"], "settled filled quantity", 0, MAX_ASSET_QUANTA)
        holds = operation["residual_holds"]
        if type(holds) is not dict or len(holds) > 2:
            raise ValueError("settlement requires at most two explicit residual asset holds")
        for asset, quantity in holds.items():
            identifier(asset, "residual asset")
            integer(quantity, "residual hold quantity", 1, MAX_ASSET_QUANTA)
    elif kind == "VOID_UNSENT":
        fields(operation, "type order_id")
    else:
        raise ValueError("unsupported explicit PAPER order operation")
    identifier(operation["order_id"], "native order ID")


def validate_consumption(request, consumed_at):
    if not instant(request["as_of"]) <= consumed_at < instant(request["expires_at"]):
        raise ValueError("order action cutoff is future or the request has expired")
    if consumed_at - instant(request["evidence"]["observed_at"]) > timedelta(
        seconds=request["max_observation_age_seconds"]
    ):
        raise ValueError("declared order observation is stale at consumption")


def admission_instruction(request):
    operation = request["operation"]
    return operation["type"] == "ADMIT" or (operation["type"] == "OBSERVE" and operation["event"] == "BEGIN_SEND")
