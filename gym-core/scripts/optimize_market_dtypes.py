"""Staged dtype migration for the market journal (text -> int64).

Stage 1: add int64 shadow columns alongside the existing TEXT columns.
Stage 2: backfill them and prove value-for-value equality; report measured bytes.

The TEXT columns are NOT dropped here. Stage 3 (switch readers in
``gym.adapters.store`` / ``gym.adapters.candle_reader``) and stage 4 (drop the
TEXT columns + VACUUM) are separate, reversible steps.

Rules that make this exact rather than approximate:
  * timestamps -> INTEGER microseconds since the Unix epoch, computed with
    integer arithmetic (no float path anywhere).
  * money and quantities -> INTEGER scaled by 10**8 ("quanta"). The venue itself
    advertises ``baseAssetPrecision: 8``, so this is the full precision it
    reports. A value that needs more precision raises instead of rounding.
  * enum columns (``flags``, ``clock_status``, ``aggressor``, ``resolution``) are
    reported but not converted yet: their dictionaries must be enumerated first.

Usage:
    python gym-core/scripts/optimize_market_dtypes.py plan --db <path>
    python gym-core/scripts/optimize_market_dtypes.py sample --db <path> --rows 5000
    python gym-core/scripts/optimize_market_dtypes.py migrate --db <path> --apply
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
SCALE_DIGITS = 8
SCALE_FACTOR = Decimal(10) ** SCALE_DIGITS
INT64_MIN = -(2**63)
INT64_MAX = 2**63 - 1

TABLES: dict[str, dict[str, tuple[str, ...]]] = {
    "book_top": {
        "timestamps": ("ts_event", "ts_avail", "ts_pub", "ts_recv"),
        "scaled": ("bid", "ask", "bid_qty", "ask_qty"),
        "enums": ("flags", "clock_status"),
    },
    "trades": {
        "timestamps": ("ts_event", "ts_avail", "ts_pub", "ts_recv"),
        "scaled": ("price", "qty"),
        "enums": ("aggressor", "clock_status"),
    },
    "venue_candles": {
        "timestamps": ("t", "fetched_at"),
        "scaled": ("o", "h", "l", "c", "v"),
        "enums": ("resolution",),
    },
    "candle_vintages": {
        "timestamps": ("t", "fetched_at"),
        "scaled": ("o", "h", "l", "c", "v"),
        "enums": ("resolution",),
    },
    "instrument_specs": {
        "timestamps": ("valid_from", "valid_to"),
        "scaled": (),
        "enums": (),
    },
}


class ConversionError(RuntimeError):
    """A stored value cannot be represented exactly in the target dtype."""


def to_microseconds(text: str | None) -> int | None:
    if text is None:
        return None
    raw = text.strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        moment = datetime.fromisoformat(raw)
    except ValueError as exc:  # pragma: no cover - defensive
        raise ConversionError(f"unparseable timestamp {text!r}") from exc
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    delta = moment - EPOCH
    return (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds


def from_microseconds(value: int) -> datetime:
    return EPOCH + timedelta(microseconds=value)


def to_quanta(text: str | None) -> int | None:
    if text is None:
        return None
    raw = text.strip()
    if not raw:
        return None
    try:
        amount = Decimal(raw)
    except InvalidOperation as exc:
        raise ConversionError(f"unparseable decimal {text!r}") from exc
    if not amount.is_finite() or abs(amount) > Decimal(INT64_MAX + 1):
        raise ConversionError("a finite, in-range amount is required")
    if amount and amount.adjusted() < -SCALE_DIGITS:
        raise ConversionError(f"value {text!r} needs more than {SCALE_DIGITS} decimal places")
    scaled = Fraction(amount) * int(SCALE_FACTOR)
    if scaled.denominator != 1:
        raise ConversionError(
            f"value {text!r} needs more than {SCALE_DIGITS} decimal places"
        )
    quanta = int(scaled)
    if not INT64_MIN <= quanta <= INT64_MAX:
        raise ConversionError(f"value {text!r} overflows int64 at scale 1e8")
    return quanta


def from_quanta(value: int) -> Decimal:
    return Decimal(value) / SCALE_FACTOR


def target_columns(table: str) -> list[tuple[str, str, str]]:
    """(source column, new column, kind) for one table."""
    spec = TABLES[table]
    out = [(c, f"{c}_us", "ts") for c in spec["timestamps"]]
    out.extend((c, f"{c}_q", "quanta") for c in spec["scaled"])
    return out


def has_column(conn: sqlite3.Connection, table: str, column: str) -> bool:
    rows = conn.execute(f'PRAGMA table_info("{table}")').fetchall()
    return any(row[1] == column for row in rows)


def existing_tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()
    return {row[0] for row in rows}


def row_estimate(conn: sqlite3.Connection, table: str) -> int:
    try:
        row = conn.execute(
            "SELECT stat FROM sqlite_stat1 WHERE tbl = ? LIMIT 1", (table,)
        ).fetchone()
    except sqlite3.OperationalError:  # ANALYZE has never run on this database
        row = None
    if row and row[0]:
        try:
            return int(str(row[0]).split()[0])
        except (ValueError, IndexError):
            pass
    return int(conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0])


def measure_text_bytes(
    conn: sqlite3.Connection, table: str, column: str, sample: int
) -> tuple[float, int]:
    """Mean stored byte length of one TEXT column over a bounded sample."""
    row = conn.execute(
        f'SELECT AVG(LENGTH("{column}")), COUNT("{column}") FROM '
        f'(SELECT "{column}" FROM "{table}" LIMIT {int(sample)})'
    ).fetchone()
    if not row or row[0] is None:
        return 0.0, 0
    return float(row[0]), int(row[1] or 0)


def plan(db: Path, sample: int) -> dict:
    conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        present = existing_tables(conn)
        report: dict = {"db": str(db), "tables": {}}
        total_saving = 0.0
        for table in TABLES:
            if table not in present:
                continue
            rows = row_estimate(conn, table)
            entry: dict = {"rows": rows, "columns": {}, "enum_pending": list(TABLES[table]["enums"])}
            saving = 0.0
            for source, target, kind in target_columns(table):
                if not has_column(conn, table, source):
                    continue
                if has_column(conn, table, target):
                    entry["columns"][source] = {"already_converted": True}
                    continue
                mean_text, seen = measure_text_bytes(conn, table, source, sample)
                delta = max(0.0, mean_text - 8.0) * rows
                entry["columns"][source] = {
                    "target": target,
                    "kind": kind,
                    "mean_text_bytes": round(mean_text, 2),
                    "sampled": seen,
                    "projected_saving_bytes": int(delta),
                }
                saving += delta
            entry["projected_saving_bytes"] = int(saving)
            total_saving += saving
            report["tables"][table] = entry
        report["projected_saving_gib"] = round(total_saving / 1024**3, 3)
        return report
    finally:
        conn.close()


def convert_table(
    conn: sqlite3.Connection, table: str, batch: int, verify: bool
) -> dict:
    columns = [column for column in target_columns(table) if has_column(conn, table, column[0])]
    if not columns:
        return {"table": table, "rows": 0, "columns": 0}

    for _source, target, _kind in columns:
        if not has_column(conn, table, target):
            conn.execute(f'ALTER TABLE "{table}" ADD COLUMN "{target}" INTEGER')
    conn.commit()

    sources = [c[0] for c in columns]
    targets = [c[1] for c in columns]
    select_sql = (
        f'SELECT rowid, {", ".join(chr(34) + c + chr(34) for c in sources)} '
        f'FROM "{table}" WHERE rowid BETWEEN ? AND ? ORDER BY rowid'
    )
    update_sql = (
        f'UPDATE "{table}" SET '
        + ", ".join(f'"{t}" = ?' for t in targets)
        + " WHERE rowid = ?"
    )
    check_sql = (
        f'SELECT {", ".join(chr(34) + t + chr(34) for t in targets)} '
        f'FROM "{table}" WHERE rowid = ?'
    )

    low, high = conn.execute(f'SELECT MIN(rowid), MAX(rowid) FROM "{table}"').fetchone()
    processed = 0
    text_bytes = 0
    quanta_rows = 0
    while low is not None and high is not None and low <= high:
        window_high = low + batch - 1
        rows = conn.execute(select_sql, (low, window_high)).fetchall()
        updates = []
        for row in rows:
            rowid = row[0]
            converted = []
            for index, (source, _target, kind) in enumerate(columns):
                raw = row[index + 1]
                try:
                    value = to_microseconds(raw) if kind == "ts" else to_quanta(raw)
                except ConversionError as exc:
                    raise ConversionError(
                        f"{table}.{source} rowid {rowid}: {exc}"
                    ) from exc
                text_bytes += len(raw) if raw is not None else 0
                converted.append(value)
            updates.append(tuple(converted) + (rowid,))
            quanta_rows += 1
        conn.executemany(update_sql, updates)
        conn.commit()

        if verify and rows:
            for row, update in zip(rows, updates, strict=True):
                rowid = update[-1]
                stored = conn.execute(check_sql, (rowid,)).fetchone()
                for index, (_source, _target, kind) in enumerate(columns):
                    original = row[index + 1]
                    expected = to_microseconds(original) if kind == "ts" else to_quanta(original)
                    if stored[index] != expected:
                        raise ConversionError(
                            f"{table} rowid {rowid} column {_source}: "
                            f"{stored[index]!r} != {expected!r}"
                        )
        processed += len(rows)
        low = window_high + 1

    int_bytes = processed * 8 * len(columns)
    return {
        "table": table,
        "rows": processed,
        "columns": len(columns),
        "text_bytes": text_bytes,
        "int_bytes": int_bytes,
        "saving_bytes": text_bytes - int_bytes,
        "verified": bool(verify),
    }


def migrate(db: Path, batch: int, verify: bool) -> dict:
    conn = sqlite3.connect(str(db))
    try:
        present = existing_tables(conn)
        results = []
        for table in TABLES:
            if table in present:
                results.append(convert_table(conn, table, batch, verify))
        return {"db": str(db), "results": results}
    finally:
        conn.close()


def sample_run(db: Path, rows: int, verify: bool) -> dict:
    """Prove the mechanism on a bounded copy; never writes to the source DB."""
    out = Path(tempfile.mkdtemp(prefix="dtype-sample-")) / "sample.db"
    source = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    target = sqlite3.connect(str(out))
    try:
        present = existing_tables(source)
        copied = []
        for table in TABLES:
            if table not in present:
                continue
            columns = [
                row[1] for row in source.execute(f'PRAGMA table_info("{table}")')
            ]
            column_list = ", ".join(f'"{c}"' for c in columns)
            placeholders = ", ".join("?" for _ in columns)
            target.execute(f'CREATE TABLE "{table}" ({column_list})')
            data = source.execute(
                f'SELECT {column_list} FROM "{table}" LIMIT {int(rows)}'
            ).fetchall()
            target.executemany(
                f'INSERT INTO "{table}" ({column_list}) VALUES ({placeholders})',
                data,
            )
            copied.append(table)
        target.commit()
        before = out.stat().st_size
        results = [convert_table(target, t, batch=rows, verify=verify) for t in copied]
        sizes = {}
        for table in copied:
            sizes[table] = target.execute(
                f'SELECT COUNT(*) FROM "{table}"'
            ).fetchone()[0]
        return {
            "source": str(db),
            "copy": str(out),
            "copy_bytes": out.stat().st_size,
            "copy_bytes_before_shadow_columns": before,
            "results": results,
            "row_counts": sizes,
        }
    finally:
        source.close()
        target.close()


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("plan", "sample", "migrate"))
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--rows", type=int, default=5000, help="sample mode row cap per table")
    parser.add_argument("--batch", type=int, default=20000, help="rows per write transaction")
    parser.add_argument("--sample", type=int, default=50000, help="plan mode measurement sample")
    parser.add_argument("--apply", action="store_true", help="migrate mode: really write")
    parser.add_argument("--no-verify", action="store_true")
    args = parser.parse_args(argv)
    if min(args.rows, args.batch, args.sample) < 1:
        parser.error("row, batch, and sample counts must be positive")

    if not args.db.exists():
        print(json.dumps({"error": f"missing database: {args.db}"}), file=sys.stderr)
        return 2

    verify = not args.no_verify
    if args.mode == "plan":
        result = plan(args.db, args.sample)
    elif args.mode == "sample":
        result = sample_run(args.db, args.rows, verify)
    else:
        if not args.apply:
            print(
                json.dumps(
                    {
                        "error": "migrate writes in place; pass --apply and a database "
                        "copy, not the live journal"
                    }
                ),
                file=sys.stderr,
            )
            return 2
        if "live" in (part.casefold() for part in args.db.resolve().parts):
            parser.error("migrate requires an isolated copy outside the live store")
        result = migrate(args.db, args.batch, verify)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
