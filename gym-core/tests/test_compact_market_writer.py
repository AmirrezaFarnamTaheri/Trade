import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gym.adapters.compact_market import compact_market_tables
from gym.adapters.store import MarketDB, compact_quotes
from gym.domain.model import BookTop, TradeTick, iso


def test_compact_market_publication_keeps_clocks_and_deduplicates_trade(tmp_path):
    p = tmp_path / "market.db"
    at = datetime(2026, 12, 5, tzinfo=UTC)
    trade = TradeTick("BTCUSDT", at, at, Decimal("123.45"), Decimal("0.000000001"), "BUY", trade_id="x")
    book = BookTop("BTCUSDT", at, Decimal("123.45"), Decimal("123.46"), Decimal(2), Decimal(3), frozenset())
    with closing(MarketDB(p).c) as legacy:
        compact_market_tables(legacy)
        assert legacy.execute("PRAGMA quick_check").fetchall() == [("ok",)]
    db = MarketDB(p, publication_writer=True)
    with closing(db.c):
        assert db.add_trade(trade, "raw#1")
        assert not db.add_trade(replace(trade, ts_avail=at + timedelta(seconds=1)), "raw#2")
        with pytest.raises(ValueError, match="conflicting economics"):
            db.add_trade(replace(trade, price=Decimal(1)), "raw#3")
        db.add_book_top(book, "raw#4", "[[123.45,2]]")
    with closing(sqlite3.connect(p)) as reader:
        assert reader.execute("SELECT price,qty,ts_event,ts_avail,seg_ref FROM trades").fetchall() == [
            ("123.45", "1E-9", iso(at), iso(at), "raw#1"),
        ]
        assert reader.execute("SELECT bid,ask,depth FROM book_top").fetchall() == [
            ("123.45", "123.46", "[[123.45,2]]"),
        ]
        assert reader.execute("SELECT typeof(price),typeof(qty),typeof(ts_event) FROM packed_trades").fetchone() == (
            "integer", "text", "integer",
        )


def test_quote_compaction_counts_deletions_through_the_view(tmp_path):
    p = tmp_path / "market.db"
    at = datetime(2026, 12, 5, tzinfo=UTC)
    book = BookTop("BTCUSDT", at, Decimal(1), Decimal(2), Decimal(2), Decimal(3), frozenset())
    with closing(MarketDB(p).c) as legacy:
        compact_market_tables(legacy)
    db = MarketDB(p)
    with closing(db.c):
        db.add_book_top(book, "raw#1")
        db.add_book_top(replace(book, ts_avail=at + timedelta(microseconds=1)), "raw#2")
        assert compact_quotes(db, at + timedelta(seconds=1), "1s", at + timedelta(seconds=2)) == 1
        assert db.c.execute("SELECT depth_ref FROM book_top").fetchall() == [("raw#2",)]
