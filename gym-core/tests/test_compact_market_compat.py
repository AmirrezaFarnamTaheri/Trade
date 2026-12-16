"""Compact v8 market.db compatibility tests (packing, schema validation, DataPortal, cold dedup)."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import timedelta
from decimal import Decimal

import pytest

from gym.adapters.compact_market import compact_market_db_for_test, pack, pack_candle
from gym.adapters.store import MarketDB
from gym.domain.model import EVENT_CLOCK_PROVEN, TradeTick, iso
from gym.services.data_portal import DataPortal
from tests.support import START, quote


def test_pack_and_pack_candle_roundtrip():
    ts = "2026-12-16T03:45:01.000123Z"
    assert isinstance(pack("ts_avail", ts), int)
    assert isinstance(pack("price", "43805.39"), int)
    assert pack("price", "0.000000001") == "0.000000001"  # >8dp falls back cleanly to TEXT
    row = ("wallex:BTCUSDT", "1d", ts, "43000", "44000.5", "42500.25", "43805.39", "12.345", ts)
    packed = pack_candle(row)
    assert all(isinstance(v, int) for v in packed[3:8])


def test_compact_v8_readonly_writable_and_dataportal_roundtrip(tmp_path):
    path = tmp_path / "market.db"
    db = MarketDB(path)
    t1 = START + timedelta(minutes=1)
    tick1 = TradeTick(
        "BTCUSDT", START, t1, Decimal("43500.125"), Decimal("0.25"), "BUY",
        trade_id="t-1", ts_pub=START, ts_recv=t1, provider_seq=1, connection_epoch=1,
        clock_status=EVENT_CLOCK_PROVEN, clock_skew_bound_ms=10,
    )
    book1 = quote(t1, "43490.5", "43510.25")
    candle1 = {
        "t": START, "o": Decimal("43000"), "h": Decimal("44000"),
        "l": Decimal("42900"), "c": Decimal("43500.125"), "v": Decimal("10.5"),
    }
    with closing(db.c):
        assert db.add_trade(tick1, "seg#1")
        db.add_book_top(book1, "seg#1")
        db.upsert_candles("BTCUSDT", "1d", [candle1], t1)
        compact_market_db_for_test(db.c)

    # Read-only open on compacted v8 layout
    ro = MarketDB(path, readonly=True)
    with closing(ro.c):
        assert ro.schema_version == 8
        assert ro.compact_market is True
        assert ro.compact_candles is True
        portal = DataPortal(ro)
        assert portal.trades_by_event("BTCUSDT", START, t1) == [tick1]
        assert len(portal.tops("BTCUSDT", t1, t1 + timedelta(seconds=1))) == 1
        assert ro.c.execute("SELECT c FROM venue_candles WHERE instrument_id='wallex:BTCUSDT'").fetchone() == ("43500.125",)

    # Writable open writes directly into packed_* tables & enforces dedup/immutability
    rw = MarketDB(path)
    t2 = t1 + timedelta(minutes=1)
    tick2 = TradeTick(
        "BTCUSDT", t1, t2, Decimal("43550"), Decimal("0.5"), "SELL",
        trade_id="t-2", ts_pub=t1, ts_recv=t2, provider_seq=2, connection_epoch=1,
        clock_status=EVENT_CLOCK_PROVEN, clock_skew_bound_ms=10,
    )
    with closing(rw.c):
        assert rw.add_trade(tick2, "seg#2")
        assert not rw.add_trade(tick1, "seg#2")
        rw.add_book_top(quote(t2, "43540", "43560"), "seg#2")
        rw.upsert_candles("BTCUSDT", "1d", [candle1], t2)
        with pytest.raises(ValueError, match="conflicting candle"):
            rw.upsert_candles("BTCUSDT", "1d", [{**candle1, "c": Decimal("99999")}], t1)
        with pytest.raises(sqlite3.IntegrityError, match="immutable candle vintage"):
            rw.c.execute("UPDATE packed_candle_vintages SET c=1")


def test_compact_v8_rejects_unknown_table_and_handles_cold_trade_dedup(tmp_path):
    path = tmp_path / "market.db"
    db = MarketDB(path)
    with closing(db.c):
        compact_market_db_for_test(db.c)
        db.c.execute(
            "CREATE TABLE market_history_trade_keys("
            "instrument_id TEXT NOT NULL, trade_id TEXT NOT NULL, ts_event TEXT, "
            "price TEXT NOT NULL, qty TEXT NOT NULL, aggressor TEXT, PRIMARY KEY(instrument_id, trade_id)) STRICT, WITHOUT ROWID"
        )
        db.c.execute(
            "CREATE TRIGGER dedup_cold_trade BEFORE INSERT ON packed_trades "
            "WHEN NEW.trade_id IS NOT NULL AND EXISTS ("
            "SELECT 1 FROM market_history_trade_keys WHERE instrument_id=NEW.instrument_id AND trade_id=NEW.trade_id"
            ") BEGIN SELECT RAISE(IGNORE); END"
        )
        db.c.execute(
            "INSERT INTO market_history_trade_keys VALUES(?,?,?,?,?,?)",
            ("wallex:BTCUSDT", "cold-1", iso(START), "43000", "0.1", "BUY"),
        )
        db.c.commit()

    rw = MarketDB(path)
    cold_tick = TradeTick("BTCUSDT", START, START, Decimal("43000"), Decimal("0.1"), "BUY", trade_id="cold-1")
    bad_tick = TradeTick("BTCUSDT", START, START, Decimal("99999"), Decimal("0.1"), "BUY", trade_id="cold-1")
    with closing(rw.c):
        assert not rw.add_trade(cold_tick, "seg#1")
        with pytest.raises(ValueError, match="conflicting economics"):
            rw.add_trade(bad_tick, "seg#1")
        rw.c.execute("CREATE TABLE evil_table(x INTEGER)")

    with pytest.raises(ValueError, match="unsupported market schema"):
        MarketDB(path, readonly=True)
