"""Segment-reference quarantine: the batched scan must match the per-segment scan exactly.

Every case runs against a throwaway store built in the test, in both storage layouts (plain tables, and the
`packed_*` layout the live store uses where `trades`/`book_top` are read-through views), and compares the
batched path with the per-segment path the recovery used before.
"""
import json
import sqlite3
from datetime import UTC, datetime

import pytest

from gym.adapters.compact_market import compact_market_tables
from gym.adapters.segments import _quarantine_segment_refs, _quarantine_segments
from gym.adapters.store import MarketDB

SEG_A = "20260101/00-0.jsonl.zst"      # sealed range 2..5
SEG_B = "20260101/00-12.jsonl.zst"     # sealed range 1..3, longer id (a different prefix length)
SEG_C = "20260101/00-7.jsonl.zst"      # sealed range 1..3, every reference to it is clean
OTHER = "20260101/00-9.jsonl.zst"      # never a candidate
CANDIDATES = ((SEG_A, 2, 5), (SEG_B, 1, 3), (SEG_C, 1, 3))
NOW = datetime(2026, 1, 2, tzinfo=UTC)
STAMP = "2026-01-01T00:00:00.000000Z"
TABLES = ("trades", "book_top", "global_reference_observations")
REFERENCE_COLUMNS = {"trades": ("seg_ref",), "book_top": ("depth_ref", "bid_ref", "ask_ref"),
                     "global_reference_observations": ("seg_ref",)}

# A row is quarantined only when one of its references to the segment is malformed or outside first..last.
TRADE_REFS = (
    SEG_A + "#3",   # inside the sealed range: kept
    SEG_A + "#x",   # malformed: quarantined (a)
    SEG_A + "#9",   # past the sealed tail: quarantined (b)
    SEG_A + "#2",   # first record of the sealed range: kept
    SEG_A + "#",    # empty sequence number: malformed, quarantined (a)
    SEG_B + "#1",   # kept
    SEG_B + "#4",   # past the sealed tail: quarantined (b)
    SEG_C + "#2",   # clean segment: kept (c)
    OTHER + "#1",   # not a candidate: untouched
    None,           # no reference: untouched
)
BOOK_REFS = (  # depth_ref, bid_ref, ask_ref
    (SEG_A + "#3", None, SEG_B + "#9"),    # clean for A, past B's tail: quarantined under B
    (SEG_A + "#bad", None, SEG_B + "#2"),  # malformed for A: quarantined under A, B never sees the row
    (SEG_A + "#4", None, None),            # clean: kept
    (SEG_C + "#3", SEG_C + "#1", None),    # clean segment: kept (c)
    (None, None, None),                    # no references: untouched
    (SEG_A + "#1", None, None),            # before the sealed head: quarantined (b)
)
OBSERVATION_REFS = (
    SEG_A + "#5",   # kept
    SEG_B + "#7",   # past the sealed tail: quarantined (b)
    SEG_C + "#1",   # clean segment: kept (c)
    SEG_A + "#00",  # not a valid sequence number: malformed, quarantined (a)
)

EXPECTED_QUARANTINE = {  # (table, segment) -> the references carried by the quarantined payloads
    ("trades", SEG_A): [(SEG_A + "#x",), (SEG_A + "#9",), (SEG_A + "#",)],
    ("trades", SEG_B): [(SEG_B + "#4",)],
    ("book_top", SEG_A): [(SEG_A + "#1", None, None), (SEG_A + "#bad", None, SEG_B + "#2")],
    ("book_top", SEG_B): [(SEG_A + "#3", None, SEG_B + "#9")],
    ("global_reference_observations", SEG_A): [(SEG_A + "#00",)],
    ("global_reference_observations", SEG_B): [(SEG_B + "#7",)],
}
EXPECTED_SURVIVORS = {  # the references of every row that must still be readable
    "trades": ((SEG_A + "#3",), (SEG_A + "#2",), (SEG_B + "#1",), (SEG_C + "#2",), (OTHER + "#1",), (None,)),
    "book_top": ((SEG_A + "#4", None, None), (SEG_C + "#3", SEG_C + "#1", None), (None, None, None)),
    "global_reference_observations": ((SEG_A + "#5",), (SEG_C + "#1",)),
}


def _build(path, *, compacted):
    """A store holding the fixture rows above, in the requested layout."""
    path.parent.mkdir(parents=True, exist_ok=True)
    db = MarketDB(path)
    try:
        db.c.executemany(
            "INSERT INTO trades(instrument_id,ts_event,ts_avail,price,qty,aggressor,seg_ref)"
            " VALUES('BTCUSDT',?,?,'1.5','2','BUY',?)",
            [(STAMP, STAMP, ref) for ref in TRADE_REFS],
        )
        db.c.executemany(
            "INSERT INTO book_top(instrument_id,ts_event,ts_avail,depth_ref,bid_ref,ask_ref)"
            " VALUES('BTCUSDT',?,?,?,?,?)",
            [(STAMP, STAMP, *refs) for refs in BOOK_REFS],
        )
        db.c.executemany(
            "INSERT INTO global_reference_observations(venue,market,symbol,field_group,ts_recv,ts_avail,"
            "payload_json,seg_ref) VALUES('binance','spot','BTCUSDT','QUOTE_L1',?,?,'{}',?)",
            [(STAMP, STAMP, ref) for ref in OBSERVATION_REFS],
        )
        if compacted:  # the live layout: `trades` and `book_top` become views over `packed_*`
            compact_market_tables(db.c)
    finally:
        db.c.close()
    return path


def _read_state(db):
    db.c.row_factory = sqlite3.Row
    quarantined = db.c.execute(
        "SELECT table_name, old_rowid, segment_id, recorded_at, payload_json FROM segment_quarantine"
        " ORDER BY table_name, old_rowid",
    ).fetchall()
    survivors = {table: db.c.execute(f"SELECT rowid AS source_rowid,* FROM {table} ORDER BY rowid").fetchall()
                 for table in TABLES}
    return quarantined, survivors


def _run(path, *, compacted, mode, candidates=CANDIDATES, trace=None):
    """Run the real quarantine functions: one call per segment, or one batched call for all of them."""
    _build(path, compacted=compacted)
    db = MarketDB(path)
    if trace is not None:
        db.c.set_trace_callback(trace.append)
    try:
        if mode == "single":
            for candidate in candidates:
                db.c.execute("BEGIN IMMEDIATE")
                _quarantine_segment_refs(db, *candidate, NOW)
                db.c.commit()
        else:
            db.c.execute("BEGIN IMMEDIATE")
            _quarantine_segments(db, candidates, NOW)
            db.c.commit()
        return _read_state(db)
    finally:
        db.c.set_trace_callback(None)
        db.c.close()


def _references(record, table):
    return tuple(record[column] for column in REFERENCE_COLUMNS[table])


@pytest.mark.parametrize("compacted", [False, True])
def test_batch_matches_single_segment_quarantine(tmp_path, compacted):
    single = _run(tmp_path / "single" / "market.db", compacted=compacted, mode="single")
    batched = _run(tmp_path / "batch" / "market.db", compacted=compacted, mode="batch")
    assert single == batched, "one scan per table must quarantine and keep exactly the same rows"


@pytest.mark.parametrize("compacted", [False, True])
def test_batched_call_scans_each_table_once(tmp_path, compacted):
    """The whole point of the batch: N candidate segments must not mean N scans of each table."""
    scans = {}
    for mode in ("single", "batch"):
        statements = []
        _run(tmp_path / mode / "market.db", compacted=compacted, mode=mode, trace=statements)
        scans[mode] = {table: sum(1 for sql in statements
                                  if sql.startswith(f"SELECT rowid AS source_rowid,* FROM {table} WHERE"))
                       for table in TABLES}
    assert scans["single"] == {table: len(CANDIDATES) for table in TABLES}
    assert scans["batch"] == {table: 1 for table in TABLES}


@pytest.mark.parametrize("compacted", [False, True])
def test_quarantine_outcome_is_the_expected_one(tmp_path, compacted):
    """Guards the comparison above: both paths could agree on doing nothing."""
    quarantined, survivors = _run(tmp_path / "market.db", compacted=compacted, mode="batch")

    by_segment = {}
    for table, old_rowid, segment_id, recorded_at, payload in quarantined:
        record = json.loads(payload)
        assert recorded_at == "2026-01-02T00:00:00.000000Z"
        assert record["source_rowid"] == old_rowid, "the payload must carry the deleted rowid"
        by_segment.setdefault((table, segment_id), []).append(_references(record, table))
    assert {key: sorted(map(str, value)) for key, value in by_segment.items()} == {
        key: sorted(map(str, value)) for key, value in EXPECTED_QUARANTINE.items()
    }
    kept = {table: tuple(_references(record, table) for record in rows) for table, rows in survivors.items()}
    assert kept == EXPECTED_SURVIVORS


@pytest.mark.parametrize("compacted", [False, True])
def test_single_candidate_batch_matches_the_per_segment_call(tmp_path, compacted):
    single = _run(tmp_path / "single" / "market.db", compacted=compacted, mode="single",
                  candidates=((SEG_B, 1, 3),))
    batched = _run(tmp_path / "batch" / "market.db", compacted=compacted, mode="batch",
                   candidates=((SEG_B, 1, 3),))
    assert single == batched
    assert single[0], "the candidate must actually quarantine something"


@pytest.mark.parametrize("compacted", [False, True])
def test_unknown_first_quarantines_every_reference(tmp_path, compacted):
    """`first is None` keeps its meaning: nothing about that segment can be trusted, in range or not."""
    candidates = ((SEG_A, None, None), (SEG_C, 1, 3))
    single = _run(tmp_path / "single" / "market.db", compacted=compacted, mode="single", candidates=candidates)
    quarantined, survivors = _run(tmp_path / "batch" / "market.db", compacted=compacted, mode="batch",
                                  candidates=candidates)
    assert single == (quarantined, survivors)

    assert {segment_id for _, _, segment_id, _, _ in quarantined} == {SEG_A}
    assert [(table, sum(1 for row in quarantined if row["table_name"] == table)) for table in TABLES] == [
        ("trades", 5), ("book_top", 4), ("global_reference_observations", 2)]
    kept = {table: tuple(_references(record, table) for record in rows) for table, rows in survivors.items()}
    assert kept == {
        "trades": ((SEG_B + "#1",), (SEG_B + "#4",), (SEG_C + "#2",), (OTHER + "#1",), (None,)),
        "book_top": ((SEG_C + "#3", SEG_C + "#1", None), (None, None, None)),
        "global_reference_observations": ((SEG_B + "#7",), (SEG_C + "#1",)),
    }
