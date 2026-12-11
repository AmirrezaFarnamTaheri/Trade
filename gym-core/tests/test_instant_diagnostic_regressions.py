"""Synthetic independent accounting/clock probes; no observed holdout is read."""
from __future__ import annotations

import importlib.util
import io
import json
import math
import sqlite3
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def gate():
    spec = importlib.util.spec_from_file_location("instant_diagnostic_test", Path(__file__).parents[1] / "scripts/instant_gate_check.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _feed_fixture(gate, tmp_path, monkeypatch, *, lag=0, age=0, depth=None):
    as_of = datetime(2026, 12, 8, 12, tzinfo=UTC)
    stamp = (as_of - timedelta(seconds=age)).isoformat()
    link = tmp_path / "TradingGYM/workspace-link.txt"
    link.parent.mkdir()
    link.write_text("http://127.0.0.1:1/workspace")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    health = {"connected": True, "shards": [{"markets": 20}, {"markets": 20}], "last_frame_age_s": lag}
    monkeypatch.setattr(gate.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(json.dumps(health).encode()))
    wallex, multi = tmp_path / "w.db", tmp_path / "n.db"
    depth = depth if depth is not None else [[[100 - i, 1] for i in range(5)], [[101 + i, 1] for i in range(5)]]
    with sqlite3.connect(wallex) as con:
        con.execute("CREATE TABLE book_top(ts_event TEXT, ts_avail TEXT, depth TEXT)")
        con.execute("INSERT INTO book_top VALUES (?, ?, ?)", (stamp, stamp, json.dumps(depth)))
    with sqlite3.connect(multi) as con:
        con.execute("CREATE TABLE venue_quotes(venue TEXT, ts_event TEXT, ts_avail TEXT, bid TEXT, ask TEXT, bid_qty TEXT, ask_qty TEXT)")
        con.execute("INSERT INTO venue_quotes VALUES ('nobitex', ?, ?, '100', '101', '1', '1')", (stamp, stamp))
    return gate.check_g1_instant(wallex, multi, as_of=as_of)


@pytest.mark.parametrize("lag,age,depth", [(864000, 0, None), (float("nan"), 0, None), (-1, 0, None),
                                           (0, 121, None), (0, -1, None), (0, 0, {}),
                                           (0, 0, [[[100, 1]] * 5, [[101, 1]] * 5])])
def test_stale_future_or_malformed_feed_cannot_pass(gate, tmp_path, monkeypatch, lag, age, depth):
    assert not _feed_fixture(gate, tmp_path, monkeypatch, lag=lag, age=age, depth=depth)["passed"]


def test_valid_feed_is_only_a_snapshot(gate, tmp_path, monkeypatch):
    result = _feed_fixture(gate, tmp_path, monkeypatch)
    assert result["passed"] is True
    assert result["qualification"] == "NOT_ESTABLISHED"


def _hourly(gate, monkeypatch, *, entry_index=0, exit_gap=False, jumped_price=200.0,
            final_close=None):
    start = datetime(2026, 1, 1, tzinfo=UTC)
    coins = ("BTC", "ETH", "SOL", "XRP", "ADA")
    def price(i):
        return (100.0 if i < 49 else jumped_price) if exit_gap else (100.0 if i == 0 else jumped_price)
    rows = [(start + timedelta(hours=i), *(price(i),) * 4) for i in range(201)]
    if final_close is not None:
        stamp, opening, _, _, _ = rows[-1]
        rows[-1] = (stamp, opening, max(opening, final_close), min(opening, final_close), final_close)
    class OneEntry:
        def __init__(self, **kwargs):
            pass
        def update(self, *, as_of, **kwargs):
            return SimpleNamespace(forecast_usdt_leg=float(as_of == start + timedelta(hours=entry_index)), z_score=1.0)
    monkeypatch.setattr(gate, "DUAL_QUOTED_COINS", coins)
    monkeypatch.setattr(gate, "_load_candles", lambda *a, **k: rows)
    monkeypatch.setattr(gate, "KalmanBasisFilter", OneEntry)
    monkeypatch.setattr(gate, "leave_one_out_fx_interval", lambda *a, **k: SimpleNamespace(fx_center=Decimal(1)))
    monkeypatch.setattr(gate, "run_path_preserving_placebo", lambda *a, **k: SimpleNamespace(p_value=1.0))
    return gate.eval_candidate_a_hourly_causal(None)


@pytest.mark.parametrize("jumped_price", [50.0, 200.0])
def test_pre_entry_jump_is_not_owned_and_cashflows_reconcile(gate, monkeypatch, jumped_price):
    result = _hourly(gate, monkeypatch, jumped_price=jumped_price)
    expected = Decimal("0.9985") / Decimal("1.0015")
    terminal = result["terminal"]["wallex"]
    cash_delta = sum((Decimal(r["cash_delta"]) for r in result["cashflow_ledger"] if r["venue"] == "wallex"), Decimal(0))
    assert Decimal(terminal["marked_equity"]) == pytest.approx(expected, abs=Decimal("1e-25"))
    assert Decimal(terminal["cash"]) == pytest.approx(1 + cash_delta, abs=Decimal("1e-25"))
    assert result["holdout_wlx_net_bps"] == pytest.approx(float((expected - 1) * 10000))
    assert result["holdout_trades"] == 5
    assert terminal["inventory"] == {}
    assert not result["hourly_passes"]


@pytest.mark.parametrize("jumped_price", [50.0, 200.0])
def test_exit_open_jump_is_owned_before_selling(gate, monkeypatch, jumped_price):
    result = _hourly(gate, monkeypatch, exit_gap=True, jumped_price=jumped_price)
    gross_factor = Decimal(str(jumped_price)) / Decimal(100)
    for venue, fee in (("wallex", Decimal(".0015")), ("nobitex", Decimal(".0010"))):
        expected = gross_factor * (1 - fee) / (1 + fee)
        assert Decimal(result["terminal"][venue]["cash"]) == pytest.approx(expected, abs=Decimal("1e-25"))


def test_terminal_inventory_is_not_fictionally_liquidated(gate, monkeypatch):
    result = _hourly(gate, monkeypatch, entry_index=199)
    terminal = result["terminal"]["wallex"]
    assert result["holdout_trades"] == 0
    assert len(terminal["inventory"]) == 5
    assert terminal["liquidation_performed"] is False
    assert Decimal(terminal["cash"]) == 0
    assert Decimal(terminal["marked_equity"]) == pytest.approx(1 / Decimal("1.0015"), abs=Decimal("1e-25"))


@pytest.mark.parametrize("final_close", [50.0, 200.0])
def test_final_bar_close_values_owned_inventory_and_preserves_no_liquidation(gate, monkeypatch, final_close):
    result = _hourly(gate, monkeypatch, entry_index=199, jumped_price=100, final_close=final_close)
    terminal = result["terminal"]["wallex"]
    expected = Decimal(str(final_close)) / Decimal(100) / Decimal("1.0015")
    assert Decimal(terminal["marked_equity"]) == pytest.approx(expected, abs=Decimal("1e-25"))
    assert all(Decimal(item["mark"]) == Decimal(str(final_close)) for item in terminal["inventory"].values())
    assert terminal["marked_at"] == (datetime(2026, 1, 1, tzinfo=UTC) + timedelta(hours=201)).isoformat()
    assert terminal["liquidation_performed"] is False
    assert result["holdout_wlx_net_bps"] == pytest.approx(float((expected - 1) * 10000))


@pytest.mark.parametrize("dsr,placebo,expected", [(0.01, 0.99, False), (0.99, 0.99, False),
                                                   (None, 0.01, False), (float("inf"), 0.01, False),
                                                   (0.99, -0.01, False), (0.99, 0.01, True)])
def test_candidate_b_requires_holdout_dsr_and_placebo(gate, monkeypatch, dsr, placebo, expected):
    start = datetime(2025, 1, 1, tzinfo=UTC)
    rows = [(start + timedelta(days=i), 100.0, 101.0, 99.0, 100.0) for i in range(800)]
    good = {"n": 365, "ann_sharpe": 2.0, "dsr": 0.99, "ret_pct": 10.0, "max_dd_pct": 1.0}
    hold = {**good, "dsr": dsr}
    metrics = iter([good, hold, good])
    monkeypatch.setattr(gate, "_load_candles", lambda *a, **k: rows)
    monkeypatch.setattr(gate, "solve_convex_portfolio", lambda *a, **k: SimpleNamespace(weights=(0.0,) * 4))
    monkeypatch.setattr(gate, "_metrics", lambda *a, **k: next(metrics))
    monkeypatch.setattr(gate, "pbo_rank_logit", lambda *a, **k: {"pbo": 0.1})
    seen = []
    def placebo_probe(returns, positions, **kwargs):
        seen.append((len(returns), len(positions)))
        return SimpleNamespace(p_value=placebo)
    monkeypatch.setattr(gate, "run_path_preserving_placebo", placebo_probe)
    monkeypatch.setattr(gate, "check_causality_perturbation", lambda *a, **k: True)
    result = gate.eval_candidate_b_sealed_holdout(None)
    assert result["passes_g2_instant"] is expected
    assert result["holdout_clock_complete"] is True
    assert seen == [(365, 365)]
    assert result["qualification"] == "NOT_ESTABLISHED"


def test_metrics_does_not_invent_trial_variance_or_zero_variance_sharpe(gate):
    assert gate._metrics([0.01, -0.01] * 100)["dsr"] is None
    flat = gate._metrics([0.0] * 100)
    assert flat["ann_sharpe"] is None and flat["dsr"] is None
    assert gate._metrics([math.nan] * 100)["status"] == "INVALID_RETURNS"
    assert gate._metrics([1e308, -0.5] * 10)["status"] == "INVALID_RETURNS"


@pytest.mark.parametrize("value,n", [(0.1, 6), (0.1, 100), (0.01, 20), (0.001, 100), (-0.1, 20)])
def test_nonzero_constant_returns_have_no_sharpe(gate, value, n):
    result = gate._metrics([value] * n, trial_sharpe_variance=0.001)
    assert result["ann_sharpe"] is None and result["dsr"] is None
    assert result["dsr_status"] == "UNDEFINED_ZERO_RETURN_VARIANCE"
    assert result["ret_pct"] == round(((1 + value) ** n - 1) * 100, 2)


def test_small_but_real_return_variation_is_not_floored(gate):
    returns = [0.1, math.nextafter(0.1, math.inf)] * 10
    result = gate._metrics(returns)
    assert result["ann_sharpe"] is not None and math.isfinite(result["ann_sharpe"])


@pytest.mark.parametrize("cutoff_price", [50.0, 200.0])
def test_holdout_begins_at_cutoff_nav_and_excludes_development_gap(gate, monkeypatch, cutoff_price):
    start = gate.HOLDOUT_CUTOFF - timedelta(hours=100)
    coins = ("BTC", "ETH", "SOL", "XRP", "ADA")
    rows = [(start + timedelta(hours=i), *((100.0 if i < 100 else cutoff_price),) * 4)
            for i in range(250)]
    class OneEntry:
        def __init__(self, **kwargs):
            pass
        def update(self, *, as_of, **kwargs):
            return SimpleNamespace(forecast_usdt_leg=float(as_of == gate.HOLDOUT_CUTOFF - timedelta(hours=2)),
                                   z_score=1.0)
    monkeypatch.setattr(gate, "DUAL_QUOTED_COINS", coins)
    monkeypatch.setattr(gate, "_load_candles", lambda *a, **k: rows)
    monkeypatch.setattr(gate, "KalmanBasisFilter", OneEntry)
    monkeypatch.setattr(gate, "leave_one_out_fx_interval", lambda *a, **k: SimpleNamespace(fx_center=Decimal(1)))
    placebo_returns = []
    def placebo_probe(returns, positions, **kwargs):
        placebo_returns.extend(returns)
        return SimpleNamespace(p_value=1.0)
    monkeypatch.setattr(gate, "run_path_preserving_placebo", placebo_probe)
    result = gate.eval_candidate_a_hourly_causal(None)
    for venue, fee in (("wallex", Decimal(".0015")), ("nobitex", Decimal(".0010"))):
        opening = Decimal(str(cutoff_price)) / Decimal(100) / (1 + fee)
        assert Decimal(result["opening_holdout"]["marked_equity_before_trades_by_venue"][venue]) == pytest.approx(opening)
        assert Decimal(result["terminal"][venue]["marked_equity"]) / opening - 1 == pytest.approx(-fee)
    assert result["holdout_wlx_net_bps"] == pytest.approx(-15)
    assert result["holdout_nbx_net_bps"] == pytest.approx(-10)
    assert all(r == 0 for r in placebo_returns)
    # Development owns the price gap into the cutoff; telescoping NAV is conserved.
    whole_factor = (1 + result["dev_wlx_net_bps"] / 10000) * (1 + result["holdout_wlx_net_bps"] / 10000)
    assert whole_factor == pytest.approx(float(result["terminal"]["wallex"]["marked_equity"]))


def test_candle_end_boundary_is_applied_before_latest_limit(gate):
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE instruments(instrument_id INTEGER, symbol TEXT)")
    con.execute("INSERT INTO instruments VALUES (1, 'BTCUSDT')")
    con.execute("CREATE TABLE venue_candles(instrument_id INTEGER,resolution TEXT,t TEXT,o REAL,h REAL,l REAL,c REAL)")
    con.executemany("INSERT INTO venue_candles VALUES (1,'1d',?,100,101,99,100)",
                    [("2026-11-23T00:00:00Z",), ("2026-11-24T00:00:00Z",), ("2027-01-01T00:00:00Z",)])
    rows = gate._load_candles(con, "BTCUSDT", "1d", limit=1)
    assert [r[0] for r in rows] == [datetime(2026, 11, 23, tzinfo=UTC)]


def test_report_cannot_turn_raw_pass_flags_into_qualification(gate, tmp_path):
    report = tmp_path / "report.md"
    gate.write_instant_report(report, {"passed": True}, {"hourly_passes": True},
                              {"orderbook_passes": True}, {"passes_g2_instant": True}, g3={"status": "PASS"})
    text = report.read_text()
    assert "Qualification: NOT_ESTABLISHED" in text
    assert "Caveats Resolved" not in text
    assert "UNVERIFIED_RECEIPT" in text
    assert "**Executor:** `DISARMED`" not in text
