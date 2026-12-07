import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from gym.adapters.store import MarketDB
from gym.domain.model import BookTop, TradeTick
from scripts.stage_compact_market import build, reconcile


def test_staging_reconciles_market_rows_and_preserves_writer(tmp_path):
    source = tmp_path / "market.db"
    candidate = tmp_path / "market-compact.db"
    at = datetime(2026, 12, 5, tzinfo=UTC)
    trade = TradeTick("BTCUSDT", at, at, Decimal("10.5"), Decimal("0.001"), "BUY", trade_id="1")
    book = BookTop("BTCUSDT", at, Decimal(10), Decimal(11), Decimal(1), Decimal(1), frozenset())
    live = MarketDB(source)
    with closing(live.c):
        assert live.add_trade(trade, "raw#1")
        live.add_book_top(book, "raw#2")
    with closing(sqlite3.connect(candidate, uri=True)) as output:
        output.execute("ATTACH DATABASE ? AS source", (source.as_uri() + "?mode=ro",))
        build(output)
    live = MarketDB(source)
    with closing(live.c):
        live.c.execute("DELETE FROM book_top")
        live.c.execute("UPDATE trades SET seg_ref='raw#updated' WHERE trade_id='1'")
        live.add_book_top(book, "raw#replacement")
    with closing(sqlite3.connect(candidate, uri=True)) as output:
        output.execute("ATTACH DATABASE ? AS source", (source.as_uri() + "?mode=ro",))
        reconcile(output)
        assert output.execute("PRAGMA quick_check").fetchall() == [("ok",)]
        assert output.execute("SELECT price,qty FROM trades").fetchall() == [("10.5", "0.001")]
        assert output.execute("SELECT seg_ref FROM trades").fetchall() == [("raw#updated",)]
        assert output.execute("SELECT depth_ref FROM book_top").fetchall() == [("raw#replacement",)]
    writer = MarketDB(candidate, publication_writer=True)
    with closing(writer.c):
        assert not writer.add_trade(trade, "raw#3")
        next_trade = TradeTick(
            "BTCUSDT", at + timedelta(seconds=1), at + timedelta(seconds=1),
            Decimal(12), Decimal(2), "BUY", trade_id="2",
        )
        assert writer.add_trade(next_trade, "raw#4")
