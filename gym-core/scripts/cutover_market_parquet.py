"""Install a verified Parquet partition during market-store maintenance."""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path

from gym.adapters.compact_market import unpack_sql
from gym.adapters.market_history import (
    CATALOG,
    CATALOG_DDL,
    COLD_TABLES,
    HISTORY_DIR,
    PENDING,
    TRADE_KEYS,
    TRADE_KEYS_DDL,
    TRADE_KEYS_TRIGGER,
    decode_batch,
    partition_file,
)
from gym.adapters.store import MIN_FREE_BYTES, MarketDB
from gym.domain.model import parse_ts
from scripts.verify_market_parquet import (
    TABLES,
    _layout,
    _update_digest,
    _used_bytes,
)


def _read_receipt(source):
    receipt = json.loads((source / "verified.json").read_text(encoding="utf-8"))
    if receipt.get("schema") != "tradinggym-market-parquet/1":
        raise ValueError("unknown Parquet receipt format")
    if receipt.get("verification") != "exact-rows" and (
        not receipt.get("paper") or receipt.get("cold_reader") != receipt["paper"]
    ):
        raise ValueError("the pilot partition must pass ordinary paper replay on the cold reader")
    instrument, start, end = (receipt[key] for key in ("instrument", "from", "to"))
    if not instrument or parse_ts(start) >= parse_ts(end):
        raise ValueError("invalid verified history scope")
    key = hashlib.sha256(f"{instrument} {start} {end}".encode()).hexdigest()[:16]
    return receipt, key, (instrument, start, end)


def _install_files(db_path, source, key):
    root = db_path.parent / HISTORY_DIR
    root.mkdir(exist_ok=True)
    if not (root / key).exists():
        with tempfile.TemporaryDirectory(prefix="stage-", dir=root) as staging:
            files = Path(staging) / key
            files.mkdir()
            for name in ("verified.json", *(f"{table}.parquet" for table in COLD_TABLES)):
                with (source / name).open("rb") as src, (files / name).open("xb") as dst:
                    shutil.copyfileobj(src, dst)
                    dst.flush()
                    os.fsync(dst.fileno())
            os.rename(files, root / key)


def _stored_pages(connection, db_path, key, table, *, fields=None):
    from pyarrow.parquet import ParquetFile

    if fields is None:
        fields, _, _ = _layout(connection, table)
    with ParquetFile(partition_file(db_path.parent, key, table)) as source:
        for batch in source.iter_batches(batch_size=8192):
            yield list(decode_batch(batch, fields))


def _fingerprint(pages):
    checksum = hashlib.sha256()
    count = 0
    for batch in pages:
        _update_digest(checksum, batch)
        count += len(batch)
    return count, checksum.hexdigest()


def _scope(table):
    return f"instrument_id=? AND {TABLES[table][0]}>=? AND {TABLES[table][0]}<?"


def _scope_count(connection, table, scope, *, packed=False):
    name = f"main.packed_{table}" if packed else f"main.{table}"
    if table != "candle_vintages":
        where = _scope(table) if packed else "instrument_id=? AND ts_avail>=? AND ts_avail<?"
        return connection.execute(f"SELECT count(*) FROM {name} WHERE {where}", scope).fetchone()[0]
    instrument, start, end = scope
    count, resolution = 0, ""
    while True:
        resolution, = connection.execute(
            "SELECT min(resolution) FROM main.packed_candle_vintages WHERE instrument_id=? AND resolution>?",
            (instrument, resolution),
        ).fetchone()
        if resolution is None:
            return count
        count += connection.execute(
            f"SELECT count(*) FROM {name} WHERE instrument_id=? AND resolution=? AND t>=? AND t<?",
            (instrument, resolution, start, end),
        ).fetchone()[0]


def _stage_expected(connection, db_path, key, table, entry, fields, scope):
    names = [name for _, name, _, *_ in fields]
    primary = sorted((order, name) for _, name, _, _, _, order in fields if order)
    keys = [name for _, name in primary]
    columns = ",".join(f'"{name}" {affinity}' for _, name, affinity, *_ in fields)
    connection.execute(f"CREATE TEMP TABLE verify_{table}({columns}, PRIMARY KEY({','.join(keys)})) STRICT, WITHOUT ROWID")
    insert = f"INSERT INTO temp.verify_{table} VALUES ({','.join('?' for _ in fields)})"
    checksum = hashlib.sha256()
    rows = 0
    for batch in _stored_pages(connection, db_path, key, table, fields=fields):
        _update_digest(checksum, batch)
        connection.executemany(insert, batch)
        rows += len(batch)
    if (rows, checksum.hexdigest()) != (entry["rows"], entry["sha256"]):
        raise ValueError(f"installed Parquet file differs for {table}")
    scoped, = connection.execute(
        f"SELECT count(*) FROM temp.verify_{table} WHERE {_scope(table)}", scope,
    ).fetchone()
    if scoped != rows:
        raise ValueError(f"Parquet observations fall outside the declared partition for {table}")
    last_fetch = None
    if table == "candle_vintages":
        last_fetch, = connection.execute("SELECT max(fetched_at) FROM temp.verify_candle_vintages").fetchone()
    return names, keys, last_fetch


def _replace(connection, key, scope, receipt, verified_layouts):
    instrument, start, end = scope
    if connection.execute(
        f"SELECT 1 FROM {CATALOG} WHERE instrument_id=? AND starts_at<? AND ends_at>? LIMIT 1",
        (instrument, end, start),
    ).fetchone():
        raise ValueError("existing cold history overlaps the requested partition")
    for table in COLD_TABLES:
        entry = receipt["tables"][table]
        wanted = (entry["rows"], entry["sha256"])
        names, keys, last_fetch = verified_layouts[table]
        matches = " AND ".join(f'p."{name}" IS v."{name}" AND typeof(p."{name}")=typeof(v."{name}")' for name in names)
        join_keys = " AND ".join(f'p."{name}"=v."{name}"' for name in keys)
        unchanged, = connection.execute(
            f"SELECT count(*) FROM temp.verify_{table} v CROSS JOIN main.packed_{table} p "
            f"WHERE {join_keys} AND {matches}",
        ).fetchone()
        present = _scope_count(connection, table, scope, packed=True)
        if unchanged != wanted[0] or present != wanted[0]:
            raise ValueError(f"{table} changed after the replay verification")
        if table in ("book_top", "trades"):
            maximum, = connection.execute(f"SELECT max(rowid) FROM packed_{table}").fetchone()
            covered, = connection.execute(f"SELECT max(rowid) FROM temp.verify_{table}").fetchone()
            if covered is not None and covered >= maximum:
                raise ValueError(f"the partition contains the latest {table} rowid")
        connection.execute(
            f"INSERT INTO {CATALOG} VALUES (?,?,?,?,?,?,?,?)",
            (key, table, *scope, *wanted, last_fetch),
        )
    trade_fields = ("instrument_id", "trade_id", "ts_event", "price", "qty", "aggressor")
    projection = ",".join(unpack_sql(name) for name in trade_fields)
    connection.execute(f"INSERT INTO {TRADE_KEYS} SELECT {projection} FROM temp.verify_trades WHERE trade_id IS NOT NULL")
    trigger, = connection.execute(
        "SELECT sql FROM sqlite_schema WHERE name='retain_candle_vintage' AND tbl_name='packed_candle_vintages'",
    ).fetchone()
    connection.execute("DROP TRIGGER retain_candle_vintage")
    for table in COLD_TABLES:
        keys = ",".join(verified_layouts[table][1])
        removed = connection.execute(
            f"DELETE FROM packed_{table} WHERE ({keys}) IN (SELECT {keys} FROM temp.verify_{table})",
        ).rowcount
        if removed != receipt["tables"][table]["rows"]:
            raise ValueError(f"unexpected deletion count for {table}")
    connection.execute(trigger)


def _verify_live_reader(db_path, scope, receipt):
    from gym.services.paper import paper

    instrument, start, end = scope
    venue, symbol = instrument.split(":", 1)
    market = MarketDB(db_path, readonly=True)
    with closing(market.c):
        for table, stamp in COLD_TABLES.items():
            bounds = f"instrument_id=? AND {stamp}>=? AND {stamp}<?"
            original = _scope_count(market.c, table, scope)
            restored, = market.c.execute(f"SELECT count(*) FROM cold_{table} WHERE {bounds}", scope).fetchone()
            if original or restored != receipt["tables"][table]["rows"]:
                raise ValueError(f"cutover observations differ for {table}")
        if receipt.get("verification") == "exact-rows":
            return None
        if venue != "wallex":
            raise ValueError("the pilot cold cutover receipt expects Wallex paper replay")
        run = paper(market, symbol, parse_ts(start), parse_ts(end), fast=2, slow=5)
        if (run["run_id"], run["outputs_digest"]) != (receipt["paper"]["run_id"], receipt["paper"]["outputs_digest"]):
            raise ValueError("paper replay differs after installing the partition")
        return run["outputs_digest"]


def restore(db_path, key):
    """Reinstate an installed partition without rebuilding or changing row identities."""
    db_path = db_path.resolve()
    with closing(sqlite3.connect(db_path, isolation_level=None, timeout=30)) as connection:
        connection.execute("BEGIN IMMEDIATE")
        try:
            if connection.execute(
                "SELECT 1 FROM sqlite_schema WHERE name=? AND type='table'", (PENDING,),
            ).fetchone() and connection.execute(
                f"SELECT 1 FROM {PENDING} WHERE partition_id=?", (key,),
            ).fetchone():
                raise ValueError("complete the ordered retirement before restoring its partition")
            records = connection.execute(
                f"SELECT table_name,observations,payload_hash FROM {CATALOG} WHERE partition_id=?", (key,),
            ).fetchall()
            if {record[0] for record in records} != COLD_TABLES.keys():
                raise ValueError("the complete cold partition is required to restore")
            for table, count, checksum in records:
                if _fingerprint(_stored_pages(connection, db_path, key, table)) != (count, checksum):
                    raise ValueError(f"cannot restore changed Parquet files for {table}")
                fields, _, _ = _layout(connection, table)
                statement = f"INSERT INTO packed_{table} VALUES ({','.join('?' for _ in fields)})"
                if table == "trades":
                    names = [entry[1] for entry in fields]
                    instrument, trade_id = names.index("instrument_id"), names.index("trade_id")
                for rows in _stored_pages(connection, db_path, key, table):
                    if table == "trades":
                        connection.executemany(
                            f"DELETE FROM {TRADE_KEYS} WHERE instrument_id=? AND trade_id=?",
                            [(row[instrument], row[trade_id]) for row in rows if row[trade_id] is not None],
                        )
                    connection.executemany(statement, rows)
            connection.execute(f"DELETE FROM {CATALOG} WHERE partition_id=?", (key,))
            connection.commit()
        except BaseException:
            connection.rollback()
            raise


def cutover(db_path, source, *, write_lock_seconds=None):
    """Publish files followed by an atomic SQLite catalog and row transition."""
    db_path = db_path.resolve(strict=True)
    receipt, key, scope = _read_receipt(source)
    _install_files(db_path, source, key)
    with closing(sqlite3.connect(db_path, isolation_level=None, timeout=30)) as connection:
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute("PRAGMA cache_size=-131072")
        files = {table: partition_file(db_path.parent, key, table) for table in COLD_TABLES}
        signatures = {table: _file_signature(path) for table, path in files.items()}
        fields = {table: _layout(connection, table)[0] for table in COLD_TABLES}
        connection.execute("BEGIN")
        try:
            verified_layouts = {table: _stage_expected(connection, db_path, key, table, receipt["tables"][table], fields[table], scope)
                                for table in COLD_TABLES}
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        before = _used_bytes(connection)
        connection.execute("BEGIN IMMEDIATE")
        deadline = time.monotonic() + write_lock_seconds if write_lock_seconds is not None else None
        if deadline is not None:
            connection.set_progress_handler(lambda: int(time.monotonic() >= deadline), 8192)
        try:
            connection.execute(CATALOG_DDL)
            connection.execute(TRADE_KEYS_DDL)
            connection.execute(TRADE_KEYS_TRIGGER)
            existing = connection.execute(
                f"SELECT table_name,observations,payload_hash FROM {CATALOG} WHERE partition_id=?", (key,),
            ).fetchall()
            if existing:
                expected = {(table, item["rows"], item["sha256"]) for table, item in receipt["tables"].items()
                            if table in COLD_TABLES}
                if set(existing) != expected:
                    raise ValueError("conflicting receipt for an installed partition")
                connection.set_progress_handler(None, 0)
                connection.commit()
                return {"partition": key, "already_installed": True}
            if receipt.get("verification") == "exact-rows" and not connection.execute(
                f"SELECT 1 FROM {CATALOG} LIMIT 1",
            ).fetchone():
                raise ValueError("install and verify the paper-replayed pilot partition before the follow-on export")
            if signatures != {table: _file_signature(path) for table, path in files.items()}:
                raise ValueError("a Parquet file changed during cutover")
            _replace(connection, key, scope, receipt, verified_layouts)
            connection.set_progress_handler(None, 0)
            connection.commit()
        except BaseException:
            connection.set_progress_handler(None, 0)
            connection.rollback()
            raise
        after = _used_bytes(connection)
    try:
        digest = _verify_live_reader(db_path, scope, receipt)
    except BaseException:
        restore(db_path, key)
        raise
    parquet_bytes = sum(partition_file(db_path.parent, key, table).stat().st_size for table in COLD_TABLES)
    return {"partition": key, "rows": {table: receipt["tables"][table]["rows"] for table in COLD_TABLES},
            "sqlite_used_bytes_before": before, "sqlite_used_bytes_after": after, "parquet_bytes": parquet_bytes,
            "outputs_digest": digest}


def _file_signature(path):
    stat = path.stat()
    return stat.st_ino, stat.st_mtime_ns, stat.st_size


def _wait_for_market_checkpoint(path):
    """Yield to the collector if archive work is retaining a large write log."""
    wal = path.with_name(path.name + "-wal")
    announced = False
    while True:
        try:
            retained = wal.stat().st_size
        except FileNotFoundError:
            return
        if retained < 2 * 1024**3:
            return
        if shutil.disk_usage(path.parent).free < MIN_FREE_BYTES:
            raise RuntimeError("market archive paused because the collector needs the remaining disk space")
        if not announced:
            print(json.dumps({"waiting_for_checkpoint_bytes": retained}), flush=True)
            announced = True
        time.sleep(2)


def reclaim_free_pages(db_path, *, step=512, write_lock_seconds=3.0):
    """Return free SQLite pages between short writer transactions."""
    path = db_path.resolve(strict=True)
    stats = {"released_pages": 0, "transactions": 0, "bytes_before": path.stat().st_size}
    largest_step = step
    last_progress = time.monotonic()
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, isolation_level=None, timeout=5)) as connection:
        if connection.execute("PRAGMA auto_vacuum").fetchone() != (2,):
            raise ValueError("the live database requires incremental auto-vacuum to return pages in place")
        connection.execute("PRAGMA synchronous=NORMAL")
        connection.execute("PRAGMA cache_size=-262144")
        connection.execute("CREATE TEMP TABLE vacuum_measurement(before INTEGER,after INTEGER)")
        page_size, = connection.execute("PRAGMA page_size").fetchone()
        while True:
            _wait_for_market_checkpoint(path)
            free, = connection.execute("PRAGMA freelist_count").fetchone()
            if not free:
                break
            started = time.monotonic()
            deadline = started + write_lock_seconds
            connection.set_progress_handler(lambda stop=deadline: int(time.monotonic() >= stop), 256)
            try:
                # sqlite3's cursor stops after the first page of this zero-column PRAGMA.
                # executescript drives the SQLite statement to completion within the bounded write transaction.
                connection.executescript(f"""
                    BEGIN IMMEDIATE;
                    DELETE FROM temp.vacuum_measurement;
                    INSERT INTO temp.vacuum_measurement(before) SELECT page_count FROM pragma_page_count;
                    PRAGMA incremental_vacuum({step});
                    UPDATE temp.vacuum_measurement SET after=(SELECT page_count FROM pragma_page_count);
                    COMMIT;
                """)
                connection.set_progress_handler(None, 0)
                before, after = connection.execute("SELECT before,after FROM temp.vacuum_measurement").fetchone()
                if before == after and connection.execute("PRAGMA freelist_count").fetchone() == (0,):
                    break
                if before <= after:
                    raise ValueError("SQLite did not return pages from its freelist")
                stats["released_pages"] += before - after
                stats["transactions"] += 1
                now = time.monotonic()
                if now - started < write_lock_seconds / 4:
                    step = min(largest_step, step * 2)
                if now - last_progress >= 10:
                    remaining, = connection.execute("PRAGMA freelist_count").fetchone()
                    print(json.dumps({"released_pages": stats["released_pages"], "remaining_pages": remaining,
                                      "next_step": step, "file_bytes": path.stat().st_size}), flush=True)
                    last_progress = now
            except BaseException as error:
                connection.set_progress_handler(None, 0)
                connection.rollback()
                code = getattr(error, "sqlite_errorcode", 0) & 0xFF
                if code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                    time.sleep(0.25)
                    continue
                if code == sqlite3.SQLITE_INTERRUPT and step > 1:
                    step = max(1, step // 2)
                    continue
                raise
            time.sleep(0.05)
    stats["released_bytes"] = stats["released_pages"] * page_size
    stats["bytes_at_return"] = path.stat().st_size
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--verified", type=Path)
    operation.add_argument("--restore")
    operation.add_argument("--reclaim-free-pages", action="store_true")
    parser.add_argument("--write-lock-seconds", type=float)
    args = parser.parse_args()
    if args.write_lock_seconds is not None and args.write_lock_seconds <= 0:
        parser.error("--write-lock-seconds must be positive")
    if args.reclaim_free_pages:
        print(json.dumps(reclaim_free_pages(args.db, step=4096, write_lock_seconds=args.write_lock_seconds or 3.0)), flush=True)
    elif args.restore:
        restore(args.db, args.restore)
    else:
        print(json.dumps(cutover(args.db, args.verified, write_lock_seconds=args.write_lock_seconds)), flush=True)


if __name__ == "__main__":
    main()
