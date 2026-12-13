"""Bounded declared targets for an isolated, unleveraged paper decision replay."""

import json
from datetime import timedelta
from decimal import Decimal

from .decision_contracts import identifier
from .instruments.quanta import AssetScaleSpec
from .market_models import decimal, fields, instant
from .paper_instruments import BASE_EXPONENT as BASE_EXPONENT
from .paper_instruments import QUOTE as QUOTE
from .paper_instruments import declared_quote, execution_rules, instrument_set

SCHEMA = "tradinggym-paper-decision-workflow/1"
INSTRUMENT_SCHEMA = "tradinggym-paper-decision-workflow/2"
SYMBOLS = frozenset({"BTCUSDT", "ETHUSDT"})
SIMULATIONS = {"FULL_FILL_AT_SUPPLIED_BOOK": (1, 2), "UNKNOWN_DELIVERY_LATE_FILL": (2, 5)}


def validate_simulation_instruments(request):
    """Reject impossible immediate simulations before registering durable work.

    Explicit native order actions retain their admission terms across later
    observations and therefore do not use this synthetic settlement deadline.
    """
    if "instruments" not in request:
        return
    at = instant(request["as_of"])
    fills, seconds = SIMULATIONS[request["simulation"]]
    instrument_set(request["instruments"], at + timedelta(seconds=seconds), quote_scale=declared_quote(request))
    for row in request["markets"]:
        execution_rules(request, row["symbol"], at, Decimal(row["fee_rate"]), fills)


def integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer from {low} through {high}")
    return value


def amount(value, name, *, positive=False, ceiling="1000000000000"):
    if type(value) is not str:
        raise ValueError(f"{name} requires an exact decimal string")
    result = decimal(value, name, positive=positive)
    if result > Decimal(ceiling):
        raise ValueError(f"{name} exceeds the bounded paper scope")
    return result


def validate_mandate(value, *, versioned=False):
    fields(value, "owner_id mandate_id account_id venue_id quote_asset opening_cash max_gross_weight "
           "max_order_quote max_total_notional max_evidence_age_seconds max_quote_age_seconds "
           "allowed_purposes min_horizon_seconds max_horizon_seconds")
    for key in ("owner_id", "mandate_id", "account_id"):
        identifier(value[key], key)
    if value["venue_id"] != "paper" or (not versioned and value["quote_asset"] != "USDT"):
        raise ValueError("legacy mandates require declared paper-venue USDT spot scenarios")
    quote = declared_quote(value)
    cash = amount(value["opening_cash"], "opening cash", positive=True)
    quote.quanta(cash)
    amount(value["max_gross_weight"], "gross weight", ceiling="1")
    for key in ("max_order_quote", "max_total_notional"):
        quote.quanta(amount(value[key], key, positive=True))
    integer(value["max_evidence_age_seconds"], "evidence age", 1, 366 * 86400)
    integer(value["max_quote_age_seconds"], "quote age", 1, 3600)
    purposes = value["allowed_purposes"]
    if (type(purposes) is not list or not 1 <= len(purposes) <= 2
            or any(purpose not in ("STRATEGIC", "TACTICAL") for purpose in purposes)
            or len(set(purposes)) != len(purposes)):
        raise ValueError("mandate requires distinct supported allowed purposes")
    minimum = integer(value["min_horizon_seconds"], "mandate minimum horizon", 60, 30 * 86400)
    integer(value["max_horizon_seconds"], "mandate maximum horizon", minimum, 30 * 86400)


def validate_markets(rows, at, mandate, contracts=None):
    supported = contracts if contracts is not None else SYMBOLS
    quote = declared_quote(mandate)
    if type(rows) is not list or not 1 <= len(rows) <= len(supported):
        raise ValueError("bounded supported spot markets required")
    seen = set()
    for row in rows:
        fields(row, "symbol bid ask bid_size ask_size observed_at available_at fee_rate")
        symbol = row["symbol"]
        if type(symbol) is not str or symbol not in supported or symbol in seen:
            raise ValueError("unsupported or duplicate paper spot symbol")
        seen.add(symbol)
        bid, ask = (amount(row[k], k, positive=True, ceiling="1000000000") for k in ("bid", "ask"))
        if bid > ask:
            raise ValueError("crossed paper quote")
        quote.quanta(bid)
        quote.quanta(ask)
        for key in ("bid_size", "ask_size"):
            base = contracts[symbol].base if contracts is not None else AssetScaleSpec(symbol[:-4], BASE_EXPONENT)
            base.quanta(amount(row[key], key, ceiling="1000000000"))
        fee = amount(row["fee_rate"], "fee rate", ceiling="0.1")
        if contracts is not None and fee != contracts[symbol].execution_rules.taker_fee_rate:
            raise ValueError("declared fee differs from the pinned instrument contract")
        observed, available = instant(row["observed_at"]), instant(row["available_at"])
        if not observed <= available <= at or at - observed > timedelta(seconds=mandate["max_quote_age_seconds"]):
            raise ValueError("quote is future, inverted or stale at the decision")
    return seen


def validate_request(value):
    versioned = type(value) is dict and value.get("schema") == INSTRUMENT_SCHEMA
    fields(value, "schema request_id environment simulation as_of expires_at mandate markets proposals"
           + (" instruments" if versioned else ""))
    if len(json.dumps(value, allow_nan=False, sort_keys=True).encode()) > 256 * 1024:
        raise ValueError("paper workflow request exceeds 256 KiB")
    if (value["schema"] not in (SCHEMA, INSTRUMENT_SCHEMA) or value["environment"] != "paper"
            or type(value["simulation"]) is not str or value["simulation"] not in SIMULATIONS):
        raise ValueError("explicit supported paper simulation required")
    identifier(value["request_id"], "request ID")
    at, expires = instant(value["as_of"]), instant(value["expires_at"])
    if not timedelta(seconds=SIMULATIONS[value["simulation"]][1]) < expires - at <= timedelta(days=1):
        raise ValueError("paper expiry must follow its final simulated settlement and be within one day")
    validate_mandate(value["mandate"], versioned=versioned)
    contracts = instrument_set(value["instruments"], at, quote_scale=declared_quote(value)) if versioned else None
    symbols = validate_markets(value["markets"], at, value["mandate"], contracts)
    validate_proposals(value["proposals"], at, value["mandate"], symbols)
    return at, expires, symbols


def validate_proposals(rows, at, mandate, symbols):
    if type(rows) is not list or len(rows) > 8:
        raise ValueError("at most eight declared target proposals are supported")
    seen = set()
    for row in rows:
        fields(row, "proposal_id owner_id mandate_id account_id venue_id instrument_id purpose available_at "
               "horizon_seconds target_weight priority evidence")
        identifier(row["proposal_id"], "proposal ID")
        if row["proposal_id"] in seen:
            raise ValueError("duplicate proposal identity")
        seen.add(row["proposal_id"])
        if any(row[key] != mandate[key] for key in ("owner_id", "mandate_id", "account_id", "venue_id")):
            raise ValueError("proposal cannot cross its declared owner, mandate, account or venue")
        identifier(row["instrument_id"], "instrument ID")
        if row["instrument_id"] not in {"paper:" + symbol for symbol in symbols}:
            raise ValueError("proposal instrument must match its supported scenario quote")
        if row["purpose"] not in mandate["allowed_purposes"] or instant(row["available_at"]) > at:
            raise ValueError("proposal purpose and causal availability required")
        integer(row["priority"], "proposal priority", 1, 8)
        integer(row["horizon_seconds"], "proposal horizon", mandate["min_horizon_seconds"], mandate["max_horizon_seconds"])
        amount(row["target_weight"], "target weight", ceiling="1")
        _references(row["evidence"], row["instrument_id"])


def _references(values, instrument):
    if type(values) is not list or not 1 <= len(values) <= 4:
        raise ValueError("one through four source references required per proposal")
    seen = set()
    for reference in values:
        names = "source_id series subject kind unit"
        if type(reference) is dict and "context_id" in reference:
            names += " context_id"
        fields(reference, names)
        for key, value in reference.items():
            identifier(value, key)
        if reference["subject"] != instrument:
            raise ValueError("source subject must match its proposed instrument")
        key = json.dumps(reference, sort_keys=True)
        if key in seen:
            raise ValueError("duplicate proposal evidence reference")
        seen.add(key)


def arbitrate(proposals):
    """Priority is declared; tied disagreement abstains instead of inventing confidence."""
    targets, decisions = {}, []
    for instrument in sorted({row["instrument_id"] for row in proposals}):
        rows = sorted((row for row in proposals if row["instrument_id"] == instrument),
                      key=lambda row: (row["priority"], row["proposal_id"]))
        first = rows[0]
        tied = [row for row in rows if row["priority"] == first["priority"]]
        disagreement = len({(Decimal(row["target_weight"]), row["horizon_seconds"], row["purpose"]) for row in tied}) > 1
        if not disagreement:
            targets[instrument.removeprefix("paper:")] = Decimal(first["target_weight"])
        for row in rows:
            status = ("LOWER_PRIORITY" if row["priority"] != first["priority"] else
                      "ABSTAIN_CONFLICT" if disagreement else "SELECTED" if row is first else "CORROBORATING_TARGET")
            decisions.append({"proposal_id": row["proposal_id"], "instrument_id": instrument,
                              "status": status, "priority": row["priority"]})
    return targets, decisions
