"""A prospective clock can advance only after the whole collector tick is visible."""
import asyncio
import json
import sqlite3
from contextlib import closing
from datetime import timedelta
from decimal import Decimal

import pytest

from gym.adapters.store import MarketDB, SegmentWriter, read_segment
from gym.domain.model import iso
from gym.services import collector as collector_module
from gym.services import live_paper
from gym.services.collector import Collector
from gym.services.data_portal import DataPortal
from tests.support import START, market_db, quote, quote_history


@pytest.mark.parametrize("flags,expected", [([], "0.0027"), (["--fee", "0.0031"], "0.0031")])
def test_session_cli_uses_observed_taker_fee_unless_overridden(tmp_path, monkeypatch, flags, expected):
    from gym.cli import main
    from gym.services import cost_defaults

    root = tmp_path / "live"
    root.mkdir()
    market_db(root, []).c.close()
    fee_receipt = (Decimal("0.0012"), Decimal("0.0027"), iso(START),
                   {"BTCUSDT": {"maker": "0.0012", "taker": "0.0027"}})
    monkeypatch.setattr(cost_defaults, "_recent_fees", lambda *_: fee_receipt)
    observed = []

    async def record_cost(_db, _root, symbol, _duration, _resolution, _cash, _demo, _subscriptions, cost, **_):
        observed.append(cost.for_market(symbol).fee_rate)

    monkeypatch.setattr(live_paper, "watch", record_cost)
    assert main(["--data", str(tmp_path), "session", "btcusdt", *flags]) == 0
    assert observed == [Decimal(expected)]


def test_tick_publishes_all_markets_and_watermark_in_one_transaction(tmp_path, monkeypatch):
    db = market_db(tmp_path, [])
    observer = MarketDB(tmp_path/"market.db", readonly=True)
    collector = Collector(db, SegmentWriter(tmp_path/"raw",db), ["BTCUSDT","ETHUSDT"])
    insert = db.add_book_top
    visible = []
    def append(top, ref, depth=None, **kwargs):
        insert(top, ref, depth, **kwargs)
        visible.append((observer.c.execute("SELECT count(*) FROM book_top").fetchone()[0],DataPortal(observer).publication()))
    monkeypatch.setattr(db,"add_book_top",append)
    try:
        collector.tick(START)
        assert visible == [(0,None),(0,None)]
        assert observer.c.execute("SELECT count(*) FROM book_top").fetchone()[0] == 2
        assert DataPortal(observer).publication() == START
        assert not db.c.in_transaction
        collector.tick(START-timedelta(seconds=1))  # clock stepped back: publication pauses, app keeps running
        assert DataPortal(observer).publication() == START
        assert observer.c.execute("SELECT count(*) FROM book_top").fetchone()[0] == 2
        assert collector.status["clock_paused"] is True
        assert [r[2] for r in db.quality(5)].count("CLOCK_REGRESSION") == 1
        collector.tick(START+timedelta(seconds=2))
        assert DataPortal(observer).publication() == START+timedelta(seconds=2) and not collector.status["clock_paused"]
    finally:
        observer.c.close()
        db.c.close()


def test_failed_tick_does_not_publish_partial_rows_or_advance_cached_state(tmp_path,monkeypatch):
    db = market_db(tmp_path, [])
    collector = Collector(db, SegmentWriter(tmp_path/"raw",db), ["BTCUSDT","ETHUSDT"])
    insert = db.add_book_top
    def fail(top,ref,depth=None,**kwargs):
        insert(top,ref,depth,**kwargs)
        if top.symbol == "ETHUSDT":
            raise OSError("write failed")
    monkeypatch.setattr(db,"add_book_top",fail)
    try:
        with pytest.raises(OSError):
            collector.tick(START)
        assert db.c.execute("SELECT count(*) FROM book_top").fetchone()[0] == 0
        assert DataPortal(db).publication() is None
        assert collector.tops == collector.written == {}
        assert not db.c.in_transaction
        monkeypatch.setattr(db,"add_book_top",insert)
        collector.tick(START)
        assert db.c.execute("SELECT count(*) FROM book_top").fetchone()[0] == 2
    finally:
        db.c.close()


def test_scheduled_publication_yields_on_writer_lock_and_records_gap_on_recovery(tmp_path):
    db = market_db(tmp_path, [])
    collector = Collector(db, SegmentWriter(tmp_path / "raw", db), ["BTCUSDT"])
    async def scenario():
        with closing(sqlite3.connect(tmp_path / "market.db")) as other:
            other.execute("BEGIN IMMEDIATE")
            await asyncio.wait_for(collector.publish_tick(START), 5)
            assert DataPortal(db).publication() is None
            assert collector.status["publication_delayed_since"] == iso(START)
            assert not db.c.in_transaction
            assert db.c.execute("PRAGMA busy_timeout").fetchone()[0] == 30000
        later = START + timedelta(seconds=2)
        await collector.publish_tick(later)
        assert DataPortal(db).publication() == later
        assert "publication_delayed_since" not in collector.status
        assert [row[2] for row in db.quality(20)].count("GAP") == 1
    try:
        asyncio.run(scenario())
    finally:
        db.c.close()


def test_primary_archives_and_drains_a_busy_queue_before_indexing_more_frames(tmp_path, monkeypatch):
    db = MarketDB(tmp_path / "market.db")
    with closing(db.c), closing(SegmentWriter(tmp_path / "raw", db)) as archive:
        collector = Collector(db, archive, ["BTCUSDT"])
        monkeypatch.setattr(collector_module, "MAX_PENDING_WRITES", 8)
        archive.write("test", "open the hour before SQLite contention", START)
        raw = json.dumps({"push": {"channel": "public:BTCUSDT@trade", "pub": {"data": {
            "timestamp": iso(START), "price": "99", "quantity": "1", "isBuyOrder": False,
        }}}})

        async def scenario():
            with closing(sqlite3.connect(tmp_path / "market.db")) as blocker:
                blocker.execute("BEGIN IMMEDIATE")
                await collector._publish_ws_frames(((raw, START), (raw, START)))
                assert collector.status["write_queue_depth"] == 2
                next_frame = asyncio.create_task(collector._publish_ws_frames(((raw, START),)))
                try:
                    async with asyncio.timeout(10):
                        while "publication_delayed_since" not in collector.status:
                            await asyncio.sleep(.01)
                    assert not next_frame.done()
                    assert collector.status["write_queue_depth"] == 2
                    blocker.rollback()
                    assert await asyncio.wait_for(next_frame, 10)
                finally:
                    if not next_frame.done():
                        next_frame.cancel()
                        await asyncio.gather(next_frame, return_exceptions=True)

        asyncio.run(scenario())
        assert collector.status["write_queue_depth"] == 0
        assert not collector.status["fatal"]
        archive.close()
        expected = {
            f"{path.relative_to(archive.root).as_posix()}#{frame['seq']}"
            for path in archive.root.rglob("*.jsonl.zst") for frame in read_segment(path) if frame["src"] == "ws"
        }
        indexed = db.c.execute("SELECT seg_ref FROM trades WHERE instrument_id='wallex:BTCUSDT'").fetchall()
        assert len(indexed) == len(expected) == 3
        assert {row[0] for row in indexed} == expected


def test_live_watch_waits_for_publication_and_accepts_a_row_after_an_earlier_wall_scan(tmp_path,monkeypatch):
    db = market_db(tmp_path,quote_history(n=13))
    db.c.execute("INSERT INTO collector_publication VALUES(1,?)",(iso(START+timedelta(seconds=130)),))
    times = iter([START,*[START+timedelta(seconds=value) for value in (130,150,260,310,311)]])
    monkeypatch.setattr(live_paper,"now_utc",lambda:next(times))
    polls = 0
    async def advance(_):
        nonlocal polls
        polls += 1
        if polls == 2:
            # It was absent at wall time 150 but lies after the committed watermark 130.
            db.add_book_top(quote(START+timedelta(seconds=135),"70100","70101"),None)
            db.c.execute("UPDATE collector_publication SET through=?",(iso(START+timedelta(seconds=260)),))
        elif polls == 3:
            db.c.execute("UPDATE collector_publication SET through=?",(iso(START+timedelta(seconds=310)),))
    monkeypatch.setattr(live_paper.asyncio,"sleep",advance)
    try:
        out = asyncio.run(live_paper.watch(db,tmp_path/"runs","BTCUSDT",180,"1min",Decimal(1000), params={'fast': 1, 'slow': 2}))
        assert out["result"]["session"]["state"] == "ENDED"
        assert out["result"]["observations"] == 13  # The quote exactly at session start is not replayed.
        assert out["result"]["end"]["mark_time"] == iso(START+timedelta(seconds=135))
        assert "publication_policy" in out["inputs"]
        assert not any("watermark was unavailable" in warning for warning in out["warnings"])
    finally:
        db.c.close()


@pytest.mark.parametrize("cancellation",[None,"Campaign wall limit reached"])
def test_wall_deadline_does_not_claim_completion_ahead_of_publication(tmp_path,monkeypatch,cancellation):
    db = market_db(tmp_path,quote_history(n=13))
    db.c.execute("INSERT INTO collector_publication VALUES(1,?)",(iso(START+timedelta(seconds=130)),))
    times = iter([START,*[START+timedelta(seconds=value) for value in (130,310,311)]])
    monkeypatch.setattr(live_paper,"now_utc",lambda:next(times))
    polls = 0
    async def stop_after_deadline(_):
        nonlocal polls
        polls += 1
        if polls == 2:
            raise asyncio.CancelledError(*([cancellation] if cancellation else []))
    monkeypatch.setattr(live_paper.asyncio,"sleep",stop_after_deadline)
    try:
        out = asyncio.run(live_paper.watch(db,tmp_path/"runs","BTCUSDT",180,"1min",Decimal(1000), params={'fast': 1, 'slow': 2}))
        assert out["result"]["session"]["state"] == "ABORTED"
        assert out["result"]["session"]["events"][-1]["reason"] == (cancellation or "Session cancelled")
    finally:
        db.c.close()


def test_late_publication_keeps_decisions_before_the_requested_deadline(tmp_path,monkeypatch):
    db = market_db(tmp_path,quote_history(n=13))
    db.c.execute("INSERT INTO collector_publication VALUES(1,?)",(iso(START+timedelta(seconds=130)),))
    times = iter([START,*[START+timedelta(seconds=value) for value in (130,310,320,321)]])
    monkeypatch.setattr(live_paper,"now_utc",lambda:next(times))
    polls = 0
    async def publish_after_wall_deadline(_):
        nonlocal polls
        polls += 1
        if polls == 2:
            for second in (180,240,299):
                db.add_book_top(quote(START+timedelta(seconds=second),"70100","70101"),None)
            db.c.execute("UPDATE collector_publication SET through=?",(iso(START+timedelta(seconds=310)),))
    monkeypatch.setattr(live_paper.asyncio,"sleep",publish_after_wall_deadline)
    try:
        out = asyncio.run(live_paper.watch(db,tmp_path/"runs","BTCUSDT",180,"1min",Decimal(1000), params={'fast': 1, 'slow': 2}))
        assert out["result"]["session"]["state"] == "ENDED"
        decisions = {row["t"] for row in out["result"]["decisions"]}
        assert {iso(START+timedelta(seconds=second)) for second in (180,240)} <= decisions
    finally:
        db.c.close()


def test_quiet_scan_cannot_add_decisions_after_the_running_deadline(tmp_path,monkeypatch):
    db = market_db(tmp_path,quote_history(n=13))
    db.c.execute("INSERT INTO collector_publication VALUES(1,?)",(iso(START+timedelta(seconds=123)),))
    times = iter([START,*[START+timedelta(seconds=value) for value in (123,201,202)]])
    monkeypatch.setattr(live_paper,"now_utc",lambda:next(times))
    async def publish_quiet(_):
        db.c.execute("UPDATE collector_publication SET through=?",(iso(START+timedelta(seconds=200)),))
    monkeypatch.setattr(live_paper.asyncio,"sleep",publish_quiet)
    try:
        out = asyncio.run(live_paper.watch(db,tmp_path/"runs","BTCUSDT",5,"1min",Decimal(1000), params={'fast': 1, 'slow': 2}))
        assert out["result"]["session"]["state"] == "ENDED"
        assert max(row["t"] for row in out["result"]["decisions"]) <= iso(START+timedelta(seconds=125))
    finally:
        db.c.close()
