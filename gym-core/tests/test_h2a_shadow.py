"""Unit & ledger-integrity tests for frozen H2A dual-venue shadow engine."""
from __future__ import annotations

import math
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from gym.domain.h2a_policy import (
    H2AConfig,
    ShadowPortfolioState,
    VenueBook,
    apply_shadow_rebalance,
    compute_h2a_signal,
    decide_rebalance_weights,
    select_dual_venue_route,
    walk_book_vwap,
)
from gym.execution.h2a_shadow import (
    ShadowFeedBundle,
    _http_get_json,
    filter_completed_utc_bars,
    run_shadow_tick,
)


def _make_series(n: int = 80, start_date: str = "2026-09-25") -> tuple[list[str], list[float], list[float]]:
    d0 = datetime.fromisoformat(start_date).replace(tzinfo=UTC)
    dates = [(d0 + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(n)]
    btc = [40000.0 + 100.0 * i + (300.0 if i % 2 == 0 else -150.0) for i in range(n)]
    gld = [3500.0 + 3.0 * i + (10.0 if i % 3 == 0 else -5.0) for i in range(n)]
    return dates, btc, gld


def _make_books() -> tuple[tuple[VenueBook, ...], tuple[VenueBook, ...]]:
    btc_books = (
        VenueBook(
            "nobitex", "BTCUSDT",
            bids=((43480.0, 0.20), (43450.0, 0.50)),
            asks=((43495.0, 0.20), (43510.0, 0.50)),
            taker_bps=13.0, observed_at_utc="2026-12-16T00:05:00Z",
        ),
        VenueBook(
            "wallex", "BTCUSDT",
            bids=((43490.0, 0.20), (43470.0, 0.50)),
            asks=((43540.0, 0.20), (43560.0, 0.50)),
            taker_bps=13.0, observed_at_utc="2026-12-16T00:05:00Z",
        ),
    )
    gld_books = (
        VenueBook(
            "nobitex", "XAUTUSDT",
            bids=((3640.0, 2.0), (3638.0, 5.0)),
            asks=((3645.0, 2.0), (3648.0, 5.0)),
            taker_bps=13.0, observed_at_utc="2026-12-16T00:05:00Z",
        ),
        VenueBook(
            "wallex", "XAUTUSDT",
            bids=((3630.0, 2.0), (3628.0, 5.0)),
            asks=((3637.0, 2.0), (3640.0, 5.0)),
            taker_bps=13.0, observed_at_utc="2026-12-16T00:05:00Z",
        ),
    )
    return btc_books, gld_books


def test_compute_h2a_signal_matches_numpy():
    _, btc, gld = _make_series(80)
    cfg = H2AConfig(vol_target=0.15)
    sig = compute_h2a_signal(btc, gld, cfg)

    rb = np.diff(np.log(np.array(btc)))[-60:]
    rg = np.diff(np.log(np.array(gld)))[-60:]
    vb = float(np.std(rb) * math.sqrt(365.25))
    vg = float(np.std(rg) * math.sqrt(365.25))
    corr = float(np.corrcoef(rb, rg)[0, 1])

    assert sig.btc_ma == pytest.approx(sum(btc[-50:]) / 50.0, rel=1e-12)
    assert sig.btc_above_ma is True
    assert sig.vol_btc == pytest.approx(vb, rel=1e-12)
    assert sig.vol_gld == pytest.approx(vg, rel=1e-12)
    assert sig.corr_bg == pytest.approx(corr, rel=1e-12)
    assert 0.0 < sig.wb_base + sig.wg_base <= 1.0 + 1e-12


def test_decide_rebalance_weights_deadband_and_exit_to_zero():
    _, btc, gld = _make_series(80)
    cfg = H2AConfig(vol_target=0.15, deadband=0.05)
    sig = compute_h2a_signal(btc, gld, cfg)

    # Small drift within 5% deadband preserves prev_wb/prev_wg
    wb, wg = decide_rebalance_weights(
        sig, cur_wb=sig.wb_base + 0.02, cur_wg=sig.wg_base - 0.02,
        prev_wb=0.11, prev_wg=0.44, is_month_start=True, static_only=False, deadband=0.05,
    )
    assert (wb, wg) == (0.11, 0.44)

    # Exit to zero overrides deadband even when cur_wb <= 5%
    sig_bear = compute_h2a_signal(btc[:-1] + [10000.0], gld, cfg)
    wb2, wg2 = decide_rebalance_weights(
        sig_bear, cur_wb=0.03, cur_wg=0.45,
        prev_wb=0.03, prev_wg=0.45, is_month_start=False, static_only=False, deadband=0.05,
    )
    assert wb2 == 0.0
    assert wg2 == 0.45


def test_walk_book_vwap_and_dual_venue_routing():
    levels = ((100.0, 2.0), (102.0, 5.0))
    w = walk_book_vwap(levels, 302.0)
    assert w.full_fill is True
    assert w.levels_consumed == 2
    assert w.filled_qty == pytest.approx(2.0 + 102.0 / 102.0, rel=1e-9)

    btc_books, gld_books = _make_books()
    q_buy_btc = select_dual_venue_route("BUY", 500.0, btc_books, child_slice_usdt=250.0)
    assert q_buy_btc.venue == "nobitex"
    assert q_buy_btc.alt_venue == "wallex"
    assert q_buy_btc.saving_bps_vs_alt > 0.0

    q_sell_btc = select_dual_venue_route("SELL", 500.0, btc_books, child_slice_usdt=250.0)
    assert q_sell_btc.venue == "wallex"
    assert q_sell_btc.alt_venue == "nobitex"

    q_buy_gld = select_dual_venue_route("BUY", 500.0, gld_books, child_slice_usdt=250.0)
    assert q_buy_gld.venue == "wallex"


def test_split_fallback_when_single_venue_shallow():
    thin_a = VenueBook("nobitex", "BTCUSDT", ((100.0, 1.0),), ((100.0, 1.0),), 10.0, "2026-12-16T00:00:00Z")
    thin_b = VenueBook("wallex", "BTCUSDT", ((99.0, 2.0),), ((101.0, 2.0),), 10.0, "2026-12-16T00:00:00Z")
    q = select_dual_venue_route("BUY", 250.0, (thin_a, thin_b))
    assert q.venue == "split"
    assert q.full_fill is True


def test_apply_shadow_rebalance_cash_conservation():
    btc_books, gld_books = _make_books()
    cfg = H2AConfig()
    init = ShadowPortfolioState(10000.0, 0.0, 0.0, 0.0, 0.0)
    st1, fills1 = apply_shadow_rebalance(init, 0.25, 0.60, btc_books, gld_books, cfg)
    assert st1.cash_usdt >= 0.0
    assert st1.btc_qty > 0.0 and st1.gld_qty > 0.0
    assert len(fills1) == 2

    # Tiny < $10 rebalance skipped
    st2, fills2 = apply_shadow_rebalance(st1, 0.2501, 0.6001, btc_books, gld_books, cfg)
    assert fills2 == ()
    assert st2.cash_usdt == st1.cash_usdt


def test_filter_completed_utc_bars_drops_open_today():
    now = datetime(2026, 12, 16, 15, 0, tzinfo=UTC)
    bars = [("2026-12-14", 10.0), ("2026-12-15", 11.0), ("2026-12-16", 12.0)]
    out = filter_completed_utc_bars(bars, now_utc=now)
    assert out == [("2026-12-14", 10.0), ("2026-12-15", 11.0)]


def test_run_shadow_tick_end_to_end_idempotent_and_immutable(tmp_path: Path):
    dates, btc, gld = _make_series(80, start_date="2026-09-25")
    btc_books, gld_books = _make_books()
    db_path = tmp_path / "h2a_shadow.sqlite3"
    report_path = tmp_path / "h2a-shadow-status.md"

    bundle = ShadowFeedBundle(
        fetched_at_utc="2026-12-16T00:05:00Z",
        btc_bars=tuple(zip(dates, btc)),
        gld_bars=tuple(zip(dates, gld)),
        btc_books=btc_books,
        gld_books=gld_books,
    )
    res1 = run_shadow_tick(db_path, report_path, feed_bundle=bundle)
    assert res1.already_recorded is False
    assert res1.bar_date_utc == dates[-1]
    assert set(res1.arm_navs) == {"H2A_15", "H2A_20", "STATIC_15", "H2A_MM_CAP1_15", "H2A_XAUT_TILT_15"}
    assert report_path.exists()

    # Repeat same day -> idempotent
    res2 = run_shadow_tick(db_path, report_path, feed_bundle=bundle)
    assert res2.already_recorded is True
    assert res2.arm_navs == res1.arm_navs

    # Immutability triggers block UPDATE and DELETE
    con = sqlite3.connect(str(db_path))
    try:
        with pytest.raises(sqlite3.IntegrityError, match="immutable shadow ledger"):
            con.execute("UPDATE shadow_decisions SET post_nav_usdt = 99999.0")
        with pytest.raises(sqlite3.IntegrityError, match="immutable shadow ledger"):
            con.execute("DELETE FROM shadow_fills")
    finally:
        con.close()


def test_multi_day_scorecard_and_month_boundary(tmp_path: Path):
    dates, btc, gld = _make_series(82, start_date="2026-10-12")
    # Ensure last 3 dates cross month boundary: 2026-12-30, 2026-12-31, 2027-01-01
    assert dates[-3] < "2027-01-01"
    dates[-3], dates[-2], dates[-1] = "2026-12-30", "2026-12-31", "2027-01-01"
    btc_books, gld_books = _make_books()
    db_path = tmp_path / "h2a_multi.sqlite3"
    report_path = tmp_path / "h2a-multi-status.md"

    for end_idx in (len(dates) - 2, len(dates) - 1, len(dates)):
        bundle = ShadowFeedBundle(
            fetched_at_utc="2027-01-01T00:05:00Z",
            btc_bars=tuple(zip(dates[:end_idx], btc[:end_idx])),
            gld_bars=tuple(zip(dates[:end_idx], gld[:end_idx])),
            btc_books=btc_books,
            gld_books=gld_books,
        )
        run_shadow_tick(db_path, report_path, feed_bundle=bundle)

    con = sqlite3.connect(str(db_path))
    try:
        obs_cnt = con.execute("SELECT COUNT(*) FROM shadow_observations").fetchone()[0]
        dec_cnt = con.execute("SELECT COUNT(*) FROM shadow_decisions").fetchone()[0]
        assert obs_cnt == 3
        assert dec_cnt == 15
    finally:
        con.close()

    md = report_path.read_text(encoding="utf-8")
    assert "## 0. Prospective Qualification Scorecard" in md
    assert "`3/90`" in md
    assert "Alpha vs STATIC_15" in md


def test_http_get_json_retries_transient_error(monkeypatch):
    calls = {"n": 0}

    class _FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self) -> bytes:
            return b'{"s":"ok"}'

    def _fake_urlopen(req, context=None, timeout=None):
        calls["n"] += 1
        if calls["n"] == 1:
            raise TimeoutError("transient timeout")
        return _FakeResp()

    monkeypatch.setattr("urllib.request.urlopen", _fake_urlopen)
    out = _http_get_json("https://example.test/api", backoff_s=(0.0, 0.0))
    assert out == {"s": "ok"}
    assert calls["n"] == 2


def test_xaut_tilt_and_maker_route():
    _, btc, gld = _make_series(80)
    cfg = H2AConfig(vol_target=0.15)
    sig = compute_h2a_signal(btc, gld, cfg)
    wb_disc, wg_disc = decide_rebalance_weights(
        sig, 0.0, 0.0, 0.0, 0.0,
        is_month_start=True, static_only=False, deadband=0.05,
        xaut_spread=-0.02, xaut_tilt_thr=0.015, xaut_tilt_delta=0.20,
    )
    assert wg_disc == pytest.approx(min(1.0 - wb_disc, sig.wg_base + 0.20))

    wb_prem, wg_prem = decide_rebalance_weights(
        sig, 0.0, 0.0, 0.0, 0.0,
        is_month_start=True, static_only=False, deadband=0.05,
        xaut_spread=0.02, xaut_tilt_thr=0.015, xaut_tilt_delta=0.20,
    )
    assert wg_prem == pytest.approx(max(0.0, sig.wg_base - 0.20))

    btc_books, gld_books = _make_books()
    st0 = ShadowPortfolioState(cash_usdt=10000.0, btc_qty=0.0, gld_qty=0.0, prev_wb=0.0, prev_wg=0.0)
    _, fills = apply_shadow_rebalance(st0, 0.15, 0.40, btc_books, gld_books, cfg, xaut_maker_bps=10.0)
    by_sym = {f.symbol: f for f in fills}
    assert by_sym["BTCUSDT"].venue == "nobitex"
    assert by_sym["BTCUSDT"].taker_bps == 13.0
    assert by_sym["XAUTUSDT"].venue == "wallex:maker"
    assert by_sym["XAUTUSDT"].taker_bps == 10.0
