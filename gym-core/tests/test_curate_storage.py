"""Tests for lossless raw repack and Parquet market-history retirement."""
from __future__ import annotations

import hashlib
import json
from contextlib import closing
from datetime import UTC, datetime, timedelta

from gym.adapters.compact_market import compact_market_db_for_test
from gym.adapters.segments import SegmentWriter, read_segment, verify_segments
from gym.adapters.store import MarketDB
from gym.domain.model import EVENT_CLOCK_PROVEN, BookTop, TradeTick, dec
from scripts.curate_storage import repack_raw, retire_market
from scripts.verify_legacy_book_chain import verify as verify_chain

T0 = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
T1 = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


def _legacy_segment_with_per_line_sha(db: MarketDB, raw_dir, stamp: datetime) -> tuple[str, str]:
    import zstandard as zstd

    writer = SegmentWriter(raw_dir, db)
    raw_msg = json.dumps({"result": {"bid": [{"price": "100", "quantity": "2"}], "ask": [{"price": "101", "quantity": "3"}]}})
    ref = writer.write("rest:/v1/depth?symbol=BTCUSDT", raw_msg, stamp)
    writer.close()
    seg_id = ref.split("#", 1)[0]
    seg_path = raw_dir / seg_id
    frame = read_segment(seg_path)[0]
    frame["sha256"] = hashlib.sha256(frame["raw"].encode()).hexdigest()
    with seg_path.open("wb") as fout:
        with zstd.ZstdCompressor(level=3).stream_writer(fout, closefd=False) as w:
            w.write((json.dumps(frame) + "\n").encode("utf-8"))
    with seg_path.open("rb") as fin:
        digest = hashlib.file_digest(fin, "sha256").hexdigest()
    db.c.execute("UPDATE segments SET sha256=?, bytes=? WHERE seg_id=?", (digest, seg_path.stat().st_size, seg_id))
    return ref, raw_msg


def test_repack_raw_is_lossless_and_passes_legacy_chain(tmp_path):
    db_path = tmp_path / "market.db"
    raw_dir = tmp_path / "raw"
    archive_dir = tmp_path / "archive" / "raw"
    db = MarketDB(db_path)
    with closing(db.c):
        ref, _ = _legacy_segment_with_per_line_sha(db, raw_dir, T0)
        book = BookTop("BTCUSDT", T0, dec("100"), dec("101"), dec("2"), dec("3"), set(), ts_event=T0, clock_status=EVENT_CLOCK_PROVEN)
        db.add_book_top(book, ref)
    res = repack_raw(db_path, raw_dir, archive_dir, level=3, workers=1, keep_days=0)
    assert res["days"] == 1 and res["files"] == 1
    assert not (raw_dir / "20261210").exists()
    repacked_frames = read_segment(archive_dir / ref.split("#", 1)[0])
    assert len(repacked_frames) == 1 and "sha256" not in repacked_frames[0]
    db_ro = MarketDB(db_path, readonly=True)
    with closing(db_ro.c):
        assert verify_segments(db_ro, [raw_dir, archive_dir])["checked"] == 1
        assert verify_chain(db_ro, [archive_dir], "BTCUSDT", T0, "bid", 1, [ref.split("#", 1)[0]])["status"] == "VERIFIED_FRAME_CHAIN"


def test_retire_market_preserves_exact_logical_rows(tmp_path):
    db_path = tmp_path / "market.db"
    staging = tmp_path / "staging"
    db = MarketDB(db_path)
    with closing(db.c):
        for i, at in enumerate((T0, T0 + timedelta(hours=1), T1)):
            db.add_book_top(BookTop("BTCUSDT", at, dec("100"), dec("101"), dec("1"), dec("1"), set(), ts_event=at, clock_status=EVENT_CLOCK_PROVEN), None)
            db.add_trade(TradeTick("BTCUSDT", at, at, dec("100"), dec("0.5"), "BUY", clock_status=EVENT_CLOCK_PROVEN, trade_id=f"t{i}"), f"20261210/12-0.jsonl.zst#{i+1}")
            db.upsert_candles("BTCUSDT", "1h", [{"t": at, "o": "100", "h": "101", "l": "99", "c": "100", "v": "10"}], at)
        compact_market_db_for_test(db.c)
        import pyarrow as pa
        import pyarrow.parquet as pq

        from gym.adapters.market_history import CATALOG, CATALOG_DDL, parquet_schema
        db.c.execute(CATALOG_DDL)
        pilot_dir = tmp_path / "market-history" / "0000000000000000"
        pilot_dir.mkdir(parents=True)
        pq.write_table(parquet_schema(db.c.execute("PRAGMA table_info(packed_book_top)").fetchall(), pa).empty_table(), pilot_dir / "book_top.parquet")
        empty_sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        db.c.execute(f"INSERT INTO {CATALOG} VALUES('0000000000000000','book_top','wallex:PILOT','2026-10-01T00:00:00Z','2026-10-02T00:00:00Z',0,?,'')", (empty_sha,))
    res = retire_market(db_path, staging, before_day=T1.date())
    assert res["partitions_retired"] == 1
    assert res["before_counts"] == res["after_counts"] == {"book_top": 3, "trades": 3, "candle_vintages": 3}
    db_ro = MarketDB(db_path, readonly=True)
    with closing(db_ro.c):
        assert db_ro.c.execute("SELECT count(*) FROM main.book_top").fetchone()[0] == 1
        assert db_ro.c.execute("SELECT count(*) FROM cold_book_top").fetchone()[0] == 2
        assert db_ro.c.execute("SELECT count(*) FROM book_top").fetchone()[0] == 3
