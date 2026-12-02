"""Unit and integration tests for promoted paper-only strategies and main-engine integration."""
from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from gym.domain.bars import Bar, BarSpec
from gym.domain.promoted_strategies import (
    PROMOTED_STRATEGY_MANIFEST,
    SlowCorePolicy,
    SlowS1Trend,
    admit_conditional_ignition,
    apply_cost_aware_band,
    apply_metals_reserve,
)
from gym.domain.registry import catalog, create_strategy
from gym.domain.strategy import Snapshot
from gym.services.trading.promoted_portfolio import run_promoted_reference_portfolio


def _bar(ts: datetime, close: Decimal) -> Bar:
    spec = BarSpec("1day", "MID")
    return Bar("BTCUSDT", spec, ts - timedelta(days=1), ts, ts, close, close, close, close, Decimal("10"), 1, False)


def _snap(ts: datetime, close: Decimal, *, with_quote: bool = True) -> Snapshot:
    return Snapshot(
        as_of=ts,
        symbol="BTCUSDT",
        bar=_bar(ts, close),
        bid=close - Decimal("0.5") if with_quote else None,
        ask=close + Decimal("0.5") if with_quote else None,
        quote_time=ts if with_quote else None,
    )


def test_promoted_manifest_classifies_winners_challengers_and_retirements() -> None:
    assert PROMOTED_STRATEGY_MANIFEST["slow-s1-s5-cost-aware"]["tier"] == "REFERENCE_DEFAULT"
    assert PROMOTED_STRATEGY_MANIFEST["multi-issuer-metals-reserve"]["tier"] == "SHADOW_CHALLENGER"
    assert PROMOTED_STRATEGY_MANIFEST["momentum-ignition-2h-shadow"]["tier"] == "RETIRED_PARKED"
    assert PROMOTED_STRATEGY_MANIFEST["bellman-early-exit"]["tier"] == "RETIRED_PARKED"
    assert PROMOTED_STRATEGY_MANIFEST["four-quadrant-leveraged-macro"]["tier"] == "RETIRED_PARKED"


def test_apply_cost_aware_band_suppresses_small_churn_and_allows_exits() -> None:
    cur = {"BTCUSDT": 0.25, "ETHUSDT": 0.20, "SOLUSDT": 0.15}
    # BTC change (+0.01) is inside 3.2% band -> held at 0.25
    # ETH target is 0.0 -> full exit MUST always execute
    # SOL change (+0.10) exceeds band -> updates to 0.25
    tgt = {"BTCUSDT": 0.26, "ETHUSDT": 0.0, "SOLUSDT": 0.25}
    out = apply_cost_aware_band(tgt, cur, leg_fee_rate=0.0016, min_band=0.032)
    assert out["BTCUSDT"] == pytest.approx(0.25)
    assert "ETHUSDT" not in out
    assert out["SOLUSDT"] == pytest.approx(0.25)

    # Gross cap rescales cleanly
    capped = apply_cost_aware_band({"A": 0.8, "B": 0.6}, {}, max_gross=0.95)
    assert sum(capped.values()) == pytest.approx(0.95, abs=1e-4)


def test_apply_metals_reserve_uses_only_free_cash_headroom() -> None:
    slow = {"BTCUSDT": 0.70, "XAUTUSDT": 0.10}
    reserve = {"XAUTUSDT": 0.25, "PAXGUSDT": 0.15, "SLVONUSDT": 0.10}
    out = apply_metals_reserve(slow, reserve, max_invested=0.95)
    # Free cash = 0.95 - 0.80 = 0.15 -> PAXGUSDT gets up to 0.15 (sorted order: PAXGUSDT first)
    assert sum(out.values()) <= 0.95 + 1e-6
    assert out["BTCUSDT"] == pytest.approx(0.70)
    assert out["PAXGUSDT"] == pytest.approx(0.15)


def test_admit_conditional_ignition_protects_slow_reserve() -> None:
    # 15% of $1,000 = $150 protected floor -> $200 cash leaves $50 spendable
    amt, status = admit_conditional_ignition(200.0, 1000.0, 40.0, slow_reserve_frac=0.15)
    assert status == "FULL" and amt == pytest.approx(40.0)

    amt_p, status_p = admit_conditional_ignition(200.0, 1000.0, 80.0, slow_reserve_frac=0.15)
    assert status_p == "PARTIAL" and amt_p == pytest.approx(50.0)

    amt_r, status_r = admit_conditional_ignition(155.0, 1000.0, 80.0, slow_reserve_frac=0.15, min_notional=10.0)
    assert status_r == "REJECTED_RESERVE" and amt_r == 0.0

    amt_i, status_i = admit_conditional_ignition(200.0, 1000.0, 0.0)
    assert status_i == "REJECTED_INVALID" and amt_i == 0.0


def test_slow_s1_trend_strategy_registry_and_lifecycle() -> None:
    ids = {item["id"] for item in catalog()}
    assert "slow-s1-trend" in ids

    with pytest.raises(ValueError):
        SlowS1Trend(fast=16, mid=8, slow=32)
    with pytest.raises(ValueError):
        SlowS1Trend(fast=2, mid=4, slow=8, hysteresis_bps=-1)

    strat = create_strategy("slow-s1-trend", {"fast": 2, "mid": 4, "slow": 8, "hysteresis_bps": 10})
    t0 = datetime(2026, 1, 1, tzinfo=UTC)
    # Warmup bars -> ABSTAIN_WARMUP
    act, _, _, _ = strat.decide(_snap(t0, Decimal("100")), False)
    assert act == "ABSTAIN_WARMUP"

    # Strong monotonic uptrend across 60 bars -> BUY_REQUEST
    last_action = None
    for i in range(1, 65):
        px = Decimal(100 + i * 2)
        act, _, _, _ = strat.decide(_snap(t0 + timedelta(days=i), px), False)
        last_action = act
    assert last_action == "BUY_REQUEST"

    # Missing quote after warmup -> ABSTAIN_NO_QUOTE
    act_nq, _, _, _ = strat.decide(_snap(t0 + timedelta(days=65), Decimal("230"), with_quote=False), True)
    assert act_nq == "ABSTAIN_NO_QUOTE"

    # Sharp breakdown below regime EMA -> SELL_REQUEST while holding
    sell_seen = False
    for i in range(66, 95):
        px = Decimal(max(20, 230 - (i - 65) * 10))
        act, _, _, _ = strat.decide(_snap(t0 + timedelta(days=i), px), True)
        if act == "SELL_REQUEST":
            sell_seen = True
            break
    assert sell_seen is True


def test_promoted_reference_portfolio_handles_empty_db_safely(tmp_path: Path) -> None:
    db_path = tmp_path / "empty.db"
    con = sqlite3.connect(db_path)
    con.execute("CREATE TABLE instruments (instrument_id INTEGER PRIMARY KEY, symbol TEXT)")
    con.execute("CREATE TABLE venue_candles (instrument_id INTEGER, resolution TEXT, t INTEGER, o TEXT, h TEXT, l TEXT, c TEXT, v TEXT)")
    con.commit()
    con.close()

    res = run_promoted_reference_portfolio(db_path, policy=SlowCorePolicy())
    assert res["status"] == "INSUFFICIENT_CANDLES"
    assert res["mode"] == "PAPER_ONLY"
    assert res["executor_state"] == "DISARMED"
    assert res["arms"] == []


def test_promoted_reference_portfolio_runs_all_arms_on_synthetic_db(tmp_path: Path, capsys) -> None:
    from gym.domain.strategies.forward_signals import BASE_13_SYMBOLS

    db_path = tmp_path / "synth.db"
    con = sqlite3.connect(db_path)
    con.execute("CREATE TABLE instruments (instrument_id INTEGER PRIMARY KEY, symbol TEXT)")
    con.execute("CREATE TABLE venue_candles (instrument_id INTEGER, resolution TEXT, t TEXT, o TEXT, h TEXT, l TEXT, c TEXT, v TEXT)")
    t0 = datetime(2025, 1, 1, tzinfo=UTC)
    for idx, sym in enumerate(BASE_13_SYMBOLS, start=1):
        con.execute("INSERT INTO instruments VALUES (?, ?)", (idx, sym))
        px = 100.0 + idx * 5.0
        for d in range(170):
            ts = (t0 + timedelta(days=d)).isoformat().replace("+00:00", "Z")
            px = px * (1.003 if (d % 5 != 0) else 0.994)
            con.execute(
                "INSERT INTO venue_candles VALUES (?, '1d', ?, ?, ?, ?, ?, ?)",
                (idx, ts, f"{px * 0.995:.4f}", f"{px * 1.01:.4f}", f"{px * 0.99:.4f}", f"{px:.4f}", "500.0"),
            )
    con.commit()
    con.close()

    import json
    from types import SimpleNamespace

    from gym.commands.research import reference_portfolio_cmd

    (tmp_path / "live").mkdir()
    db_path.rename(tmp_path / "live" / "market.db")
    args = SimpleNamespace(data=str(tmp_path), days=30, paper_cash=Decimal(1000), compare_retries=True)
    assert reference_portfolio_cmd(args) == 0
    res = json.loads(capsys.readouterr().out)
    coverage = res["paper_engine"]["opening_hour_archive"]
    assert coverage["missing_symbol_hours"] == res["paper_engine"]["days"] * len(BASE_13_SYMBOLS)
    assert coverage["zero_volume_symbol_hours"] == coverage["positive_volume_symbol_hours"] == 0
    assert res["status"] == "OK"
    assert res["mode"] == "PAPER_ONLY"
    assert res["executor_state"] == "DISARMED"
    assert res["paper_engine"]["arm"] == "REFERENCE_SPOT_V1"
    assert res["paper_engine"]["days"] == res["arms"][0]["days"]
    arm_names = [a["arm"] for a in res["arms"]]
    assert arm_names == [
        "PROMOTED_SLOW_S1_S5_COST_AWARE",
        "SLOW_S1_S5_IMMEDIATE_CONTROL",
        "SLOW_40PCT_PLUS_CASH_CONTROL",
        "CASH_100PCT_CONTROL",
    ]
    assert res["arms"][-1]["ending_nav"] == 1000.0
    assert res["arms"][0]["fills"] <= res["arms"][1]["fills"]


def test_conditional_gold_requires_available_complete_breadth():
    from types import SimpleNamespace

    from gym.domain.strategies.forward_signals import BASE_13_SYMBOLS
    from gym.services.trading.promoted_portfolio import conditional_gold_targets

    ts = datetime(2026, 1, 1, tzinfo=UTC)

    def point(days_ago, close):
        start = ts - timedelta(days=days_ago)
        return SimpleNamespace(ts_start=start, ts_avail=start + timedelta(days=1),
                               close=close, clock_complete=True)

    panel = {s: [point(22, 100), point(1, 101 if s == "XAUTUSDT" else 99)]
             for s in BASE_13_SYMBOLS}
    raw = {ts: {"BTCUSDT": .75, "XAUTUSDT": .2}}
    adjusted, dates = conditional_gold_targets(panel, raw, .95)
    assert dates == {ts}
    assert adjusted[ts] == pytest.approx({"BTCUSDT": .6, "XAUTUSDT": .30})
    panel["BTCUSDT"][-1].ts_avail += timedelta(seconds=1)
    assert conditional_gold_targets(panel, raw, .95)[1] == {ts}
    for symbol in ("ETHUSDT", "SOLUSDT"):
        panel[symbol][-1].clock_complete = False
    assert conditional_gold_targets(panel, raw, .95) == (raw, set())

def test_first_hour_capacity_applies_to_both_sides_and_missing_hours():
    from decimal import Decimal

    from gym.domain.paper_ledger import SelfFinancingLedger

    ledger = SelfFinancingLedger(Decimal(1000), fee_rate=Decimal(0))
    ts = datetime(2026, 1, 1, tzinfo=UTC)
    prices = {"BTC": Decimal(100)}
    limits = {"BTC": Decimal(2)}
    buys = ledger.rebalance_to_targets(ts, {"BTC": 1}, prices, max_fill_units=limits)
    assert [f.gross_qty for f in buys] == [Decimal(2)]
    assert ledger.cash == Decimal(800)
    assert ledger.rebalance_to_targets(ts, {}, prices, max_fill_units={}) == []
    sells = ledger.rebalance_to_targets(ts, {}, prices, max_fill_units={"BTC": Decimal(1)})
    assert [f.gross_qty for f in sells] == [Decimal(1)]
    assert ledger.units == {"BTC": Decimal(1)}
    assert ledger.mark_nav(prices) == Decimal(1000)

def test_retry_schedule_consumes_only_the_daily_residual():
    from decimal import Decimal
    from types import SimpleNamespace

    from gym.domain.execution_schedule import execute_daily_schedule
    from gym.domain.paper_ledger import SelfFinancingLedger

    ts = datetime(2026, 1, 1, tzinfo=UTC)
    price = Decimal("100")
    hours = {"BTC": {ts + timedelta(hours=h): SimpleNamespace(volume=v, close=100, high=100, low=100)
                     for h, v in [(0, 0), (6, 10), (12, 60), (18, 100)]}}
    ledger = SelfFinancingLedger(Decimal("1000"), fee_rate=Decimal("0"))
    _, counts = execute_daily_schedule(ledger, ts, {"BTC": .5}, {"BTC": price}, {"BTC"},
                                       hours, (0, 6, 12, 18))
    assert counts["BUY_requested"] == 1
    assert counts["BUY_partial"] == counts["BUY_unfilled"] == 0
    assert [f.ts for f in ledger.fills] == [ts + timedelta(hours=h) for h in (7, 13)]
    assert [f.gross_qty for f in ledger.fills] == [1, 4]
    assert ledger.cash == 500
    _, counts = execute_daily_schedule(ledger, ts + timedelta(days=1), {}, {"BTC": price},
                                       {"BTC"}, hours, (0, 6, 12, 18))
    assert counts["SELL_unfilled"] == 1
    assert ledger.units["BTC"] == 5


def test_opening_capacity_prefers_wallex_and_preserves_observed_zero():
    from gym.adapters.candle_reader import load_keyed_candles
    from gym.services.trading.promoted_portfolio import _load_opening_capacity

    with sqlite3.connect(":memory:") as con:
        con.execute("CREATE TABLE instruments(instrument_id TEXT, symbol TEXT)")
        con.execute("CREATE TABLE venue_candles(instrument_id TEXT,resolution TEXT,t TEXT,o,h,l,c,v)")
        ts = datetime(2026, 1, 1, tzinfo=UTC)
        for venue, volume in [("nobitex", 100), ("wallex", 0)]:
            name = f"{venue}:BTCUSDT"
            con.execute("INSERT INTO instruments VALUES(?, 'BTCUSDT')", (name,))
            con.execute("INSERT INTO venue_candles VALUES(?, '1h', ?,100,100,100,100,?)",
                        (name, ts.isoformat(), volume))
        assert load_keyed_candles(con, "BTCUSDT", "1h")[0].volume == 0
        assert _load_opening_capacity(con, ts) == {}
        assert _load_opening_capacity(con, ts + timedelta(hours=1)) == {ts: {"BTCUSDT": Decimal(0)}}


def test_retry_uses_net_units_and_preserves_cash_during_appreciation():
    from types import SimpleNamespace

    from gym.domain.execution_schedule import execute_daily_schedule
    from gym.domain.paper_ledger import SelfFinancingLedger

    ts = datetime(2026, 1, 1, tzinfo=UTC)

    def bar(px, volume):
        return SimpleNamespace(close=px, high=px, low=px, volume=volume)

    ledger = SelfFinancingLedger(Decimal(1000), fee_rate=Decimal(".02"))
    hours = {"BTC": {ts: bar(100, 10), ts + timedelta(hours=6): bar(100, 100)}}
    _, counts = execute_daily_schedule(ledger, ts, {"BTC": .5}, {"BTC": Decimal(100)},
                                       {"BTC"}, hours, (0, 6))
    assert ledger.fills[1].gross_qty == pytest.approx(Decimal("4.02"), abs=Decimal(".000001"))
    assert counts["BUY_partial"] == 1
    ledger = SelfFinancingLedger(Decimal(1000), fee_rate=Decimal(0))
    hours["BTC"][ts + timedelta(hours=6)] = bar(200, 1000)
    marks, _ = execute_daily_schedule(ledger, ts, {"BTC": .95}, {"BTC": Decimal(100)},
                                      {"BTC"}, hours, (0, 6))
    assert ledger.cash >= Decimal(".05") * ledger.mark_nav(marks)


def test_astra_post_band_caps_and_locked_issuer_budget():
    from gym.domain.promoted_strategies import (
        apply_portfolio_band,
        cap_portfolio_metals,
    )

    weights = {"XAUTUSDT": .21, "PAXGUSDT": .12}
    target = apply_portfolio_band({"XAUTUSDT": .19, "PAXGUSDT": .11}, weights, SlowCorePolicy())
    assert max(target.values()) <= .20
    assert sum(target.values()) <= .30
    frozen = cap_portfolio_metals({"PAXGUSDT": .2}, {"XAUTUSDT": .19}, sellable={"PAXGUSDT": 1})
    assert frozen["PAXGUSDT"] <= .11
