"""Verify an exact Parquet market partition against ordinary TradingGYM paper replay."""

import argparse
import hashlib
import json
import shutil
import tempfile
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from gym.adapters.compact_market import unpack_sql
from gym.adapters.market_history import (
    CATALOG,
    CATALOG_DDL,
    COLD_TABLES,
    decode_batch,
    encode_batch,
    parquet_schema,
    partition_file,
)
from gym.adapters.store import MarketDB
from gym.domain.model import iso
from gym.services.data_portal import DataPortal
from gym.services.paper import paper

TABLES = {
    "book_top": (unpack_sql("ts_avail"), "rowid"),
    "trades": (unpack_sql("ts_avail"), "rowid"),
    "candle_vintages": ("t", "resolution,t,fetched_at"),
    "venue_candles": ("t", "resolution,t"),
}
PAGE_ROWS = 32_768


def _update_digest(check, rows):
    for row in rows:
        check.update(json.dumps(row, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode())
        check.update(b"\n")


def _layout(connection, table):
    packed = "packed_" + table
    fields = connection.execute(f"PRAGMA table_info({packed})").fetchall()
    if not fields:
        raise ValueError(f"{packed} requires the compact SQLite schema")
    ddl = connection.execute(
        "SELECT sql FROM sqlite_schema WHERE tbl_name=? AND type IN ('table','index') "
        "AND sql IS NOT NULL ORDER BY type DESC,name",
        (packed,),
    ).fetchall()
    view, = connection.execute("SELECT sql FROM sqlite_schema WHERE type='view' AND name=?", (table,)).fetchone()
    return fields, [statement for statement, in ddl], view


def _rows(connection, table, instrument, start, end):
    stamp, keys = TABLES[table]
    packed = f"packed_{table}"
    if keys == "rowid":
        where = f"instrument_id=? AND {stamp}>=? AND {stamp}<?"
        with closing(connection.execute(f"SELECT max(rowid) FROM {packed}")) as query:
            high, = query.fetchone()
        if high is None:
            return
        last, last_stamp = 0, start
        while True:
            # Release the live snapshot before Parquet compression and verification.
            with closing(connection.execute(
                f"SELECT {stamp},* FROM {packed} WHERE {where} AND rowid<=? "
                f"AND {stamp}>=? AND ({stamp},rowid)>(?,?) ORDER BY {stamp},rowid LIMIT ?",
                (instrument, start, end, high, last_stamp, last_stamp, last, PAGE_ROWS),
            )) as query:
                page = query.fetchall()
            if not page:
                break
            last_stamp, last, *_ = page[-1]
            yield [row[1:] for row in page]
    else:
        resolution = None
        while True:
            clause = " AND resolution>?" if resolution is not None else ""
            params = (instrument, resolution) if resolution is not None else (instrument,)
            with closing(connection.execute(
                f"SELECT min(resolution) FROM {packed} WHERE instrument_id=?{clause}", params,
            )) as query:
                resolution, = query.fetchone()
            if resolution is None:
                break
            yield from _candle_pages(connection, table, instrument, resolution, start, end)


def _candle_pages(connection, table, instrument, resolution, start, end):
    revision = table == "candle_vintages"
    key = "t,fetched_at" if revision else "t"
    seek = "(t,fetched_at)>(?,?)" if revision else "t>?"
    last = ()
    while True:
        suffix = " AND " + seek if last else ""
        with closing(connection.execute(
            f"SELECT * FROM packed_{table} WHERE instrument_id=? AND resolution=? AND t>=? AND t<?"
            f"{suffix} ORDER BY {key} LIMIT ?",
            (instrument, resolution, last[0] if last else start, end, *last, PAGE_ROWS),
        )) as query:
            page = query.fetchall()
        if not page:
            return
        last = (page[-1][2], page[-1][-1]) if revision else (page[-1][2],)
        yield page


def _copy_context(source, target, instrument):
    for table in ("instruments", "instrument_specs", "regime_events", "quality_events"):
        scoped = "" if table in ("regime_events", "quality_events") else " WHERE instrument_id=?"
        columns = ["rowid", *[row[1] for row in target.execute(f"PRAGMA table_info({table})")]]
        if "seq" in columns:
            columns.remove("rowid")  # The INTEGER PRIMARY KEY already aliases rowid.
        markers = ",".join("?" for _ in columns)
        with closing(source.execute(f"SELECT {','.join(columns)} FROM {table}{scoped}",
                                    (instrument,) if scoped else ())) as query:
            rows = query.fetchall()
        target.executemany(f"INSERT INTO {table}({','.join(columns)}) VALUES({markers})", rows)


def _used_bytes(connection):
    pages, = connection.execute("PRAGMA page_count").fetchone()
    unused, = connection.execute("PRAGMA freelist_count").fetchone()
    size, = connection.execute("PRAGMA page_size").fetchone()
    return (pages - unused) * size


def _test_rows(source, restored, symbol, start, end):
    original, reconstructed = DataPortal(source), DataPortal(restored)
    def available(portal):
        try:
            return portal.trades_by_availability(symbol, start, end - timedelta(microseconds=1))
        except ValueError as error:
            return str(error)

    original_trades = available(original)
    if original_trades != available(reconstructed):
        raise ValueError("trade availability replay differs")
    for resolution in ("1min", "1h", "1d"):
        for cutoff in (start + (end - start) / 2, end):
            if original.venue_candles(symbol, resolution, start, end, as_of=cutoff) != (
                reconstructed.venue_candles(symbol, resolution, start, end, as_of=cutoff)
            ):
                raise ValueError(f"candle revision replay differs: {resolution} as of {cutoff}")
    expected = paper(source, symbol, start, end, fast=2, slow=5)
    actual = paper(restored, symbol, start, end, fast=2, slow=5)
    if actual != expected:
        raise ValueError("paper replay differs")
    return {
        "run_id": actual["run_id"], "outputs_digest": actual["outputs_digest"],
        "decisions": len(actual["result"]["decisions"]), "fills": actual["result"]["fills"],
        "end": actual["result"]["end"], "venue_stop_trade_gate": original_trades if isinstance(original_trades, str) else "passed",
    }


def _verify_cold_reader(source, restored, restored_path, output, receipt, symbol, start, end):
    partition = hashlib.sha256(f"{receipt['instrument']} {receipt['from']} {receipt['to']}".encode()).hexdigest()[:16]
    restored.c.execute(CATALOG_DDL)
    restored.c.execute("BEGIN")
    for table in COLD_TABLES:
        dst = partition_file(restored_path.parent, partition, table)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(output / (table + ".parquet"), dst)
        entry = receipt["tables"][table]
        restored.c.execute(f"DELETE FROM packed_{table}")
        restored.c.execute(
            f"INSERT INTO {CATALOG} VALUES (?,?,?,?,?,?,?,?)",
            (partition, table, receipt["instrument"], receipt["from"], receipt["to"], entry["rows"], entry["sha256"], None),
        )
    restored.c.commit()
    cold = MarketDB(restored_path, readonly=True)
    with closing(cold.c):
        if cold.c.execute("SELECT COUNT(*) FROM main.book_top").fetchone()[0]:
            raise ValueError("the cold-reader fixture still contains its SQLite quotes")
        for table in COLD_TABLES:
            count, = cold.c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
            if count != receipt["tables"][table]["rows"]:
                raise ValueError(f"the cold reader omitted rows from {table}")
        return _test_rows(source, cold, symbol, start, end)


def verify(db_file, day, symbol, output):
    import pyarrow as pa
    import pyarrow.parquet as pq

    start = datetime.combine(day, datetime.min.time(), tzinfo=UTC)
    end = start + timedelta(days=1)
    instrument = "wallex:" + symbol
    source = MarketDB(db_file, readonly=True)
    output.mkdir(parents=True, exist_ok=False)
    receipt = {"schema": "tradinggym-market-parquet/1", "instrument": instrument,
               "from": iso(start), "to": iso(end), "tables": {}}
    with closing(source.c), tempfile.TemporaryDirectory(prefix="tradinggym-parquet-replay-") as work:
        baseline_path, restored_path = (Path(work) / name for name in ("sqlite.db", "restored.db"))
        baseline, restored = MarketDB(baseline_path), MarketDB(restored_path)
        with closing(baseline.c), closing(restored.c):
            _copy_context(source.c, restored.c, instrument)
            for table in TABLES:
                packed = "packed_" + table
                fields, ddl, view = _layout(source.c, table)
                schema = parquet_schema(fields, pa)
                path = output / (table + ".parquet")
                insert = f"INSERT INTO {packed} VALUES ({','.join('?' for _ in fields)})"
                for con in (baseline.c, restored.c):
                    con.execute(f"DROP TABLE {table}")
                before = _used_bytes(baseline.c)
                for con in (baseline.c, restored.c):
                    con.execute(ddl[0])
                    con.execute("BEGIN")
                original_hash = hashlib.sha256()
                count = 0
                with pq.ParquetWriter(path, schema, compression="zstd", compression_level=6) as writer:
                    for rows in _rows(source.c, table, instrument, iso(start), iso(end)):
                        _update_digest(original_hash, rows)
                        baseline.c.executemany(insert, rows)
                        writer.write_table(encode_batch(rows, fields, schema, pa))
                        count += len(rows)
                decoded_hash = hashlib.sha256()
                decoded = 0
                for batch in pq.ParquetFile(path).iter_batches(batch_size=PAGE_ROWS):
                    rows = list(decode_batch(batch, fields))
                    _update_digest(decoded_hash, rows)
                    restored.c.executemany(insert, rows)
                    decoded += len(rows)
                if decoded != count or decoded_hash.digest() != original_hash.digest():
                    raise ValueError(f"Parquet round trip differs for {table}")
                for con in (baseline.c, restored.c):
                    for statement in ddl[1:]:
                        con.execute(statement)
                    con.execute(view)
                    con.commit()
                indexed_bytes = _used_bytes(baseline.c) - before
                receipt["tables"][table] = {"rows": count, "sha256": decoded_hash.hexdigest(),
                                            "sqlite_bytes": indexed_bytes, "parquet_bytes": path.stat().st_size}
            receipt["paper"] = _test_rows(source, restored, symbol, start, end)
            receipt["cold_reader"] = _verify_cold_reader(source, restored, restored_path, output, receipt, symbol, start, end)
            receipt["sqlite_bytes"] = sum(record["sqlite_bytes"] for record in receipt["tables"].values())
            receipt["parquet_bytes"] = sum(record["parquet_bytes"] for record in receipt["tables"].values())
    (output / "verified.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def export_exact(db_file, start_day, end_day, instrument, output):
    """Export a follow-on partition, verifying every original typed value."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    start = iso(datetime.combine(start_day, datetime.min.time(), tzinfo=UTC))
    end = iso(datetime.combine(end_day, datetime.min.time(), tzinfo=UTC))
    if start >= end:
        raise ValueError("the market history interval must be nonempty")
    receipt = {"schema": "tradinggym-market-parquet/1", "instrument": instrument,
               "from": start, "to": end, "tables": {}, "verification": "exact-rows"}
    source = MarketDB(db_file, readonly=True, history=False)
    with closing(source.c):
        output.mkdir(parents=True, exist_ok=False)
        for table in COLD_TABLES:
            path = output / f"{table}.parquet"
            fields, _, _ = _layout(source.c, table)
            schema = parquet_schema(fields, pa)
            expected, actual = hashlib.sha256(), hashlib.sha256()
            count, decoded = 0, 0
            with pq.ParquetWriter(path, schema, compression="zstd", compression_level=6, write_page_checksum=True) as writer:
                for rows in _rows(source.c, table, instrument, start, end):
                    _update_digest(expected, rows)
                    writer.write_table(encode_batch(rows, fields, schema, pa))
                    count += len(rows)
            with pq.ParquetFile(path, page_checksum_verification=True) as stored:
                for batch in stored.iter_batches(batch_size=PAGE_ROWS):
                    _update_digest(actual, decode_batch(batch, fields))
                    decoded += batch.num_rows
            if count != decoded or expected.digest() != actual.digest():
                raise ValueError(f"{table} Parquet export differs from the original observations")
            receipt["tables"][table] = {"rows": count, "sha256": actual.hexdigest(), "parquet_bytes": path.stat().st_size}
    if not any(table["rows"] for table in receipt["tables"].values()):
        raise ValueError("no observations found to migrate in this interval")
    (output / "verified.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def export_batch(db_file, start, end, venue, output):
    """Prepare complete, idempotent partitions while the collector keeps writing."""
    first = iso(datetime.combine(start, datetime.min.time(), tzinfo=UTC))
    last = iso(datetime.combine(end, datetime.min.time(), tzinfo=UTC))
    if first >= last:
        raise ValueError("the market history interval must be nonempty")
    source = MarketDB(db_file, readonly=True, history=False)
    with closing(source.c):
        instruments = source.c.execute("SELECT instrument_id FROM instruments WHERE venue=? ORDER BY instrument_id",
                                       (venue,)).fetchall()
        enabled = [
            instrument for instrument, in instruments if any(
                source.c.execute(f"SELECT 1 FROM {table} WHERE instrument_id=? AND {stamp}>=? AND {stamp}<? LIMIT 1",
                                 (instrument, first, last)).fetchone()
                for table, stamp in COLD_TABLES.items()
            )
        ]
    output.mkdir(parents=True, exist_ok=True)
    stats = {"partitions": 0, "rows": 0, "parquet_bytes": 0}
    for instrument in enabled:
        key = hashlib.sha256(f"{instrument} {first} {last}".encode()).hexdigest()[:16]
        destination = output / key
        if destination.is_dir():
            receipt = json.loads((destination / "verified.json").read_text(encoding="utf-8"))
            if (receipt["instrument"], receipt["from"], receipt["to"]) != (instrument, first, last):
                raise ValueError(f"unrelated Parquet export already exists for {key}")
        else:
            with tempfile.TemporaryDirectory(prefix="stage-", dir=output) as staging:
                prepared = Path(staging) / key
                receipt = export_exact(db_file, start, end, instrument, prepared)
                prepared.rename(destination)
        stats["partitions"] += 1
        stats["rows"] += sum(row["rows"] for row in receipt["tables"].values())
        stats["parquet_bytes"] += sum(row["parquet_bytes"] for row in receipt["tables"].values())
        print(json.dumps({"completed": instrument, "scope": len(enabled), **stats}), flush=True)
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--day", type=date.fromisoformat, required=True)
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--until", type=date.fromisoformat, help="exclusive UTC date for a follow-on exact export")
    parser.add_argument("--instrument", help="venue-qualified instrument for an exact export")
    parser.add_argument("--venue", help="export all observed instruments from this venue when --until is specified")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.until and args.venue:
        result = export_batch(args.db, args.day, args.until, args.venue, args.output)
    elif args.until:
        result = export_exact(args.db, args.day, args.until, args.instrument or "wallex:" + args.symbol.upper(), args.output)
    else:
        result = verify(args.db, args.day, args.symbol.upper(), args.output)
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
