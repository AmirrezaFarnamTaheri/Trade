import asyncio
import hashlib
import json
from contextlib import closing, suppress
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from aiohttp import web

from gym.adapters.bybit_depth import apply_depth_update
from gym.adapters.store import MarketDB, SegmentWriter, read_segment
from gym.domain.model import EVENT_CLOCK_PROVEN, now_utc, parse_ts
from gym.services import bybit_capture
from gym.services import collector as collector_module
from gym.services.collector import Collector
from gym.services.l2_replay_inputs import FidelityUnavailable, load_l2_inputs
from gym.services.nobitex_capture import NobitexCapture


def _update(at, kind, update, sequence, bids, asks):
    ts = int(at.timestamp() * 1000)
    return {"topic": "orderbook.50.BTCUSDT", "type": kind, "ts": ts, "cts": ts - 2,
            "data": {"s": "BTCUSDT", "u": update, "seq": sequence, "b": bids, "a": asks}}


def test_depth_requires_snapshot_and_replaces_levels_atomically():
    received = now_utc()
    stamp = received - timedelta(milliseconds=20)
    original = _update(stamp, "snapshot", 100, 400, [["9", "2"], ["8", "3"]], [["11", "1"]])
    delta = _update(stamp, "delta", 105, 990, [["9", "0"], ["8", "7"]], [["10", "2"]])
    with pytest.raises(ValueError, match="before a snapshot"):
        apply_depth_update(None, delta, "BTCUSDT", received)
    first = apply_depth_update(None, original, "BTCUSDT", received)
    second = apply_depth_update(first, delta, "BTCUSDT", received)
    assert second.bids == ((Decimal(8), Decimal(7)),)
    assert second.asks == ((Decimal(10), Decimal(2)), (Decimal(11), Decimal(1)))
    assert first.bids[0] == (Decimal(9), Decimal(2))
    with pytest.raises(ValueError, match="regressed"):
        apply_depth_update(second, delta, "BTCUSDT", received)
    crossed = _update(stamp, "delta", 106, 991, [["12", "1"]], [])
    with pytest.raises(ValueError, match="crossed"):
        apply_depth_update(second, crossed, "BTCUSDT", received)
    future = _update(received + timedelta(seconds=1), "delta", 106, 991, [], [])
    with pytest.raises(ValueError, match="clocks are out of order"):
        apply_depth_update(second, future, "BTCUSDT", received)
    restarted = _update(stamp, "snapshot", 1, 2, [["7", "1"]], [["15", "1"]])
    third = apply_depth_update(second, restarted, "BTCUSDT", received)
    assert third.update_id == 1 and third.bids[0][0] == Decimal(7)


@pytest.mark.parametrize("interrupted", ["spot", "linear"])
def test_supervised_depth_separates_scopes_records_restart_and_archives_four_clocks(tmp_path, monkeypatch, interrupted):
    db = MarketDB(tmp_path / "market.db")
    venue = "bybit" if interrupted == "spot" else "bybit-linear"
    instrument_id = f"{venue}:BTCUSDT"
    with closing(db.c), closing(SegmentWriter(tmp_path / "raw", db)) as archive:
        collector = Collector(db, archive, None)
        monkeypatch.setattr(bybit_capture, "SYMBOLS", {"BTCUSDT"})

        async def idle(*args):
            await asyncio.Future()

        monkeypatch.setattr(collector, "_run_wallex", idle)
        monkeypatch.setattr(collector, "_run_bybit_reference", idle)
        monkeypatch.setattr(NobitexCapture, "run", idle)

        async def scenario():
            resume = asyncio.Event()
            visits = {"spot": 0, "linear": 0}

            async def stream(request):
                category = request.match_info["category"]
                visits[category] += 1
                socket = web.WebSocketResponse()
                await socket.prepare(request)
                assert await socket.receive_json() == {"op": "subscribe", "args": ["orderbook.50.BTCUSDT", "publicTrade.BTCUSDT"]}
                recovering = category == interrupted and visits[category] > 1
                if recovering:
                    await resume.wait()
                stamp = now_utc() - timedelta(seconds=1)
                await socket.send_json(_update(stamp, "snapshot", 200 if recovering else 100, 400,
                                               [["9", "2"]], [["11", "1"]]))
                await socket.send_json({"op": "subscribe", "success": True})
                if category == interrupted and not recovering:
                    await socket.send_json(_update(stamp, "delta", 105, 990, [["9", "0"], ["8", "7"]], [["10", "2"]]))
                    await socket.send_json(_update(stamp, "snapshot", 1, 5, [["7", "1"]], [["15", "1"]]))
                    await socket.close()
                else:
                    async for _ in socket:
                        pass
                return socket

            app = web.Application()
            app.router.add_get("/v5/public/{category}", stream)
            server = web.AppRunner(app)
            await server.setup()
            try:
                await web.TCPSite(server, "127.0.0.1", 0).start()
                port = server.addresses[0][1]
                monkeypatch.setattr(bybit_capture, "STREAM_ROOT", f"ws://127.0.0.1:{port}/v5/public")
                task = asyncio.create_task(collector.run())
                try:
                    async with asyncio.timeout(10):
                        while True:
                            rows = db.c.execute("SELECT instrument_id,detail FROM quality_events WHERE flag='GAP'").fetchall()
                            healthy = db.c.execute("SELECT 1 FROM book_top WHERE instrument_id LIKE 'bybit%:BTCUSDT' "
                                                   "AND instrument_id<>? AND bid IS NOT NULL", (instrument_id,)).fetchone()
                            if any(detail == "Bybit depth connection ended" for _, detail in rows) and healthy:
                                break
                            await asyncio.sleep(.01)
                    assert (instrument_id, "Bybit supplied a replacement depth snapshot") in rows
                    assert all(instrument == instrument_id for instrument, _ in rows)
                    [(scope, start, end)] = db.c.execute(
                        "SELECT instrument_id,window_start,window_end FROM quality_events WHERE flag='QUALITY_DROP_DETECTED'",
                    ).fetchall()
                    assert scope == instrument_id
                    for fidelity in ("L2_DEPTH", "QUEUE_REACTIVE_L2"):
                        with pytest.raises(FidelityUnavailable, match="REPORTED_DATA_GAP"):
                            load_l2_inputs(db, [archive.root], "BTCUSDT", parse_ts(start),
                                           parse_ts(end) + timedelta(milliseconds=1), fidelity, venue=venue)
                    resume.set()
                    async with asyncio.timeout(10):
                        while not db.c.execute("SELECT 1 FROM book_top WHERE instrument_id=? AND provider_seq=200",
                                               (instrument_id,)).fetchone():
                            await asyncio.sleep(.01)
                    assert visits == {category: 2 if category == interrupted else 1 for category in visits}
                finally:
                    resume.set()
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task
            finally:
                await server.cleanup()

        asyncio.run(scenario())
        collector.flush_pending_writes()
        archive.close()
        rows = db.c.execute("SELECT instrument_id,provider_seq,bid,ask,depth,depth_ref,clock_status,"
                            "ts_event,ts_pub,ts_recv,ts_avail FROM book_top WHERE bid IS NOT NULL ORDER BY rowid").fetchall()
        affected = [row[1:4] for row in rows if row[0] == instrument_id]
        assert affected == [(100, "9", "11"), (105, "8", "10"), (1, "7", "15"), (200, "9", "11")]
        assert [row[1] for row in rows if row[0] != instrument_id] == [100]
        epochs = db.c.execute("SELECT connection_epoch FROM book_top WHERE instrument_id=? AND bid IS NOT NULL "
                              "ORDER BY rowid", (instrument_id,)).fetchall()
        assert epochs[:3] == [epochs[0]] * 3 and epochs[3] != epochs[0]
        for instrument, update, _, _, depth, ref, status, *clocks in rows:
            path, seq = ref.split("#")
            record = next(row for row in read_segment(archive.root / path) if row["seq"] == int(seq))
            assert json.loads(record["raw"])["data"]["u"] == update
            assert record["src"] == ("ws:bybit:spot" if instrument == "bybit:BTCUSDT" else "ws:bybit:linear")
            assert "sha256" not in record or record["sha256"] == hashlib.sha256(record["raw"].encode()).hexdigest()
            assert json.loads(depth) and status == EVENT_CLOCK_PROVEN
            assert [parse_ts(clock) for clock in clocks] == sorted(parse_ts(clock) for clock in clocks)


def test_depth_backlog_archives_frame_and_keeps_primary_queue_headroom(tmp_path, monkeypatch):
    db = MarketDB(tmp_path / "market.db")
    with closing(db.c), closing(SegmentWriter(tmp_path / "raw", db)) as archive:
        collector = Collector(db, archive, None)
        monkeypatch.setattr(collector_module, "MAX_PENDING_WRITES", 8)
        received = now_utc()
        raw = json.dumps(_update(received - timedelta(milliseconds=10), "snapshot", 5, 10, [["9", "2"]], [["10", "1"]]))
        capture = bybit_capture.BybitDepthCapture(collector, "spot")
        collector._enqueue_write(("quality", received, None, "GAP", "primary publisher busy", None, None))
        collector._enqueue_write(("quality", received, None, "GAP", "primary raw batch retained", None, None))
        states = {}
        with pytest.raises(ValueError, match="primary write backlog"):
            asyncio.run(capture._batch([(SimpleNamespace(data=raw), received)], states, 1))
        assert not states and collector.status["write_queue_depth"] == 2
        collector._enqueue_write(("quality", received, None, "GAP", "another primary batch retained", None, None))
        assert collector.flush_pending_writes() == 3
        assert db.c.execute("SELECT COUNT(*) FROM book_top").fetchone() == (0,)
        archive.close()
        frames = [row for path in archive.root.rglob("*.jsonl.zst") for row in read_segment(path)]
        assert [row["raw"] for row in frames] == [raw]
