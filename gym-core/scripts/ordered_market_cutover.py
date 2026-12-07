"""Move a verified market cohort in short transactions ordered by SQLite key."""

import argparse
import hashlib
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from gym.adapters.compact_market import unpack_sql
from gym.adapters.market_history import (
    CATALOG,
    CATALOG_DDL,
    COLD_TABLES,
    FRONTIER,
    FRONTIER_DDL,
    HISTORY_KEYS,
    PENDING,
    PENDING_DDL,
    TRADE_KEYS,
    TRADE_KEYS_DDL,
    TRADE_KEYS_TRIGGER,
    decode_market_value,
)
from scripts.cutover_market_parquet import (
    _install_files,
    _read_receipt,
    _stored_pages,
    _wait_for_market_checkpoint,
)
from scripts.verify_market_parquet import _layout, _update_digest

_STAGE_META = "ordered_history_stage"
_CANDLE_GATE = "market_history_candle_retirement"


def _readonly(path):
    return path.resolve().as_uri() + "?mode=ro"


def _put_partition(source, staged, db_path, key, scope, receipt):
    instrument, start, end = scope
    for table, stamp in COLD_TABLES.items():
        fields, _, _ = _layout(source, table)
        names = [entry[1] for entry in fields]
        instrument_index, clock_index = names.index("instrument_id"), names.index(stamp)
        fetch_index = names.index("fetched_at") if table == "candle_vintages" else None
        insert = f"INSERT INTO expected_{table} VALUES ({','.join('?' for _ in fields)})"
        count, digest, last_fetch = 0, hashlib.sha256(), None
        for rows in _stored_pages(source, db_path, key, table, fields=fields):
            for row in rows:
                at = decode_market_value(table, stamp, row[clock_index])
                if row[instrument_index] != instrument or not start <= at < end:
                    raise ValueError(f"{table} contains an observation outside partition {key}")
            if fetch_index is not None and rows:
                latest = max(row[fetch_index] for row in rows)
                last_fetch = max(last_fetch, latest) if last_fetch is not None else latest
            staged.executemany(insert, rows)
            _update_digest(digest, rows)
            count += len(rows)
        metadata = receipt["tables"][table]
        if (count, digest.hexdigest()) != (metadata["rows"], metadata["sha256"]):
            raise ValueError(f"{table} differs from verified partition {key}")
        staged.execute(f"INSERT INTO {CATALOG} VALUES(?,?,?,?,?,?,?,?)",
                       (key, table, *scope, count, metadata["sha256"], last_fetch))


def prepare_stage(db_path: Path, verified: Path, stage: Path):
    """Validate installed Parquet bytes once and order their original data on scratch storage."""
    db_path, stage = db_path.resolve(strict=True), stage.resolve()
    stage.parent.mkdir(parents=True, exist_ok=True)
    if stage == db_path:
        raise ValueError("the ordered staging database must be separate from the live store")
    with closing(sqlite3.connect(_readonly(db_path), uri=True)) as source, closing(sqlite3.connect(stage)) as staged:
        staged.execute("PRAGMA cache_size=-262144")
        staged.execute(CATALOG_DDL)
        staged.execute(f"CREATE TABLE IF NOT EXISTS {_STAGE_META}(source TEXT NOT NULL, batch_id TEXT NOT NULL)")
        recorded = staged.execute(f"SELECT source,batch_id FROM {_STAGE_META}").fetchone()
        if recorded:
            if recorded[0] != str(db_path):
                raise ValueError("this ordered history stage belongs to a different market database")
            return _stage_summary(staged, recorded[1])
        for table, keys in HISTORY_KEYS.items():
            fields, _, _ = _layout(source, table)
            columns = ",".join(f'"{name}" {affinity}' for _, name, affinity, *_ in fields)
            staged.execute(
                f"CREATE TABLE IF NOT EXISTS expected_{table}({columns},PRIMARY KEY({','.join(keys)})) STRICT, WITHOUT ROWID",
            )
        installed = {key for key, in source.execute(f"SELECT DISTINCT partition_id FROM {CATALOG}")}
        prepared = {key for key, in staged.execute(f"SELECT DISTINCT partition_id FROM {CATALOG}")}
        for file in sorted(verified.glob("*/verified.json")):
            receipt, key, scope = _read_receipt(file.parent)
            if key in installed:
                if key in prepared:
                    raise ValueError(f"stage overlaps already installed history: {key}")
                continue
            if key in prepared:
                continue
            _install_files(db_path, file.parent, key)
            with staged:
                _put_partition(source, staged, db_path, key, scope, receipt)
            print(json.dumps({"prepared": key, "instrument": scope[0]}), flush=True)
        proofs = staged.execute(
            f"SELECT partition_id,table_name,payload_hash FROM {CATALOG} ORDER BY partition_id,table_name",
        ).fetchall()
        batch_id = hashlib.sha256(json.dumps(proofs).encode()).hexdigest()[:16]
        staged.execute(f"INSERT INTO {_STAGE_META} VALUES(?,?)", (str(db_path), batch_id))
        staged.commit()
        return _stage_summary(staged, batch_id)


def _stage_summary(connection, key):
    partitions, observations = connection.execute(
        f"SELECT count(DISTINCT partition_id),coalesce(sum(observations),0) FROM {CATALOG}",
    ).fetchone()
    return {"batch_id": key, "partitions": partitions, "observations": observations}


def _activate(connection, batch_id):
    connection.execute("BEGIN IMMEDIATE")
    try:
        # A first installation still requires the separate replay-verified pilot.
        if not connection.execute(f"SELECT 1 FROM main.{CATALOG} LIMIT 1").fetchone():
            raise ValueError("install the replay-verified pilot before a bulk history cutover")
        connection.execute(PENDING_DDL)
        connection.execute(FRONTIER_DDL)
        if connection.execute(f"SELECT 1 FROM main.{PENDING} WHERE batch_id=?", (batch_id,)).fetchone():
            connection.commit()
            return True
        membership, = connection.execute(
            f"SELECT count(*) FROM stage.{CATALOG} s JOIN main.{CATALOG} m "
            "ON m.table_name=s.table_name AND m.partition_id=s.partition_id AND m.payload_hash=s.payload_hash",
        ).fetchone()
        stage_count, = connection.execute(f"SELECT count(*) FROM stage.{CATALOG}").fetchone()
        if membership == stage_count:
            connection.commit()
            return False
        if connection.execute(
            f"SELECT 1 FROM stage.{CATALOG} s JOIN main.{CATALOG} m "
            "ON m.table_name=s.table_name AND m.instrument_id=s.instrument_id "
            "AND m.starts_at<s.ends_at AND m.ends_at>s.starts_at LIMIT 1",
        ).fetchone():
            raise ValueError("ordered cutover overlaps existing cold history")
        for table in ("book_top", "trades"):
            (cold,), (hot,) = (
                connection.execute(f"SELECT max(rowid) FROM stage.expected_{table}").fetchone(),
                connection.execute(f"SELECT max(rowid) FROM main.packed_{table}").fetchone(),
            )
            if cold is not None and (hot is None or cold >= hot):
                raise ValueError(f"ordered cutover includes the latest {table} rowid")
        connection.execute(TRADE_KEYS_DDL)
        connection.execute(TRADE_KEYS_TRIGGER)
        connection.execute(f"CREATE TABLE IF NOT EXISTS {_CANDLE_GATE}(slot INTEGER PRIMARY KEY CHECK(slot=1)) STRICT")
        connection.execute("DROP TRIGGER retain_candle_vintage")
        connection.execute(
            "CREATE TRIGGER retain_candle_vintage BEFORE DELETE ON packed_candle_vintages "
            f"WHEN NOT EXISTS (SELECT 1 FROM {_CANDLE_GATE} WHERE slot=1) "
            "BEGIN SELECT RAISE(ABORT,'retain candle vintage'); END",
        )
        connection.execute(f"INSERT INTO main.{CATALOG} SELECT * FROM stage.{CATALOG}")
        connection.execute(f"INSERT INTO main.{PENDING} SELECT DISTINCT partition_id,? FROM stage.{CATALOG}", (batch_id,))
        connection.executemany(
            f"INSERT INTO main.{FRONTIER} VALUES(?,?,NULL,0)", [(batch_id, table) for table in COLD_TABLES],
        )
        connection.commit()
        return True
    except BaseException:
        connection.rollback()
        raise


def _key_range(keys, previous, last=None):
    columns = ",".join(f'v."{key}"' for key in keys)
    marks = ",".join("?" for _ in keys)
    conditions, params = [], ()
    if previous:
        conditions.append(f"({columns})>({marks})")
        params += previous
    if last:
        conditions.append(f"({columns})<=({marks})")
        params += last
    return " AND ".join(conditions) or "1", params


def _retire_table(connection, db_path, batch_id, table, *, step, lock_seconds):
    keys = HISTORY_KEYS[table]
    key_sql = ",".join(f'"{name}"' for name in keys)
    columns = [field[1] for field in _layout(connection, table)[0]]
    joins = " AND ".join(f'p."{name}"=v."{name}"' for name in keys)
    matches = " AND ".join(f'p."{name}" IS v."{name}" AND typeof(p."{name}")=typeof(v."{name}")' for name in columns)
    selected_keys = ",".join(f'p."{name}"' for name in keys)
    last_key, transferred = connection.execute(
        f"SELECT last_key,observations FROM main.{FRONTIER} WHERE batch_id=? AND table_name=?", (batch_id, table),
    ).fetchone()
    previous = tuple(json.loads(last_key)) if last_key else ()
    expected, = connection.execute(f"SELECT count(*) FROM stage.expected_{table}").fetchone()
    progress_mark = time.monotonic()
    while True:
        _wait_for_market_checkpoint(db_path)
        where, params = _key_range(keys, previous)
        count, last = _next_chunk(connection, table, key_sql, where, params, step)
        if last is None:
            if transferred != expected:
                raise ValueError(f"ordered retirement count differs for {table}")
            return transferred
        where, params = _key_range(keys, previous, last)
        connection.execute("BEGIN IMMEDIATE")
        deadline = time.monotonic() + lock_seconds
        connection.set_progress_handler(lambda end=deadline: int(time.monotonic() >= end), 512)
        try:
            if table == "trades":
                fields = ("instrument_id", "trade_id", "ts_event", "price", "qty", "aggressor")
                expression = ",".join(unpack_sql(name, f'v."{name}"') for name in fields)
                connection.execute(
                    f"INSERT INTO main.{TRADE_KEYS} SELECT {expression} FROM stage.expected_trades v "
                    f"WHERE ({where}) AND v.trade_id IS NOT NULL", params,
                )
            if table == "candle_vintages":
                connection.execute(f"INSERT INTO main.{_CANDLE_GATE} VALUES(1)")
            deleted = connection.execute(
                f"DELETE FROM main.packed_{table} WHERE ({key_sql}) IN ("
                f"SELECT {selected_keys} FROM stage.expected_{table} v CROSS JOIN main.packed_{table} p "
                f"WHERE {where} AND {joins} AND {matches})", params,
            ).rowcount
            if deleted != count:
                raise ValueError(f"live {table} rows differ from their verified Parquet copy after key {previous}")
            if table == "candle_vintages":
                connection.execute(f"DELETE FROM main.{_CANDLE_GATE} WHERE slot=1")
            connection.execute(
                f"UPDATE main.{FRONTIER} SET last_key=?,observations=observations+? WHERE batch_id=? AND table_name=?",
                (json.dumps(last), count, batch_id, table),
            )
            connection.set_progress_handler(None, 0)
            connection.commit()
        except BaseException as error:
            connection.set_progress_handler(None, 0)
            connection.rollback()
            if isinstance(error, sqlite3.OperationalError) and "interrupt" in str(error).lower() and step > 1:
                step = max(1, step // 2)
                continue
            raise
        previous = last
        transferred += count
        if time.monotonic() - progress_mark > 5 or transferred == expected:
            print(json.dumps({"table": table, "retired": transferred, "expected": expected}), flush=True)
            progress_mark = time.monotonic()
        time.sleep(0.05)


def _next_chunk(connection, table, keys, where, params, step):
    rows = connection.execute(
        f"SELECT {keys} FROM stage.expected_{table} v WHERE {where} ORDER BY {keys} LIMIT ?", (*params, step),
    ).fetchall()
    return len(rows), rows[-1] if rows else None


def apply_stage(db_path: Path, stage: Path, *, step=4096, lock_seconds=4.0):
    db_path, stage = db_path.resolve(strict=True), stage.resolve(strict=True)
    with closing(sqlite3.connect(db_path, isolation_level=None, timeout=30, uri=True)) as db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA cache_size=-131072")
        db.execute("ATTACH DATABASE ? AS stage", (_readonly(stage),))
        intended, batch_id = db.execute(f"SELECT source,batch_id FROM stage.{_STAGE_META}").fetchone()
        if intended != str(db_path):
            raise ValueError("this ordered history stage belongs to a different market database")
        _wait_for_market_checkpoint(db_path)
        if not _activate(db, batch_id):
            return {"batch_id": batch_id, "already_installed": True}
        counts = {table: _retire_table(db, db_path, batch_id, table, step=step, lock_seconds=lock_seconds)
                  for table in COLD_TABLES}
        db.execute("BEGIN IMMEDIATE")
        try:
            db.execute(f"DELETE FROM main.{PENDING} WHERE batch_id=?", (batch_id,))
            db.execute(f"DELETE FROM main.{FRONTIER} WHERE batch_id=?", (batch_id,))
            db.commit()
        except BaseException:
            db.rollback()
            raise
        return {"batch_id": batch_id, "rows": counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--prepare", type=Path, help="directory of replay-verified Parquet export receipts")
    parser.add_argument("--step", type=int, default=4096)
    parser.add_argument("--seconds", type=float, default=4.0)
    args = parser.parse_args()
    if args.step <= 0 or args.seconds <= 0:
        parser.error("step and seconds must be positive")
    result = prepare_stage(args.db, args.prepare, args.stage) if args.prepare else apply_stage(
        args.db, args.stage, step=args.step, lock_seconds=args.seconds,
    )
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
