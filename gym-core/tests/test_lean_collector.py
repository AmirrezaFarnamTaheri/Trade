"""Tests for low-footprint dual-venue collector."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import UTC, datetime

from gym.data.lean_collector import collect_snapshot


def test_lean_collector_writes_wallex_and_nobitex_l5(tmp_path):
    def fake_fetch(url: str) -> dict:
        if "wallex" in url:
            return {"result": {"bid": [{"price": "100", "quantity": "2"}], "ask": [{"price": "101", "quantity": "3"}]}}
        return {"bids": [["100.2", "1.5"]], "asks": [["100.8", "2.5"]]}

    db_path = tmp_path / "lean_market.sqlite3"
    dry = collect_snapshot(db_path, ("BTCUSDT",), dry_run=True, fetcher=fake_fetch, now=datetime(2026, 12, 16, 12, 0, tzinfo=UTC))
    assert dry["books_fetched"] == 2 and not db_path.exists()

    res = collect_snapshot(db_path, ("BTCUSDT",), dry_run=False, fetcher=fake_fetch, now=datetime(2026, 12, 16, 12, 0, tzinfo=UTC))
    assert res["books_written"] == 2
    with closing(sqlite3.connect(db_path)) as conn:
        rows = conn.execute("SELECT venue, symbol, bid, ask FROM lean_l5_books ORDER BY venue").fetchall()
        assert rows == [("nobitex", "BTCUSDT", 100.2, 100.8), ("wallex", "BTCUSDT", 100.0, 101.0)]
