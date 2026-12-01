"""Slow public REST refresh cannot suspend freshness checks and raw-book heartbeats."""
import asyncio
import itertools
import json
from datetime import timedelta
from types import SimpleNamespace

import pytest

from gym.adapters.store import MarketDB, SegmentWriter
from gym.domain.model import iso
from gym.services import collector
from gym.services.collector import Collector
from tests.support import START, market_db, quote_history


def test_reseed_preserves_equal_time_prints_and_uses_response_availability(tmp_path, monkeypatch):
    db = market_db(tmp_path, quote_history(n=3))
    seg = SegmentWriter(tmp_path / "raw", db)
    symbol = "BTCUSDT"
    col = Collector(db, seg, [symbol])
    depth_at = START + timedelta(seconds=2)
    receipt = START + timedelta(seconds=7)
    prints = [{"timestamp": iso(START), "price": price, "quantity": "1", "isBuyOrder": False}
              for price in ("10", "10.00", "11")]
    col.on_trade(symbol, prints[0], START, "ws:1")

    clock = iter([START, depth_at, depth_at, receipt, receipt] + [receipt] * 5)
    monkeypatch.setattr(collector, "now_utc", lambda: next(clock))

    async def rest(_session, path, **_params):
        if path == "/v1/depth":
            return json.dumps({"result": {"bid": [], "ask": []}})
        return json.dumps({"result": {"latestTrades": list(reversed(prints))}})

    monkeypatch.setattr(col, "rest_text", rest)
    try:
        asyncio.run(col.seed(object()))
        assert col.books[symbol]["bid"].ts == depth_at
        asyncio.run(col.seed(object()))
        rows = db.c.execute("SELECT price, ts_avail FROM trades ORDER BY rowid").fetchall()
        assert rows == [("10", iso(START)), ("10.00", iso(receipt)), ("11", iso(receipt))]
    finally:
        seg.close()
        db.c.close()


def test_reseed_recovers_a_distinct_print_below_the_high_water_mark(tmp_path):
    db = market_db(tmp_path, [])
    seg = SegmentWriter(tmp_path / "raw", db)
    symbol = "BTCUSDT"
    col = Collector(db, seg, [symbol])
    receipt = START + timedelta(minutes=11)
    prints = [{"timestamp": iso(START + timedelta(minutes=minute)), "price": str(minute),
               "quantity": "1", "isBuyOrder": False} for minute in (5, 7, 10)]
    try:
        col.on_trade(symbol, prints[0], START + timedelta(minutes=5), "ws:1")
        col.on_trade(symbol, prints[2], START + timedelta(minutes=10), "ws:2")
        for _ in range(2):
            col._seed_trades(symbol, list(reversed(prints)), receipt, "rest:1", col.last_trade_ts[symbol])
        rows = db.c.execute("SELECT price, ts_avail FROM trades ORDER BY ts_event").fetchall()
        assert rows == [("5", prints[0]["timestamp"]), ("7", iso(receipt)), ("10", prints[2]["timestamp"])]
        assert col.last_trade_ts[symbol] == START + timedelta(minutes=10)
        db.c.close()
        db = MarketDB(tmp_path / "market.db")
        restarted = Collector(db, SegmentWriter(tmp_path / "raw", db), [symbol])
        restarted._seed_trades(symbol, list(reversed(prints)), receipt + timedelta(minutes=1), "rest:2",
                               restarted.last_trade_ts[symbol])
        assert db.c.execute("SELECT price, ts_avail FROM trades ORDER BY ts_event").fetchall() == rows
    finally:
        seg.close()
        db.c.close()


def test_maintenance_ticks_continue_during_a_blocked_reseed(tmp_path, monkeypatch):
    db = market_db(tmp_path, quote_history(n=3))
    seg = SegmentWriter(tmp_path / "raw", db)
    col = Collector(db, seg, ["BTCUSDT"])
    original_sleep = asyncio.sleep
    publish = col.publish_tick
    clock = itertools.count(0, 61)
    monkeypatch.setattr(collector, "time", SimpleNamespace(monotonic=lambda: next(clock)))

    async def check():
        blocked, reached = asyncio.Event(), asyncio.Event()
        ticks = []

        async def sleep(_):
            await original_sleep(0)

        async def seed(*args, **kwargs):
            blocked.set()
            await asyncio.Event().wait()

        async def tick():
            await publish()
            watermark = col.db.c.execute("SELECT through FROM collector_publication").fetchone()
            if watermark is not None and (not ticks or ticks[-1] < watermark):
                ticks.append(watermark)
            if blocked.is_set() and len(ticks) >= 3:
                reached.set()

        monkeypatch.setattr(collector.asyncio, "sleep", sleep)
        monkeypatch.setattr(col, "seed", seed)
        monkeypatch.setattr(col, "publish_tick", tick)
        # Missing tops need reseeding too, including while WS is disconnected.
        tasks = [asyncio.create_task(col._housekeeping()), asyncio.create_task(col._refresh_rest(object()))]
        try:
            await asyncio.wait_for(reached.wait(), 1)
            assert blocked.is_set() and len(ticks) >= 3
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    try:
        asyncio.run(check())
    finally:
        seg.close()
        db.c.close()


def test_collector_failure_cancels_maintenance_before_returning(tmp_path, monkeypatch):
    db = market_db(tmp_path, quote_history(n=3))
    seg = SegmentWriter(tmp_path / "raw", db)
    col = Collector(db, seg, ["BTCUSDT"], demo=True)

    async def check():
        started, stopped = asyncio.Event(), asyncio.Event()
        async def housekeeping():
            await started.wait()
            raise RuntimeError("maintenance failed")
        async def feed():
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                stopped.set()
        monkeypatch.setattr(col, "_housekeeping", housekeeping)
        monkeypatch.setattr(col, "_demo", feed)
        with pytest.raises(ExceptionGroup):
            await col.run()
        assert stopped.is_set()
    try:
        asyncio.run(check())
    finally:
        seg.close()
        db.c.close()
