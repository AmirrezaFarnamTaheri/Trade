"""Shared read-only data loaders, volatility estimators, and portfolio simulator for research studies."""
from .backtest import (
    circular_placebo_p,
    ma_array,
    ma_gate,
    metrics_from_rets,
    oos_circular_placebo,
    rolling_cc_vol_corr,
    rolling_downside_vol,
    rolling_yang_zhang_vol,
    simulate_portfolio,
    slice_oos,
    smooth_ma_gate,
)
from .loaders import (
    load_binance_funding,
    load_binance_ohlcv,
    load_wallex_ohlcv,
    parse_depth_levels,
    ts_to_date,
    walk_book_vwap,
)

__all__ = [
    "circular_placebo_p",
    "load_binance_funding",
    "load_binance_ohlcv",
    "load_wallex_ohlcv",
    "ma_array",
    "ma_gate",
    "metrics_from_rets",
    "oos_circular_placebo",
    "parse_depth_levels",
    "rolling_cc_vol_corr",
    "rolling_downside_vol",
    "rolling_yang_zhang_vol",
    "simulate_portfolio",
    "slice_oos",
    "smooth_ma_gate",
    "ts_to_date",
    "walk_book_vwap",
]
