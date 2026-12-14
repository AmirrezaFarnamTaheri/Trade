"""Independent instrument, parent-clock and fee witnesses for PAPER execution."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

import pytest

from gym.domain.execution_schedule import compare_execution_timing_arms
from gym.domain.model import BookTop, TradeTick
from gym.domain.passive_execution import PassiveOrderSpec, simulate_passive_orders
from gym.domain.venue_contracts import wallex_l1_fee_schedule

AT = datetime(2026, 12, 14, tzinfo=UTC)
FEES = wallex_l1_fee_schedule("USDT", observed_at=AT)


def book(symbol="BTCUSDT", seconds=0, bid="99", ask="101", size="10"):
    return BookTop(symbol, AT + timedelta(seconds=seconds), D(bid), D(ask), D(size), D(size), frozenset())


def tick(symbol="BTCUSDT", seconds=1, price="100", qty="1", *, event_seconds=None):
    at = AT + timedelta(seconds=seconds)
    event = AT + timedelta(seconds=event_seconds) if event_seconds is not None else at
    return TradeTick(symbol, event, at, D(price), D(qty), "SELL")


def order(symbol="BTCUSDT", order_id="one", qty="1", **kwargs):
    return PassiveOrderSpec(order_id, symbol, "BUY", D(qty), D("100"), AT, **kwargs)


def simulate(orders, books, trades, *, fees=FEES, mode="deduplicated"):
    return simulate_passive_orders(orders, books, trades, fees, duplicate_print_mode=mode)


def test_foreign_book_cannot_supply_a_missing_arrival_state():
    result, = simulate([order()], [book("ETHUSDT")], [tick()])
    assert result.status == "UNFILLED"
    assert result.filled_qty == 0


def test_foreign_latest_book_does_not_change_post_only_classification():
    own = [book()]
    foreign = book("ETHUSDT", 0.1, bid="89", ask="90")
    expected = simulate([order()], own, [tick()])
    assert expected[0].status == "FILLED"
    assert simulate([order()], [*own, foreign], [tick()]) == expected


def test_foreign_print_never_fills_an_order():
    result, = simulate([order()], [book()], [tick("ETHUSDT")])
    assert result.status == "UNFILLED"
    assert not result.fills


def test_identical_prints_in_distinct_markets_are_not_duplicates():
    orders = [order("BTCUSDT", "btc"), order("ETHUSDT", "eth")]
    books = [book("BTCUSDT"), book("ETHUSDT")]
    trades = [tick("BTCUSDT"), tick("ETHUSDT")]
    results = simulate(orders, books, trades)
    assert [(r.order_id, r.filled_qty, r.ambiguous_filled_qty) for r in results] == [
        ("btc", D(1), D(0)), ("eth", D(1), D(0)),
    ]


def test_foreign_markout_cannot_qualify_an_ambiguous_print():
    trades = [tick(), tick(seconds=2, event_seconds=1)]
    foreign = book("ETHUSDT", 302, bid="89", ask="90")
    result, = simulate([order(qty="2")], [book(), foreign], trades, mode="adversarial_lower_bound")
    assert result.status == "PARTIAL"
    assert result.filled_qty == D(1) and result.ambiguous_filled_qty == 0


def test_interleaved_orders_keep_input_order_and_shared_same_market_capacity():
    orders = [order("BTCUSDT", "btc-first"), order("ETHUSDT", "eth"), order("BTCUSDT", "btc-second")]
    books = [book("BTCUSDT"), book("ETHUSDT")]
    trades = [tick("ETHUSDT"), tick("BTCUSDT", qty="1.5")]
    results = simulate(orders, books, trades)
    assert [(r.order_id, r.filled_qty) for r in results] == [
        ("btc-first", D(1)), ("eth", D(1)), ("btc-second", D("0.5")),
    ]


def test_single_market_print_capacity_is_still_shared():
    results = simulate([order(order_id="one"), order(order_id="two")], [book()], [tick(qty="1.5")])
    assert [r.filled_qty for r in results] == [D(1), D("0.5")]


def test_same_market_duplicate_is_still_excluded():
    result, = simulate([order(qty="2")], [book()], [tick(), tick(seconds=2, event_seconds=1)])
    assert result.filled_qty == D(1) and result.ambiguous_filled_qty == 0


def compare(books, trades, *, fees=FEES, wait=1.0, **kwargs):
    return compare_execution_timing_arms("BTCUSDT", "BUY", D(1), AT, wait, books, trades, fees,
                                         enforce_displayed_size=True, **kwargs)


def test_timing_overlay_requires_a_quote_for_its_own_market():
    with pytest.raises(ValueError, match="no qualified quote"):
        compare([book("ETHUSDT")], [])


def test_timing_overlay_is_invariant_to_foreign_books_and_prints():
    books = [book(), book(seconds=0.5, bid="99.9", ask="100.1")]
    foreign = [book("ETHUSDT", bid="19", ask="20"), book("ETHUSDT", 0.75, bid="9", ask="10")]
    own = compare(books, [])
    mixed = compare(books + foreign, [tick("ETHUSDT", 0.75, price="19")])
    assert mixed == own


@pytest.mark.parametrize("seconds, expected_forced", [(1.0, D(0)), (1.125, D(1))])
def test_fixed_passive_respects_parent_deadline_including_send_latency(seconds, expected_forced):
    books = [book(bid="100", ask="101", size="1")]
    # The first unit trades through displayed queue ahead; the second could fill the order.
    comparison = compare(books, [tick(seconds=seconds, qty="2")])
    arm = comparison.fixed_passive
    assert arm.filled_qty == D(1)
    assert arm.forced_completion_qty == expected_forced
    assert arm.delay_exposure_s <= 1.0


@pytest.mark.parametrize("seconds, expected_forced", [(1.0, D(0)), (1.125, D(1))])
def test_opportunistic_passive_respects_original_parent_deadline(seconds, expected_forced):
    books = [book(bid="100", ask="100.2", size="1"), book(seconds=0.5, bid="100", ask="100.1", size="1")]
    comparison = compare(books, [tick(seconds=seconds, qty="2")])
    arm = comparison.opportunistic_recovery
    assert arm.filled_qty == D(1)
    assert arm.forced_completion_qty == expected_forced
    assert arm.delay_exposure_s <= 1.0


def expiring_discount():
    return replace(FEES, permanent_discount=D("0.5"), discount_expires_at=AT + timedelta(seconds=1))


def test_maker_fees_follow_the_discount_at_each_fill_not_order_arrival():
    result, = simulate([order(qty="2")], [book()], [tick(seconds=0.5), tick(seconds=1)], fees=expiring_discount())
    assert [f.fee_rate for f in result.fills] == [D("0.0005"), D("0.001")]
    assert result.total_fee_base == D("0.0015")


def test_forced_completion_does_not_reuse_an_expired_taker_discount():
    report = compare([book()], [], fees=expiring_discount())
    assert report.immediate.fee_quote_equiv == D("101") * D("0.00065")
    assert report.fixed_passive.fee_quote_equiv == D("101") * D("0.0013")
    assert report.opportunistic_recovery.fee_quote_equiv == D("101") * D("0.0013")


def test_adverse_drift_exit_uses_the_discount_at_the_trigger_clock():
    report = compare([book(), book(seconds=1.5, bid="110", ask="111")], [], fees=expiring_discount(), wait=2)
    assert report.opportunistic_recovery.delay_exposure_s == 1.5
    assert report.opportunistic_recovery.fee_quote_equiv == D("111") * D("0.0013")
