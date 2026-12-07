import asyncio
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest

from gym.adapters.market_vintages import (
    global_reference_as_of,
    instrument_reality_as_of,
    record_bybit_reference,
    record_instrument_reality,
)
from gym.adapters.store import (
    MIGRATIONS,
    MarketDB,
    SegmentWriter,
    move_raw_days,
    read_segment,
    readable_prefix,
    recover_segments,
    verify_segments,
)
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.instruments.reality import InstrumentRealityBundle
from gym.domain.model import (
    EVENT_CLOCK_PROVEN,
    EVENT_CLOCK_UNPROVEN,
    TradeTick,
    iso,
    now_utc,
)
from gym.services.collector import Collector
from gym.services.data_portal import DataPortal
from gym.services.replay_input_audit import audit_replay_inputs
from tests.support import START, quote


@pytest.mark.parametrize("old_version", [6, 7])
def test_legacy_read_and_migration_preserve_values(old_version, tmp_path):
    path = tmp_path / "market.db"
    with sqlite3.connect(path) as snapshot:
        snapshot.executescript("".join(MIGRATIONS[:old_version]) + f"PRAGMA user_version={old_version}")
        snapshot.execute("INSERT INTO book_top(instrument_id,ts_event,ts_avail,bid,ask,flags) VALUES(?,?,?,?,?,'')",
                         ("wallex:BTCUSDT", iso(START), iso(START), "9", "10"))
    with closing(MarketDB(path, readonly=True).c) as reader:
        assert reader.execute("PRAGMA user_version").fetchone()[0] == old_version
    db = MarketDB(path)
    with closing(db.c):
        assert db.schema_version == 8
        assert db.c.execute("SELECT bid,ask,clock_status,ts_recv FROM book_top").fetchone() == (
            "9", "10", EVENT_CLOCK_UNPROVEN, None,
        )
        (top,) = DataPortal(db).tops("BTCUSDT", START, START + timedelta(seconds=1))
        assert top.ts_event is None and top.ts_avail == START


def test_four_clock_roundtrip_and_trade_id_retry(tmp_path):
    event, published, received, known = (START + timedelta(seconds=i) for i in range(4))
    db = MarketDB(tmp_path / "market.db")
    clocks = dict(ts_pub=published, ts_recv=received, provider_seq=9, connection_epoch=2,
                  clock_status=EVENT_CLOCK_PROVEN, clock_skew_bound_ms=5)
    original = TradeTick("BTCUSDT", event, known, Decimal(10), Decimal(1), "BUY", trade_id="fill-1", **clocks)
    book = replace(quote(known, "9", "10"), ts_event=event, **clocks)
    with closing(db.c):
        assert db.add_trade(original, "segment#1")
        assert not db.add_trade(replace(original, ts_avail=known + timedelta(seconds=3)), "segment#2")
        with pytest.raises(ValueError, match="conflicting economics"):
            db.add_trade(replace(original, qty=Decimal(2)), "segment#2")
        db.add_book_top(book, "segment#1")
        db.add_book_top(quote(known, "9", "10"), None)
        portal = DataPortal(db)
        assert portal.trades_by_event("BTCUSDT", event, known) == [original]
        saved, unknown = portal.tops("BTCUSDT", known, known + timedelta(seconds=1))
        assert saved == book
        assert unknown.ts_event is None and unknown.clock_status == EVENT_CLOCK_UNPROVEN


def test_bitemporal_market_rules_and_field_clocks_do_not_look_forward(tmp_path):
    db = MarketDB(tmp_path / "market.db")
    later = START + timedelta(minutes=1)
    base = InstrumentRealityBundle(
        "wallex:BTCTMN", "DEFAULT", "ACTIVE", "toman-v1",
        AssetScaleSpec("BTC", 8), AssetScaleSpec("TMN", 0), START, None, START, "source-1",
    )
    revised = replace(base, market_status="HALTED", known_from=later, source_ref="source-2")
    common = {"venue": "bybit", "market": "linear", "symbol": "BTCUSDT", "bid": "9", "ask": "11", "mid": "10"}
    with closing(db.c):
        record_instrument_reality(db.c, base)
        record_instrument_reality(db.c, revised)
        lookup = lambda at: instrument_reality_as_of(db.c, base.instrument_id, "DEFAULT", effective_at=START, known_at=at)
        assert lookup(START) == base
        assert lookup(later) == revised
        assert instrument_reality_as_of(db.c, base.instrument_id, "VIP", effective_at=START, known_at=later) is None
        assert record_bybit_reference(db.c, [dict(common, response_time=iso(START), ts_avail=iso(START), funding="0.01")],
                                      "segment#1") == 2
        assert record_bybit_reference(db.c, [dict(common, response_time=iso(START), ts_avail=iso(later))],
                                      "segment#2") == 1
        funding = global_reference_as_of(db.c, "bybit", "linear", "BTCUSDT", "FUNDING", later)
        quote_found = global_reference_as_of(db.c, "bybit", "linear", "BTCUSDT", "QUOTE_L1", later)
        assert funding["ts_avail"] == iso(START)
        assert quote_found["ts_avail"] == iso(later)
        assert quote_found["ts_event"] is None and quote_found["ts_pub"] == iso(START)


def test_segment_prefix_is_readable_before_indexing(tmp_path):
    db = MarketDB(tmp_path / "market.db")
    with closing(db.c), closing(SegmentWriter(tmp_path / "raw", db)) as writer:
        ref = writer.write("ws", "a complete raw record", START)
        seg_id, _ = ref.split("#")
        assert db.c.execute("SELECT state FROM segments WHERE seg_id=?", (seg_id,)).fetchone() == ("OPEN",)
        assert readable_prefix(tmp_path / "raw" / seg_id)[:3] == (1, 1, 1)
        db.add_book_top(quote(START, "9", "10"), ref)
        writer.close()
        assert db.c.execute("SELECT state FROM segments WHERE seg_id=?", (seg_id,)).fetchone() == ("SEALED",)


@pytest.mark.parametrize("owned_only", [False, True])
def test_crash_recovery_seals_verified_prefix_and_quarantines_orphaned_index(tmp_path, owned_only):
    db = MarketDB(tmp_path / "market.db")
    raw = tmp_path / "raw"
    writer = SegmentWriter(raw, db)
    with closing(db.c):
        raw_frame = json.dumps({"result": {
            "bid": [{"price": "9", "quantity": "1"}],
            "ask": [{"price": "10", "quantity": "1"}],
        }})
        ref = writer.write("rest:/v1/depth?symbol=BTCUSDT", raw_frame, START)
        seg_id, _ = ref.split("#")
        source = raw / seg_id
        # Simulate abrupt process loss without invoking SegmentWriter.close().
        crash_bytes = source.read_bytes()
        writer.close()
        source.write_bytes(crash_bytes)
        os.utime(source, (START.timestamp(), START.timestamp()))
        db.c.execute("UPDATE segments SET sha256=NULL,state='OPEN' WHERE seg_id=?", (seg_id,))
        db.add_book_top(quote(START, "9", "10"), ref)
        db.add_book_top(quote(START + timedelta(seconds=1), "9", "10"), f"{seg_id}#2")
        (recovery,) = recover_segments(db, raw, START + timedelta(hours=1), apply=True, owned_only=owned_only)
        assert source.read_bytes() == crash_bytes
        recovered = raw / recovery["sealed_relpath"]
        assert [frame["raw"] for frame in read_segment(recovered)] == [raw_frame]
        assert db.c.execute("SELECT count(*) FROM book_top").fetchone() == (1,)
        assert db.c.execute("SELECT table_name,segment_id FROM segment_quarantine").fetchall() == [("book_top", seg_id)]
        assert verify_segments(db, [raw]) == {
            "checked": 1, "missing": [], "mismatched": [], "unclosed": [], "unregistered": [],
        }
        assert audit_replay_inputs(db, [raw], "BTCUSDT", START, START + timedelta(seconds=1))["verified"]
        assert recover_segments(db, raw, START + timedelta(hours=1), apply=True) == []


def test_pinned_segments_can_move_only_to_a_registered_archive(tmp_path):
    db = MarketDB(tmp_path / "market.db")
    raw, archive = tmp_path / "raw", tmp_path / "archive"
    with closing(db.c), closing(SegmentWriter(raw, db)) as writer:
        writer.write("ws", "pinned raw data", START)
        writer.close()
        (seg_id, digest, *_), = db.segment_manifest()
        manifest = {seg_id: digest}
        db.pin_segments("registered-experiment", manifest)
        db.pin_segments("registered-experiment", manifest)
        assert db.c.execute("SELECT pinned_count FROM segments").fetchone() == (1,)
        with pytest.raises(ValueError, match="registered archive"):
            move_raw_days(raw, archive, "20261101", db=db)
        db.register_archive_root(archive)
        assert move_raw_days(raw, archive, "20261101", db=db) == [seg_id[:8]]
        assert verify_segments(db, [archive])["checked"] == 1


def test_automatic_recovery_leaves_a_live_writer_alone(tmp_path):
    db = MarketDB(tmp_path / "market.db")
    raw = tmp_path / "raw"
    with closing(db.c), closing(SegmentWriter(raw, db)) as writer:
        writer.write("ws", "still open", START)
        assert recover_segments(db, raw, now_utc(), apply=True, owned_only=True) == []
        assert db.c.execute("SELECT state FROM segments").fetchone() == ("OPEN",)
        assert writer.write("ws", "next frame", START).endswith("#2")
        with pytest.raises(ValueError, match="unsealed segments"):
            move_raw_days(raw, tmp_path / "archive", "20261101", db=db)
        assert writer.path.is_file()


def test_archive_maintenance_uses_a_worker_owned_market_snapshot(tmp_path):
    db = MarketDB(tmp_path / "market.db")
    raw = tmp_path / "raw"
    target = tmp_path / "archive"
    with closing(db.c), closing(SegmentWriter(raw, db)) as writer:
        col = Collector(db, writer, ["BTCUSDT"], archive=(target, 2))
        writer.write("ws", "finished raw data", START)
        writer.close()
        asyncio.run(col._maintain(col.archive_raw, START + timedelta(days=3)))
        assert col.status["archived"]["days"] == [START.strftime("%Y%m%d")]
        assert verify_segments(db, [target])["checked"] == 1


def test_collector_restart_seals_recent_crash_tail_using_released_os_lock(tmp_path, monkeypatch):
    path = tmp_path / "market.db"
    raw = tmp_path / "raw"
    code = (
        "import os,sys\n"
        "from pathlib import Path\n"
        "from gym.adapters.store import MarketDB, SegmentWriter\n"
        "from gym.domain.model import now_utc\n"
        "writer = SegmentWriter(Path(sys.argv[2]), MarketDB(Path(sys.argv[1])))\n"
        "writer.write('fixture', 'durable before abrupt exit', now_utc())\n"
        "os._exit(0)\n"
    )
    subprocess.run([sys.executable, "-c", code, str(path), str(raw)], check=True, timeout=20)
    source, = raw.rglob("*.jsonl.zst")
    original = source.read_bytes()
    assert now_utc().timestamp() - source.stat().st_mtime < 600
    db = MarketDB(path)
    with closing(db.c), closing(SegmentWriter(raw, db)) as writer:
        collector = Collector(db, writer, ["BTCUSDT"], demo=True)

        async def scenario():
            ready = asyncio.Event()

            async def pause_demo():
                ready.set()
                await asyncio.Future()

            monkeypatch.setattr(collector, "_demo", pause_demo)
            task = asyncio.create_task(collector.run())
            try:
                await asyncio.wait_for(ready.wait(), 10)
            finally:
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task

        asyncio.run(scenario())
        assert source.read_bytes() == original
        state, alias = db.c.execute("SELECT state,sealed_relpath FROM segments").fetchone()
        assert state == "SEALED" and alias.endswith(".recovered.jsonl.zst")
        assert [row["raw"] for row in read_segment(raw / alias)] == ["durable before abrupt exit"]
        assert recover_segments(db, raw, now_utc(), apply=True, owned_only=True) == []


def test_interrupted_market_migration_leaves_schema_seven_readable(tmp_path, monkeypatch):
    path = tmp_path / "market.db"
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript("".join(MIGRATIONS[:7]) + "PRAGMA user_version=7")

    def interrupted(conn, sql):
        conn.execute(sql.split(";", 1)[0])
        raise OSError("interrupted schema transaction")

    with monkeypatch.context() as fault:
        fault.setattr("gym.adapters.store.execute_schema", interrupted)
        with pytest.raises(OSError, match="interrupted schema"):
            MarketDB(path)
    with closing(MarketDB(path, readonly=True).c) as legacy:
        assert legacy.execute("PRAGMA user_version").fetchone() == (7,)
        assert "ts_pub" not in {row[1] for row in legacy.execute("PRAGMA table_info(book_top)")}
    with closing(MarketDB(path).c) as upgraded:
        assert upgraded.execute("PRAGMA user_version").fetchone() == (8,)
        assert upgraded.execute("PRAGMA integrity_check").fetchone() == ("ok",)
