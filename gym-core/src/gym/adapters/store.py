"""market.db (SQLite WAL) and append-only Zstd raw segments with a manifest (spec §4.5, §5.7)."""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
from datetime import datetime, timedelta
from itertools import groupby
from pathlib import Path
from uuid import uuid4

import zstandard as zstd

from ..domain.model import (
    EVENT_CLOCK_PROVEN,
    EVENT_CLOCK_UNPROVEN,
    UTC,
    BookTop,
    TradeTick,
    dec,
    iso,
    parse_ts,
)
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


class DiskLow(RuntimeError):
    """The archive volume is nearly full. Collection stops; it is never retried."""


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
    def __init__(self, path: Path, *, readonly=False, publication_writer=False):
        if readonly or publication_writer:
            mode = "ro" if readonly else "rw"
            self.c = sqlite3.connect(path.resolve().as_uri() + f"?mode={mode}", uri=True,
                                     isolation_level=None, timeout=0 if publication_writer else 30.0)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            self.c = sqlite3.connect(path, isolation_level=None, timeout=30.0)
        try:
            if publication_writer:
                self.schema_version = self.c.execute("PRAGMA user_version").fetchone()[0]
                if readonly or self.schema_version != len(MIGRATIONS):
                    raise ValueError("publication requires a current writable market store")
                self.c.execute("PRAGMA synchronous=NORMAL")
                self.c.execute("PRAGMA wal_autocheckpoint=0")
                return
            self.c.execute("pragma busy_timeout=30000")
            v = self.c.execute("pragma user_version").fetchone()[0]
            if not readonly and v <= len(MIGRATIONS):
                enable_wal(self.c)
                self.c.execute("pragma synchronous=NORMAL")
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
        inserted = self.c.execute(
            "INSERT INTO trades(instrument_id,ts_event,ts_avail,price,qty,aggressor,seg_ref,"
            "trade_id,ts_pub,ts_recv,provider_seq,connection_epoch,clock_status,clock_skew_bound_ms)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(instrument_id,trade_id) WHERE trade_id IS NOT NULL DO NOTHING",
            (identity, event[0], iso(t.ts_avail), *event[1:], seg_ref, t.trade_id, *clocks),
        ).rowcount
        if not inserted:
            prior = self.c.execute(
                "SELECT ts_event,price,qty,aggressor FROM trades WHERE instrument_id=? AND trade_id=?",
                (identity, t.trade_id),
            ).fetchone()
            if (prior[0], dec(prior[1]), dec(prior[2]), prior[3]) != (event[0], t.price, t.qty, t.aggressor):
                raise ValueError("conflicting economics for a venue trade identity")
        return bool(inserted)

    def add_book_top(self, b: BookTop, depth_ref: str | None, depth: str | None = None, *, side_refs=(None, None), venue="wallex"):
        clocks = _clock_values(b)
        self.c.execute("INSERT INTO book_top(instrument_id,ts_event,ts_avail,bid,ask,bid_qty,ask_qty,depth_ref,flags,depth,"
                       "bid_ref,ask_ref,ts_pub,ts_recv,provider_seq,connection_epoch,clock_status,clock_skew_bound_ms)"
                       " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (f"{venue}:{b.symbol}", iso(b.ts_event), iso(b.ts_avail),
                       _decimal_text(b.bid), _decimal_text(b.ask), _decimal_text(b.bid_qty), _decimal_text(b.ask_qty),
                       depth_ref, ",".join(sorted(b.flags)), depth, *side_refs, *clocks))

    def upsert_candles(self, symbol: str, resolution: str, candles: list[dict], fetched_at: datetime):
        """Retain each fetch; latest projection may advance but cannot erase older knowledge."""
        # Take the write lock before the first read: a read that later turns into a write fails at once, without
        # waiting, when another process (the collector) has committed in between.
        own = not self.c.in_transaction
        if own:
            self.c.execute("BEGIN IMMEDIATE")
        self.c.execute("SAVEPOINT candle_batch")
        try:
            for k in candles:
                row = (f"wallex:{symbol}", resolution, iso(k["t"]), *(str(k[name]) for name in "ohlcv"), iso(fetched_at))
                prior = self.c.execute("SELECT o,h,l,c,v FROM candle_vintages WHERE instrument_id=? AND resolution=? AND t=? AND fetched_at=?",
                                      (*row[:3], row[-1])).fetchone()
                if prior is not None and prior != row[3:8]:
                    raise ValueError("conflicting candle values at the same fetch identity")
                self.c.execute("INSERT OR IGNORE INTO candle_vintages(instrument_id,resolution,t,o,h,l,c,v,fetched_at)"
                               " VALUES(?,?,?,?,?,?,?,?,?)", row)
                self.c.execute("""INSERT INTO venue_candles(instrument_id,resolution,t,o,h,l,c,v,fetched_at) VALUES(?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(instrument_id,resolution,t) DO UPDATE SET o=excluded.o,h=excluded.h,l=excluded.l,
                    c=excluded.c,v=excluded.v,fetched_at=excluded.fetched_at WHERE excluded.fetched_at>venue_candles.fetched_at""", row)
            self.c.execute("RELEASE candle_batch")
            if own:
                self.c.execute("COMMIT")
        except BaseException:
            self.c.execute("ROLLBACK TO candle_batch")
            self.c.execute("RELEASE candle_batch")
            if own:
                self.c.execute("ROLLBACK")
            raise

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


def _vintage_digest(rows):
    digest = hashlib.sha256()
    count = 0
    for row in rows:
        digest.update(json.dumps(row, ensure_ascii=True, separators=(",", ":")).encode("ascii") + b"\n")
        count += 1
    return {"rows": count, "sha256": digest.hexdigest()}


def _create_owned_segment(path):
    from .raw_segment_owner import mark_owned, owner_path, try_lock

    if path.exists():
        raise FileExistsError(str(path))
    owner = owner_path(path).open("x+b")
    stream = None
    try:
        if not try_lock(owner):
            raise FileExistsError(str(path))
        stream = path.open("xb")
        mark_owned(owner)
        return owner, stream
    except BaseException:
        if stream is not None:
            stream.close()
        owner.close()
        raise


class _HashedArchiveSink:
    def __init__(self, stream):
        self.stream, self.digest = stream, hashlib.sha256()

    def write(self, data):
        written = self.stream.write(data)
        self.digest.update(memoryview(data)[:written])
        return written

    def flush(self):
        self.stream.flush()


class SegmentWriter:
    """Raw frames, append-only, one Zstd file per UTC hour.

    The manifest row is written when a file opens (sha256 NULL) and completed on rotate/close, so a hard kill
    leaves a visible unclosed row instead of an unlisted file.
    """

    def __init__(self, root: Path, db: MarketDB, flush_s: float = 2.0):
        self.root, self.db = root, db
        self.seq, self.f, self.w, self.hour = 0, None, None, None
        self._owner = None
        self._manifest_open = False

    def _open(self, hour: str):
        self.close()
        self._open_file(hour)
        self._register_open()

    def _open_file(self, hour):
        d = self.root / hour[:8]
        d.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(d).free
        if free < MIN_FREE_BYTES:
            raise DiskLow(f"only {free // 2**20} MiB free for {self.root}; move old day folders with "
                          "`gymctl raw-move` (or free space) before collecting again")
        n = 0
        while True:
            p = d / f"{hour[8:]}-{n}.jsonl.zst"
            try:
                self._owner, self.f = _create_owned_segment(p)
                break
            except FileExistsError:
                n += 1
        self.path, self.hour, self.seq_from = p, hour, self.seq + 1
        self._manifest_open = False
        self._sink = _HashedArchiveSink(self.f)
        self._closed_metadata = None
        self.w = zstd.ZstdCompressor(level=3).stream_writer(self._sink, closefd=False)

    def _register_open(self):
        if self._manifest_open:
            return
        self.db.c.execute("INSERT INTO segments(seg_id,path,seq_from,state) VALUES(?,?,?,'OPEN')",
                          (self.path.relative_to(self.root).as_posix(), str(self.path), self.seq_from))
        self._manifest_open = True

    def write(self, src: str, raw: str, now: datetime) -> str:
        (ref,) = self.write_batch(((src, raw, now),))
        return ref

    def write_batch(self, frames) -> list[str]:
        """Return references in input order after every touched segment reaches disk."""
        refs = []
        for frame in frames:
            refs.append(self._append(*frame))
        if refs:
            self._sync_block()
        return refs

    async def write_batch_async(self, frames) -> list[str]:
        """Perform raw filesystem work off-loop. The caller serializes writers."""
        operation = asyncio.create_task(self._write_batch_async(frames))
        cancelled = False
        while True:
            try:
                refs = await asyncio.shield(operation)
                break
            except asyncio.CancelledError:
                if operation.cancelled():
                    raise
                cancelled = True
        if cancelled:
            raise asyncio.CancelledError
        return refs

    async def _write_batch_async(self, frames) -> list[str]:
        refs = []
        for hour, group in groupby(frames, lambda item: self._hour(item[2])):
            items = tuple(group)
            if hour != self.hour or self.w is None:
                if self.hour is not None:
                    digest = await asyncio.to_thread(self._close_file)
                    self._register_closed(*digest)
                await asyncio.to_thread(self._open_file, hour)
            self._register_open()
            refs.extend(await asyncio.to_thread(self.write_batch, items))
        return refs

    @staticmethod
    def _hour(at):
        return at.astimezone(UTC).strftime("%Y%m%d%H")

    def _append(self, src, raw, now, ingress=None):
        hour = self._hour(now)
        if hour != self.hour or self.w is None:
            # Rotation closes and syncs the previous segment before changing its manifest.
            self._open(hour)
        self._register_open()
        self.seq += 1
        line = {"seq": self.seq, "src": src, "t": iso(now), "sha256": hashlib.sha256(raw.encode()).hexdigest(), "raw": raw}
        if ingress is not None:
            line["ingress"] = ingress
        self.w.write((json.dumps(line, ensure_ascii=False) + "\n").encode())
        return f"{self.path.relative_to(self.root).as_posix()}#{self.seq}"

    def _sync_block(self):
        self.w.flush(zstd.FLUSH_BLOCK)
        self.f.flush()
        os.fsync(self.f.fileno())

    def close(self):
        if self.hour is None:
            return
        self._register_closed(*self._close_file())

    def _close_file(self):
        if self.w is not None:
            self.w.flush(zstd.FLUSH_FRAME)
            self.w.close()
            self.f.flush()
            os.fsync(self.f.fileno())
            self._closed_metadata = self._sink.digest.hexdigest(), self.f.tell()
            self.f.close()
            self.w = self.f = None
        return self._closed_metadata

    def _register_closed(self, sha, size):
        self.db.add_segment(self.path.relative_to(self.root).as_posix(), self.path, self.seq_from, self.seq,
                            sha, size, datetime.now(UTC))
        self._owner.close()
        self._owner = None
        self.w = self.f = self.hour = None


def move_raw_days(raw: Path, target: Path, before: str, *, db: MarketDB | None = None) -> list[str]:
    """Move whole raw/YYYYMMDD day folders strictly before `before` (never today's) to `target`.

    Refuses everything if any destination day exists, so a move never merges or overwrites.
    """
    if not re.fullmatch(r"[0-9]{8}", before):
        raise ValueError("before must be YYYYMMDD")
    cutoff = min(before, datetime.now(UTC).strftime("%Y%m%d"))  # the current UTC day may still be written
    days = sorted(d for d in raw.iterdir() if d.is_dir() and re.fullmatch(r"[0-9]{8}", d.name) and d.name < cutoff) if raw.is_dir() else []
    clashes = [d.name for d in days if (target / d.name).exists()]
    if clashes:
        raise ValueError(f"destination already has {', '.join(clashes)}; nothing moved")
    if db is not None and db.schema_version >= 8 and days:
        unsealed = db.c.execute(
            "SELECT seg_id FROM segments WHERE sha256 IS NULL AND seg_id<? ORDER BY seg_id", (cutoff,),
        )
        if any(_segment_file(raw, seg_id) is not None for (seg_id,) in unsealed):
            raise ValueError("unsealed segments must be recovered or closed before moving raw days")
        pinned = db.c.execute(
            "SELECT 1 FROM segments WHERE pinned_count>0 AND substr(seg_id,1,8)<? LIMIT 1", (cutoff,),
        ).fetchone()
        registered = db.c.execute("SELECT 1 FROM archive_roots WHERE root=?", (str(target.resolve()),)).fetchone()
        if pinned and not registered:
            raise ValueError("pinned segments require a registered archive root")
    target.mkdir(parents=True, exist_ok=True)
    for day in days:
        shutil.move(day, target / day.name)
    return [d.name for d in days]


COMPACT_BUCKETS = {"1s": 19, "1min": 16}  # ISO prefix length that identifies the bucket


def compact_quotes(db: MarketDB, before: datetime, bucket: str, now: datetime) -> int:
    """Keep only the last quote row per market and bucket before `before`; returns rows removed.

    Replays over compacted time see one quote per bucket. The raw archive still holds every frame,
    and a COMPACTED quality event records the change so later runs can warn.
    """
    if bucket not in COMPACT_BUCKETS or before > now:
        raise ValueError("bucket must be 1s or 1min, and the cut must not be in the future")
    width, cut = COMPACT_BUCKETS[bucket], iso(before)
    db.c.execute("BEGIN IMMEDIATE")
    try:
        removed = db.c.execute(f"""DELETE FROM book_top WHERE ts_avail < ? AND rowid NOT IN (
            SELECT max(rowid) FROM book_top WHERE ts_avail < ? GROUP BY instrument_id, substr(ts_avail, 1, {width}))""",
                               (cut, cut)).rowcount
        db.add_quality(now, None, "COMPACTED", f"before={cut};bucket={bucket};rows={removed}")
        db.c.execute("COMMIT")
    except BaseException:
        db.c.execute("ROLLBACK")
        raise
    return removed


def _unregistered_segments(root: Path, known: set[str], since: str = "") -> list[str]:
    if not root.is_dir():
        return []
    return sorted(f"{day.name}/{item.name}" for day in root.iterdir()
                  if day.is_dir() and re.fullmatch(r"[0-9]{8}", day.name) and day.name >= since[:8]
                  for item in day.glob("*.jsonl.zst") if f"{day.name}/{item.name}" not in known)


def verify_segments(db: MarketDB, roots: list[Path], since: str = "") -> dict:
    """Re-hash closed raw segments against the manifest; `roots` are the raw folder and any archive folders.

    `unclosed` lists rows opened but never completed (the live file, or a crash tail with no hash yet);
    `unregistered` lists segment files on disk that have no manifest row at all.
    """
    report = {"checked": 0, "missing": [], "mismatched": [], "unclosed": [], "unregistered": []}
    rows = list(db.segment_manifest(since))
    known = {name for seg_id, _, _, _, alternate in rows for name in (seg_id, alternate) if name}
    for root in roots:
        report["unregistered"] += _unregistered_segments(root, known, since)
    for seg_id, sha, size, _, alternate in rows:
        if sha is None:
            report["unclosed"].append(seg_id)
            continue
        name = alternate or seg_id
        path = next((candidate for root in roots if (candidate := _segment_file(root, name)) is not None), None)
        if path is None:
            report["missing"].append(seg_id)
            continue
        with open(path, "rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        report["checked"] += 1
        if digest != sha or path.stat().st_size != size:
            report["mismatched"].append(seg_id)
    return report


def _segment_file(root, name):
    if not re.fullmatch(r"[0-9]{8}/[0-9]{2}-[0-9]+(?:\.recovered)?\.jsonl\.zst", name):
        return None
    candidate = root / name
    if not candidate.resolve().is_relative_to(root.resolve()) or not candidate.is_file():
        return None
    return candidate


def storage_forecast(db: MarketDB, raw: Path, now: datetime) -> dict:
    """Free space on the archive volume and how long until collection stops at the floor, from the last day's growth."""
    since = iso(now - timedelta(hours=24))
    written = db.c.execute("SELECT coalesce(sum(bytes), 0), min(closed_at) FROM segments WHERE closed_at >= ?", (since,)).fetchone()
    hours = max(1.0, (now - datetime.fromisoformat(written[1])).total_seconds() / 3600) if written[1] else None
    per_hour = written[0] / hours if hours else None
    probe = raw if raw.exists() else raw.parent
    free = shutil.disk_usage(probe).free
    return {"free_bytes": free, "floor_bytes": MIN_FREE_BYTES, "growth_bytes_per_hour": round(per_hour) if per_hour else None,
            "hours_to_floor": round(max(0, free - MIN_FREE_BYTES) / per_hour, 1) if per_hour else None}


def iter_segment(path: Path):
    with open(path, "rb") as f:
        yield from iter_segment_frames(f)


def iter_segment_frames(source):
    with io.TextIOWrapper(zstd.ZstdDecompressor().stream_reader(source, read_across_frames=True, closefd=False),
                          "utf-8") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def read_segment(path: Path) -> list[dict]:
    return list(iter_segment(path))


def accepted_websocket_lines(frame):
    """Read the accepted part of a recorded websocket message, including legacy segments."""
    cutoff = frame.get("ingress", {}).get("accepted_after_line", -1)
    if type(cutoff) is not int or not -1 <= cutoff <= frame["raw"].count("\n"):
        raise ValueError("invalid archived websocket line cutoff")
    for index, line in enumerate(frame["raw"].split("\n")):
        if index > cutoff and line.strip() and line.strip() != "{}":
            yield line


def readable_prefix(path: Path) -> tuple[int, int | None, int | None, bool]:
    """(records, first seq, last seq, complete) for the records a crash left readable, stopping at the first bad one.

    The collector writes one zstd frame per file and ends it only on close, so a crash tail is a frame that
    never reaches its end; `complete` is the decompressor's end-of-frame flag plus a terminated last record.
    """
    return _scan_prefix(path)[:4]


def _scan_prefix(path, emit=None):
    count, first, last = 0, None, None
    first_clock = last_clock = None
    inflate = zstd.ZstdDecompressor().decompressobj()
    buffer, broken = b"", False
    with open(path, "rb") as f:
        while (chunk := f.read(1 << 12)) and not broken:
            try:
                buffer += inflate.decompress(chunk)
            except zstd.ZstdError:
                broken = True
            *lines, buffer = buffer.split(b"\n")
            for line in lines:
                try:
                    frame = json.loads(line)
                    seq, stamp, raw = frame["seq"], parse_ts(frame["t"]), frame["raw"]
                    if (type(seq) is not int or seq <= 0 or (last is not None and seq != last + 1)
                            or hashlib.sha256(raw.encode()).hexdigest() != frame["sha256"]):
                        raise ValueError("invalid raw sequence or digest")
                except (ValueError, KeyError, TypeError, AttributeError):
                    broken = True
                    break
                first = seq if first is None else first
                first_clock = stamp if first_clock is None else first_clock
                last_clock = stamp
                last, count = seq, count + 1
                if emit is not None:
                    emit(line + b"\n")
    return count, first, last, inflate.eof and not broken and not buffer, first_clock, last_clock


def _seal_prefix(source, destination, expected):
    stage = destination.with_name(f".{destination.name}.{uuid4().hex}.tmp")
    try:
        with stage.open("xb") as output:
            with zstd.ZstdCompressor(level=3).stream_writer(output, closefd=False) as writer:
                if _scan_prefix(source, writer.write) != expected:
                    raise ValueError("raw crash tail changed during recovery")
            output.flush()
            os.fsync(output.fileno())
        if destination.exists():
            with destination.open("rb") as old, stage.open("rb") as new:
                if hashlib.file_digest(old, "sha256").digest() != hashlib.file_digest(new, "sha256").digest():
                    raise ValueError("conflicting sealed crash-tail recovery")
        else:
            os.replace(stage, destination)
    finally:
        stage.unlink(missing_ok=True)


def _quarantine_segment_refs(db, seg_id, first, last, now):
    prefix = seg_id + "#"
    for table, references in (
        ("trades", ("seg_ref",)), ("book_top", ("depth_ref", "bid_ref", "ask_ref")),
        ("global_reference_observations", ("seg_ref",)),
    ):
        scoped = " OR ".join(f"substr({key},1,?)=?" for key in references)
        cursor = db.c.execute(f"SELECT rowid AS source_rowid,* FROM {table} WHERE {scoped}",
                              (len(prefix), prefix) * len(references))
        names = tuple(col[0] for col in cursor.description)
        for row in cursor.fetchall():
            record = dict(zip(names, row, strict=True))
            refs = [record[key][len(prefix):] for key in references if (record[key] or "").startswith(prefix)]
            if any(first is None or not re.fullmatch(r"[1-9][0-9]{0,17}", ref) or not first <= int(ref) <= last
                   for ref in refs):
                db.c.execute("INSERT INTO segment_quarantine(table_name,old_rowid,segment_id,recorded_at,payload_json)"
                             " VALUES(?,?,?,?,?)",
                             (table, row[0], seg_id, iso(now), json.dumps(record, sort_keys=True)))
                db.c.execute(f"DELETE FROM {table} WHERE rowid=?", (row[0],))


def _register_recovery(db, seg_id, path, row, prefix, now):
    _, first, last, complete, earliest, latest = prefix
    alias = None
    if not complete:
        alias = seg_id.removesuffix(".jsonl.zst") + ".recovered.jsonl.zst"
        dest = path.with_name(Path(alias).name)
        _seal_prefix(path, dest, prefix)
        path = dest
        row["sealed_relpath"] = alias
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    db.c.execute("BEGIN IMMEDIATE")
    try:
        db.add_segment(seg_id, path, first or 0, last or 0, digest, path.stat().st_size, now, sealed_relpath=alias)
        _quarantine_segment_refs(db, seg_id, first, last, now)
        if alias:
            beginning, end = sorted((earliest, latest)) if earliest and latest else (None, None)
            db.add_quality(now, None, "CRASH_TAIL_RECOVERED", seg_id, window_start=beginning, window_end=end)
        db.add_quality(now, None, "SEGMENT_RECOVERED",
                       f"{seg_id}: {row['records']} verified records, seq {first}..{last}")
        db.c.commit()
    except BaseException:
        db.c.rollback()
        raise


def _inspect_tail(db, root, seg_id, now, apply, owned_only):
    from .raw_segment_owner import is_marked, owner_path, try_lock

    path = _segment_file(root, seg_id)
    if path is None:
        return None
    owner = owner_path(path)
    if owner.is_symlink():
        return None
    if owner.is_file():
        with owner.open("r+b") as marker:
            if not try_lock(marker):
                return None
            if is_marked(marker):
                return _recover_tail(db, path, seg_id, now, apply)
    if owned_only or now.timestamp() - path.stat().st_mtime < 600:
        return None
    return _recover_tail(db, path, seg_id, now, apply)


def _recover_tail(db, path, seg_id, now, apply):
    current = db.c.execute("SELECT sha256 FROM segments WHERE seg_id=?", (seg_id,)).fetchone()
    if current and current[0] is not None:
        return None
    prefix = _scan_prefix(path)
    count, first, last, complete = prefix[:4]
    with path.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    row = {"seg_id": seg_id, "records": count, "seq_from": first, "seq_to": last, "complete": complete,
           "bytes": path.stat().st_size, "sha256": sha}
    if apply:
        _register_recovery(db, seg_id, path, row, prefix, now)
    return row


def recover_segments(db: MarketDB, root: Path, now: datetime, *, apply: bool = False, owned_only=False) -> list[dict]:
    """Seal the verified crash prefix and retain the original raw evidence."""
    manifest = {seg_id: digest for seg_id, digest, _, _, _ in db.segment_manifest()}
    unregistered = [name for name in _unregistered_segments(root, set(manifest)) if not name.endswith(".recovered.jsonl.zst")]
    candidates = unregistered + [seg_id for seg_id, digest in manifest.items() if digest is None]
    out = []
    for seg_id in candidates:
        if (row := _inspect_tail(db, root, seg_id, now, apply, owned_only)) is not None:
            out.append(row)
    return out
