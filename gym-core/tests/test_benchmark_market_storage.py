import sqlite3
from contextlib import closing

import pytest

from scripts.benchmark_market_storage import (
    benchmark_table,
    decode,
    encode,
    infer_decimal_scale,
    migrate_market_snapshot,
)


@pytest.mark.parametrize(
    ("text", "kind", "expected"),
    [
        ("12.3456789", "decimal", 1234567890),
        ("12.3400", "decimal", "12.3400"),
        ("0.000000001", "decimal", "0.000000001"),
        ("92233720368.54775808", "decimal", "92233720368.54775808"),
        ("-92233720368.54775808", "decimal", -(2**63)),
        ("2026-12-05T00:00:00.000001Z", "time", 1796428800000001),
        ("2026-12-05T00:00:00.0000001Z", "time", "2026-12-05T00:00:00.0000001Z"),
        (None, "time", None),
    ],
)
def test_encoding_preserves_the_original_value(text, kind, expected):
    packed = encode(text, kind, 8)
    assert packed == expected
    assert decode(packed, kind, 8) == text


def test_replacement_retains_row_identity_depth_and_index(tmp_path):
    with closing(sqlite3.connect(":memory:")) as source:
        source.execute("CREATE TABLE book_top(bid TEXT, ts_avail TEXT, depth TEXT)")
        source.execute("CREATE INDEX test_time ON book_top(ts_avail)")
        source.executemany("INSERT INTO book_top VALUES(?, ?, ?)", [
            ("1.5", "2026-12-05T00:00:00.000001Z", "[[1.50,2]]"),
            ("1.000000001", "2026-12-05T00:00:00.000002Z", None),
        ])
        report = benchmark_table(tmp_path, source, "book_top", 6, 8, False)
    assert report["sqlite_indexes"] == 1
    assert report["text_fallbacks"]["bid"] == 1
    assert report["sqlite_integer"]["exact_ordered_rows"]
    with closing(sqlite3.connect(tmp_path / "book_top-compact.db")) as compact:
        rows = compact.execute("SELECT source_rowid, typeof(bid), depth FROM book_top").fetchall()
    assert rows == [(1, "integer", "[[1.50,2]]"), (2, "text", None)]


def test_inference_preserves_precise_values_when_they_fit():
    assert infer_decimal_scale(["12.5", "0.000000001", "0.000000002", None]) == 9


def test_inference_respects_signed_integer_range_and_exact_text():
    values = ["-9223372036854775808", "9223372036854775807", "0.000000001", "2.00"]
    assert infer_decimal_scale(values) == 0
    assert encode(values[2], "decimal", 0) == values[2]
    assert encode(values[3], "decimal", 0) == values[3]


def test_replacement_reports_independent_price_and_quantity_scales(tmp_path):
    with closing(sqlite3.connect(":memory:")) as source:
        source.execute("CREATE TABLE trades(price TEXT, qty TEXT)")
        source.executemany("INSERT INTO trades VALUES(?, ?)", [("100.01", "0.000000001"), ("100", "16")])
        report = benchmark_table(tmp_path, source, "trades", 6, None, False)
    assert report["decimal_scales"] == {"price": 2, "qty": 9}
    assert report["text_fallbacks"] == {"price": 0, "qty": 0}
    assert report["sqlite_integer"]["exact_ordered_rows"]


def test_snapshot_migration_keeps_rowids_and_preserves_source(tmp_path):
    original = tmp_path / "source.db"
    with closing(sqlite3.connect(original)) as db, db:
        db.execute("CREATE TABLE trades(price TEXT PRIMARY KEY, qty TEXT)")
        db.execute("CREATE INDEX test_price ON trades(price)")
        db.executemany("INSERT INTO trades VALUES(?, ?)", [("12", "2"), ("1.20", "0.001"), ("14", "4")])
    before = original.read_bytes()
    out = tmp_path / "compact"
    manifest = migrate_market_snapshot(original, out, ("trades",), None, 2, 3)
    assert manifest["quick_check"] == "ok"
    assert manifest["tables"]["trades"]["rows"] == 2
    assert manifest["tables"]["trades"]["sqlite_indexes"] == 2
    with closing(sqlite3.connect(out / "market-compact.db")) as compact:
        assert compact.execute("SELECT * FROM trades ORDER BY source_rowid").fetchall() == [
            (2, "1.20", 1), (3, 14, 4000),
        ]
    assert (out / "manifest.json").is_file()
    assert original.read_bytes() == before
