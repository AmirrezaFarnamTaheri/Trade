"""Lossless packed market columns and SQLite view expressions for compact v8 market.db."""
from __future__ import annotations

import re
from datetime import UTC, datetime

from ..domain.model import iso, parse_ts

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
SCALE = 8
CLOCKS = frozenset({"ts_event", "ts_avail", "ts_pub", "ts_recv"})
AMOUNTS = frozenset({"price", "qty", "bid", "ask", "bid_qty", "ask_qty"})
DECIMAL_RE = re.compile(r"(-?)(0|[1-9][0-9]*)(?:\.([0-9]*[1-9]))?")
CANDLE_COLUMNS = ("instrument_id", "resolution", "t", "o", "h", "l", "c", "v", "fetched_at")
CANDLE_VALUES = frozenset(CANDLE_COLUMNS[3:8])


def pack(name: str, value):
    """Losslessly pack ISO UTC timestamps (us) and <=8dp decimals (1e8 scaled int)."""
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
        match = DECIMAL_RE.fullmatch(value)
        if match:
            negative, whole, fractional = match.groups()
            fractional = fractional or ""
            if len(whole) <= 11 and len(fractional) <= SCALE and value != "-0":
                packed = int(f"{negative}{whole}{fractional.ljust(SCALE, '0')}")
                if -(2**63) <= packed < 2**63:
                    return packed
    return value


def pack_candle(row: tuple) -> tuple:
    """Pack OHLCV values of a 9-column candle row into lossless integers."""
    return (*row[:3], *(pack("price", value) for value in row[3:8]), row[8])


def unpack_sql(name: str, column: str | None = None) -> str:
    """Return SQLite expression recovering original TEXT from packed integer or fallback text."""
    col = column or f'"{name}"'
    if name in CLOCKS:
        remainder = f"(({col} % 1000000 + 1000000) % 1000000)"
        seconds = f"({col} / 1000000 - ({col} % 1000000 < 0))"
        value = f"strftime('%Y-%m-%dT%H:%M:%S', {seconds}, 'unixepoch') || printf('.%06dZ', {remainder})"
    elif name in AMOUNTS:
        whole = f"abs({col} / 100000000)"
        fraction = f"rtrim(printf('%08d', abs({col} % 100000000)), '0')"
        value = (
            f"(CASE WHEN {col}<0 THEN '-' ELSE '' END) || {whole} || "
            f"(CASE WHEN {col} % 100000000 = 0 THEN '' ELSE '.' || {fraction} END)"
        )
    else:
        return col
    return f"CASE WHEN typeof({col})='integer' THEN ({value}) ELSE {col} END"


def _compact_one_market_table(conn, table: str) -> None:
    meta = conn.execute(f"PRAGMA table_info({table})").fetchall()
    names = tuple(field[1] for field in meta)
    packed = f"packed_{table}"
    col_defs = ", ".join(
        f'"{name}" ANY' + (" NOT NULL" if req else "") + (f" DEFAULT {dflt}" if dflt is not None else "")
        for _, name, _, req, dflt, _ in meta
    )
    conn.execute(f"CREATE TABLE {packed}(rowid INTEGER PRIMARY KEY,{col_defs}) STRICT")
    quoted_cols = ",".join(f'"{n}"' for n in names)
    rows = conn.execute(f"SELECT rowid,{quoted_cols} FROM {table}").fetchall()
    if rows:
        placeholders = ",".join("?" for _ in range(len(names) + 1))
        packed_rows = [
            (r[0], *(pack(n, v) for n, v in zip(names, r[1:], strict=True)))
            for r in rows
        ]
        conn.executemany(f"INSERT INTO {packed}(rowid,{quoted_cols}) VALUES({placeholders})", packed_rows)

    indexes = []
    for _, idx_name, unique, _, partial in conn.execute(f"PRAGMA index_list({table})").fetchall():
        fields = conn.execute(f'PRAGMA index_info("{idx_name}")').fetchall()
        terms = ",".join(unpack_sql(f[2]) for f in fields)
        pred = " WHERE trade_id IS NOT NULL" if partial else ""
        uniq = "UNIQUE " if unique else ""
        indexes.append(f'CREATE {uniq}INDEX "{idx_name}" ON {packed}({terms}){pred}')

    conn.execute(f"DROP TABLE {table}")
    for sql in indexes:
        conn.execute(sql)
    proj = ", ".join(f'{unpack_sql(n)} AS "{n}"' for n in names)
    conn.execute(f"CREATE VIEW {table} AS SELECT rowid,{proj} FROM {packed}")
    conn.execute(
        f"CREATE TRIGGER delete_{packed} INSTEAD OF DELETE ON {table} BEGIN "
        f"DELETE FROM {packed} WHERE rowid=old.rowid; END"
    )


def _compact_candle_tables(conn) -> None:
    specs = (("venue_candles", CANDLE_COLUMNS[:3]), ("candle_vintages", (*CANDLE_COLUMNS[:3], "fetched_at")))
    fields = ",".join(CANDLE_COLUMNS)
    marks = ",".join("?" for _ in CANDLE_COLUMNS)
    for table, keys in specs:
        packed = f"packed_{table}"
        decls = ",".join(f"{n} {'ANY' if n in CANDLE_VALUES else 'TEXT'}" for n in CANDLE_COLUMNS)
        conn.execute(f"CREATE TABLE {packed}({decls},PRIMARY KEY({','.join(keys)})) STRICT, WITHOUT ROWID")
        rows = conn.execute(f"SELECT {fields} FROM {table}").fetchall()
        if rows:
            conn.executemany(f"INSERT INTO {packed}({fields}) VALUES({marks})", [pack_candle(r) for r in rows])
        proj = ",".join(f"{unpack_sql('price', n)} AS {n}" if n in CANDLE_VALUES else n for n in CANDLE_COLUMNS)
        conn.execute(f"DROP TABLE {table}")
        conn.execute(f"CREATE VIEW {table} AS SELECT {proj} FROM {packed}")
        if table == "candle_vintages":
            for ev, trig, msg in (
                ("UPDATE", "freeze_candle_vintage", "immutable candle vintage"),
                ("DELETE", "retain_candle_vintage", "retain candle vintage"),
            ):
                conn.execute(f"CREATE TRIGGER {trig} BEFORE {ev} ON {packed} BEGIN SELECT RAISE(ABORT,'{msg}'); END")
                conn.execute(
                    f"CREATE TRIGGER {trig}_view INSTEAD OF {ev} ON {table} "
                    f"BEGIN SELECT RAISE(ABORT,'{msg}'); END"
                )


def compact_market_db_for_test(conn) -> None:
    """Convert a standard v8 MarketDB connection into compact v8 layout (for tests)."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("CREATE TABLE compact_market_layout(version INTEGER NOT NULL CHECK(version=1))")
        conn.execute("INSERT INTO compact_market_layout(version) VALUES(1)")
        _compact_one_market_table(conn, "book_top")
        _compact_one_market_table(conn, "trades")
        _compact_candle_tables(conn)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
