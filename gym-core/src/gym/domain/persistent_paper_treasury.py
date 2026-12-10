"""Versioned declared treasury obligations and explicit unsettled PAPER cash movements."""

import copy

from .decision_contracts import identifier
from .decision_workflow import QUOTE, amount, integer
from .market_models import fields, instant
from .persistent_paper import treasury_reserve
from .strategy import digest

SCHEMA = "tradinggym-paper-treasury-state/1"
MAX_MOVEMENTS = 128
MOVEMENT_PREFIX = "paper-treasury:"


def initial_state(opening):
    return {"schema": SCHEMA, "contract": copy.deepcopy(opening.get("treasury", {
        "minimum_buffer": "0", "liabilities": []})), "movements": []}


def treasury_state(record):
    value = record.get("treasury_state")
    if value is None:
        return initial_state(record["opening_declaration"])
    validate_state(value)
    if digest(value) != record.get("treasury_state_sha256"):
        raise ValueError("persistent treasury state identity mismatch")
    return copy.deepcopy(value)


def pending_movements(value):
    return [row for row in value["movements"] if row["status"] == "IN_TRANSIT"]


def reserved_quanta(value):
    required = treasury_reserve({"treasury": value["contract"]})
    return required - sum(row["amount_quanta"] for row in pending_movements(value) if row["kind"] == "PAYMENT")


def _validate_movement(row):
    fields(row, "movement_id kind liability_id amount_quanta fee_quanta destination_ref initiated_at "
           "status acknowledgement")
    for key in ("movement_id", "destination_ref"):
        identifier(row[key], key)
    if row["kind"] not in ("PAYMENT", "TRANSFER") or row["status"] not in ("IN_TRANSIT", "SETTLED", "RETURNED"):
        raise ValueError("explicit supported treasury movement kind and status required")
    if row["kind"] == "PAYMENT":
        identifier(row["liability_id"], "liability ID")
    elif row["liability_id"] is not None:
        raise ValueError("a transfer cannot discharge a liability")
    integer(row["amount_quanta"], "movement amount", 1, 10**30)
    integer(row["fee_quanta"], "movement fee", 0, 10**30)
    initiated = instant(row["initiated_at"])
    if row["status"] == "IN_TRANSIT":
        if row["acknowledgement"] is not None:
            raise ValueError("an in-transit movement cannot already be acknowledged")
    else:
        acknowledgement = row["acknowledgement"]
        fields(acknowledgement, "observed_at known_at evidence_ref amount")
        identifier(acknowledgement["evidence_ref"], "settlement evidence reference")
        if not initiated <= instant(acknowledgement["observed_at"]) <= instant(acknowledgement["known_at"]):
            raise ValueError("treasury acknowledgement predates initiation or has inverted clocks")
        if QUOTE.quanta(amount(acknowledgement["amount"], "acknowledged amount", positive=True)) != row["amount_quanta"]:
            raise ValueError("acknowledgement principal differs from the initiated amount")


def validate_state(value):
    fields(value, "schema contract movements")
    if value["schema"] != SCHEMA:
        raise ValueError("versioned paper treasury state required")
    treasury_reserve({"treasury": value["contract"]})
    rows = value["movements"]
    if type(rows) is not list or len(rows) > MAX_MOVEMENTS:
        raise ValueError("bounded treasury movement history required")
    seen = set()
    pending = {}
    for row in rows:
        _validate_movement(row)
        if row["movement_id"] in seen:
            raise ValueError("duplicate treasury movement identity")
        seen.add(row["movement_id"])
        if row["kind"] == "PAYMENT" and row["status"] == "IN_TRANSIT":
            pending[row["liability_id"]] = pending.get(row["liability_id"], 0) + row["amount_quanta"]
    liabilities = {row["liability_id"]: QUOTE.quanta(amount(row["amount"], "liability amount"))
                   for row in value["contract"]["liabilities"]}
    if any(quantity > liabilities.get(key, 0) for key, quantity in pending.items()):
        raise ValueError("pending payments exceed their declared outstanding liability")


def validate_projection(value, balances):
    """Keep every declared cash movement backed by its exact canonical transit entry."""
    expected = {MOVEMENT_PREFIX + row["movement_id"]: row["amount_quanta"] for row in pending_movements(value)}
    actual = {row["sub_key"]: int(row["quanta"]) for row in balances
              if row["asset"] == "USDT" and row["class"] == "ASSET_IN_TRANSIT"
              and row["sub_key"].startswith(MOVEMENT_PREFIX) and int(row["quanta"])}
    if actual != expected:
        raise ValueError("treasury movements disagree with canonical in-transit cash")
