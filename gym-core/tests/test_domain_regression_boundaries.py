"""Causal replay, sizing, denomination and ledger rejection regression tests."""
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from gym.domain.accounting import double_entry_ledger, templates
from gym.domain.accounting.settlement_buy import ContingentBuyPlan
from gym.domain.execution.depth_replay import (
    DepthOrder,
    ReplayLatencies,
    VenueBookDepletionTracker,
    checked_depth_levels,
    simulate_depth_orders,
)
from gym.domain.instruments.quanta import AssetScaleSpec, allocate_quanta
from gym.domain.instruments.reality import InstrumentRealityBundle, PublicSpotPolicy
from gym.domain.model import BookTop, TradeTick
from gym.domain.passive_execution import PassiveOrderSpec, simulate_passive_orders
from gym.domain.strategies import forward_signals as signals
from gym.domain.timeframe_panel import (
    BarPoint,
    build_bar_points_from_rows,
    resample_1min_to_minutes,
    resample_hourly_to_bucket,
    resolution_timedelta,
)
from gym.domain.tmn_carry import (
    TmnBorrowTerms,
    compare_fx_appreciation_scenarios,
    simulate_tmn_borrow_carry,
)
from gym.domain.venue_contracts import FeeSchedule, FeeTier

T0 = datetime(2026, 1, 1, tzinfo=UTC)
D = Decimal
BTC = AssetScaleSpec("BTC", 6)
USDT = AssetScaleSpec("USDT", 6)


def bar(i, close, *, symbol="BTCUSDT", minutes=120, volume=100.0, opening=None):
    start = T0 + timedelta(minutes=i * minutes)
    opening = close if opening is None else opening
    return BarPoint(symbol, start, start + timedelta(minutes=minutes), opening,
                    max(opening, close), min(opening, close), close, volume,
                    "NATIVE_1H", True, float(volume > 0), 0, volume > 0, "FRESH")


def test_cross_sectional_impulse_rank_is_point_in_time():
    names = ("BTCUSDT", "ETHUSDT", "SOLUSDT")
    a = [bar(i, 100.0 + i % 2, symbol=names[0]) for i in range(38)]
    b = [bar(i, 100.0, symbol=names[1]) for i in range(38)]
    a.append(bar(38, 125.0, symbol=names[0], volume=300.0))
    b.append(bar(38, 101.0, symbol=names[1]))
    panel = {names[0]: a, names[1]: b, names[2]: [bar(38, 0.0, symbol=names[2])]}
    wave, rank = signals.compute_cross_sectional_2h_context(panel, names)
    cutoff = a[-1].ts_avail
    assert wave[cutoff] == 0.5
    assert rank[cutoff, names[0]] == 1 and rank[cutoff, names[1]] == 0
    assert (cutoff, names[2]) not in rank
    assert wave[a[0].ts_avail] == 0
    before = signals.compute_cross_sectional_2h_context({names[0]: a[:-1], names[1]: b[:-1]}, names)
    assert before == ({t: v for t, v in wave.items() if t < cutoff},
                      {k: v for k, v in rank.items() if k[0] < cutoff})


def test_ignition_leverage_requires_calibration_and_drawdown_budget():
    def size(score, **changes):
        args = dict(score_is_return=True, base_prob=0.55, use_conformal=True,
                    recent_scores=[-0.01] * 15 + [0.01] * 15, in_dd_throttle=False)
        return signals.select_leverage_and_collateral(score, **(args | changes))

    assert size(None) == (1.0, 0.30)
    assert size(0.02) == (1.5, 0.30)
    assert size(0.02, in_dd_throttle=True) == (1.0, 0.30)
    assert size(0.0) == (1.0, 0.30)
    assert size(-0.02) == (1.0, 0.15)
    assert size(0.60, score_is_return=False, recent_scores=[0.4] * 30) == (1.5, 0.30)


def test_defensive_reserve_and_acceleration_reject_missing_signals():
    eligible = SimpleNamespace(eligible_for_entry=True, s1_trend=0.5)
    missing = SimpleNamespace(eligible_for_entry=False, s1_trend=None)
    metals = dict.fromkeys(signals.DEFENSIVE_METALS_CAPS, eligible)
    reserve = signals.compute_defensive_metals_reserve(metals, 0.0, max_total_reserve=0.2)
    assert sum(reserve.values()) == pytest.approx(0.2)
    assert all(v == 0 for v in signals.compute_defensive_metals_reserve({"XAUTUSDT": missing}, 0.0).values())
    later = T0 + timedelta(days=1)
    trend = signals.compute_second_order_trend_map({T0: {"BTCUSDT": missing}, later: {"BTCUSDT": eligible}},
                                                 ("BTCUSDT", "ETHUSDT"))
    assert trend == {T0: {}, later: {"BTCUSDT": 0.0}}


def test_episode_uses_next_open_and_bounded_path_pnl():
    assert signals.simulate_episode_path_pnl([bar(0, 100)], 0, 0.01) == 0
    assert signals.simulate_episode_path_pnl([bar(0, 100), bar(1, 100, opening=0), bar(2, 110)], 0, 0.01) == 0
    assert signals.simulate_episode_path_pnl([bar(0, 100), bar(1, 0, opening=100), bar(2, 100)],
                                             0, 0.01, max_hold_bars=1) == pytest.approx(-0.0016)
    assert signals.simulate_episode_path_pnl([bar(0, 100), bar(1, 95, opening=100), bar(2, 90)], 0, 0.01) == -0.06
    result = signals.simulate_episode_path_pnl([bar(0, 100), bar(1, 95, opening=100), bar(2, 100, opening=0)], 0, 0.01)
    assert result == pytest.approx(-0.05 - 0.0016 * 1.95)
    assert signals.simulate_episode_path_pnl([bar(0, 100), bar(1, 110, opening=100), bar(2, 150)], 0, 0.01) == 0.14


def test_bar_resampling_causal_closes_and_ineligible_gaps():
    with pytest.raises(ValueError, match="unsupported"):
        resolution_timedelta("7m")
    rows = [(T0.isoformat(), None, 2, 1, 2, 1), (T0.isoformat(), 0, 2, 1, 2, 1),
            (T0.isoformat(), 1, 2, 1, 2, None)]
    native, = build_bar_points_from_rows("BTCUSDT", "1min", rows)
    assert native.ts_avail == T0 + timedelta(minutes=1) and not native.entry_eligible
    for hours, offset in ((5, 0), (2, 2)):
        with pytest.raises(ValueError):
            resample_hourly_to_bucket([], hours, offset_hours=offset)
    assert resample_hourly_to_bucket([], 2) == []
    for minutes, offset in ((7, 0), (5, 5)):
        with pytest.raises(ValueError):
            resample_1min_to_minutes([], minutes, offset_minutes=offset)
    assert resample_1min_to_minutes([], 5) == []
    minute_bars = [bar(i, float(100 + i), minutes=1, volume=10 if i < 4 else 0) for i in (0, 1, 2, 3, 5, 6)]
    full, partial = resample_1min_to_minutes(list(reversed(minute_bars)), 5)
    assert (full.open, full.close, full.volume, full.ts_avail) == (100, 103, 40, T0 + timedelta(minutes=5))
    # Minute 4 is absent: four of five closes cannot establish a complete clock.
    assert not full.clock_complete and not full.entry_eligible
    assert not partial.clock_complete and not partial.entry_eligible and partial.mark_status == "STALE_MARK"
    assert partial.last_trade_age_bars == 1


def test_depth_replay_respects_order_clocks_and_shared_liquidity():
    with pytest.raises(ValueError, match="latencies"):
        ReplayLatencies(-1, 0, 0, 0, 0, 0)
    with pytest.raises(ValueError, match="repeats"):
        checked_depth_levels((("100", "1"), ("100", "2")))
    delays = ReplayLatencies(0, 0, 1_000_000, 2_000_000, 0, 100_000)
    t = T0 + timedelta(seconds=1)
    order = DepthOrder("ioc", "SELL", t, D(99), D(2), None)
    updates = [(T0, 0, "snapshot", (("bid", (("100", "1"), ("99", "1"))), ("ask", (("101", "2"),))), None)]
    end = T0 + timedelta(seconds=10)

    def replay(orders, max_age=10, start=T0):
        return list(simulate_depth_orders(updates, orders, delays, start, end, timedelta(seconds=max_age)))

    first, second = replay([order, replace(order, order_id="ioc2")])
    assert first[1] == second[1] == "IOC_SIMULATED"
    assert first[-1] == [(D(100), D(1)), (D(99), D(1))] and second[-1] == []
    assert first[3] == t + timedelta(seconds=3.1)
    assert replay([order], start=t + timedelta(seconds=1))[0][1] == "OUTSIDE_VERIFIED_WINDOW"
    assert replay([replace(order, decision_at=T0)])[0][1] == "STALE_OR_MISSING_DECISION_BOOK"
    assert replay([order], max_age=2)[0][1] == "STALE_OR_MISSING_MATCH_BOOK"
    assert replay([replace(order, cancel_at=t)])[0][1] == "CANCEL_RACES_SUBMISSION"
    cancelled, = replay([replace(order, cancel_at=t + timedelta(seconds=2))])
    assert cancelled[1] == "CANCELLED_BEFORE_MATCH" and cancelled[-1] == []
    with pytest.raises(ValueError, match="precedes"):
        replay([replace(order, cancel_at=T0)])
    tracker = VenueBookDepletionTracker()
    tracker.update("bid", (("102", "1"),), T0, "bid")
    tracker.update("ask", (("101", "1"),), T0, "ask")
    assert tracker.receipt(t, timedelta(seconds=5)) is None
    tracker.update("ask", (("103", "1"),), T0, "ask2")
    assert tracker.take(replace(order, limit_price=D(103))) == []


def top(seconds, bid, ask, *, symbol="BTCUSDT", depth=None):
    return BookTop(symbol, T0 + timedelta(seconds=seconds), None if bid is None else D(bid),
                   None if ask is None else D(ask), D(1), D(1), frozenset(), depth)


def test_tmn_carry_depth_and_expiry_paths():
    with pytest.raises(ValueError):
        TmnBorrowTerms("USDTTMN", D(0), D(2))
    terms = TmnBorrowTerms("USDTTMN", D(1000), D(2), max_age_days=1, allow_renewal_at_expiry=False)
    with pytest.raises(ValueError, match="non-empty"):
        simulate_tmn_borrow_carry(terms, [])
    first = top(0, 100, 101, symbol=terms.symbol)
    depth = ((("100", "1"), ("90", "1")), (("101", "1"),))
    last = top(86400, 100, 101, symbol=terms.symbol, depth=depth)
    with pytest.raises(ValueError, match="two-sided"):
        simulate_tmn_borrow_carry(terms, [replace(first, ask=None)])
    result = simulate_tmn_borrow_carry(terms, [last, first, replace(first, ts_avail=T0 + timedelta(seconds=1), bid=None)])
    assert result.status == "RENEWAL_REJECTED_DAY21_PARTIAL"
    assert 90 < result.liquidation_fill_price_tmn < 100 and result.total_extend_fees_tmn > 0
    assert result.filled_base_qty == 2 and result.residual_base_qty > 0
    assert result.final_levered_equity_tmn is None and result.remaining_debt_tmn > 0
    assert result.roll_count == 0
    rolled = simulate_tmn_borrow_carry(replace(terms, allow_renewal_at_expiry=True), [first, last])
    assert rolled.roll_count == 1 and rolled.total_roll_fees_tmn > 0
    assert rolled.status == "CLOSED_AT_HORIZON_PARTIAL" and rolled.residual_base_qty > 0
    comparison = compare_fx_appreciation_scenarios(terms, start_at=T0, horizon_days=2)
    assert set(comparison) == {D(0), D("0.25"), D("0.50")}
    assert comparison[D("0.50")].final_unlevered_1x_equity_tmn > comparison[D(0)].final_unlevered_1x_equity_tmn


def test_passive_repeg_remains_exposed_until_cancel_ack():
    fee = FeeSchedule("wallex", "SPOT_BOOK", "USDT", (FeeTier("1", None, D("0.001"), D("0.002")),),
                      D(0), None, False, T0, "fixture")
    books = [top(0, 99, 101), top(10, 98, 100)]
    spec = PassiveOrderSpec("p", "BTCUSDT", "BUY", D(1), D(99), T0, send_latency_ms=0,
                            repeg_offset_bps=D(0), repeg_cooldown_s=1, max_repegs=1, cancel_latency_ms=1000)

    def trade(seconds, price, qty=2, side="SELL"):
        at = T0 + timedelta(seconds=seconds)
        return TradeTick("BTCUSDT", at, at, D(price), D(qty), side)

    def run(trades, **kwargs):
        return simulate_passive_orders([spec], books, trades, fee, **kwargs)[0]

    old = run([trade(10, 99), trade(12, 98)])
    assert old.status == "FILLED" and old.fills[0].price == D(99) and old.repeg_count == 1
    new = run([trade(10, 101), trade(12, 98)])
    assert new.status == "FILLED" and new.fills[0].price == D(98) and new.total_fee_quote == D("0.098")
    gap = T0 + timedelta(seconds=11)
    result = run([trade(10, 101), trade(12, 98)], feed_gap_windows=((gap, gap),))
    assert result.status == "UNCERTAIN_CANCEL" and result.filled_qty == 0
    partial_gap = T0 + timedelta(seconds=10.5)
    result = run([trade(10, 101), trade(10.5, 98)], feed_gap_windows=((partial_gap, partial_gap),))
    assert result.status == "UNCERTAIN_CANCEL"
    assert simulate_passive_orders([spec], [], [], fee)[0].status == "UNFILLED"
    with pytest.raises(ValueError, match="duplicate_print_mode"):
        run([], duplicate_print_mode="unknown")
    sell = replace(spec, side="SELL", limit_price=D(102))
    result, = simulate_passive_orders([sell], [top(0, 99, 101), top(10, 100, 103)],
                                     [trade(10, 100, side="BUY"), trade(12, 103, side="BUY")], fee)
    assert result.status == "FILLED" and result.avg_fill_price == D(103)


def test_instrument_reality_rejects_unknown_or_inconsistent_contracts():
    policy = PublicSpotPolicy("1", "received")
    for args in (("", "quote"), ("1", "unknown")):
        with pytest.raises(ValueError):
            PublicSpotPolicy(*args)
    valid = InstrumentRealityBundle("wallex:BTCUSDT", "1", "ACTIVE", "epoch", BTC, USDT, T0,
                                    T0 + timedelta(days=1), T0, "source", public_spot_policy=policy)
    for change in ({"source_ref": " "}, {"market_status": "MAYBE"}, {"quote": BTC},
                   {"known_from": T0.replace(tzinfo=None)}, {"effective_to": T0}, {"public_spot_policy": "bad"},
                   {"execution_rules": "bad", "public_spot_policy": None}):
        with pytest.raises(ValueError):
            replace(valid, **change)


def test_exact_quanta_and_contingent_buy_reject_ambiguous_amounts():
    for args in (("", 6), ("BTC", -1)):
        with pytest.raises(ValueError):
            AssetScaleSpec(*args)
    for amount in (1.0, D("NaN"), D("0.0000001")):
        with pytest.raises(ValueError):
            BTC.quanta(amount)
    with pytest.raises(ValueError):
        BTC.amount(True)
    for text in ("01", "-0", "0.0000001"):
        with pytest.raises(ValueError):
            BTC.decode(text)
    assert BTC.convert(100, AssetScaleSpec("BTC", 8)) == 10000
    with pytest.raises(ValueError):
        BTC.convert(100, USDT)
    with pytest.raises(ValueError):
        allocate_quanta(1, {(1, "lot"): 0})
    with pytest.raises(ValueError):
        allocate_quanta(1, {(1, "lot"): -1})
    assert allocate_quanta(0, {(1, "lot"): 0}) == {(1, "lot"): 0}
    plan = ContingentBuyPlan("buy", "frame", "wallex:BTCUSDT", BTC, USDT, 10, D(100), 0, 100, 20, ("sale",))
    assert ContingentBuyPlan.from_body(plan.body()) == plan
    for change in ({"sale_order_ids": ()}, {"order_id": "bad id"}, {"sale_order_ids": ("buy",)},
                   {"quote": BTC}, {"original_cash_quanta": -1}, {"max_book_age_ms": 60001}, {"price_limit": D(0)}):
        with pytest.raises(ValueError):
            replace(plan, **change)


def test_ledger_transactions_require_typed_balanced_economic_evidence():
    c = double_entry_ledger.AccountClass
    scope = double_entry_ledger.LedgerScope(double_entry_ledger.FinancialEnvironment.PAPER, "wallex", "account")
    for args in (("paper", "wallex", "account"), (scope.environment, "", "account")):
        with pytest.raises(ValueError):
            double_entry_ledger.LedgerScope(*args)
    for args in (("BTC", c.ASSET_AVAILABLE), (BTC, c.RESERVATION_HOLD), (BTC, c.ASSET_AVAILABLE, "other")):
        with pytest.raises(ValueError):
            double_entry_ledger.LedgerAccount(*args)
    account = double_entry_ledger.LedgerAccount(BTC, c.ASSET_AVAILABLE)
    with pytest.raises(ValueError):
        double_entry_ledger.JournalPosting(account, 0)
    tx = double_entry_ledger.AccountingTransaction(scope, "id", "OPEN", templates.opening_balance_postings(BTC, 5))
    for change in ({"scope": "bad"}, {"postings": []}, {"lot_events": []}, {"order_event": "bad"},
                   {"lease_event": "bad"}, {"strategy_stop": "bad"}, {"event_kind": "STRATEGY_STOP"},
                   {"barrier_trigger": "bad"}, {"event_kind": "PROTECTIVE_BARRIER_TRIGGER"},
                   {"capital_lease_id": "lease"}, {"parent_settlements": []}, {"origin_frame_id": ""},
                   {"contingent_buy": "bad"}, {"event_kind": "CONTINGENT_BUY_PLAN"}):
        with pytest.raises(ValueError):
            replace(tx, **change)
    assert double_entry_ledger.DoubleEntryLedger.apply(tx, {})[account] == 5
    for postings in ((), (double_entry_ledger.JournalPosting(account, 1),),
                     double_entry_ledger.transfer(BTC, 1, c.ASSET_AVAILABLE, c.EQUITY_OPENING),
                     (double_entry_ledger.JournalPosting(account, 1), double_entry_ledger.JournalPosting(double_entry_ledger.LedgerAccount(AssetScaleSpec("BTC", 8), c.EQUITY_OPENING), -1))):
        with pytest.raises(double_entry_ledger.AccountingInvariantError):
            double_entry_ledger.DoubleEntryLedger.apply(replace(tx, postings=postings), {})
    with pytest.raises(ValueError):
        double_entry_ledger.transfer(BTC, 0, c.ASSET_AVAILABLE, c.EQUITY_OPENING)
