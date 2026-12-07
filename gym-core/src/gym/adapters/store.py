"""market.db (SQLite WAL) and append-only Zstd raw segments with a manifest (spec §4.5, §5.7)."""
from __future__ import annotations

import hashlib  # noqa: F401
import json
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from ..domain.model import (
    EVENT_CLOCK_PROVEN,
    EVENT_CLOCK_UNPROVEN,
    BookTop,
    TradeTick,
    dec,
    iso,
    parse_ts,
)
from .compact_candles import pack_candle
from .compact_market import pack
from .market_history import CATALOG, TRADE_KEYS, open_market_readonly
from .market_schema_v8 import MARKET_SCHEMA_V8
from .public_venue_metadata import PUBLIC_METADATA_SCHEMA
from .sqlite_migrations import enable_wal, execute_schema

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


# The raw archive grows ~200 MB/hour with all markets; stop cleanly well before the volume fills.
MIN_FREE_BYTES = 5 * 1024**3
MARKET_WAL_RETAIN_BYTES = 256 * 1024**2


from .segments import (  # noqa: E402, F401
    DiskLow,
    SegmentWriter,
    _vintage_digest,
    accepted_websocket_lines,
    compact_quotes,
    iter_segment,
    iter_segment_frames,
    move_raw_days,
    read_segment,
    readable_prefix,
    recover_segments,
    storage_forecast,
    verify_segments,
)


def _decimal_text(value) -> str | None:
    return None if value is None else str(value)


def _clock_values(row) -> tuple:
    timestamps = row.ts_event, row.ts_pub, row.ts_recv, row.ts_avail
    if row.ts_avail is None or any(value is not None and value.utcoffset() is None for value in timestamps):
        raise ValueError("market clocks require timezone-aware instants")
    if row.ts_recv is not None and row.ts_recv > row.ts_avail:
        raise ValueError("availability cannot precede receipt")
    status = row.clock_status
    if status not in (EVENT_CLOCK_PROVEN, EVENT_CLOCK_UNPROVEN):
        raise ValueError("invalid event clock provenance")
    if status == EVENT_CLOCK_PROVEN and (row.ts_event is None or row.ts_event > row.ts_avail):
        raise ValueError("proven event clock requires an event no later than availability")
    numbers = row.provider_seq, row.connection_epoch, row.clock_skew_bound_ms
    if any(value is not None and (type(value) is not int or not 0 <= value < 2**63) for value in numbers):
        raise ValueError("market clock counters require nonnegative SQLite integers")
    return iso(row.ts_pub), iso(row.ts_recv), row.provider_seq, row.connection_epoch, status, row.clock_skew_bound_ms


class MarketDB:
    def __init__(self, path: Path, *, readonly=False, publication_writer=False, history=True):
        self.path = path
        if readonly and history and not publication_writer:
            self.c = open_market_readonly(path, timeout=30.0, isolation_level=None)
        elif readonly or publication_writer:
            mode = "ro" if readonly else "rw"
            self.c = sqlite3.connect(path.resolve().as_uri() + f"?mode={mode}", uri=True,
                                     isolation_level=None, timeout=0 if publication_writer else 30.0)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            self.c = sqlite3.connect(path, isolation_level=None, timeout=30.0)
        try:
            self.compact_market = self.c.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='compact_market_layout'"
            ).fetchone() is not None
            self.compact_candles = self.c.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='packed_candle_vintages'"
            ).fetchone() is not None
            self._has_market_history = not readonly and self.c.execute(
                "SELECT 1 FROM sqlite_schema WHERE name=? AND type='table'", (CATALOG,),
            ).fetchone() is not None
            if publication_writer:
                self.schema_version = self.c.execute("PRAGMA user_version").fetchone()[0]
                if readonly or self.schema_version != len(MIGRATIONS):
                    raise ValueError("publication requires a current writable market store")
                self.c.execute("PRAGMA synchronous=NORMAL")
                self.c.execute("PRAGMA wal_autocheckpoint=0")
                # Bound the space retained after a reset. Active readers can delay resets.
                self.c.execute(f"PRAGMA journal_size_limit={MARKET_WAL_RETAIN_BYTES}")
                return
            self.c.execute("pragma busy_timeout=30000")
            v = self.c.execute("pragma user_version").fetchone()[0]
            if not readonly and v <= len(MIGRATIONS):
                enable_wal(self.c)
                self.c.execute("pragma synchronous=NORMAL")
                self.c.execute(f"PRAGMA journal_size_limit={MARKET_WAL_RETAIN_BYTES}")
                self.c.execute("BEGIN IMMEDIATE")
                # Reject future layouts before journal mutation; recheck under the migration lock.
                v = self.c.execute("pragma user_version").fetchone()[0]
            # Schema 6 already has every replay column except the two new nullable side references.
            if v > len(MIGRATIONS) or (readonly and v not in (6, 7, len(MIGRATIONS))):
                raise ValueError(f"unsupported market schema {v}; expected {len(MIGRATIONS)}. "
                                 "Older stores require a writable open to migrate before read-only use.")
            if not readonly:
                for i, sql in enumerate(MIGRATIONS[v:], v + 1):
                    execute_schema(self.c, sql)
                    self.c.execute(f"pragma user_version={i}")
                self.c.execute(
                    "CREATE TABLE IF NOT EXISTS collector_connection_epochs ("
                    "epoch INTEGER PRIMARY KEY AUTOINCREMENT, shard INTEGER NOT NULL, connected_at TEXT NOT NULL)"
                )
                self.c.execute(
                    "CREATE TABLE IF NOT EXISTS l2_dataset_windows ("
                    "dataset_id TEXT PRIMARY KEY, descriptor_json TEXT NOT NULL)"
                )
                execute_schema(self.c, PUBLIC_METADATA_SCHEMA)
                self.c.commit()
                v = len(MIGRATIONS)
            self.schema_version = v
        except BaseException:
            self.c.rollback()
            self.c.close()
            raise

    def allocate_connection_epoch(self, shard: int, at: datetime) -> int:
        return self.c.execute(
            "INSERT INTO collector_connection_epochs(shard,connected_at) VALUES(?,?)", (shard, iso(at)),
        ).lastrowid

    def upsert_instrument(self, inst, names: dict, spec: dict, source: str, now: datetime):
        iid = f"{inst.venue}:{inst.symbol}"
        self.c.execute("insert or replace into instruments(instrument_id,venue,symbol,base,quote,kind,names) values(?,?,?,?,?,?,?)",
                       (iid, inst.venue, inst.symbol, inst.base, inst.quote, inst.kind, json.dumps(names, ensure_ascii=False)))
        body = json.dumps(spec, sort_keys=True, default=str)
        last = self.c.execute("select spec from instrument_specs where instrument_id=? and valid_to is null", (iid,)).fetchone()
        if last and last[0] == body:
            return
        # Close and successor in one savepoint: a crash between them must not leave the instrument with no open spec.
        self.c.execute("SAVEPOINT instrument_spec")
        try:
            self.c.execute("update instrument_specs set valid_to=? where instrument_id=? and valid_to is null", (iso(now), iid))
            self.c.execute("insert into instrument_specs(instrument_id,valid_from,valid_to,spec,source) values(?,?,?,?,?)",
                           (iid, iso(now), None, body, source))
            self.c.execute("RELEASE instrument_spec")
        except BaseException:
            self.c.execute("ROLLBACK TO instrument_spec")
            self.c.execute("RELEASE instrument_spec")
            raise

    def add_trade(self, t: TradeTick, seg_ref: str, *, venue="wallex"):
        identity = f"{venue}:{t.symbol}"
        clocks = _clock_values(t)
        if t.trade_id is not None and (not isinstance(t.trade_id, str) or not 0 < len(t.trade_id) <= 256):
            raise ValueError("invalid venue trade identity")
        event = iso(t.ts_event), str(t.price), str(t.qty), t.aggressor
        expected = (event[0], t.price, t.qty, t.aggressor)
        columns = (
            "instrument_id", "ts_event", "ts_avail", "price", "qty", "aggressor", "seg_ref", "trade_id",
            "ts_pub", "ts_recv", "provider_seq", "connection_epoch", "clock_status", "clock_skew_bound_ms",
        )
        inserted = self._insert_market(
            "trades", columns, (identity, event[0], iso(t.ts_avail), *event[1:], seg_ref, t.trade_id, *clocks),
            " ON CONFLICT(instrument_id,trade_id) WHERE trade_id IS NOT NULL DO NOTHING",
        )
        if not inserted:
            prior = self.c.execute(
                "SELECT ts_event,price,qty,aggressor FROM trades WHERE instrument_id=? AND trade_id=?",
                (identity, t.trade_id),
            ).fetchone()
            if prior is None and self._has_market_history:
                prior = self.c.execute(
                    f"SELECT ts_event,price,qty,aggressor FROM {TRADE_KEYS} WHERE instrument_id=? AND trade_id=?",
                    (identity, t.trade_id),
                ).fetchone()
            if prior is None or (prior[0], dec(prior[1]), dec(prior[2]), prior[3]) != expected:
                raise ValueError("conflicting economics for a venue trade identity")
        return bool(inserted)

    def add_book_top(self, b: BookTop, depth_ref: str | None, depth: str | None = None, *, side_refs=(None, None), venue="wallex"):
        clocks = _clock_values(b)
        columns = (
            "instrument_id", "ts_event", "ts_avail", "bid", "ask", "bid_qty", "ask_qty", "depth_ref",
            "flags", "depth", "bid_ref", "ask_ref", "ts_pub", "ts_recv", "provider_seq", "connection_epoch",
            "clock_status", "clock_skew_bound_ms",
        )
        self._insert_market(
            "book_top", columns, (f"{venue}:{b.symbol}", iso(b.ts_event), iso(b.ts_avail),
                                  _decimal_text(b.bid), _decimal_text(b.ask), _decimal_text(b.bid_qty),
                                  _decimal_text(b.ask_qty), depth_ref, ",".join(sorted(b.flags)),
                                  depth, *side_refs, *clocks),
        )

    def _insert_market(self, table, columns, values, conflict=""):
        if self.compact_market:
            table = f"packed_{table}"
            values = tuple(pack(name, value) for name, value in zip(columns, values, strict=True))
        placeholders = ",".join("?" for _ in columns)
        return self.c.execute(
            f"INSERT INTO {table}({','.join(columns)}) VALUES({placeholders}){conflict}", values,
        ).rowcount

    def upsert_candles(self, symbol: str, resolution: str, candles: list[dict], fetched_at: datetime):
        """Retain each fetch; latest projection may advance but cannot erase older knowledge."""
        # Take the write lock before the first read: a read that later turns into a write fails at once, without
        # waiting, when another process (the collector) has committed in between.
        own = not self.c.in_transaction
        if own:
            self.c.execute("BEGIN IMMEDIATE")
        self.c.execute("SAVEPOINT candle_batch")
        history = None
        try:
            instrument = f"wallex:{symbol}"
            fetched = iso(fetched_at)
            if self._has_market_history and self.c.execute(
                f"SELECT 1 FROM {CATALOG} WHERE table_name='candle_vintages' AND instrument_id=? AND last_fetch>=? LIMIT 1",
                (instrument, fetched),
            ).fetchone():
                history = open_market_readonly(self.path)
            vintages, latest = ("packed_candle_vintages", "packed_venue_candles") if self.compact_candles else (
                "candle_vintages", "venue_candles"
            )
            for k in candles:
                row = (instrument, resolution, iso(k["t"]), *(str(k[name]) for name in "ohlcv"), fetched)
                prior = self.c.execute(
                    "SELECT o,h,l,c,v FROM candle_vintages WHERE instrument_id=? AND resolution=? AND t=? AND fetched_at=?",
                    (*row[:3], fetched),
                ).fetchone()
                if prior is None and history is not None:
                    prior = history.execute(
                        "SELECT o,h,l,c,v FROM cold_candle_vintages "
                        "WHERE instrument_id=? AND resolution=? AND t=? AND fetched_at=?",
                        (*row[:3], fetched),
                    ).fetchone()
                if prior is not None and prior != row[3:8]:
                    raise ValueError("conflicting candle values at the same fetch identity")
                stored = pack_candle(row) if self.compact_candles else row
                if prior is None:
                    self.c.execute(f"INSERT OR IGNORE INTO {vintages}(instrument_id,resolution,t,o,h,l,c,v,fetched_at)"
                                   " VALUES(?,?,?,?,?,?,?,?,?)", stored)
                self.c.execute(f"""INSERT INTO {latest}(instrument_id,resolution,t,o,h,l,c,v,fetched_at) VALUES(?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(instrument_id,resolution,t) DO UPDATE SET o=excluded.o,h=excluded.h,l=excluded.l,
                    c=excluded.c,v=excluded.v,fetched_at=excluded.fetched_at WHERE excluded.fetched_at>{latest}.fetched_at""", stored)
            self.c.execute("RELEASE candle_batch")
            if own:
                self.c.execute("COMMIT")
        except BaseException:
            self.c.execute("ROLLBACK TO candle_batch")
            self.c.execute("RELEASE candle_batch")
            if own:
                self.c.execute("ROLLBACK")
            raise
        finally:
            if history is not None:
                history.close()

    def add_quality(self, now: datetime, symbol: str | None, flag: str, detail: str = "", *,
                    window_start=None, window_end=None, venue="wallex"):
        if window_start is not None and window_end is not None and window_end < window_start:
            raise ValueError("quality event time interval is reversed")
        stamp = iso(now)
        self.c.execute("INSERT INTO quality_events(ts,instrument_id,flag,detail,detected_at,window_start,window_end)"
                       " VALUES(?,?,?,?,?,?,?)",
                       (stamp, symbol and f"{venue}:{symbol}", flag, detail[:500], stamp, iso(window_start), iso(window_end)))

    def quality(self, limit: int = 50):
        return self.c.execute("select ts,instrument_id,flag,detail from quality_events order by rowid desc limit ?", (limit,)).fetchall()

    # --- regulation ledger: every change is an immutable event; current set is a fold ---
    def put_rule(self, body: dict, op: str, actor: str, now: datetime) -> int:
        cur = self.c.execute("insert into regime_events(ts, op, rule_id, body, actor) values(?,?,?,?,?)",
                             (iso(now), op, str(body.get("id")), json.dumps(body, ensure_ascii=False), actor))
        return cur.lastrowid

    def rule_events(self, rule_id: str | None = None):
        q = "select seq, ts, op, rule_id, body, actor from regime_events"
        rows = self.c.execute(q + (" where rule_id=?" if rule_id else "") + " order by seq", (rule_id,) if rule_id else ())
        return [{"seq": r[0], "ts": r[1], "op": r[2], "rule_id": r[3], "body": json.loads(r[4]), "actor": r[5]} for r in rows]

    def rules_as_of(self, at: datetime | None = None) -> tuple[int, dict[str, dict]]:
        """Point-in-time rule vintage: the seq-order prefix before the first event stamped after `at`.

        A backdated event (stamped earlier than an already-recorded one) joins vintages only from the
        first cutoff that also covers its later-stamped predecessors; rules_version_as_of agrees exactly.
        """
        version, cur = 0, {}
        for e in self.rule_events():
            if at and e["ts"] > iso(at):
                break
            version, cur[e["rule_id"]] = e["seq"], e["body"]
        return version, cur

    def rules_version_as_of(self, at: datetime | None = None) -> int:
        """The last seq rules_as_of(at) folds. Events are append-only, so it identifies that vintage exactly."""
        if at is None:
            return self.c.execute("select coalesce(max(seq), 0) from regime_events").fetchone()[0]
        return self.c.execute(
            "select coalesce(max(seq), 0) from regime_events where seq < "
            "coalesce((select min(seq) from regime_events where ts > ?), 9223372036854775807)", (iso(at),)).fetchone()[0]

    def next_rule_change(self, at: datetime) -> str | None:
        """Time of the first rule event after `at`; the vintage rules_as_of(at) returns holds until then."""
        return self.c.execute("select min(ts) from regime_events where ts > ?", (iso(at),)).fetchone()[0]

    def add_segment(self, seg_id, path, seq_from, seq_to, sha, nbytes, now, *, state=None, sealed_relpath=None):
        state = state or ("OPEN_OR_UNCLOSED" if sha is None else "SEALED")
        self.c.execute("""INSERT INTO segments(seg_id,path,seq_from,seq_to,sha256,bytes,closed_at,state,sealed_relpath)
            VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(seg_id) DO UPDATE SET path=excluded.path,seq_from=excluded.seq_from,
            seq_to=excluded.seq_to,sha256=excluded.sha256,bytes=excluded.bytes,closed_at=excluded.closed_at,
            state=excluded.state,sealed_relpath=excluded.sealed_relpath
            WHERE segments.pinned_count=0 OR segments.sha256=excluded.sha256""",
            (seg_id, str(path), seq_from, seq_to, sha, nbytes, iso(now), state, sealed_relpath))

    def pin_segments(self, dataset_id: str, manifest: dict[str, str], *, window=None, expected_window=None):
        if not isinstance(dataset_id, str) or not dataset_id or not manifest:
            raise ValueError("dataset identity and segment hashes required")
        self.c.execute("BEGIN IMMEDIATE")
        try:
            if window is not None:
                descriptor = self.l2_descriptor(*window)
                if expected_window is not None and descriptor != expected_window:
                    raise ValueError("dataset evidence changed before pinning")
                body = json.dumps(descriptor, sort_keys=True, separators=(",", ":"))
                self.c.execute(
                    "INSERT INTO l2_dataset_windows VALUES(?,?) ON CONFLICT DO NOTHING", (dataset_id, body),
                )
                if self.l2_window(dataset_id) != descriptor:
                    raise ValueError("dataset identity already binds a different window or vintage snapshot")
            existing = dict(self.c.execute("SELECT seg_id,sha256 FROM segment_dataset_pins WHERE dataset_id=?",
                                           (dataset_id,)))
            if existing and existing != manifest:
                raise ValueError("dataset already has a different segment manifest")
            for seg_id, digest in manifest.items():
                row = self.c.execute("SELECT state,sha256 FROM segments WHERE seg_id=?", (seg_id,)).fetchone()
                if row != ("SEALED", digest) or not re.fullmatch(r"[0-9a-f]{64}", digest):
                    raise ValueError("dataset requires a sealed segment with the declared digest")
                inserted = self.c.execute(
                    "INSERT INTO segment_dataset_pins(dataset_id,seg_id,sha256) VALUES(?,?,?) ON CONFLICT DO NOTHING",
                    (dataset_id, seg_id, digest),
                ).rowcount
                if inserted:
                    self.c.execute("UPDATE segments SET pinned_count=pinned_count+1 WHERE seg_id=?", (seg_id,))
            self.c.commit()
        except BaseException:
            self.c.rollback()
            raise
        return descriptor if window is not None else None

    def l2_window(self, dataset_id):
        if not self.c.execute("SELECT 1 FROM sqlite_schema WHERE name='l2_dataset_windows'").fetchone():
            return None
        stored = self.c.execute("SELECT descriptor_json FROM l2_dataset_windows WHERE dataset_id=?", (dataset_id,)).fetchone()
        return json.loads(stored[0]) if stored else None

    def l2_windows(self, *, venue=None, symbol=None, through=None):
        if not self.c.execute("SELECT 1 FROM sqlite_schema WHERE name='l2_dataset_windows'").fetchone():
            return ()
        rows = self.c.execute(
            "SELECT dataset_id, descriptor_json FROM l2_dataset_windows ORDER BY dataset_id"
        ).fetchall()
        out = []
        for dataset_id, raw in rows:
            row = {"dataset_id": dataset_id, **json.loads(raw)}
            if venue is not None and row.get("venue", "wallex") != venue:
                continue
            if symbol is not None and row.get("symbol") != symbol:
                continue
            if through is not None and parse_ts(row["end_exclusive"]) > through:
                continue
            out.append(row)
        return tuple(out)

    def nobitex_l2_receipts(self, symbol, start, end):
        scope = (f"nobitex:{symbol}", start, end)
        return self.c.execute(
            "SELECT 'ORDERBOOK',depth_ref,provider_seq,connection_epoch,ts_recv,ts_avail,ts_event,"
            "bid,ask,bid_qty,ask_qty,depth,NULL FROM book_top "
            "WHERE instrument_id=? AND ts_recv>=? AND ts_recv<? AND depth_ref IS NOT NULL "
            "UNION ALL SELECT 'TRADE',seg_ref,provider_seq,connection_epoch,ts_recv,ts_avail,ts_event,"
            "price,qty,aggressor,NULL,NULL,trade_id FROM trades "
            "WHERE instrument_id=? AND ts_recv>=? AND ts_recv<? "
            "ORDER BY 5,2,3,1 LIMIT 50001", (*scope, *scope),
        )

    def bybit_l2_receipts(self, symbol, start, end, venue):
        return self.c.execute(
            "SELECT depth_ref,ts_recv,ts_avail,connection_epoch,provider_seq,ts_event,ts_pub,clock_status,"
            "bid,ask,bid_qty,ask_qty,depth FROM book_top "
            "WHERE instrument_id=? AND ts_recv>=? AND ts_recv<? AND depth_ref IS NOT NULL "
            "ORDER BY ts_recv,depth_ref LIMIT 50001",
            (f"{venue}:{symbol}", iso(parse_ts(start) - timedelta(hours=1)), end),
        )

    def bybit_trade_receipts(self, symbol, start, end, venue):
        return self.c.execute(
            "SELECT trade_id,seg_ref,ts_recv,ts_avail,connection_epoch,provider_seq,ts_event,ts_pub,clock_status,"
            "price,qty,aggressor FROM trades WHERE instrument_id=? AND ts_recv>=? AND ts_recv<? "
            "ORDER BY ts_recv,seg_ref,trade_id LIMIT 50001",
            (f"{venue}:{symbol}", iso(parse_ts(start) - timedelta(hours=1)), end),
        )

    def l2_descriptor(self, symbol, start, end, venue="wallex"):
        scope = (f"{venue}:{symbol}", start, end, end)
        candle = self.c.execute(
            "SELECT resolution,t,fetched_at,o,h,l,c,v FROM candle_vintages "
            "WHERE instrument_id=? AND t>=? AND t<? AND fetched_at<=? ORDER BY resolution,t,fetched_at",
            scope,
        )
        candles = _vintage_digest(candle)
        reality = self.c.execute(
            "SELECT vintage_id,account_tier,market_status,denomination_epoch,effective_from,effective_to,known_from,"
            "CASE WHEN superseded_known_at<=? THEN superseded_known_at END,bundle_sha256,bundle_json,source_ref "
            "FROM instrument_reality_vintages WHERE instrument_id=? AND (effective_to IS NULL OR effective_to>?) "
            "AND effective_from<? AND known_from<=? ORDER BY account_tier,known_from,effective_from,vintage_id",
            (end, *scope),
        )
        result = {"symbol": symbol, "start": start, "end_exclusive": end, "knowledge_cutoff": end,
                  "candle_vintages": candles, "instrument_reality_vintages": _vintage_digest(reality)}
        if venue == "nobitex":
            result.update(venue=venue, capture_receipts=_vintage_digest(self.nobitex_l2_receipts(symbol, start, end)))
        elif venue in ("bybit", "bybit-linear"):
            result.update(venue=venue, capture_receipts=_vintage_digest(self.bybit_l2_receipts(symbol, start, end, venue)))
            trades = _vintage_digest(self.bybit_trade_receipts(symbol, start, end, venue))
            if trades["rows"]:
                result["trade_receipts"] = trades
        return result

    def register_archive_root(self, path: Path):
        self.c.execute("INSERT INTO archive_roots(root) VALUES(?) ON CONFLICT DO NOTHING", (str(path.resolve()),))

    def segment_manifest(self, since=""):
        alias = "sealed_relpath" if self.schema_version >= 8 else "NULL"
        return self.c.execute(
            f"SELECT seg_id,sha256,bytes,closed_at,{alias} FROM segments WHERE seg_id>=? ORDER BY seg_id", (since,),
        )
