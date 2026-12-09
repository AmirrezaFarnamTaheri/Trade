"""Shared operator JSON and market book clock regression cases."""

from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from gym.domain.model import BookSide, book_top, strict_loads

ZONE = ZoneInfo("Europe/Amsterdam")
FIRST = datetime(2026, 10, 25, 2, 30, tzinfo=ZONE, fold=0)
SECOND = datetime(2026, 10, 25, 2, 30, tzinfo=ZONE, fold=1)


def side(price, at):
    return BookSide([(Decimal(price), Decimal(1))], at, ts_event=at, ts_pub=at, ts_recv=at)


@pytest.mark.parametrize("value", ["1e309", "-1e309", "[1e309]", '{"nested":{"weight":-1e309}}'])
def test_strict_json_rejects_nonfinite_float_overflow(value):
    with pytest.raises(ValueError, match="finite"):
        strict_loads(value)


def test_strict_json_preserves_finite_float_and_exact_integer():
    assert strict_loads('{"weight":1e308,"qty":9007199254740993}') == {"weight": 1e308, "qty": 9007199254740993}


def test_quote_from_first_fold_is_stale_in_second_fold():
    assert "STALE" in book_top("BTCUSDT", side(100, FIRST), side(101, FIRST), SECOND).flags


def test_future_quote_in_second_fold_is_not_fresh_at_first_fold():
    assert "STALE" in book_top("BTCUSDT", side(100, SECOND), side(101, SECOND), FIRST).flags


def test_book_clock_merges_latest_actual_instant():
    result = book_top("BTCUSDT", side(100, FIRST), side(101, SECOND), SECOND)
    for value in (result.ts_event, result.ts_pub, result.ts_recv):
        assert value.astimezone(UTC) == SECOND.astimezone(UTC)


def test_fresh_quote_is_not_marked_stale():
    assert "STALE" not in book_top("BTCUSDT", side(100, SECOND), side(101, SECOND), SECOND).flags
