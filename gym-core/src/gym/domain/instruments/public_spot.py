"""Compose the public fee and lot observations for an explicitly declared paper model."""

from decimal import Decimal

from ..execution.feasibility import VenueInstrumentRules
from ..market_models import decimal

_FIELDS = ("baseAsset", "quoteAsset", "baseAssetPrecision", "quotePrecision", "quoteAssetPrecision",
           "stepSize", "tickSize", "minQty", "maxQty", "minNotional")


def public_market_rule_projection(symbols):
    if type(symbols) is not dict or len(symbols) > 1000:
        raise ValueError("public venue market metadata must contain at most 1000 symbols")
    selected = {}
    for symbol, raw in symbols.items():
        if type(symbol) is not str or type(raw) is not dict:
            continue
        key = symbol.upper()
        if key in selected:
            raise ValueError("public venue market metadata has an ambiguous symbol")
        selected[key] = {name: _project(raw[name]) for name in _FIELDS if name in raw}
    return {"symbols": selected}


def _project(value):
    if type(value) is Decimal:
        if value.is_finite() and abs(value.as_tuple().exponent) <= 64 and value.adjusted() <= 63:
            return format(value, "f")
        return None
    if type(value) in (str, int):
        return value
    return None


def _precision(value):
    if type(value) not in (int, str):
        raise ValueError("venue precision must be a bounded decimal-place count")
    places = int(value)
    if str(places) != str(value) or not 0 <= places <= 18:
        raise ValueError("venue precision must be a bounded decimal-place count")
    return places


def _quote_precision(row):
    declared = [_precision(row[name]) for name in ("quotePrecision", "quoteAssetPrecision") if row.get(name) is not None]
    if not declared or any(item != declared[0] for item in declared):
        raise ValueError("quote precision missing or inconsistent")
    return declared[0]


def terms_from_public_spot_metadata(bundle, market_body, fee_body):
    venue, _, symbol = bundle.instrument_id.partition(":")
    policy = bundle.public_spot_policy
    try:
        row = market_body["symbols"].get(symbol)
        if row is None:
            return None, "PUBLIC_MARKET_RULES_UNAVAILABLE"
        candidates = [fee for fee in fee_body["groups"].get(bundle.quote.asset, ())
                      if str(fee["level"]) == policy.fee_level]
        if len(candidates) != 1:
            return None, "PUBLIC_FEE_LEVEL_UNAVAILABLE"
        return _build_rules(bundle, venue, row, candidates[0]), None
    except (ValueError, KeyError, TypeError, AttributeError, ArithmeticError):
        return None, "PUBLIC_RULES_CONTRACT_MISMATCH"


def _build_rules(bundle, venue, row, rate):
    base, quote = bundle.base, bundle.quote
    base_exp, quote_exp = _precision(row["baseAssetPrecision"]), _quote_precision(row)
    qty_places, tick_places = _precision(row["stepSize"]), _precision(row["tickSize"])
    if ((row["baseAsset"], row["quoteAsset"], base_exp, quote_exp) !=
            (base.asset, quote.asset, base.atomic_exponent, quote.atomic_exponent)
            or qty_places > base_exp or tick_places > quote_exp):
        raise ValueError("publication disagrees with the declared denominations")
    minimum = base.quanta(decimal(str(row["minQty"]), "minimum base quantity"))
    cap = row.get("maxQty")
    maximum = base.quanta(decimal(str(cap), "maximum base quantity", positive=True)) if cap is not None else None
    minimum_notional = decimal(str(row["minNotional"]), "minimum quote notional")
    maker, taker = (decimal(rate[side], side + " rate") for side in ("maker", "taker"))
    if (maximum is not None and maximum < minimum) or max(maker, taker) >= 1:
        raise ValueError("public venue quantity or fee limits disagree")
    return VenueInstrumentRules(
        venue, bundle.instrument_id, base.asset, quote.asset, base_exp, quote_exp,
        10 ** (base_exp - qty_places), Decimal((0, (1,), -tick_places)), minimum, maximum,
        minimum_notional, None, None, None, bundle.public_spot_policy.fee_mode,
        None, None, maker, taker, False,
    )
