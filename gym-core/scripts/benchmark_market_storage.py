"""Compare equivalent SQLite and Parquet layouts without rewriting the market store."""

import argparse
import hashlib
import json
import re
import sqlite3
import tempfile
from contextlib import closing, contextmanager, nullcontext
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from scripts.optimize_market_dtypes import (
    INT64_MAX,
    INT64_MIN,
    TABLES,
    ConversionError,
    from_microseconds,
    to_microseconds,
)

BENCHMARK_TABLES = ("book_top", "trades", "candle_vintages")
MAX_DECIMAL_SCALE = 15
CANONICAL_DECIMAL = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.([0-9]*[1-9]))?")


def decode(value, kind, scale):
    if type(value) is not int:
        return value
    if kind == "time":
        return from_microseconds(value).isoformat(timespec="microseconds").replace("+00:00", "Z")
    sign = "-" if value < 0 else ""
    whole, remainder = divmod(abs(value), 10**scale)
    if remainder:
        return f"{sign}{whole}.{remainder:0{scale}d}".rstrip("0")
    return f"{sign}{whole}"


def encode(text, kind, scale):
    """Keep the original text whenever the compact value cannot reproduce it exactly."""
    if text is None:
        return None
    if type(text) is not str:
        raise ValueError(f"Expected SQLite text or NULL, received {type(text).__name__}")
    try:
        if kind == "time":
            value = to_microseconds(text)
        else:
            decimal = Decimal(text)
            if not decimal.is_finite() or (decimal and not -scale <= decimal.adjusted() <= 18 - scale):
                return text
            quanta = Fraction(decimal) * 10**scale
            value = int(quanta) if quanta.denominator == 1 else None
    except (ConversionError, ValueError, ArithmeticError):
        return text
    if value is not None and INT64_MIN <= value <= INT64_MAX and decode(value, kind, scale) == text:
        return value
    return text


def infer_decimal_scale(values):
    """Choose the smallest scale that encodes the most observed values exactly."""
    coverage = [0] * (MAX_DECIMAL_SCALE + 1)
    for text in values:
        if not isinstance(text, str) or not (match := CANONICAL_DECIMAL.fullmatch(text)):
            continue
        minimum = len(match[1] or "")
        if minimum > MAX_DECIMAL_SCALE:
            continue
        value = encode(text, "decimal", minimum)
        if type(value) is not int:
            continue
        for scale in range(minimum, MAX_DECIMAL_SCALE + 1):
            if not INT64_MIN <= value <= INT64_MAX:
                break
            coverage[scale] += 1
            value *= 10
    return max(range(len(coverage)), key=coverage.__getitem__)


def sample_table(connection, table, rows):
    columns = connection.execute(f'PRAGMA table_info("{table}")').fetchall()
    if not columns:
        return (), (), ()
    lo, hi = connection.execute(
        f'SELECT (SELECT rowid FROM "{table}" ORDER BY rowid LIMIT 1),'
        f'(SELECT rowid FROM "{table}" ORDER BY rowid DESC LIMIT 1)'
    ).fetchone()
    if lo is None:
        return (), (), ()
    count_per_range = max(1, (rows + 2) // 3)
    starts = (lo, lo + (hi - lo) // 2, max(lo, hi - count_per_range + 1))
    by_rowid = {}
    for start in starts:
        for row in connection.execute(
            f'SELECT rowid,* FROM "{table}" WHERE rowid>=? ORDER BY rowid LIMIT ?',
            (start, count_per_range),
        ):
            by_rowid[row[0]] = row
    indexes = [row[0] for row in connection.execute(
        "SELECT sql FROM sqlite_master WHERE tbl_name=? AND type='index' AND sql IS NOT NULL ORDER BY name",
        (table,),
    )]
    primary_key = [col[1] for col in sorted(columns, key=lambda col: col[5]) if col[5]]
    if primary_key:
        key_columns = ", ".join(f'"{name}"' for name in primary_key)
        indexes.append(f'CREATE UNIQUE INDEX "{table}_source_primary_key" ON "{table}" ({key_columns})')
    return tuple(col[1] for col in columns), tuple(by_rowid[k] for k in sorted(by_rowid)[:rows]), tuple(indexes)


def write_sqlite(path, table, columns, rows, indexes):
    with closing(sqlite3.connect(path)) as db, db:
        # STRICT ANY preserves the supplied SQLite type, including exact fallback text.
        fields = ", ".join(f'"{c}" ANY' for c in columns)
        db.execute(f'CREATE TABLE "{table}" (source_rowid INTEGER PRIMARY KEY, {fields}) STRICT')
        placeholders = ",".join("?" for _ in range(len(columns) + 1))
        db.executemany(f'INSERT INTO "{table}" VALUES ({placeholders})', rows)
        for index in indexes:
            db.execute(index)
        result = db.execute(f'SELECT * FROM "{table}" ORDER BY source_rowid').fetchall()
    return result


def write_parquet(path, names, records, kinds):
    import pyarrow as pa
    import pyarrow.parquet as pq

    fields = {}
    for name, values in zip(names, zip(*records, strict=True), strict=True):
        if name in kinds:
            fields[name] = pa.array([v if type(v) is int else None for v in values], type=pa.int64())
            fields[name + "__text"] = pa.array([v if isinstance(v, str) else None for v in values], type=pa.string())
        else:
            fields[name] = pa.array(values)
    pq.write_table(pa.table(fields), path, compression="zstd")
    stored = pq.read_table(path).to_pydict()
    decoded_columns = []
    for name in names:
        column = stored[name]
        if name in kinds:
            column = [i if i is not None else s for i, s in zip(column, stored[name + "__text"], strict=True)]
        decoded_columns.append(column)
    return list(zip(*decoded_columns, strict=True))


def benchmark_table(directory, connection, table, rows, scale, parquet):
    columns, original, indexes = sample_table(connection, table, rows)
    if not original:
        return None
    names = ("source_rowid", *columns)
    types = TABLES[table]
    kinds = {name: "time" for name in types["timestamps"] if name in columns}
    kinds.update({name: "decimal" for name in types["scaled"] if name in columns})
    scales = {
        name: scale if scale is not None else infer_decimal_scale(row[i] for row in original)
        for i, name in enumerate(names) if kinds.get(name) == "decimal"
    }
    packed = [
        tuple(encode(v, kinds[n], scales.get(n, 0)) if n in kinds else v for n, v in zip(names, row, strict=True))
        for row in original
    ]
    baseline_path = directory / f"{table}-baseline.db"
    compact_path = directory / f"{table}-compact.db"
    if write_sqlite(baseline_path, table, columns, original, indexes) != list(original):
        raise ValueError(f"{table} baseline SQLite changed a value")
    formats = {
        "sqlite_integer": (compact_path, write_sqlite(compact_path, table, columns, packed, indexes)),
    }
    if parquet:
        parquet_path = directory / f"{table}.parquet"
        formats["parquet_zstd"] = (parquet_path, write_parquet(parquet_path, names, packed, kinds))
    baseline_bytes = baseline_path.stat().st_size
    report = {
        "rows": len(original),
        "first_rowid": original[0][0],
        "last_rowid": original[-1][0],
        "sqlite_indexes": len(indexes),
        "sqlite_baseline_bytes": baseline_bytes,
        "decimal_scales": scales,
        "integer_fields": kinds,
        "text_fallbacks": {
            n: sum(isinstance(row[i], str) for row in packed)
            for i, n in enumerate(names) if n in kinds
        },
        "source_row_sha256": hashlib.sha256(json.dumps(original, ensure_ascii=False).encode()).hexdigest(),
    }
    for label, (path, records) in formats.items():
        decoded = [
            tuple(decode(v, kinds[n], scales.get(n, 0)) if n in kinds else v for n, v in zip(names, row, strict=True))
            for row in records
        ]
        if decoded != list(original):
            raise ValueError(f"{table} {label} failed exact ordered row comparison")
        report[label] = {
            "bytes": path.stat().st_size,
            "saved_pct": round(100 * (1 - path.stat().st_size / baseline_bytes), 1),
            "exact_ordered_rows": True,
        }
    return report


def checked_hash(digest, row):
    digest.update(json.dumps(row, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode())
    digest.update(b"\n")


def migrate_table(source, destination, table, scale, start_rowid, end_rowid):
    """Write a compact range and verify every decoded row against the source."""
    columns, sample, indexes = sample_table(source, table, 30000)
    if not sample:
        raise ValueError(f"No source rows available for {table}")
    names = ("source_rowid", *columns)
    spec = TABLES[table]
    kinds = {name: "time" for name in spec["timestamps"] if name in columns}
    kinds.update({name: "decimal" for name in spec["scaled"] if name in columns})
    scales = {
        name: scale if scale is not None else infer_decimal_scale(row[i] for row in sample)
        for i, name in enumerate(names) if kinds.get(name) == "decimal"
    }
    definitions = ", ".join(f'"{c}" ANY' for c in columns)
    destination.execute(f'CREATE TABLE "{table}" (source_rowid INTEGER PRIMARY KEY, {definitions}) STRICT')
    marks = ",".join("?" for _ in names)
    values = source.execute(
        f'SELECT rowid,* FROM "{table}" WHERE rowid BETWEEN ? AND ? ORDER BY rowid',
        (start_rowid, end_rowid),
    )
    expected = hashlib.sha256()
    count = 0
    while batch := values.fetchmany(8192):
        for row in batch:
            checked_hash(expected, row)
        destination.executemany(f'INSERT INTO "{table}" VALUES ({marks})', [
            tuple(encode(v, kinds[n], scales.get(n, 0)) if n in kinds else v
                  for n, v in zip(names, row, strict=True))
            for row in batch
        ])
        count += len(batch)
    if not count:
        raise ValueError(f"No rows found in the selected {table} range")
    for sql in indexes:
        destination.execute(sql)
    actual = hashlib.sha256()
    for row in destination.execute(f'SELECT * FROM "{table}" ORDER BY source_rowid'):
        checked_hash(actual, tuple(decode(v, kinds[n], scales.get(n, 0)) if n in kinds else v
                                  for n, v in zip(names, row, strict=True)))
    if actual.digest() != expected.digest():
        raise ValueError(f"Decoded {table} rows did not match the source")
    return {
        "rows": count, "sha256": actual.hexdigest(), "integer_fields": kinds, "decimal_scales": scales,
        "sqlite_indexes": len(indexes),
    }


def migrate_market_snapshot(db, output_dir, tables, scale, start_rowid, end_rowid):
    # A new directory keeps partial output separate. The manifest is emitted only after verification.
    output_dir.mkdir(exist_ok=False)
    target_path = output_dir / "market-compact.db"
    with (
        closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as source,
        closing(sqlite3.connect(target_path)) as destination,
    ):
        source.execute("BEGIN")
        # This is isolated build output. SQLite can roll back a failed batch in memory.
        destination.execute("PRAGMA journal_mode=MEMORY")
        with destination:
            results = {
                table: migrate_table(source, destination, table, scale, start_rowid, end_rowid)
                for table in tables
            }
        check = destination.execute("PRAGMA quick_check").fetchall()
        if check != [("ok",)]:
            raise ValueError(f"Compact SQLite quick_check failed: {check}")
    manifest = {
        "schema": "market-compact-snapshot/1",
        "source": str(db.resolve()),
        "rowid_bounds": [start_rowid, end_rowid],
        "tables": results,
        "compact_bytes": target_path.stat().st_size,
        "quick_check": "ok",
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


@contextmanager
def open_compact_replay(output_dir, instrument_db):
    """Expose compact rows through the existing read-only replay SQL interface."""
    manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("schema") != "market-compact-snapshot/1" or manifest.get("quick_check") != "ok":
        raise ValueError("A verified compact snapshot manifest is required")
    compact = (output_dir / "market-compact.db").resolve().as_uri() + "?mode=ro"
    instruments = instrument_db.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(":memory:", uri=True)) as connection:
        connection.execute("ATTACH DATABASE ? AS compact", (compact,))
        connection.execute("ATTACH DATABASE ? AS catalog", (instruments,))
        connection.create_function("decode_market_value", 3, decode, deterministic=True)
        connection.execute("CREATE TEMP VIEW instruments AS SELECT * FROM catalog.instruments")
        for table in set(manifest["tables"]) & set(BENCHMARK_TABLES):
            fields = manifest["tables"][table]
            kinds = fields["integer_fields"]
            scales = fields["decimal_scales"]
            projection = ["source_rowid AS rowid"]
            for column in connection.execute(f'PRAGMA compact.table_info("{table}")'):
                name = column[1]
                if name == "source_rowid":
                    continue
                quoted = '"' + name.replace('"', '""') + '"'
                kind = kinds.get(name)
                if kind in {"time", "decimal"}:
                    scale = int(scales.get(name, 0))
                    projection.append(f"decode_market_value({quoted}, '{kind}', {scale}) AS {quoted}")
                else:
                    projection.append(quoted)
            connection.execute(f'CREATE TEMP VIEW "{table}" AS SELECT {", ".join(projection)} FROM compact."{table}"')
        connection.execute("PRAGMA query_only=ON")
        yield connection


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--rows", type=int, default=30_000)
    parser.add_argument(
        "--scale", type=int, choices=range(MAX_DECIMAL_SCALE + 1),
        help="use one fixed decimal scale instead of inferring it for each column",
    )
    parser.add_argument("--parquet", action="store_true", help="also measure Parquet ZSTD (requires pyarrow)")
    parser.add_argument("--output-dir", type=Path, help="retain the verified sample and its manifest in a new directory")
    parser.add_argument("--migrate", action="store_true", help="build a verified compact SQLite copy")
    parser.add_argument("--table", action="append", choices=BENCHMARK_TABLES, help="select tables for --migrate")
    parser.add_argument("--first-rowid", type=int, default=1)
    parser.add_argument("--last-rowid", type=int, default=INT64_MAX)
    args = parser.parse_args(argv)
    if args.rows < 3 or not args.db.is_file():
        parser.error("--rows must be at least three and --db must exist")
    if args.migrate:
        if not args.output_dir or args.parquet or not 1 <= args.first_rowid <= args.last_rowid <= INT64_MAX:
            parser.error("--migrate requires --output-dir, valid rowid bounds, and SQLite output")
        if args.last_rowid == INT64_MAX and any(part.casefold() == "live" for part in args.db.resolve().parts):
            parser.error("Use an isolated snapshot for a full migration, or specify an explicit rowid range")
        result = migrate_market_snapshot(
            args.db, args.output_dir, tuple(dict.fromkeys(args.table or BENCHMARK_TABLES)),
            args.scale, args.first_rowid, args.last_rowid,
        )
        print(json.dumps(result, indent=2))
        return
    output = args.output_dir.resolve() if args.output_dir else None
    if output is not None:
        output.mkdir(exist_ok=False)
    with (
        (nullcontext(output) if output else tempfile.TemporaryDirectory(prefix="trade-market-layout-")) as directory,
        closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as source,
    ):
        source.execute("BEGIN")
        report = {
            name: benchmark_table(Path(directory), source, name, args.rows, args.scale, args.parquet)
            for name in BENCHMARK_TABLES
        }
    if output is not None:
        manifest = {"schema": "market-storage-sample/2", "source": str(args.db.resolve()), "tables": report}
        (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
