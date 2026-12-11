"""Explicit ownership and starting balances for a bounded canonical paper account."""

import copy
import json

from .decision_contracts import identifier
from .decision_workflow import BASE_EXPONENT, QUOTE, SYMBOLS, amount, integer
from .decision_workflow import SCHEMA as DECISION_SCHEMA
from .decision_workflow import validate_request as validate_isolated_request
from .instruments.quanta import AssetScaleSpec
from .market_models import fields, instant

ACCOUNT_SCHEMA = "tradinggym-persistent-paper-account/1"
SCHEMA = "tradinggym-persistent-paper-decision/1"
MAX_REVISIONS = 128
TREASURY_HOLD = "paper-treasury-reserve"


def validate_opening(value):
    names = "schema initialization_id owner_id mandate_id account_id venue_id quote_asset opened_at opening_cash opening_positions"
    fields(value, names + (" treasury" if type(value) is dict and "treasury" in value else ""))
    if value["schema"] != ACCOUNT_SCHEMA or value["venue_id"] != "paper" or value["quote_asset"] != "USDT":
        raise ValueError("explicit paper-venue USDT account initialization required")
    for key in ("initialization_id", "owner_id", "mandate_id", "account_id"):
        identifier(value[key], key)
    instant(value["opened_at"])
    cash = QUOTE.quanta(amount(value["opening_cash"], "opening cash"))
    rows = value["opening_positions"]
    if type(rows) is not list or len(rows) > len(SYMBOLS):
        raise ValueError("at most two supported opening positions")
    seen = set()
    for row in rows:
        fields(row, "symbol quantity cost_basis_quote")
        symbol = row["symbol"]
        if type(symbol) is not str or symbol not in SYMBOLS or symbol in seen:
            raise ValueError("opening position requires a distinct supported symbol")
        seen.add(symbol)
        AssetScaleSpec(symbol[:-4], BASE_EXPONENT).quanta(amount(row["quantity"], "opening quantity", positive=True))
        QUOTE.quanta(amount(row["cost_basis_quote"], "declared opening cost basis"))
    if not cash and not rows:
        raise ValueError("opening account requires nonzero declared assets")
    if treasury_reserve(value) > cash:
        raise ValueError("opening cash cannot fund the declared treasury reserve")


def treasury_reserve(opening):
    value = opening.get("treasury", {"minimum_buffer": "0", "liabilities": []})
    fields(value, "minimum_buffer liabilities")
    total = QUOTE.quanta(amount(value["minimum_buffer"], "minimum treasury buffer"))
    rows = value["liabilities"]
    if type(rows) is not list or len(rows) > 32:
        raise ValueError("at most 32 declared treasury liabilities")
    seen = set()
    for row in rows:
        fields(row, "liability_id amount due_at priority evidence_ref")
        identifier(row["liability_id"], "liability ID")
        identifier(row["evidence_ref"], "liability evidence reference")
        if row["liability_id"] in seen:
            raise ValueError("duplicate treasury liability identity")
        seen.add(row["liability_id"])
        total += QUOTE.quanta(amount(row["amount"], "liability amount", positive=True))
        integer(row["priority"], "liability priority", 0, 100)
        instant(row["due_at"])
    return total


def validate_decision(value):
    fields(value, "schema request_id environment simulation as_of expires_at mandate markets proposals "
           "expected_account_revision")
    if value["schema"] != SCHEMA:
        raise ValueError("persistent paper decision schema required")
    integer(value["expected_account_revision"], "expected account revision", 1, MAX_REVISIONS - 1)
    if type(value["mandate"]) is not dict or "opening_cash" in value["mandate"]:
        raise ValueError("continuation mandates cannot reset opening cash")
    if len(json.dumps(value, allow_nan=False).encode()) > 256 * 1024:
        raise ValueError("persistent paper request exceeds 256 KiB")
    # Reuse the same evidence, timing, market and mandate contract. The placeholder
    # only validates common fields; actual capital comes from the verified journal.
    common = copy.deepcopy(value)
    common.pop("expected_account_revision")
    common["schema"] = DECISION_SCHEMA
    common["mandate"]["opening_cash"] = "1"
    return validate_isolated_request(common)
