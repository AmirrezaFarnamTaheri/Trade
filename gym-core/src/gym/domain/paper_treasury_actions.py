"""Explicit, revision-bound PAPER reserve and cash-movement instructions."""

import json
from datetime import timedelta

from .decision_contracts import identifier
from .decision_workflow import QUOTE, amount, integer
from .market_models import fields, instant
from .paper_instruments import cash_scale
from .paper_order_actions import validate_portfolio_guard
from .persistent_paper import MAX_REVISIONS, treasury_reserve

SCHEMA = "tradinggym-paper-treasury-action/1"
DENOMINATED_SCHEMA = "tradinggym-paper-treasury-action/2"
KINDS = ("SET_RESERVE", "PAYMENT_INITIATE", "PAYMENT_ACKNOWLEDGE", "TRANSFER_INITIATE", "TRANSFER_ACKNOWLEDGE")
STATUSES = ("ACTIVE", "WITHDRAWAL_HALTED", "FROZEN", "UNCONFIRMED_DEPOSIT")


def quanta(value, name, *, positive=False, scale=QUOTE):
    result = scale.quanta(amount(value, name, positive=positive))
    if result > 10**30:
        raise ValueError("treasury amount exceeds the bounded operation contract")
    return result


def validate_facts(facts, at, max_age, *, parse_time=instant):
    fields(facts, "status access_expires_at observed_at known_at evidence_ref")
    identifier(facts["evidence_ref"], "facts evidence reference")
    if facts["status"] not in STATUSES:
        raise ValueError("explicit supported account access status required")
    if facts["access_expires_at"] is not None:
        parse_time(facts["access_expires_at"])
    observed, known = parse_time(facts["observed_at"]), parse_time(facts["known_at"])
    if not observed <= known <= at or at - observed > timedelta(seconds=max_age):
        raise ValueError("treasury operation facts are future, inverted or stale")


def _validate_operation(operation, at, scale):
    if type(operation) is not dict or operation.get("type") not in KINDS:
        raise ValueError("supported explicit treasury action required")
    kind = operation["type"]
    if kind == "SET_RESERVE":
        fields(operation, "type treasury reason_ref")
        treasury_reserve({"treasury": operation["treasury"], "quote_asset": scale.asset})
        identifier(operation["reason_ref"], "reserve replacement reason")
        if any(instant(row["due_at"]) > at + timedelta(days=366) for row in operation["treasury"]["liabilities"]):
            raise ValueError("declared liability horizon exceeds 366 days")
    elif kind.endswith("_INITIATE"):
        names = "type movement_id amount fee destination_ref"
        fields(operation, names + (" liability_id" if kind == "PAYMENT_INITIATE" else ""))
        for key in ("movement_id", "destination_ref"):
            identifier(operation[key], key)
        if kind == "PAYMENT_INITIATE":
            identifier(operation["liability_id"], "liability ID")
        quanta(operation["amount"], "principal", positive=True, scale=scale)
        quanta(operation["fee"], "fee", scale=scale)
    else:
        fields(operation, "type movement_id outcome acknowledgement")
        identifier(operation["movement_id"], "movement ID")
        if operation["outcome"] not in ("SETTLED", "RETURNED"):
            raise ValueError("settlement requires a declared settled or returned outcome")
        ack = operation["acknowledgement"]
        fields(ack, "observed_at known_at evidence_ref amount")
        identifier(ack["evidence_ref"], "settlement evidence reference")
        quanta(ack["amount"], "acknowledged principal", positive=True, scale=scale)
        if not instant(ack["observed_at"]) <= instant(ack["known_at"]) <= at:
            raise ValueError("settlement acknowledgement is future or has inverted clocks")


def validate_request(value):
    versioned = type(value) is dict and value.get("schema") == DENOMINATED_SCHEMA
    guarded = type(value) is dict and "portfolio_guard" in value
    fields(value, "schema request_id owner_id mandate_id account_id expected_account_revision as_of expires_at "
           "max_fact_age_seconds facts operation" + (" quote_asset" if versioned else "")
           + (" portfolio_guard" if guarded else ""))
    scale = cash_scale(value.get("quote_asset", "USDT"))
    if versioned and scale == QUOTE:
        raise ValueError("versioned treasury action requires a non-USDT quote denomination")
    if value["schema"] not in (SCHEMA, DENOMINATED_SCHEMA) or len(json.dumps(value, allow_nan=False).encode()) > 65536:
        raise ValueError("a bounded paper treasury action request is required")
    for key in ("request_id", "owner_id", "mandate_id", "account_id"):
        identifier(value[key], key)
    integer(value["expected_account_revision"], "account revision", 1, MAX_REVISIONS - 1)
    integer(value["max_fact_age_seconds"], "fact age", 1, 86400)
    at, expires = instant(value["as_of"]), instant(value["expires_at"])
    if not timedelta(0) < expires - at <= timedelta(days=1):
        raise ValueError("treasury action expiry must follow its cutoff within one day")
    validate_facts(value["facts"], at, value["max_fact_age_seconds"])
    _validate_operation(value["operation"], at, scale)
    if guarded:
        if value["operation"]["type"].endswith("ACKNOWLEDGE"):
            raise ValueError("portfolio guard is only valid for a new treasury instruction")
        validate_portfolio_guard(value["portfolio_guard"], value["account_id"])


def validate_consumption(value, consumed_at):
    if not instant(value["as_of"]) <= consumed_at < instant(value["expires_at"]):
        raise ValueError("a new treasury action cannot be future or expired")
    if consumed_at - instant(value["facts"]["observed_at"]) > timedelta(seconds=value["max_fact_age_seconds"]):
        raise ValueError("treasury operation facts are stale at native consumption time")
    # Confirmed observations still drain an outstanding leg while access is
    # unavailable. New outflow instructions need fresh, active access facts.
    if value["operation"]["type"].endswith("_INITIATE"):
        expires = value["facts"]["access_expires_at"]
        if value["facts"]["status"] != "ACTIVE" or (expires is not None and consumed_at >= instant(expires)):
            raise ValueError("new cash outflows require declared active unexpired access")
