"""Cold market partitions exposed through the normal point-in-time SQLite views."""

import json
import operator
import re
import sqlite3
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

from ..domain.model import iso
from .compact_candles import VALUES as CANDLE_AMOUNTS
from .compact_market import AMOUNTS, CLOCKS, EPOCH, SCALE

CATALOG = "market_history_partitions"
TRADE_KEYS = "market_history_trade_keys"
HISTORY_DIR = "market-history"
COLD_TABLES = {"book_top": "ts_avail", "trades": "ts_avail", "candle_vintages": "t"}
HISTORY_KEYS = {
    "book_top": ("rowid",),
    "trades": ("rowid",),
    "candle_vintages": ("instrument_id", "resolution", "t", "fetched_at"),
}
PENDING = "market_history_pending"
FRONTIER = "market_history_frontier"
PENDING_DDL = f"""
CREATE TABLE IF NOT EXISTS {PENDING}(
    partition_id TEXT PRIMARY KEY,
    batch_id TEXT NOT NULL
) STRICT, WITHOUT ROWID
"""
FRONTIER_DDL = f"""
CREATE TABLE IF NOT EXISTS {FRONTIER}(
    batch_id TEXT NOT NULL,
    table_name TEXT NOT NULL,
    last_key TEXT,
    observations INTEGER NOT NULL,
    PRIMARY KEY (batch_id, table_name)
) STRICT, WITHOUT ROWID
"""
CATALOG_DDL = f"""
CREATE TABLE IF NOT EXISTS {CATALOG}(
    partition_id TEXT NOT NULL,
    table_name TEXT NOT NULL,
    instrument_id TEXT NOT NULL,
    starts_at TEXT NOT NULL,
    ends_at TEXT NOT NULL,
    observations INTEGER NOT NULL,
    payload_hash TEXT NOT NULL,
    last_fetch TEXT,
    PRIMARY KEY (table_name, instrument_id, starts_at, partition_id),
    UNIQUE (table_name, partition_id)
) STRICT, WITHOUT ROWID
"""
TRADE_KEYS_DDL = f"""
CREATE TABLE IF NOT EXISTS {TRADE_KEYS}(
    instrument_id TEXT NOT NULL,
    trade_id TEXT NOT NULL,
    ts_event TEXT,
    price TEXT NOT NULL,
    qty TEXT NOT NULL,
    aggressor TEXT,
    PRIMARY KEY(instrument_id, trade_id)
) STRICT, WITHOUT ROWID
"""
TRADE_KEYS_TRIGGER = f"""
CREATE TRIGGER IF NOT EXISTS dedup_cold_trade BEFORE INSERT ON packed_trades
WHEN NEW.trade_id IS NOT NULL AND EXISTS (
    SELECT 1 FROM {TRADE_KEYS} WHERE instrument_id=NEW.instrument_id AND trade_id=NEW.trade_id
)
BEGIN SELECT RAISE(IGNORE); END
"""
_PARTITION_ID = re.compile(r"[0-9a-f]{16}")
_ID_COLUMN = "instrument_id"


def decode_market_value(table, name, value):
    """Mirror the live compact view, preserving fallback TEXT values verbatim."""
    if type(value) is not int:
        return value
    if table != "candle_vintages" and name in CLOCKS:
        return iso(EPOCH + timedelta(microseconds=value))
    if name in AMOUNTS or table == "candle_vintages" and name in CANDLE_AMOUNTS:
        whole, fraction = divmod(abs(value), 10**SCALE)
        digits = f"{whole}.{fraction:0{SCALE}d}".rstrip("0").rstrip(".") if fraction else str(whole)
        return "-" + digits if value < 0 else digits
    return value


def physical_columns(fields):
    for _, name, affinity, *_ in fields:
        yield from ((name + "_int", name + "_text") if affinity == "ANY" else (name,))


def parquet_schema(fields, pa):
    columns = []
    for _, name, affinity, *_ in fields:
        if affinity == "ANY":
            columns.extend(((name + "_int", pa.int64()), (name + "_text", pa.string())))
        else:
            columns.append((name, {"TEXT": pa.string(), "INTEGER": pa.int64()}[affinity]))
    return pa.schema(columns)


def encode_batch(rows, fields, schema, pa):
    columns = []
    for (_, name, affinity, *_), values in zip(fields, zip(*rows, strict=True), strict=True):
        if affinity == "ANY":
            if any(type(value) not in (int, str, type(None)) for value in values):
                raise ValueError(f"unrecognised SQLite type in {name}")
            columns.extend([v if type(v) is kind else None for v in values] for kind in (int, str))
        else:
            columns.append(values)
    return pa.Table.from_arrays([pa.array(values, type=field.type) for values, field in zip(columns, schema, strict=True)],
                                schema=schema)


def decode_batch(batch, fields):
    values = batch.to_pydict()
    columns = []
    for _, name, affinity, *_ in fields:
        if affinity == "ANY":
            column = []
            for integer, text in zip(values[name + "_int"], values[name + "_text"], strict=True):
                if integer is not None and text is not None:
                    raise ValueError(f"conflicting Parquet values in {name}")
                column.append(text if integer is None else integer)
            columns.append(column)
        else:
            columns.append(values[name])
    return zip(*columns, strict=True)


def partition_file(root: Path, partition_id: str, table: str) -> Path:
    if not _PARTITION_ID.fullmatch(partition_id) or table not in COLD_TABLES:
        raise ValueError("invalid market history partition")
    return root / HISTORY_DIR / partition_id / (table + ".parquet")


def _could_match(operation, minimum, maximum, value):
    if type(minimum) is not type(value):
        return True
    if operation is operator.eq:
        return minimum <= value <= maximum
    edge = maximum if operation in (operator.gt, operator.ge) else minimum
    return operation(edge, value)


def _matching_groups(source, table, fields, predicates):
    """Skip row groups whose Parquet statistics exclude a usable SQLite predicate."""
    if not predicates:
        return None
    indices = {name: index for index, name in enumerate(source.schema.names)}
    by_name = {field[1]: field for field in fields}
    checks = [
        (name, operation, value, [indices[key] for key in physical_columns([by_name[name]])])
        for name, operation, value in predicates if value is not None
    ]

    def possibly_matches(group, name, operation, value, columns):
        for column in columns:
            stats = group.column(column).statistics
            if stats is not None and stats.null_count == group.num_rows:
                continue
            if stats is None or not stats.has_min_max:
                return True
            minimum = decode_market_value(table, name, stats.min)
            maximum = decode_market_value(table, name, stats.max)
            if _could_match(operation, minimum, maximum, value):
                return True
        return False

    groups = []
    for index in range(source.num_row_groups):
        group = source.metadata.row_group(index)
        if all(possibly_matches(group, *check) for check in checks):
            groups.append(index)
    return groups


class _HistoryModule:
    def __init__(self, path, operations):
        self.path, self.operations = path, operations

    def Create(self, connection, _module, _database, _vtable, table):
        if table not in COLD_TABLES:
            raise ValueError("unsupported market history table")
        fields = connection.execute(f"PRAGMA main.table_info(packed_{table})").fetchall()
        if not fields:
            raise ValueError(f"missing packed schema for {table}")
        # Use the same affinity as the ordinary SQLite view.
        logical = connection.execute(f"PRAGMA main.table_info({table})").fetchall()
        schema = ", ".join(f'"{name}" {affinity if affinity in ("TEXT", "INTEGER") else ""}'
                           for _, name, affinity, *_ in logical)
        return "CREATE TABLE history(" + schema + ")", _HistoryTable(
            connection, self.path, table, fields, self.operations,
        )

    Connect = Create


class _HistoryTable:
    def __init__(self, connection, root, table, fields, operations):
        self.connection, self.root, self.table, self.fields = connection, root, table, fields
        self.operations = operations
        self.names = [field[1] for field in fields]

    def BestIndexObject(self, info):
        constraints = []
        parsed_fields = {_ID_COLUMN, COLD_TABLES[self.table], "ts_event", "resolution", "fetched_at", "rowid"}
        for index in range(info.nConstraint):
            column = info.get_aConstraint_iColumn(index)
            comparison = info.get_aConstraint_op(index)
            if (info.get_aConstraint_usable(index) and column >= 0 and self.names[column] in parsed_fields
                    and comparison in self.operations and info.get_aConstraint_collation(index) == "BINARY"):
                constraints.append((column, comparison))
                info.set_aConstraintUsage_argvIndex(index, len(constraints))
        columns = sorted(set(info.colUsed).union(column for column, _ in constraints))
        if self.names[0] == "rowid" and 0 not in columns:
            columns.insert(0, 0)
        info.idxStr = json.dumps((constraints, columns))
        if constraints:
            info.estimatedRows = 10_000
            info.estimatedCost = 10_000.0
        return True

    def Open(self):
        return _HistoryCursor(self)

    def Disconnect(self):
        pass

    Destroy = Disconnect

    def _partitions(self, predicates):
        clauses = ["table_name=?"]
        params = [self.table]
        for name, operation, value in predicates:
            if name == _ID_COLUMN and operation is operator.eq and type(value) is str:
                clauses.append("instrument_id=?")
                params.append(value)
            if name != COLD_TABLES[self.table] or type(value) is not str:
                continue
            if operation in (operator.eq, operator.gt, operator.ge):
                clauses.append("ends_at>?")
                params.append(value)
            if operation in (operator.eq, operator.le):
                clauses.append("starts_at<=?")
                params.append(value)
            if operation is operator.lt:
                clauses.append("starts_at<?")
                params.append(value)
        return self.connection.execute(
            f"SELECT partition_id,observations FROM main.{CATALOG} WHERE {' AND '.join(clauses)}", params,
        ).fetchall()

    def _frontiers(self):
        if not self.connection.execute(
            "SELECT 1 FROM main.sqlite_schema WHERE name=? AND type='table'", (PENDING,),
        ).fetchone():
            return {}
        return {
            key: tuple(json.loads(last)) if last is not None else ()
            for key, last in self.connection.execute(
                f"SELECT p.partition_id,f.last_key FROM main.{PENDING} p LEFT JOIN main.{FRONTIER} f "
                "ON f.batch_id=p.batch_id AND f.table_name=?", (self.table,),
            )
        }

    def rows(self, constraints, columns, values) -> Iterator[dict]:
        from pyarrow.parquet import ParquetFile

        # SQLite still rechecks the predicates. Apply only comparisons with matching native value types.
        predicates = [(self.names[column], self.operations[op], value)
                      for (column, op), value in zip(constraints, values, strict=True)]
        frontiers = self._frontiers()
        keys = HISTORY_KEYS[self.table]
        selected = [self.fields[column] for column in columns or [0]]
        for partition, count in self._partitions(predicates):
            frontier = frontiers.get(partition)
            if frontier == ():
                continue
            projected = selected
            if frontier is not None:
                used = {field[1] for field in selected}
                projected = [*selected, *(self.fields[self.names.index(name)] for name in keys if name not in used)]
            path = partition_file(self.root, partition, self.table)
            with ParquetFile(path, page_checksum_verification=True) as source:
                if source.metadata.num_rows != count:
                    raise ValueError(f"wrong row count in market history partition {partition}")
                groups = _matching_groups(source, self.table, projected, predicates)
                for batch in source.iter_batches(batch_size=8192, columns=list(physical_columns(projected)), row_groups=groups):
                    for row in decode_batch(batch, projected):
                        result = {field[1]: decode_market_value(self.table, field[1], value)
                                  for field, value in zip(projected, row, strict=True)}
                        if frontier is not None and tuple(result[name] for name in keys) > frontier:
                            continue
                        if all(result[name] is not None and (
                            type(result[name]) is not type(value) or operation(result[name], value)
                        ) for name, operation, value in predicates):
                            yield result


class _HistoryCursor:
    def __init__(self, table):
        self.table = table
        self.iterator = iter(())
        self.row = None
        self.position = 0

    def Filter(self, _number, index, values):
        self.Close()
        constraints, columns = json.loads(index)
        self.iterator = self.table.rows(constraints, columns, values)
        self.position = 0
        self.Next()

    def Next(self):
        self.row = next(self.iterator, None)
        self.position += 1

    def Eof(self):
        return self.row is None

    def Rowid(self):
        return self.row.get("rowid", self.position)

    def Column(self, column):
        return self.row[self.table.names[column]]

    def Close(self):
        if hasattr(self.iterator, "close"):
            self.iterator.close()


def open_market_readonly(path, *, timeout=10.0, isolation_level=""):
    """Keep the original SQLite driver until a history catalog is installed."""
    path = Path(path).resolve()
    uri = path.as_uri() + "?mode=ro"
    hot = sqlite3.connect(uri, uri=True, timeout=timeout, isolation_level=isolation_level)
    try:
        catalogued = hot.execute("SELECT 1 FROM sqlite_schema WHERE name=? AND type='table'", (CATALOG,)).fetchone()
    except BaseException:
        hot.close()
        raise
    if not catalogued:
        return hot
    hot.close()
    return _open_with_history(path, timeout)


def _open_with_history(path, timeout):
    import apsw

    class HistoricalConnection(apsw.Connection):
        def execute(self, *args, **kwargs):
            try:
                return super().execute(*args, **kwargs)
            except apsw.Error as error:
                raise sqlite3.OperationalError(str(error)) from error

        def rollback(self):
            if self.in_transaction:
                self.execute("ROLLBACK")

        def commit(self):
            if self.in_transaction:
                self.execute("COMMIT")

    db = HistoricalConnection(str(path), flags=apsw.SQLITE_OPEN_READONLY)
    try:
        db.set_busy_timeout(round(timeout * 1000))
        operations = {apsw.SQLITE_INDEX_CONSTRAINT_EQ: operator.eq, apsw.SQLITE_INDEX_CONSTRAINT_GT: operator.gt,
                      apsw.SQLITE_INDEX_CONSTRAINT_GE: operator.ge, apsw.SQLITE_INDEX_CONSTRAINT_LT: operator.lt,
                      apsw.SQLITE_INDEX_CONSTRAINT_LE: operator.le}
        db.create_module("market_parquet", _HistoryModule(path.parent, operations),
                         use_bestindex_object=True, read_only=True)
        for table in COLD_TABLES:
            db.execute(f"CREATE VIRTUAL TABLE temp.cold_{table} USING market_parquet({table})")
            db.execute(f"CREATE TEMP VIEW {table} AS SELECT * FROM main.{table} UNION ALL SELECT * FROM cold_{table}")
        return db
    except BaseException:
        db.close()
        raise
