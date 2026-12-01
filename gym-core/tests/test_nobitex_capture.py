import asyncio
import json
from contextlib import closing, suppress
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest
from aiohttp import web

from gym.adapters import nobitex
from gym.adapters.store import MarketDB, SegmentWriter, read_segment
from gym.domain.model import EVENT_CLOCK_UNPROVEN, TradeTick, now_utc, parse_ts
from gym.services import nobitex_capture
from gym.services.bybit_capture import BybitDepthCapture
from gym.services.collector import Collector
from gym.services.l2_replay_inputs import FidelityUnavailable, load_l2_inputs

BOOK = "public:orderbook-BTCIRT"
TRADE = "public:trades-BTCIRT"
INSTRUMENT = "nobitex:BTCTMN"
PRIMARY_BATCHES = 100
PRIMARY_BATCH_SIZE = 40


async def _wait(query):
    async with asyncio.timeout(10):
        while not (result := query()):
            await asyncio.sleep(.01)
    return result


async def _paced_primary(collector, start, first_batch):
    await start.wait()
    loop = asyncio.get_running_loop()
    began = deadline = loop.time()
    for batch in range(PRIMARY_BATCHES):
        at = now_utc()
        frames = []
        for offset in range(PRIMARY_BATCH_SIZE):
            data = {"timestamp": at.isoformat(), "price": str(50000 + batch * PRIMARY_BATCH_SIZE + offset),
                    "quantity": "0.01", "isBuyOrder": True}
            frames.append((json.dumps({"push": {"channel": "public:BTCUSDT@trade", "pub": {"data": data}}}), at))
        assert await collector._publish_ws_frames(frames)
        first_batch.set()
        deadline += .02
        await asyncio.sleep(max(0, deadline - loop.time()))
    return loop.time() - began


@pytest.mark.parametrize("fault", ["offset", "backlog", "disconnect"])
def test_nobitex_supervised_stream_archives_gaps_and_deduplicates_recovered_trades(tmp_path, monkeypatch, fault):
    db = MarketDB(tmp_path / "market.db")
    with closing(db.c), closing(SegmentWriter(tmp_path / "raw", db)) as archive:
        collector = Collector(db, archive, ["BTCUSDT"])
        monkeypatch.setattr(nobitex_capture, "PUBLIC_SYMBOLS", ("BTCIRT",))
        stamp = int((now_utc() - timedelta(seconds=1)).timestamp() * 1000)
        book = {"asks": [["35010", ".20"], ["35030", ".35"]],
                "bids": [["35000", ".125"], ["34900", ".30"]], "lastUpdate": stamp}
        trade = {"price": "35010", "volume": ".125", "type": "buy", "time": stamp}

        def latest():
            return db.c.execute(
                "SELECT provider_seq,connection_epoch,bid,ask,depth,depth_ref,ts_event,ts_pub,ts_recv,ts_avail,clock_status "
                "FROM book_top WHERE instrument_id=? ORDER BY rowid DESC LIMIT 1", (INSTRUMENT,),
            ).fetchone()

        async def scenario():
            connections = 0
            resume = asyncio.Event()
            inject_fault = asyncio.Event()
            start_primary = asyncio.Event()
            first_batch = asyncio.Event()
            headroom = True

            async def serve_socket(request):
                nonlocal connections, headroom
                socket = web.WebSocketResponse()
                await socket.prepare(request)
                connections += 1
                first = connections == 1
                assert await socket.receive_json() == {"id": 1, "connect": {}}
                if not first:
                    await resume.wait()
                await socket.send_json({"id": 1, "connect": {}})
                for i, (channel, baseline) in enumerate(((BOOK, 50 if first else 60), (TRADE, 100)), 2):
                    assert await socket.receive_json() == {"id": i, "subscribe": {"channel": channel}}
                    await socket.send_json({"id": i, "subscribe": {"epoch": "wire-epoch", "offset": baseline,
                                                                  "positioned": True, "recoverable": True}})

                def push(channel, offset, data):
                    return {"push": {"channel": channel, "pub": {"offset": offset, "data": json.dumps(data)}}}

                if first:
                    quote = push(BOOK, 51, book)
                    frames = (quote, quote, push(TRADE, 101, trade))
                else:
                    frames = (push(BOOK, 61, book), push(TRADE, 101, trade), push(TRADE, 102, trade))
                await socket.send_str("\n".join(map(json.dumps, frames)))
                if first:
                    await inject_fault.wait()
                    if fault == "disconnect":
                        await socket.close()
                        return socket
                    headroom = fault != "backlog"
                    offset = 52 if fault == "backlog" else 53
                    await socket.send_json(push(BOOK, offset, book))
                async for _ in socket:
                    pass
                return socket

            async def idle_primary():
                await asyncio.Future()

            async def idle_bybit(session, market):
                await asyncio.Future()

            monkeypatch.setattr(collector, "_run_wallex", idle_primary)
            if fault == "backlog":
                monkeypatch.setattr(collector, "_has_ingestion_headroom", lambda: headroom)
            monkeypatch.setattr(collector, "_run_bybit_reference", idle_bybit)
            monkeypatch.setattr(BybitDepthCapture, "run", idle_bybit)
            app = web.Application()
            app.router.add_get("/connection/websocket", serve_socket)
            runner = web.AppRunner(app)
            await runner.setup()
            try:
                await web.TCPSite(runner, "127.0.0.1", 0).start()
                port = runner.addresses[0][1]
                monkeypatch.setattr(nobitex, "NOBITEX_WS_URL", f"ws://127.0.0.1:{port}/connection/websocket")
                task = asyncio.create_task(collector.run())
                primary = (asyncio.create_task(_paced_primary(collector, start_primary, first_batch))
                           if fault == "disconnect" else None)
                try:
                    await _wait(lambda: db.c.execute("SELECT 1 FROM trades WHERE instrument_id=?", (INSTRUMENT,))
                                .fetchone())
                    if primary is not None:
                        start_primary.set()
                        async with asyncio.timeout(10):
                            await first_batch.wait()
                    inject_fault.set()
                    gap = await _wait(lambda: db.c.execute(
                        "SELECT window_start,window_end,detail FROM quality_events WHERE instrument_id=? "
                        "AND flag='QUALITY_DROP_DETECTED'",
                        (INSTRUMENT,),
                    ).fetchone())
                    reason = {"offset": "expected offset 52, received 53", "backlog": "primary write backlog",
                              "disconnect": "connection ended"}
                    assert gap[0] <= gap[1] and reason[fault] in gap[2]
                    if primary is not None:
                        assert not primary.done()
                    for fidelity in ("L2_DEPTH", "QUEUE_REACTIVE_L2"):
                        with pytest.raises(FidelityUnavailable, match="REPORTED_DATA_GAP"):
                            load_l2_inputs(db, [archive.root], "BTCTMN", parse_ts(gap[0]),
                                           parse_ts(gap[1]) + timedelta(milliseconds=1), fidelity, venue="nobitex")
                    assert latest()[0] is None and latest()[2] is None
                    headroom = True
                    resume.set()
                    await _wait(lambda: latest() and latest()[0] == 61)
                    await _wait(lambda: db.c.execute("SELECT COUNT(*) FROM trades WHERE instrument_id=?",
                                                    (INSTRUMENT,)).fetchone()[0] == 2)
                    latest_book = latest()
                    assert latest_book[2:4] == ("3500", "3501")
                    assert json.loads(latest_book[4])[1][1] == ["3503", "0.35"]
                    assert latest_book[7] is None and latest_book[10] == EVENT_CLOCK_UNPROVEN
                    assert parse_ts(latest_book[6]) < parse_ts(latest_book[8]) <= parse_ts(latest_book[9])
                    if primary is not None:
                        elapsed = await primary
                        frames = PRIMARY_BATCHES * PRIMARY_BATCH_SIZE
                        peak = collector.status["write_queue_max_depth"]
                        print(f"Wallex ingested {frames} frames in {elapsed:.3f}s ({frames / elapsed:.1f}/s), "
                              f"with a peak write queue of {peak}")
                finally:
                    inject_fault.set()
                    resume.set()
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task
                    if primary is not None:
                        primary.cancel()
                        await asyncio.gather(primary, return_exceptions=True)
            finally:
                await runner.cleanup()

        asyncio.run(scenario())
        collector.flush_pending_writes()
        archive.close()
        rows = db.c.execute(
            "SELECT provider_seq,connection_epoch,depth_ref FROM book_top WHERE instrument_id=? AND bid IS NOT NULL "
            "ORDER BY rowid", (INSTRUMENT,),
        ).fetchall()
        assert [row[0] for row in rows] == [51, 61]
        assert rows[0][1] != rows[1][1]
        for offset, _, ref in rows:
            path, seq = ref.split("#")
            record = next(row for row in read_segment(archive.root / path) if row["seq"] == int(seq))
            assert record["src"] == "ws:nobitex" and f'"offset": {offset}' in record["raw"]
        primary_rows = db.c.execute("SELECT seg_ref,price FROM trades WHERE instrument_id='wallex:BTCUSDT' "
                                    "ORDER BY rowid").fetchall()
        primary_frames = [(f"{path.relative_to(archive.root).as_posix()}#{row['seq']}",
                           json.loads(row["raw"])["push"]["pub"]["data"]["price"])
                          for path in archive.root.rglob("*.jsonl.zst") for row in read_segment(path)
                          if row["src"] == "ws"]
        assert dict(primary_rows) == dict(primary_frames)
        assert len(primary_rows) == len(primary_frames) == (PRIMARY_BATCHES * PRIMARY_BATCH_SIZE
                                                             if fault == "disconnect" else 0)
        assert collector.status["fatal"] is None


def test_conflicting_recovered_identity_invalidates_window_during_queue_drain(tmp_path):
    db = MarketDB(tmp_path / "market.db")
    with closing(db.c), closing(SegmentWriter(tmp_path / "raw", db)) as archive:
        collector = Collector(db, archive, ["BTCUSDT"])
        instrument = nobitex_capture._instrument("BTCIRT")
        at = now_utc()
        first = TradeTick(instrument.symbol, at, at, Decimal(99), Decimal(1), "BUY", ts_recv=at,
                          provider_seq=101, connection_epoch=1, trade_id="same-venue-position")
        ref = archive.write("ws:nobitex", "original receipt fixture", at)
        collector._commit_public_observation(("nobitex_update", instrument, first, ref, None))
        conflicting = replace(first, connection_epoch=2, qty=Decimal(2), ts_recv=now_utc(), ts_avail=now_utc())
        ref = archive.write("ws:nobitex", "conflicting receipt fixture", conflicting.ts_recv)
        writer = MarketDB(collector.db_path, publication_writer=True)
        with closing(writer.c):
            writer.c.execute("BEGIN IMMEDIATE")
            collector._commit_public_observation(("nobitex_update", instrument, conflicting, ref, None))
            assert collector.status["write_queue_depth"] == 1
            writer.c.rollback()
        asyncio.run(collector.publish_tick())

        assert db.c.execute("SELECT qty FROM trades WHERE instrument_id=?", (INSTRUMENT,)).fetchall() == [("1",)]
        gaps = db.c.execute("SELECT flag,detail FROM quality_events WHERE instrument_id=?", (INSTRUMENT,)).fetchall()
        assert {flag for flag, detail in gaps if ref in detail} == {"GAP", "QUALITY_DROP_DETECTED"}
        assert db.c.execute("SELECT flags FROM book_top WHERE instrument_id=?", (INSTRUMENT,)).fetchone() == ("GAP,STALE",)
