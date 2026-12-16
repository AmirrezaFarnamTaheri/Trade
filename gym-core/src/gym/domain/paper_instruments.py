"""Explicit, immutable instrument terms for versioned canonical spot accounts."""

from dataclasses import replace
from decimal import Decimal

from .accounting.cash_fx import CASH_FX_PREFIX
from .decision_contracts import identifier
from .execution.feasibility import (
    FeasibilityBook,
    OrderFeasibilityRequest,
    OrderSide,
    PriceIntentMode,
    VenueInstrumentRules,
    evaluate_order_feasibility,
)
from .execution.venue_rules_codec import venue_rules_from_body
from .instruments.quanta import AssetScaleSpec
from .instruments.reality import InstrumentRealityBundle
from .market_models import fields, instant

MAX_INSTRUMENTS = 16
# Opening quantities are at most 10**12 units with at most eighteen decimals.
# Native observations must be able to close every admitted supported quantity.
MAX_ASSET_QUANTA = 10**30
QUOTE = AssetScaleSpec("USDT", 6)
CASH_SCALES = {QUOTE.asset: QUOTE.atomic_exponent, "USD": 2, "IRR": 0, "TMN": 0}
BASE_EXPONENT = 8
MULTI_QUOTE_ACCOUNT_SCHEMA = "tradinggym-persistent-paper-account/3"


def cash_scale(asset):
    if type(asset) is not str or asset not in CASH_SCALES:
        raise ValueError("unsupported PAPER cash denomination")
    return AssetScaleSpec(asset, CASH_SCALES[asset])


def declared_quote(value):
    """Primary treasury/account denomination or selected decision denomination."""
    scope = value.get("mandate", value) if type(value) is dict else None
    return cash_scale(scope.get("quote_asset") if type(scope) is dict else None)


def pending_cash_fx(balances):
    return [row for row in balances if row["class"] == "CLEARING_UNSETTLED"
            and row["sub_key"].startswith(CASH_FX_PREFIX) and int(row["quanta"])]


def decode_instrument(value, *, quote_scale=QUOTE):
    fields(value, "symbol account_tier market_status denomination_epoch effective_from effective_to known_from "
           "source_ref basis rules")
    for key in ("symbol", "account_tier", "denomination_epoch", "source_ref"):
        identifier(value[key], key)
    if value["basis"] != "DECLARED_PAPER_INSTRUMENT":
        raise ValueError("explicit declared PAPER instrument basis required")
    raw_rules = value["rules"]
    if (type(raw_rules) is not dict or type(raw_rules.get("base_exponent")) is not int
            or not 0 <= raw_rules["base_exponent"] <= 18):
        raise ValueError("PAPER base exponent must fit the canonical planner precision from zero through eighteen")
    rules = venue_rules_from_body(raw_rules)
    base, quote = AssetScaleSpec(rules.base_asset, rules.base_exponent), AssetScaleSpec(rules.quote_asset, rules.quote_exponent)
    if quote_scale is None:
        quote_scale = cash_scale(quote.asset)
        if base.asset in CASH_SCALES:
            raise ValueError("multi-quote cash cannot also be a spot base asset")
    if (quote != quote_scale or rules.venue_id != "paper" or rules.instrument_id != "paper:" + value["symbol"]
            or value["symbol"] != base.asset + quote.asset or base.asset == quote.asset
            or rules.fee_mode != "quote" or rules.third_fee_asset is not None or rules.third_fee_exponent is not None):
        raise ValueError("versioned PAPER spot requires matching explicit quote terms and quote fees")
    if quote != QUOTE and base.asset in CASH_SCALES and base != cash_scale(base.asset):
        raise ValueError("declared cash base conflicts with its canonical denomination")
    _validate_rules(rules, base, quote)
    return InstrumentRealityBundle(rules.instrument_id, value["account_tier"], value["market_status"],
        value["denomination_epoch"], base, quote, instant(value["effective_from"]),
        instant(value["effective_to"]) if value["effective_to"] is not None else None,
        instant(value["known_from"]), value["source_ref"], execution_rules=rules)


def _validate_rules(rules, base, quote):
    if (type(rules.supports_post_only) is not bool or type(rules.max_expected_partial_fills) is not int
            or not 1 <= rules.max_expected_partial_fills <= 32
            or not Decimal(0) <= rules.maker_fee_rate <= Decimal("0.1")
            or not Decimal(0) <= rules.taker_fee_rate <= Decimal("0.1")
            or rules.price_tick <= 0 or rules.min_notional_quote <= 0
            or (rules.max_notional_quote is not None and rules.max_notional_quote < rules.min_notional_quote)
            or (rules.price_band_low is not None and rules.price_band_high is not None
                and rules.price_band_low > rules.price_band_high)):
        raise ValueError("invalid bounded PAPER instrument rules")
    quote.quanta(rules.price_tick)
    quote.quanta(rules.min_notional_quote)
    # Reuse native feasibility validation, including lot counts, maxima and scales.
    # Empty depth never admits an order or touches a financial journal.
    evaluate_order_feasibility(OrderFeasibilityRequest(rules, "contract-validation", OrderSide.BUY,
        PriceIntentMode.MARKETABLE_LIMIT_BOUNDED, rules.price_tick, base.amount(1),
        FeasibilityBook((), (), 0), 0, {}))


def instrument_set(values, at=None, *, quote_scale=QUOTE):
    if type(values) is not list or not 1 <= len(values) <= MAX_INSTRUMENTS:
        raise ValueError("one through sixteen explicit PAPER spot instruments required")
    result, assets = {}, set()
    for value in values:
        bundle = decode_instrument(value, quote_scale=quote_scale)
        symbol = value["symbol"]
        if symbol in result or bundle.base.asset in assets:
            raise ValueError("duplicate or ambiguous PAPER instrument denomination")
        if at is not None:
            require_available(bundle, at)
        result[symbol] = bundle
        assets.add(bundle.base.asset)
    return result


def account_instruments(value, at=None):
    if "instruments" not in value:
        return {}
    multi = value.get("schema") == MULTI_QUOTE_ACCOUNT_SCHEMA
    return instrument_set(value["instruments"], at, quote_scale=None if multi else declared_quote(value))


def require_decision_instruments(opening, decision):
    quote = declared_quote(decision)
    if opening.get("schema") == MULTI_QUOTE_ACCOUNT_SCHEMA:
        expected = [row for row in opening["instruments"] if row["rules"]["quote_asset"] == quote.asset]
        if not expected or decision.get("instruments") != expected:
            raise ValueError("order admission must retain the immutable instrument contracts of its quote sleeve")
    elif quote != declared_quote(opening) or decision.get("instruments") != opening.get("instruments"):
        raise ValueError("order admission must retain the account's immutable instrument contracts")


def other_quote_assets(opening, quote, cash_assets):
    """Exclude other declared sleeve holdings and priced cash, never unknown assets."""
    return ({bundle.base.asset for bundle in account_instruments(opening).values()
             if bundle.quote.asset != quote} | (set(cash_assets) - {quote}))


def require_available(bundle, at):
    if (bundle.market_status != "ACTIVE" or max(bundle.effective_from, bundle.known_from) > at
            or (bundle.effective_to is not None and at >= bundle.effective_to)):
        raise ValueError("PAPER instrument is halted, unknown, future or expired")


def base_scale(value, symbol):
    if "instruments" in value:
        contracts = account_instruments(value)
        if symbol not in contracts:
            raise ValueError("spot symbol is absent from the declared instrument set")
        return contracts[symbol].base
    return AssetScaleSpec(symbol.removesuffix("USDT"), BASE_EXPONENT)


def execution_rules(value, symbol, at, fee_rate, max_fills):
    if "instruments" not in value:
        return VenueInstrumentRules("paper", "paper:" + symbol, symbol.removesuffix("USDT"), QUOTE.asset, BASE_EXPONENT, QUOTE.atomic_exponent, 1,
            Decimal("0.000001"), 1, None, Decimal("0.000001"), None, None, None, "quote", None, None,
            fee_rate, fee_rate, False, max_fills)
    bundle = instrument_set(value["instruments"], at, quote_scale=declared_quote(value)).get(symbol)
    if bundle is None:
        raise ValueError("spot symbol is absent from the declared instrument set")
    rules = bundle.execution_rules
    if fee_rate != rules.taker_fee_rate or max_fills > rules.max_expected_partial_fills:
        raise ValueError("spot fee or partial-fill count differs from the pinned instrument contract")
    return replace(rules, max_expected_partial_fills=max_fills)
