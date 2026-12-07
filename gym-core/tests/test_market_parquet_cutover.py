"""Cold history keeps ordinary reads and write deduplication exact across cutover."""

import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest

from gym.adapters.candle_reader import open_readonly_market_db
from gym.adapters.compact_candles import compact_candle_tables
from gym.adapters.compact_market import compact_market_tables
from gym.adapters.store import MarketDB
from gym.domain.model import TradeTick, iso
from gym.services.data_portal import DataPortal
from scripts.cutover_market_parquet import cutover, reclaim_free_pages, restore
from scripts.ordered_market_cutover import (
    _activate,
    _retire_table,
    apply_stage,
    prepare_stage,
)
from scripts.verify_market_parquet import export_exact, verify
from tests.support import START, market_db, quote, quote_history


def test_market_parquet_cutover_keeps_replay_revision_and_trade_identity(tmp_path):
    pytest.importorskip("pyarrow")
    pytest.importorskip("apsw")
    next_day = START + timedelta(days=1)
    hot_day = START + timedelta(days=2)
    trade = TradeTick("BTCUSDT", START, START, Decimal("10.000000001"), Decimal("2"), "BUY", trade_id="before-cut")
    fetch = START + timedelta(minutes=2)
    candle = {"t": START, **dict.fromkeys("ohlc", Decimal("10.000000001")), "v": Decimal(2)}
    original = market_db(tmp_path, [*quote_history(n=100, step=60), quote(next_day, "100", "101"), quote(hot_day, "100", "101")])
    path = tmp_path / "market.db"
    with closing(original.c):
        original.add_trade(trade, "raw/old#1")
        original.add_trade(replace(trade, ts_event=next_day, ts_avail=next_day, trade_id="after-cut"), "raw/new#1")
        original.add_trade(replace(trade, ts_event=hot_day, ts_avail=hot_day, trade_id="still-hot"), "raw/hot#1")
        original.upsert_candles("BTCUSDT", "1min", [candle], fetch)
        original.upsert_candles("BTCUSDT", "1min", [{**candle, "t": next_day}], next_day + timedelta(minutes=2))
        compact_market_tables(original.c)
        compact_candle_tables(original.c)
    export = tmp_path / "verified"
    receipt = verify(path, START.date(), "BTCUSDT", export)
    installed = cutover(path, export)
    assert installed["outputs_digest"] == receipt["paper"]["outputs_digest"]
    assert installed["rows"] == {"book_top": 100, "trades": 1, "candle_vintages": 1}

    with closing(open_readonly_market_db(path)) as reader:
        assert reader.execute("SELECT COUNT(*) FROM main.book_top").fetchone() == (2,)
        assert reader.execute("SELECT COUNT(*) FROM book_top").fetchone() == (102,)
        assert reader.execute("SELECT rowid,seg_ref,price FROM trades ORDER BY rowid").fetchall() == [
            (1, "raw/old#1", "10.000000001"), (2, "raw/new#1", "10.000000001"),
            (3, "raw/hot#1", "10.000000001"),
        ]
    writer = MarketDB(path)
    with closing(writer.c):
        assert not writer.add_trade(trade, "raw/retry#1")
        with pytest.raises(ValueError, match="conflicting economics"):
            writer.add_trade(replace(trade, qty=Decimal(3)), "raw/retry#1")
        writer.upsert_candles("BTCUSDT", "1min", [candle], fetch)
        with pytest.raises(ValueError, match="conflicting candle"):
            writer.upsert_candles("BTCUSDT", "1min", [{**candle, "c": Decimal(11)}], fetch)
        assert writer.c.execute("SELECT COUNT(*) FROM candle_vintages").fetchone() == (1,)
        writer.upsert_candles("BTCUSDT", "1min", [{**candle, "c": Decimal(11)}], fetch + timedelta(minutes=1))
    reader = MarketDB(path, readonly=True)
    with closing(reader.c):
        portal = DataPortal(reader)
        assert portal.venue_candles("BTCUSDT", "1min", START, next_day, as_of=fetch)[0]["c"] == candle["c"]
        assert reader.c.execute("SELECT count(*) FROM candle_vintages WHERE fetched_at>=?", (iso(fetch),)).fetchone() == (3,)

    follow_on = tmp_path / "follow-on" / "market"
    export_exact(path, next_day.date(), hot_day.date(), "wallex:BTCUSDT", follow_on)
    staged = tmp_path / "ordered.db"
    prepared = prepare_stage(path, follow_on.parent, staged)
    with closing(sqlite3.connect(staged)) as db:
        second_key, = db.execute("SELECT partition_id FROM market_history_partitions WHERE table_name='trades'").fetchone()
    with closing(open_readonly_market_db(path)) as already_open:
        with closing(sqlite3.connect(path, isolation_level=None, uri=True)) as partial:
            partial.execute("ATTACH DATABASE ? AS stage", (staged.as_uri() + "?mode=ro",))
            assert _activate(partial, prepared["batch_id"])
            assert already_open.execute("SELECT COUNT(*) FROM book_top").fetchone() == (102,)
            assert already_open.execute("SELECT COUNT(*) FROM trades").fetchone() == (3,)
            assert _retire_table(partial, path, prepared["batch_id"], "book_top", step=1, lock_seconds=4) == 1
            assert already_open.execute("SELECT COUNT(*) FROM main.book_top").fetchone() == (1,)
            assert already_open.execute("SELECT COUNT(*) FROM book_top").fetchone() == (102,)
            assert already_open.execute("SELECT COUNT(*) FROM main.trades").fetchone() == (2,)
        second = apply_stage(path, staged, step=1)
        assert second["rows"] == {"book_top": 1, "trades": 1, "candle_vintages": 1}
        assert already_open.execute("SELECT COUNT(*) FROM main.book_top").fetchone() == (1,)
        assert already_open.execute("SELECT COUNT(*) FROM book_top").fetchone() == (102,)
    restore(path, second_key)
    restore(path, installed["partition"])
    with closing(open_readonly_market_db(path)) as restored:
        assert restored.execute("SELECT COUNT(*) FROM main.book_top").fetchone() == (102,)
        assert restored.execute("SELECT COUNT(*) FROM trades").fetchone() == (3,)
        assert restored.execute("SELECT COUNT(*) FROM candle_vintages").fetchone() == (3,)


def test_incremental_reclaim_returns_file_space(tmp_path):
    path = tmp_path / "market.db"
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("PRAGMA auto_vacuum=INCREMENTAL")
        connection.execute("CREATE TABLE sample(payload BLOB)")
        connection.executemany("INSERT INTO sample VALUES(zeroblob(8192))", [()] * 25)
        connection.execute("DELETE FROM sample")
    before = path.stat().st_size
    result = reclaim_free_pages(path, step=8)
    assert result["released_bytes"] == before - path.stat().st_size > 0
    assert result["released_pages"] > 2 * result["transactions"]
