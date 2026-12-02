"""Paired bar-open replays using one captured market snapshot."""

from decimal import Decimal

from .reference_v2 import run_reference_v2


def validate_opening_liquidity_bps(value):
    if type(value) is not int or not 0 <= value <= 10_000:
        raise ValueError("opening liquidity must be an integer from 0 to 10000 basis points")
    return value


def run_opening_scenario(run, args, *, baseline, history, fill_limits, opening_liquidity_bps, opening_price_gap):
    bps = 10_000 if opening_liquidity_bps is None else validate_opening_liquidity_bps(opening_liquidity_bps)
    multiplier = Decimal(bps).scaleb(-4)
    stressed_limits = fill_limits
    if bps != 10_000:
        stressed_limits = {at: {symbol: quantity * multiplier for symbol, quantity in row.items()}
                           for at, row in fill_limits.items()}
    stressed = run_reference_v2(run, *args, history=history, fill_limits=stressed_limits,
                                opening_liquidity_bps=opening_liquidity_bps, opening_price_gap=opening_price_gap)
    paired = []
    for original, variant in zip(baseline["transitions"], stressed["transitions"], strict=True):
        if original["at"] != variant["at"]:
            raise ValueError("paired reference replays must share the same decision clocks")
        paired.append({
            "at": original["at"],
            "baseline_frame_id": original["frame_id"],
            "stressed_frame_id": variant["frame_id"],
            "baseline_cash_usdt": original["cash_usdt"],
            "stressed_cash_usdt": variant["cash_usdt"],
            "baseline_fills": sum(item["status"] == "SETTLED" for item in original["intents"]),
            "stressed_fills": sum(item["status"] == "SETTLED" for item in variant["intents"]),
        })
    return {
        "schema": "reference-opening-scenario/1" if opening_price_gap else "reference-liquidity-scenario/1",
        "opening_liquidity_bps": bps,
        **({"opening_price_gap": opening_price_gap.body()} if opening_price_gap else {}),
        "baseline": {key: baseline[key] for key in ("status", "ledger_head", "metrics")},
        "stressed": {key: stressed[key] for key in ("status", "ledger_head", "metrics")},
        "decisions": paired,
        "funded_authority": False,
    }
