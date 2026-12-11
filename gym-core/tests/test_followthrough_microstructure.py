"""Independent volume/population oracles for research microstructure summaries."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gym.domain.microstructure import MicrostructureConsolidator
from gym.domain.model import BookTop, TradeTick

T0 = datetime(2026, 12, 8, tzinfo=UTC)
D = Decimal


def tick(price: str, qty: str, side: str = "BUY") -> TradeTick:
    return TradeTick("BTCUSDT", T0, T0, D(price), D(qty), side)


def book(at: datetime = T0) -> BookTop:
    return BookTop("BTCUSDT", at, D("99"), D("101"), D("2"), D("2"), frozenset())


def test_unknown_aggressor_contributes_identical_volume_to_vwap_numerator_and_denominator():
    c = MicrostructureConsolidator("BTCUSDT", vpin_bucket_volume=D("1"), vpin_window_buckets=1)
    c.on_trade(tick("100", "1", "BUY"))
    c.on_trade(tick("200", "1", "UNKNOWN"))
    snapshot = c.on_book_top(book())
    assert snapshot is not None
    # Two equal-sized prints cost 300 for two units, independently of trade-side labels.
    assert snapshot.vwap == D("150")
    assert snapshot.buy_aggressor_vol == D("1")
    assert snapshot.sell_aggressor_vol == D("0")
    assert snapshot.vpin == 1.0  # Only the classified BUY enters the completed bucket.
    bar = c.flush_bar(T0 + timedelta(seconds=1))
    assert bar is not None
    assert (bar.vwap, bar.total_trade_vol, bar.trade_count) == (D("150"), D("2"), 2)
    assert (bar.buy_aggressor_vol, bar.sell_aggressor_vol) == (D("1"), D("0"))

    fresh = c.on_book_top(book(T0 + timedelta(seconds=2)))
    assert fresh is not None and fresh.vwap is None
    empty = c.flush_bar(T0 + timedelta(seconds=3))
    assert empty is not None
    assert (empty.vwap, empty.total_trade_vol, empty.trade_count) == (None, D("0"), 0)


def test_unknown_only_trades_have_a_price_average_without_a_classified_flow_statistic():
    c = MicrostructureConsolidator("BTCUSDT", vpin_bucket_volume=D("1"), vpin_window_buckets=1)
    c.on_trade(tick("50", "2", "UNKNOWN"))
    c.on_trade(tick("150", "2", "UNKNOWN"))
    snapshot = c.on_book_top(book())
    assert snapshot is not None
    assert snapshot.vwap == D("100")  # 100 + 300 consideration / four units.
    assert snapshot.buy_aggressor_vol == snapshot.sell_aggressor_vol == D("0")
    assert snapshot.vpin is None
    bar = c.flush_bar(T0 + timedelta(seconds=1))
    assert bar is not None
    assert (bar.vwap, bar.total_trade_vol, bar.trade_count) == (D("100"), D("4"), 2)
    assert bar.vpin is None


@pytest.mark.parametrize("invalid", ["NaN", "sNaN", "Infinity", "-Infinity", "0", "-1"])
@pytest.mark.parametrize("invalid_field", ["price", "qty"])
def test_ineligible_trade_does_not_change_any_vwap_population(invalid: str, invalid_field: str):
    c = MicrostructureConsolidator("BTCUSDT", vpin_bucket_volume=D("2"), vpin_window_buckets=1)
    c.on_trade(tick("80", "2", "SELL"))
    c.on_trade(tick(invalid if invalid_field == "price" else "100", invalid if invalid_field == "qty" else "3", "UNKNOWN"))
    snapshot = c.on_book_top(book())
    assert snapshot is not None and snapshot.vwap == D("80")
    assert snapshot.vpin == 1.0
    bar = c.flush_bar(T0 + timedelta(seconds=1))
    assert bar is not None
    assert (bar.vwap, bar.total_trade_vol, bar.trade_count) == (D("80"), D("2"), 1)
    assert (bar.buy_aggressor_vol, bar.sell_aggressor_vol) == (D("0"), D("2"))
