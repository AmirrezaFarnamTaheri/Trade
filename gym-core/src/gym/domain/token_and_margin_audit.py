"""1x margin vs spot reconciliation and Wallex token tradability/proxy diagnostics."""
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from .bars import qualified
from .execution_qualification import depth_walk_liquidation, observed_bid_levels
from .market_models import decimal
from .model import BookTop, iso
from .research_arithmetic import research_decimal_context


def reconcile_1x_margin_vs_spot(
    *,
    spot_net_quote: Decimal,
    margin_net_quote: Decimal,
    margin_opening_fee: Decimal,
    margin_extension_fees: Decimal,
    trade_fee_diff: Decimal = Decimal(0),
) -> dict:
    """Reconcile 1x margin long vs 1x spot on identical quotes, isolating financing & opening fee drag."""
    expected_margin = spot_net_quote - margin_opening_fee - margin_extension_fees - trade_fee_diff
    residual = margin_net_quote - expected_margin
    return {
        "spot_net_quote": str(spot_net_quote),
        "margin_1x_net_quote": str(margin_net_quote),
        "financing_and_fee_drag": str(margin_opening_fee + margin_extension_fees + trade_fee_diff),
        "reconciliation_residual": str(residual),
        "reconciled": residual == 0,
    }


def _quote_issue(symbol, top, at, max_age):
    if top is None:
        return "MISSING_VENUE_QUOTE"
    if top.symbol != symbol:
        return "QUOTE_INSTRUMENT_MISMATCH"
    if top.ts_avail.utcoffset() is None:
        return "STALE_OR_UNQUALIFIED_QUOTE"
    age = (at - top.ts_avail).total_seconds()
    if age < 0:
        return "FUTURE_VENUE_QUOTE"
    if "CLOSED" in top.flags:
        return "MARKET_CLOSED"
    if age > max_age or not qualified(top):
        return "STALE_OR_UNQUALIFIED_QUOTE"
    return None


def evaluate_token_tradability(
    symbol: str,
    *,
    latest_candle_day: datetime | None,
    latest_quote: BookTop | None,
    exit_qty: Decimal,
    fee_rate: Decimal,
    reference_proxy_price: Decimal | None = None,
    spec: dict | None = None,
    now: datetime | None = None,
    max_candle_stale_days: int = 3,
    max_quote_age_seconds: int = 300,
) -> dict:
    """Evaluate declared, as-of venue token evidence without proxy backfilling."""
    at = now if now is not None else datetime.now(UTC)
    if not isinstance(at, datetime) or at.utcoffset() is None:
        raise ValueError("token evaluation time must be timezone aware")
    at = at.astimezone(UTC)
    if not isinstance(exit_qty, Decimal) or not exit_qty.is_finite() or exit_qty <= 0:
        raise ValueError("exit quantity must be a positive finite Decimal")
    if not isinstance(fee_rate, Decimal) or not fee_rate.is_finite() or not 0 <= fee_rate < 1:
        raise ValueError("fee_rate must be in [0, 1)")
    if any(type(value) is not int or value < 0 for value in (max_candle_stale_days, max_quote_age_seconds)):
        raise ValueError("token freshness bounds must be nonnegative integer durations")
    issues = []
    if latest_candle_day is None:
        issues.append("NO_VENUE_CANDLES")
    elif not isinstance(latest_candle_day, datetime) or latest_candle_day.utcoffset() is None:
        issues.append("INVALID_VENUE_CANDLE_TIME")
    elif latest_candle_day > at:
        issues.append("FUTURE_VENUE_CANDLE")
    elif (at - latest_candle_day).total_seconds() > max_candle_stale_days * 86400:
        issues.append("STALE_VENUE_CANDLES")

    premium_bps, liquidation = None, None
    with research_decimal_context(160):
        issue = _quote_issue(symbol, latest_quote, at, max_quote_age_seconds)
        if issue is not None:
            issues.append(issue)
        else:
            if (isinstance(reference_proxy_price, Decimal) and reference_proxy_price.is_finite()
                    and reference_proxy_price > 0):
                mid = (latest_quote.bid + latest_quote.ask) / 2
                premium_bps = str(((mid / reference_proxy_price - 1) * 10000).quantize(Decimal("0.01")))
            levels = observed_bid_levels(latest_quote)
            if levels is None:
                issues.append("INSUFFICIENT_EXIT_DEPTH" if latest_quote.depth is None else "INVALID_EXIT_DEPTH")
            else:
                liquidation = depth_walk_liquidation("SELL", exit_qty, levels, fee_rate=fee_rate,
                                                    quote_at=latest_quote.ts_avail)
                if liquidation["status"] != "FULL":
                    issues.append("INSUFFICIENT_EXIT_DEPTH")
                elif spec is not None:
                    min_notional = decimal(str(spec.get("minNotional", "0")), "minNotional")
                    if Decimal(liquidation["gross_quote"]) < min_notional:
                        issues.append("BELOW_MIN_NOTIONAL")

    return {
        "symbol": symbol,
        "as_of": iso(at),
        "tradable": not issues,
        "status": "TRADABLE_PAPER_OBSERVED" if not issues else "UNTRADEABLE_OR_STALE",
        "issues": issues,
        "wallex_premium_vs_proxy_bps": premium_bps,
        "liquidation_estimate": liquidation,
        "corporate_actions_modeled": False,
        "backfilled_from_proxy": False,
        "proxy_limitation": "Reference ETF/futures prices never establish Wallex token liquidity, dividends, halts, or settlement.",
    }
