"""Canonical market schema and its forward-only version/extension ownership."""

from functools import lru_cache

from .compact_market import CANDLE_COLUMNS
from .market_schema_v8 import MARKET_SCHEMA_V8
from .public_venue_metadata import PUBLIC_METADATA_SCHEMA
from .sqlite_migrations import (
    execute_schema,
    layout_from_ddl,
    require_schema_layout,
    schema_layout,
)

# Forward-only migrations; index = schema version - 1.
MIGRATIONS = [
    """
    create table instruments(instrument_id text primary key, venue text, symbol text, base text, quote text,
        kind text, names text);
    create table instrument_specs(instrument_id text, valid_from text, valid_to text, spec text, source text,
        primary key(instrument_id, valid_from));
    create table trades(instrument_id text, ts_event text, ts_avail text, price text, qty text, aggressor text,
        seg_ref text);
    create index trades_avail on trades(instrument_id, ts_avail);
    create table book_top(instrument_id text, ts_event text, ts_avail text, bid text, ask text, bid_qty text,
        ask_qty text, depth_ref text, flags text);
    create index book_top_avail on book_top(instrument_id, ts_avail);
    create table quality_events(ts text, instrument_id text, flag text, detail text);
    create table segments(seg_id text primary key, path text, seq_from integer, seq_to integer, sha256 text,
        bytes integer, closed_at text);
    create table regime_events(seq integer primary key autoincrement, ts text, op text, rule_id text,
        body text, actor text);
    """,
    """
    create table venue_candles(instrument_id text, resolution text, t text, o text, h text, l text, c text, v text,
        fetched_at text, primary key(instrument_id, resolution, t));
    """,
    """
    create table candle_vintages(instrument_id text, resolution text, t text, o text, h text, l text, c text, v text,
        fetched_at text, primary key(instrument_id, resolution, t, fetched_at));
    insert into candle_vintages select * from venue_candles;
    create trigger retain_candle_vintage before delete on candle_vintages begin select raise(abort,'retain candle vintage'); end;
    create trigger freeze_candle_vintage before update on candle_vintages begin select raise(abort,'immutable candle vintage'); end;
    """,
    """
    create table collector_publication(singleton integer primary key check(singleton=1), through text not null);
    """,
    """
    alter table book_top add column depth text;
    """,
    """
    create index trades_event on trades(instrument_id, ts_event);
    create index book_top_time on book_top(ts_avail);
    """,
    """
    alter table book_top add column bid_ref text;
    alter table book_top add column ask_ref text;
    """,
    MARKET_SCHEMA_V8,
]


_AUXILIARY_DDL = (
    "CREATE TABLE IF NOT EXISTS collector_connection_epochs ("
    "epoch INTEGER PRIMARY KEY AUTOINCREMENT, shard INTEGER NOT NULL, connected_at TEXT NOT NULL);",
    "CREATE TABLE IF NOT EXISTS l2_dataset_windows ("
    "dataset_id TEXT PRIMARY KEY, descriptor_json TEXT NOT NULL);",
    PUBLIC_METADATA_SCHEMA,
)


@lru_cache(maxsize=9)
def _layout(version):
    return layout_from_ddl(*MIGRATIONS[:version])


@lru_cache(maxsize=1)
def _extensions():
    return tuple(layout_from_ddl(sql) for sql in _AUXILIARY_DDL)


_HISTORY_TABLES = frozenset({
    "market_history_partitions",
    "market_history_trade_keys",
    "market_history_pending",
    "market_history_frontier",
    "market_history_candle_retirement",
})
_CANDLE_TRIGGERS = frozenset({
    "freeze_candle_vintage",
    "retain_candle_vintage",
    "freeze_candle_vintage_view",
    "retain_candle_vintage_view",
})


def _col_names(table_layout) -> tuple[str, ...]:
    return tuple(row[1] for row in table_layout[0])


def _check_compact_candles(actual: dict, error: Exception) -> tuple[set[tuple[str, str]], set[str]]:
    allowed_keys: set[tuple[str, str]] = set()
    allowed_tables: set[str] = set()
    for tbl in ("venue_candles", "candle_vintages"):
        ptbl = f"packed_{tbl}"
        if ("table", ptbl) not in actual or ("view", tbl) not in actual:
            raise error
        if _col_names(actual["table", ptbl]) != CANDLE_COLUMNS:
            raise error
        allowed_keys.update({("table", ptbl), ("view", tbl)})
        allowed_tables.add(ptbl)
    for trig in _CANDLE_TRIGGERS:
        if ("trigger", trig) not in actual:
            raise error
        allowed_keys.add(("trigger", trig))
    return allowed_keys, allowed_tables


def _validate_compact_v8_layout(conn, required: dict, error: Exception) -> None:
    actual = schema_layout(conn)
    expected = dict(required)
    for group in _extensions():
        if actual.keys() & group.keys():
            expected.update(group)

    compact_candles = ("table", "packed_candle_vintages") in actual
    replaced_tables = {"book_top", "trades"} | ({"venue_candles", "candle_vintages"} if compact_candles else set())
    replaced_trigs = {"freeze_candle_vintage", "retain_candle_vintage"} if compact_candles else set()

    allowed_keys: set[tuple[str, str]] = {("table", "compact_market_layout")}
    allowed_tables: set[str] = {"compact_market_layout"}

    for key, value in expected.items():
        kind, name = key
        if kind == "table" and name in replaced_tables:
            continue
        if kind == "index" and value[0] in replaced_tables:
            continue
        if kind == "trigger" and name in replaced_trigs:
            continue
        if actual.get(key) != value:
            raise error
        allowed_keys.add(key)
        if kind == "table":
            allowed_tables.add(name)

    if ("table", "compact_market_layout") not in actual:
        raise error
    for tbl in ("book_top", "trades"):
        ptbl = f"packed_{tbl}"
        if ("table", ptbl) not in actual or ("view", tbl) not in actual or ("trigger", f"delete_{ptbl}") not in actual:
            raise error
        expected_cols = ("rowid", *_col_names(expected["table", tbl]))
        if _col_names(actual["table", ptbl]) != expected_cols:
            raise error
        allowed_keys.update({("table", ptbl), ("view", tbl), ("trigger", f"delete_{ptbl}")})
        allowed_tables.add(ptbl)

    if compact_candles:
        ckeys, ctables = _check_compact_candles(actual, error)
        allowed_keys.update(ckeys)
        allowed_tables.update(ctables)

    for htbl in _HISTORY_TABLES:
        if ("table", htbl) in actual:
            allowed_keys.add(("table", htbl))
            allowed_tables.add(htbl)
    if ("trigger", "dedup_cold_trade") in actual:
        allowed_keys.add(("trigger", "dedup_cold_trade"))

    for key in actual.keys() - allowed_keys:
        if key[0] != "index" or actual[key][0] not in allowed_tables:
            raise error


def market_schema_version(conn, *, readonly=False, publication=False, complete=False):
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    error = ValueError(f"unsupported market schema {version}; expected {len(MIGRATIONS)}. "
                       "Older stores require a writable open to migrate before read-only use.")
    if version not in range(len(MIGRATIONS) + 1):
        raise error
    if publication and (readonly or version != len(MIGRATIONS)):
        raise ValueError("publication requires a current writable market store")
    if readonly and version not in (6, 7, len(MIGRATIONS)):
        raise error
    required = _layout(version)
    if complete or publication:
        required = {**required, **{key: value for group in _extensions() for key, value in group.items()}}
    if version == len(MIGRATIONS) and conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='compact_market_layout'"
    ).fetchone() is not None:
        _validate_compact_v8_layout(conn, required, error)
        return version
    require_schema_layout(conn, required, error, optional=_extensions() if version else ())
    return version


def migrate_market_schema(conn, *, execute=execute_schema):
    """Apply the original DDL inside the caller's write transaction."""
    version = market_schema_version(conn)
    for i, sql in enumerate(MIGRATIONS[version:], version + 1):
        execute(conn, sql)
        conn.execute(f"PRAGMA user_version={i}")
    for sql in _AUXILIARY_DDL:
        execute(conn, sql)
    return market_schema_version(conn, complete=True)
