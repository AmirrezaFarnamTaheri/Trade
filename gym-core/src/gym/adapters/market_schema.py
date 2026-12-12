"""Canonical market schema and its forward-only version/extension ownership."""

from functools import lru_cache

from .market_schema_v8 import MARKET_SCHEMA_V8
from .public_venue_metadata import PUBLIC_METADATA_SCHEMA
from .sqlite_migrations import execute_schema, layout_from_ddl, require_schema_layout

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
