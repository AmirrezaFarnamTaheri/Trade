"""Versioned declared treasury obligations and explicit unsettled PAPER cash movements."""

import copy

from .decision_contracts import identifier
from .decision_workflow import QUOTE, amount, integer
from .instruments.quanta import AssetScaleSpec
from .market_models import fields, instant
from .paper_instruments import CASH_SCALES, cash_scale
from .persistent_paper import treasury_reserve
from .strategy import digest

SCHEMA = "tradinggym-paper-treasury-state/1"
MULTICURRENCY_SCHEMA = "tradinggym-paper-treasury-state/2"
MAX_MOVEMENTS = 128
MOVEMENT_PREFIX = "paper-treasury:"


def initial_state(opening):
    scale = cash_scale(opening.get("quote_asset", "USDT"))
    return {"schema": SCHEMA if scale == QUOTE else MULTICURRENCY_SCHEMA,
        **({"quote_asset": scale.asset} if scale != QUOTE else {}),
        "contract": copy.deepcopy(opening.get("treasury", {
            "minimum_buffer": "0", "liabilities": []})), "movements": []}


def treasury_scale(value):
    return cash_scale(value.get("quote_asset", "USDT"))


def treasury_state(record):
    value = record.get("treasury_state")
    if value is None:
        return initial_state(record["opening_declaration"])
    validate_state(value)
    if treasury_scale(value) != cash_scale(record["opening_declaration"].get("quote_asset", "USDT")):
        raise ValueError("treasury denomination differs from its initialized account")
    if digest(value) != record.get("treasury_state_sha256"):
        raise ValueError("persistent treasury state identity mismatch")
    return copy.deepcopy(value)


def pending_movements(value):
    return [row for row in value["movements"] if row["status"] == "IN_TRANSIT"]


def reserved_quanta(value):
    required = treasury_reserve({"treasury": value["contract"], "quote_asset": treasury_scale(value).asset})
    return required - sum(row["amount_quanta"] for row in pending_movements(value) if row["kind"] == "PAYMENT")


def movement_scale(row):
    if "asset" not in row:
        return QUOTE
    asset, exponent = row["asset"], row["atomic_exponent"]
    if (row["kind"] not in ("TRANSFER", "PAYMENT") or type(asset) is not str or asset == QUOTE.asset
            or type(exponent) is not int or CASH_SCALES.get(asset) != exponent):
        raise ValueError("foreign treasury movements require a supported exact cash denomination")
    return AssetScaleSpec(asset, exponent)


def _validate_movement(row, schema):
    names = "movement_id kind liability_id amount_quanta fee_quanta destination_ref initiated_at status acknowledgement"
    if schema == MULTICURRENCY_SCHEMA and type(row) is dict and "asset" in row:
        names += " asset atomic_exponent"
    fields(row, names)
    scale = movement_scale(row)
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
        if scale.quanta(amount(acknowledgement["amount"], "acknowledged amount", positive=True)) != row["amount_quanta"]:
            raise ValueError("acknowledgement principal differs from the initiated amount")


def validate_state(value):
    fields(value, "schema contract movements" + (" access" if type(value) is dict and "access" in value else "")
           + (" quote_asset" if type(value) is dict and "quote_asset" in value else ""))
    if value["schema"] not in (SCHEMA, MULTICURRENCY_SCHEMA):
        raise ValueError("versioned paper treasury state required")
    scale = treasury_scale(value)
    if "quote_asset" in value and (value["schema"] != MULTICURRENCY_SCHEMA or scale == QUOTE):
        raise ValueError("explicit treasury quote requires a non-USDT versioned denomination")
    treasury_reserve({"treasury": value["contract"], "quote_asset": scale.asset})
    rows = value["movements"]
    if type(rows) is not list or len(rows) > MAX_MOVEMENTS:
        raise ValueError("bounded treasury movement history required")
    seen = set()
    pending = {}
    for row in rows:
        _validate_movement(row, value["schema"])
        if row["movement_id"] in seen:
            raise ValueError("duplicate treasury movement identity")
        seen.add(row["movement_id"])
        if row["kind"] == "PAYMENT" and movement_scale(row) != scale:
            raise ValueError("payment denomination differs from its treasury obligation")
        if row["kind"] == "PAYMENT" and row["status"] == "IN_TRANSIT":
            pending[row["liability_id"]] = pending.get(row["liability_id"], 0) + row["amount_quanta"]
    liabilities = {row["liability_id"]: scale.quanta(amount(row["amount"], "liability amount"))
                   for row in value["contract"]["liabilities"]}
    if any(quantity > liabilities.get(key, 0) for key, quantity in pending.items()):
        raise ValueError("pending payments exceed their declared outstanding liability")
    if "access" in value:
        _validate_access(value["access"])


def _validate_access(value):
    from .paper_treasury_actions import validate_facts

    fields(value, "facts valid_until")
    facts = value["facts"]
    fields(facts, "status access_expires_at observed_at known_at evidence_ref")
    validate_facts(facts, instant(facts["known_at"]), 86400)
    instant(value["valid_until"])


def require_trading_access(value, consumed_at):
    """Explicit action observations constrain later admission until fresh facts arrive."""
    access = value.get("access")
    if access is None:
        return
    _validate_access(access)
    if access["facts"]["status"] not in ("ACTIVE", "WITHDRAWAL_HALTED"):
        raise ValueError("current treasury action declares account access unavailable for trading")
    if consumed_at >= instant(access["valid_until"]):
        raise ValueError("current treasury action access declaration expired; refresh explicit treasury facts")


def validate_projection(value, balances):
    """Keep every declared cash movement backed by its exact canonical transit entry."""
    expected = {}
    for row in pending_movements(value):
        scale = movement_scale(row)
        expected[(scale.asset, scale.atomic_exponent, MOVEMENT_PREFIX + row["movement_id"])] = row["amount_quanta"]
    actual = {(row["asset"], row.get("atomic_exponent", QUOTE.atomic_exponent if row["asset"] == QUOTE.asset else None),
               row["sub_key"]): int(row["quanta"]) for row in balances
              if row["class"] == "ASSET_IN_TRANSIT" and row["sub_key"].startswith(MOVEMENT_PREFIX) and int(row["quanta"])}
    if actual != expected:
        raise ValueError("treasury movements disagree with canonical in-transit cash")
