"""Lossless packed market columns and SQLite expressions for legacy readers."""

import re
from datetime import UTC, datetime

from ..domain.model import iso, parse_ts

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
SCALE = 8
CLOCKS = frozenset({"ts_event", "ts_avail", "ts_pub", "ts_recv"})
AMOUNTS = frozenset({"price", "qty", "bid", "ask", "bid_qty", "ask_qty"})
DECIMAL = re.compile(r"(-?)(0|[1-9][0-9]*)(?:\.([0-9]*[1-9]))?")


def pack(name, value):
    if not isinstance(value, str):
        return value
    if name in CLOCKS:
        try:
            at = parse_ts(value)
        except ValueError:
            return value
        if iso(at) != value:
            return value
        delta = at - EPOCH
        return (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds
    if name in AMOUNTS:
        match = DECIMAL.fullmatch(value)
        if match:
            negative, whole, fractional = match.groups()
            fractional = fractional or ""
            if len(whole) <= 11 and len(fractional) <= SCALE and value != "-0":
                packed = int(f"{negative}{whole}{fractional.ljust(SCALE, '0')}")
                if -(2**63) <= packed < 2**63:
                    return packed
    return value


def unpack_sql(name, column=None):
    """Return original TEXT with ordinary SQLite functions, including for external readers."""
    column = column or f'"{name}"'
    if name in CLOCKS:
        remainder = f"(({column} % 1000000 + 1000000) % 1000000)"
        seconds = f"({column} / 1000000 - ({column} % 1000000 < 0))"
        value = f"strftime('%Y-%m-%dT%H:%M:%S', {seconds}, 'unixepoch') || printf('.%06dZ', {remainder})"
    elif name in AMOUNTS:
        whole = f"abs({column} / 100000000)"
        fraction = f"rtrim(printf('%08d', abs({column} % 100000000)), '0')"
        value = (
            f"(CASE WHEN {column}<0 THEN '-' ELSE '' END) || {whole} || "
            f"(CASE WHEN {column} % 100000000 = 0 THEN '' ELSE '.' || {fraction} END)"
        )
    else:
        return column
    return f"CASE WHEN typeof({column})='integer' THEN ({value}) ELSE {column} END"


def _copy_compact_table(connection, table, schema):
    metadata = connection.execute(f"PRAGMA {schema}.table_info({table})").fetchall()
    if not metadata:
        raise ValueError(f"Missing market table {table}")
    names = tuple(field[1] for field in metadata)
    packed = f"packed_{table}"
    columns = ", ".join(
        f'"{name}" ANY'
        + (" NOT NULL" if required else "")
        + (f" DEFAULT {default}" if default is not None else "")
        for _, name, _, required, default, _ in metadata
    )
    connection.execute(
        f"CREATE TABLE {packed}(rowid INTEGER PRIMARY KEY,{columns}) STRICT"
    )
    indexes = []
    for _, name, unique, _, partial in connection.execute(
        f"PRAGMA {schema}.index_list({table})"
    ):
        fields = connection.execute(f'PRAGMA {schema}.index_info("{name}")').fetchall()
        if any(field[2] is None for field in fields) or (
            partial and name != "idx_trades_dedup"
        ):
            raise ValueError(f"Unsupported index {name}")
        terms = ",".join(unpack_sql(field[2]) for field in fields)
        predicate = " WHERE trade_id IS NOT NULL" if partial else ""
        uniqueness = "UNIQUE " if unique else ""
        indexes.append(
            f'CREATE {uniqueness}INDEX "{name}" ON {packed}({terms}){predicate}'
        )
    fields = ", ".join(f'{unpack_sql(name)} AS "{name}"' for name in names)
    _copy_packed_rows(connection, schema, table, packed, names)
    if schema == "main":
        connection.execute(f"DROP TABLE {table}")
    for sql in indexes:
        connection.execute(sql)
    connection.execute(f"CREATE VIEW {table} AS SELECT rowid,{fields} FROM {packed}")
    connection.execute(
        f"CREATE TRIGGER delete_{packed} INSTEAD OF DELETE ON {table} BEGIN "
        f"DELETE FROM {packed} WHERE rowid=old.rowid; END"
    )


def _copy_packed_rows(connection, schema, table, packed, names):
    guesses, encoded, comparable = [], [], []
    for name in names:
        original = f'"{name}"'
        comparable.append(f"({unpack_sql(name, 'd.' + original)}) IS s.{original}")
        if name not in CLOCKS | AMOUNTS:
            encoded.append(original)
            continue
        if name in CLOCKS:
            candidate = (
                f"CAST(strftime('%s',substr({original},1,19)) AS INTEGER)*1000000"
                f"+CAST(substr({original},21,6) AS INTEGER)"
            )
        else:
            point = f"instr({original},'.')"
            candidate = (
                f"CAST(CASE WHEN {point}=0 THEN {original}||'00000000' ELSE "
                f"substr({original},1,{point}-1)||substr(substr({original},{point}+1)||'00000000',1,8) END AS INTEGER)"
            )
        alias = f'"_{name}_int"'
        guesses.append(f"{candidate} AS {alias}")
        encoded.append(f"CASE WHEN ({unpack_sql(name, alias)}) IS {original} THEN {alias} ELSE {original} END")
    source = f"{schema}.{table}"
    low = connection.execute(f"SELECT min(rowid) FROM {source}").fetchone()[0]
    processed = 0
    while low is not None:
        high, count = connection.execute(
            f"SELECT max(rowid),count(*) FROM (SELECT rowid FROM {source} WHERE rowid>=? ORDER BY rowid LIMIT 65536)",
            (low,),
        ).fetchone()
        if not count:
            break
        connection.execute(
            f"WITH work AS MATERIALIZED(SELECT rowid,*,{','.join(guesses)} FROM {source} WHERE rowid BETWEEN ? AND ?) "
            f"INSERT INTO {packed} SELECT rowid,{','.join(encoded)} FROM work ORDER BY rowid",
            (low, high),
        )
        matched = connection.execute(
            f"SELECT count(*) FROM {source} s JOIN {packed} d ON s.rowid=d.rowid "
            f"WHERE s.rowid BETWEEN ? AND ? AND {' AND '.join(comparable)}",
            (low, high),
        ).fetchone()[0]
        if matched != count:
            raise ValueError(f"Exact round trip failed for {table} at rowid {low}")
        processed += count
        if processed % (65536 * 32) == 0:
            print(f"{table}: verified {processed} copied rows", flush=True)
        if high == 2**63 - 1:
            break
        low = high + 1


def compact_market_tables(connection, *, source_schema="main"):
    """Rewrite the market tables in the current transaction's destination."""
    if source_schema not in {"main", "source"}:
        raise ValueError("Unexpected market source schema")
    connection.execute("BEGIN IMMEDIATE")
    try:
        connection.execute(
            "CREATE TABLE compact_market_layout(version INTEGER NOT NULL CHECK(version=1))"
        )
        connection.execute("INSERT INTO compact_market_layout VALUES (1)")
        for table in ("book_top", "trades"):
            _copy_compact_table(connection, table, source_schema)
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
