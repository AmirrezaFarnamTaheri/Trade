"""Unit tests for shared research_studies loaders, volatility estimators, and simulator."""
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from gym.services.research_studies import (
    ma_gate,
    parse_depth_levels,
    rolling_cc_vol_corr,
    rolling_yang_zhang_vol,
    simulate_portfolio,
    slice_oos,
    walk_book_vwap,
)


def test_parse_depth_levels_and_walk_book_vwap():
    raw_nbx = json.dumps({"bids": [["100", "1.0"], ["99", "2.0"]], "asks": [["101", "1.0"], ["102", "2.0"]]})
    bids, asks = parse_depth_levels(raw_nbx, 100.0, 101.0, 1.0, 1.0, is_nobitex=True)
    assert bids == [(100.0, 1.0), (99.0, 2.0)]
    assert asks == [(101.0, 1.0), (102.0, 2.0)]
    assert walk_book_vwap(asks, 203.0) == pytest.approx(203.0 / 2.0, rel=1e-9)
    assert walk_book_vwap(asks, 500.0) is None


def test_volatility_and_simulate_portfolio_roundtrip():
    n = 140
    d0 = datetime(2021, 10, 1, tzinfo=UTC)
    dates = [(d0 + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(n)]
    btc_c = np.array([40000.0 * (1.002**i) for i in range(n)], dtype=np.float64)
    btc_o = btc_c * 0.999
    btc_h = btc_c * 1.01
    btc_l = btc_c * 0.99
    gld_c = np.array([2000.0 * (1.0005**i) for i in range(n)], dtype=np.float64)
    gld_o = gld_c * 0.9995

    vb, vg, corr = rolling_cc_vol_corr(btc_c, gld_c, win=60)
    yz = rolling_yang_zhang_vol(btc_o, btc_h, btc_l, btc_c, win=60)
    assert len(vb) == n and np.all(vb >= 0.05) and np.all(yz >= 0.05)

    gate = ma_gate(btc_c, 50)
    sim = simulate_portfolio(
        dates, btc_o, btc_c, gld_o, gld_c, gate,
        vol_b=vb, vol_g=vg, corr_bg=corr, vol_target=0.15, rt_cost_bps=65.0,
    )
    assert sim["eq"][-1] > 10000.0
    oos = slice_oos(dates, sim["rets"], "2022")
    assert "sharpe" in oos and oos["cagr"] > 0.0
