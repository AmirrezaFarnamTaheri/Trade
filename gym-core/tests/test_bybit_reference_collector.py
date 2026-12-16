import asyncio
import hashlib
import json
from contextlib import closing, suppress
from datetime import timedelta
from decimal import Decimal

from aiohttp import web

from gym.adapters import global_feed
from gym.adapters.market_vintages import global_reference_as_of
from gym.adapters.store import MarketDB, SegmentWriter, read_segment
from gym.domain.model import EVENT_CLOCK_UNPROVEN, now_utc, parse_ts
from gym.services import collector as collector_module
from gym.services.bybit_capture import BybitDepthCapture
from gym.services.collector import Collector
from gym.services.data_portal import DataPortal
from gym.services.nobitex_capture import NobitexCapture


def _payload(category, *, funding="-.0002"):
    rows = [{"symbol": "BTCUSDT", "bid1Price": "100", "ask1Price": "101",
             "markPrice": "102", "indexPrice": "100", "openInterest": "250", "fundingRate": funding}]
    return {"retCode": 0, "time": int((now_utc() - timedelta(seconds=1)).timestamp() * 1000),
            "result": {"category": category, "list": rows}}


def _latest(db, field, at=None, *, category="linear"):
    return global_reference_as_of(db.c, "bybit", category, "BTCUSDT", field, at or now_utc())


async def _until(predicate):
    async with asyncio.timeout(10):
        while not (result := predicate()):
            await asyncio.sleep(.005)
    return result


def test_live_supervisor_keeps_primary_and_linear_active_when_spot_fails(tmp_path, monkeypatch):
    db = MarketDB(tmp_path / "market.db")
    with closing(db.c), closing(SegmentWriter(tmp_path / "raw", db)) as archive:
        collector = Collector(db, archive, ["BTCUSDT"])
        monkeypatch.setattr(collector_module, "BYBIT_REFERENCE_INTERVAL_S", .1)

        async def scenario():
            calls = {"spot": 0, "linear": 0}
            replies = []
            spot_failed, allow_spot = asyncio.Event(), asyncio.Event()

            async def tickers(request):
                category = request.query["category"]
                calls[category] += 1
                if category == "spot":
                    if calls[category] == 1:
                        spot_failed.set()
                        raise web.HTTPServiceUnavailable()
                    await allow_spot.wait()
                # Malformed funding in a later response carries no new funding evidence.
                funding = "-.0002" if calls[category] == 1 else ""
                raw = json.dumps(_payload(category, funding=funding))
                replies.append(raw)
                return web.Response(text=raw)

            app = web.Application()
            app.router.add_get("/v5/market/tickers", tickers)
            server = web.AppRunner(app)
            await server.setup()
            try:
                site = web.TCPSite(server, "127.0.0.1", 0)
                await site.start()
                port = server.addresses[0][1]
                monkeypatch.setattr(global_feed, "BYBIT_TICKERS", f"http://127.0.0.1:{port}/v5/market/tickers")

                async def primary():
                    await spot_failed.wait()
                    at = now_utc()
                    for side, price in (("bid", "9"), ("ask", "10")):
                        collector.on_depth("BTCUSDT", side, [(Decimal(price), Decimal(1))], at, f"test:{side}")
                    await collector.publish_tick()
                    await asyncio.Future()

                monkeypatch.setattr(collector, "_run_wallex", primary)
                async def idle_nobitex(worker, session):
                    await asyncio.Future()

                monkeypatch.setattr(NobitexCapture, "run", idle_nobitex)
                monkeypatch.setattr(BybitDepthCapture, "run", idle_nobitex)
                task = asyncio.create_task(collector.run())
                try:
                    await _until(lambda: DataPortal(db).publication())
                    funding = await _until(lambda: _latest(db, "FUNDING"))
                    next_book = await _until(lambda: _new_quote(db, funding["seg_ref"]))
                    assert _latest(db, "FUNDING") == funding
                    assert _latest(db, "OPEN_INTEREST")["fields"] == {"open_interest": "250"}
                    assert _latest(db, "MARK_INDEX")["fields"]["basis"] == "0.02"
                    assert _latest(db, "QUOTE_L1", category="spot") is None
                    assert any("bybit spot" in item and "503" in item for item in collector.status["errors"])
                    assert next_book["ts_event"] is None and next_book["clock_status"] == EVENT_CLOCK_UNPROVEN
                    assert next_book["ts_pub"] < next_book["ts_recv"] < next_book["ts_avail"]
                    assert _latest(db, "FUNDING", parse_ts(funding["ts_recv"])) is None
                    published = DataPortal(db).publication()
                    assert DataPortal(db).latest_published_top(
                        "BTCUSDT", through=published, not_before=published - timedelta(seconds=5),
                    ).bid == Decimal(9)
                    allow_spot.set()
                    spot = await _until(lambda: _latest(db, "QUOTE_L1", category="spot"))
                    assert _latest(db, "FUNDING", category="spot") is None
                    return (funding, next_book, spot), replies
                finally:
                    allow_spot.set()
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task
            finally:
                await server.cleanup()

        observations, replies = asyncio.run(scenario())
        archive.close()
        for observation in observations:
            path, seq = observation["seg_ref"].split("#")
            frame = next(row for row in read_segment(archive.root / path) if row["seq"] == int(seq))
            assert frame["raw"] in replies
            assert "sha256" not in frame or hashlib.sha256(frame["raw"].encode()).hexdigest() == frame["sha256"]


def _new_quote(db, old_ref):
    row = _latest(db, "QUOTE_L1")
    return row if row and row["seg_ref"] != old_ref else None


def test_queued_bybit_fields_are_available_at_database_publication(tmp_path, monkeypatch):
    db = MarketDB(tmp_path / "market.db")
    with closing(db.c), closing(SegmentWriter(tmp_path / "raw", db)) as archive:
        collector = Collector(db, archive, ["BTCUSDT"])

        async def scenario():
            original = collector._archive_one
            writer = MarketDB(collector.db_path, publication_writer=True)
            with closing(writer.c):
                async def ticker(session, category):
                    return json.dumps(_payload(category))

                async def archive_then_contend(source, raw, received):
                    ref = await original(source, raw, received)
                    writer.c.execute("BEGIN IMMEDIATE")
                    return ref

                monkeypatch.setattr(global_feed, "bybit_ticker_text", ticker)
                monkeypatch.setattr(collector, "_archive_one", archive_then_contend)
                await collector._collect_bybit_reference(None, "linear")
                assert collector.status["write_queue_depth"] == 1
                before = now_utc()
                assert _latest(db, "FUNDING", before) is None
                writer.c.rollback()
                await collector.publish_tick()
                assert collector.status["write_queue_depth"] == 0
                assert _latest(db, "FUNDING", before) is None
                funding = _latest(db, "FUNDING")
                assert parse_ts(funding["ts_recv"]) <= before < parse_ts(funding["ts_avail"])
                assert _latest(db, "QUOTE_L1")["ts_avail"] == funding["ts_avail"]

        asyncio.run(scenario())
