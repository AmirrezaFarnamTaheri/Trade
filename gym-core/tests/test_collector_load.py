"""Replayed full-universe load on the collector's real write path; the event loop must stay responsive.

Every one of 373 markets changes both book sides on every tick (the worst case: every market is written each tick)
and prints a trade, all through `on_depth`, `on_trade` and `tick` on the event loop, with the lag sampler running.
Measured on the development laptop (2026-11-10): tick p99 about 30-60 ms, loop-lag p99 well under the bound.
The decision rule from the finding: a writer thread is added only if this bound is breached on the target host.
"""
import asyncio
import hashlib
import json
import os
import threading
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gym.adapters.store import MarketDB, SegmentWriter, read_segment
from gym.api.server import make_app
from gym.domain.model import BookSide, iso, now_utc
from gym.services.capabilities import market_products
from gym.services.collector import Collector
from gym.services.loop_lag import WARN_P99_MS, LoopLag
from gym.services.rules import RuleService

MARKETS = 373
TICKS = 40
# A shared CI runner is not the target host: it stalls for reasons the collector does not cause (266.8 ms seen).
LAG_BOUND_MS = WARN_P99_MS * (4 if os.environ.get("CI") else 1)


def test_checkpoint_truncates_large_wal_after_research_reader_closes(tmp_path, monkeypatch):
    from gym.services import collector_streams

    path = tmp_path / "market.db"
    db = MarketDB(path)
    reader = MarketDB(path, readonly=True)
    col = Collector(db, SegmentWriter(tmp_path / "raw", db), ["BTCUSDT"])
    monkeypatch.setattr(collector_streams, "MARKET_WAL_RETAIN_BYTES", 1)
    try:
        reader.c.execute("BEGIN")
        reader.c.execute("SELECT COUNT(*) FROM quality_events").fetchone()
        db.add_quality(now_utc(), None, "TEST", "append during research")
        col._checkpoint_market_wal()
        status = col.status["market_wal_checkpoint"]
        assert status["checkpointed_frames"] < status["frames"]
        assert status["truncate_busy"] is True
        reader.c.rollback()
        col._checkpoint_market_wal()
        assert col.status["market_wal_checkpoint"]["truncate_busy"] is False
        assert path.with_name("market.db-wal").stat().st_size == 0
    finally:
        reader.c.close()
        col.seg.close()
        db.c.close()


def test_market_publication_continues_while_checkpoint_worker_waits(tmp_path, monkeypatch):
    db = MarketDB(tmp_path / "market.db")
    col = Collector(db, SegmentWriter(tmp_path / "raw", db), ["BTCUSDT"])
    original = db.c.execute("PRAGMA wal_autocheckpoint").fetchone()
    checkpoint = col._checkpoint_market_wal
    release = threading.Event()
    completed = threading.Event()

    async def scenario():
        loop = asyncio.get_running_loop()
        started = asyncio.Event()

        def delayed_checkpoint():
            loop.call_soon_threadsafe(started.set)
            assert release.wait(5)
            checkpoint()
            completed.set()

        monkeypatch.setattr(col, "_checkpoint_market_wal", delayed_checkpoint)
        async with col.publication_checkpoints(interval=0.01):
            try:
                assert db.c.execute("PRAGMA wal_autocheckpoint").fetchone() == (0,)
                start = now_utc()
                col.tick(start)
                await asyncio.wait_for(started.wait(), 5)
                later = start + timedelta(seconds=1)
                col.tick(later)
                assert not completed.is_set()
                assert db.c.execute("SELECT through FROM collector_publication").fetchone() == (iso(later),)
            finally:
                release.set()
        assert completed.is_set()
        assert db.c.execute("PRAGMA wal_autocheckpoint").fetchone() == original

    try:
        asyncio.run(scenario())
    finally:
        col.seg.close()
        db.c.close()


def test_worker_publication_keeps_the_api_responsive_and_drains_on_cancel(tmp_path, monkeypatch):
    from aiohttp.test_utils import TestClient, TestServer

    db = MarketDB(tmp_path / "market.db")
    col = Collector(db, SegmentWriter(tmp_path / "raw", db), ["BTCUSDT", "ETHUSDT"])
    observer = MarketDB(tmp_path / "market.db", readonly=True)
    insert = MarketDB.add_book_top
    release = threading.Event()

    async def scenario():
        loop = asyncio.get_running_loop()
        first_row = asyncio.Event()

        def paused_insert(writer, top, *args, **kwargs):
            insert(writer, top, *args, **kwargs)
            if top.symbol == "BTCUSDT" and not release.is_set():
                loop.call_soon_threadsafe(first_row.set)
                assert release.wait(5)

        monkeypatch.setattr(MarketDB, "add_book_top", paused_insert)
        start = now_utc()
        async with TestClient(TestServer(make_app(col, RuleService(db), "test"), host="127.0.0.1")) as client:
            pending = asyncio.create_task(col.publish_tick(start))
            try:
                await asyncio.wait_for(first_row.wait(), 5)
                assert observer.c.execute("SELECT count(*) FROM book_top").fetchone() == (0,)
                assert observer.c.execute("SELECT through FROM collector_publication").fetchone() is None
                response = await asyncio.wait_for(client.get("/api/markets"), 2)
                assert response.status == 200 and len((await response.json())["markets"]) == 2
                col.quality(start, "BTCUSDT", "FOLLOWUP", "arrived during publication")
                assert col.status["write_queue_depth"] == 1
                pending.cancel()
                await asyncio.sleep(0)
                assert not pending.done()
            finally:
                release.set()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(pending, 5)
            assert observer.c.execute("SELECT count(*) FROM book_top").fetchone() == (2,)
            assert observer.c.execute("SELECT through FROM collector_publication").fetchone() == (iso(start),)
            assert "FOLLOWUP" not in [row[2] for row in observer.quality(20)]
            await col.publish_tick(start + timedelta(seconds=1))
            assert [row[2] for row in observer.quality(20)].count("FOLLOWUP") == 1
            assert col.status["write_queue_depth"] == 0

    try:
        asyncio.run(scenario())
    finally:
        observer.c.close()
        col.seg.close()
        db.c.close()


def test_market_response_keeps_its_book_snapshot_across_event_loop_yields(tmp_path, monkeypatch):
    from aiohttp.test_utils import TestClient, TestServer

    db = MarketDB(tmp_path / "market.db")
    seg = SegmentWriter(tmp_path / "raw", db)
    symbols = [f"S{i:03d}USDT" for i in range(17)]
    col = Collector(db, seg, symbols)
    rules = RuleService(db)
    original_actions = rules.iter_acts
    symbol = symbols[-1]
    now = now_utc()
    col.books[symbol]["bid"] = BookSide(((Decimal(100), Decimal(1)),), now)
    col.books[symbol]["ask"] = BookSide(((Decimal(102), Decimal(1)),), now)
    new_bid = BookSide(((Decimal(101), Decimal(1)),), now)

    def actions(instruments, at):
        asyncio.get_running_loop().call_soon(col.books[symbol].__setitem__, "bid", new_bid)
        captured = original_actions(instruments, at)

        def rows():
            for row in captured:
                if row[0] == symbol:
                    assert col.books[symbol]["bid"] == new_bid
                yield row

        return rows()

    monkeypatch.setattr(rules, "iter_acts", actions)

    async def check():
        async with TestClient(TestServer(make_app(col, rules, "test"), host="127.0.0.1")) as client:
            for expected in ("100", "101"):
                response = await client.get("/api/markets")
                assert response.status == 200
                payload = await response.json()
                assert payload["markets"][-1]["symbol"] == symbol
                assert payload["markets"][-1]["bid"] == expected
                assert col.books[symbol]["bid"] == new_bid

    try:
        asyncio.run(check())
    finally:
        seg.close()
        db.c.close()


def test_full_universe_ticks_keep_event_loop_lag_under_the_bound(tmp_path):
    db = MarketDB(tmp_path / "market.db")
    symbols = [f"C{i:03d}USDT" for i in range(MARKETS)]
    col = Collector(db, SegmentWriter(tmp_path / "raw", db), symbols)
    start = datetime(2026, 11, 10, 9, tzinfo=UTC)

    async def scenario():
        lag = LoopLag(interval=0.01, window=10_000)
        sampler = asyncio.create_task(lag.run())
        durations = []
        for n in range(TICKS):
            now = start + timedelta(seconds=n)
            for i, sym in enumerate(symbols):
                px = Decimal(1000 + i) + Decimal(n) / 100
                col.on_depth(sym, "bid", [(px, Decimal(1))], now, "load")
                col.on_depth(sym, "ask", [(px + Decimal("0.5"), Decimal(2))], now, "load")
                col.on_trade(sym, {"timestamp": now.isoformat(), "price": str(px), "quantity": "0.01",
                                   "isBuyOrder": bool(n % 2)}, now, "load")
                await asyncio.sleep(0)  # each market's frames arrive as their own websocket events
            began = time.perf_counter()
            await col.publish_tick(now)
            durations.append((time.perf_counter() - began) * 1000)
            await asyncio.sleep(0.02)
        sampler.cancel()
        return sorted(durations), lag.report()

    durations, report = asyncio.run(scenario())
    rows = db.c.execute("SELECT count(*) FROM book_top").fetchone()[0]
    db.c.close()
    assert rows == MARKETS * TICKS  # every market written every tick: the worst case was exercised
    tick_p99 = durations[int(0.99 * (len(durations) - 1))]
    print(f"tick p50 {durations[len(durations) // 2]:.1f} ms, p99 {tick_p99:.1f} ms; loop lag {report}")
    assert report["p99_ms"] < LAG_BOUND_MS, report
    assert tick_p99 < 1000, durations  # one tick writes every market at once; a second would stall the feed


@pytest.mark.parametrize("readers", [0, 2])
def test_full_frames_market_api_and_hour_rotation_keep_all_observations(tmp_path, readers):
    from aiohttp.test_utils import TestClient, TestServer

    from gym.services.ws_batches import MAX_FRAME_BATCH

    db = MarketDB(tmp_path / "market.db")
    seg = SegmentWriter(tmp_path / "raw", db)
    symbols = [f"C{i:03d}USDT" for i in range(MARKETS)]
    col = Collector(db, seg, symbols)
    ticks = 16
    start = datetime(2026, 11, 10, 9, 59, 55, tzinfo=UTC)

    def read_products():
        read_db = MarketDB(tmp_path / "market.db", readonly=True)
        began = time.perf_counter()
        try:
            report = market_products(tmp_path, read_db, {"margin_catalogue_id": None}, store="live")
            assert len(report["markets"]) == MARKETS
            return (time.perf_counter() - began) * 1000
        finally:
            read_db.c.close()

    async def scenario():
        lag = LoopLag(interval=0.01, window=10_000)
        sampler = asyncio.create_task(lag.run())
        frame_ms, tick_ms, api_ms = [], [], []
        products_ms, wal_peak = [], 0
        pending = []
        try:
            async with col.publication_checkpoints(), TestClient(TestServer(
                make_app(col, RuleService(db), "test"), host="127.0.0.1",
            )) as client:
                for n in range(ticks):
                    now = start + timedelta(seconds=n)
                    frames = []
                    for i, sym in enumerate(symbols):
                        px = Decimal(1000 + i) + Decimal(n) / 100
                        messages = [
                            {"push": {"channel": f"orderbook:{sym}@buyDepth", "pub": {"data": {"message": [
                                {"price": str(px), "quantity": "1"}]}}}},
                            {"push": {"channel": f"orderbook:{sym}@sellDepth", "pub": {"data": {"message": [
                                {"price": str(px + Decimal('0.5')), "quantity": "2"}]}}}},
                            {"push": {"channel": f"public:{sym}@trade", "pub": {"data": {
                                "timestamp": now.isoformat(), "price": str(px), "quantity": "0.01", "isBuyOrder": True}}}},
                        ]
                        frame = "\n".join(json.dumps(message) for message in messages)
                        frames.append((frame, now))
                    for offset in range(0, len(frames), MAX_FRAME_BATCH):
                        began = time.perf_counter()
                        await col._publish_ws_frames(frames[offset:offset + MAX_FRAME_BATCH])
                        frame_ms.append((time.perf_counter() - began) * 1000)
                        await asyncio.sleep(0)
                    began = time.perf_counter()
                    await col.publish_tick(now)
                    tick_ms.append((time.perf_counter() - began) * 1000)
                    wal = tmp_path / "market.db-wal"
                    wal_peak = max(wal_peak, wal.stat().st_size)
                    if pending:
                        products_ms.extend(await asyncio.gather(*pending))
                    pending = [asyncio.create_task(asyncio.to_thread(read_products)) for _ in range(readers)]
                    began = time.perf_counter()
                    response = await client.get("/api/markets")
                    assert response.status == 200
                    assert len((await response.json())["markets"]) == MARKETS
                    api_ms.append((time.perf_counter() - began) * 1000)
                    await asyncio.sleep(0.02)
                products_ms.extend(await asyncio.gather(*pending))
        finally:
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
            sampler.cancel()
            await asyncio.gather(sampler, return_exceptions=True)
        return lag.report(), max(frame_ms), max(tick_ms), max(api_ms), max(products_ms, default=0), wal_peak

    try:
        report, frame_max, tick_max, api_max, products_max, wal_peak = asyncio.run(scenario())
        seg.close()
        assert db.c.execute("select count(*) from book_top").fetchone()[0] == MARKETS * ticks
        assert db.c.execute("select count(*) from trades").fetchone()[0] == MARKETS * ticks
        manifests = db.c.execute("select path, sha256, seq_from, seq_to from segments order by seq_from").fetchall()
        assert len(manifests) == 2
        count = 0
        for path, digest, first, last in manifests:
            with open(path, "rb") as source:
                assert hashlib.file_digest(source, "sha256").hexdigest() == digest
            rows = list(read_segment(path))
            assert [row["seq"] for row in rows] == list(range(first, last + 1))
            count += len(rows)
        assert count == MARKETS * ticks
        print(f"full frame/rotation, readers={readers}, frame max {frame_max:.1f} ms, tick max {tick_max:.1f} ms, "
              f"market API max {api_max:.1f} ms, product max {products_max:.1f} ms, "
              f"sampled WAL peak {wal_peak} bytes, loop lag {report}")
        assert report["p99_ms"] < LAG_BOUND_MS, report
        assert max(frame_max, tick_max, api_max) < 1000
    finally:
        seg.close()
        db.c.close()
