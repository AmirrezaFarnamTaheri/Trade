"""Public market-data collector actor: raw segments, change-only book tops, trades, quality."""
from __future__ import annotations

import asyncio  # noqa: F401
import copy
import json
import sqlite3
import time  # noqa: F401
from collections import Counter, deque
from contextlib import aclosing, closing, contextmanager
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import aiohttp  # noqa: F401

from ..adapters import global_feed, wallex  # noqa: F401
from ..adapters.positioned_publications import PublicationGap
from ..adapters.store import MarketDB, SegmentWriter
from ..domain.model import (
    BookSide,
    InstrumentId,
    QualityLimits,
    TradeTick,
    iso,
    levels,
    loads,
    now_utc,
    parse_ts,
)
from ..domain.units import UnitWatch
from .collector_catalog import (
    RestRate as _RestRate,
)
from .collector_catalog import (
    _CollectorCatalogMixin,
)
from .collector_catalog import (
    _positive_decimal as _positive_decimal,
)
from .collector_catalog import (
    _value as _value,
)
from .collector_catalog import (
    parse_asset_count as parse_asset_count,
)
from .collector_catalog import (
    select_universe as select_universe,
)
from .collector_policy import (  # noqa: F401
    BYBIT_REFERENCE_INTERVAL_S,
    BYBIT_REFERENCE_MAX_DELAY_S,
    CANDLE_BATCH,
    CANDLE_REFRESH_S,
    CATALOG_PATH,
    CATALOG_REFRESH_S,
    MAX_ASSETS,
    MAX_PENDING_WRITES,
    MIN_ASSETS,
    RESEED_BATCH,
    REST_REQUESTS_PER_SECOND,
    RULE_KEYS,
    RULES_PATH,
    STRUCTURED_FEE_PATH,
)
from .collector_streams import _CollectorStreamsMixin
from .collector_tick import (
    PublicationBook,
    PublicationImage,
    write_publication_tick,
    write_queued_observation,
)
from .event_log import event
from .ws_batches import receive_batches


def _normalize_bybit_reference(raw, category, received):
    return global_feed.normalize_bybit_tickers(json.loads(raw), category, received)


class RestRate(_RestRate):
    """Compatibility facade that passes its historical clock/sleep seams explicitly."""

    def __init__(self, requests_per_second=4, *, monotonic=None, sleep=None):
        super().__init__(requests_per_second,
                         monotonic=monotonic or (lambda: time.monotonic()),
                         sleep=sleep or (lambda delay: asyncio.sleep(delay)))


class Collector(_CollectorCatalogMixin, _CollectorStreamsMixin):
    def _now_utc(self):
        return self._clock() if self._clock is not None else now_utc()

    def _monotonic(self):
        return self._monotonic_clock() if self._monotonic_clock is not None else time.monotonic()

    @staticmethod
    def _reference_interval_s():
        return BYBIT_REFERENCE_INTERVAL_S

    @staticmethod
    def _pending_write_limit():
        return MAX_PENDING_WRITES

    def __init__(self, db: MarketDB, seg: SegmentWriter, symbols: list[str] | None, *, demo: bool = False,
                 lim: QualityLimits = QualityLimits(), asset_count: int | None = None,
                 add_symbols: tuple[str, ...] = (), remove_symbols: tuple[str, ...] = (), depth_levels: int = 0,
                 archive: tuple[Path, int] | None = None, clock=None, monotonic=None):
        self._clock, self._monotonic_clock = clock, monotonic
        self.candle_errors = 0  # failed history reads; a backfill must not take an outage for "no data"
        if type(depth_levels) is not int or not 0 <= depth_levels <= 20:
            raise ValueError("depth levels must be 0..20")
        self.db, self.seg, self.demo, self.lim = db, seg, demo, lim
        self.market_write_lock = asyncio.Lock()
        self._publication_active = False
        self._market_epochs = {}
        self._disconnected_at = {}
        # Maintenance threads open their own read-only connection; this one belongs to the loop thread.
        self.db_path = Path(db.c.execute("PRAGMA database_list").fetchone()[2])
        # Levels per side stored with each quote row for depth-walking replays; 0 keeps rows compact.
        self.depth_levels = depth_levels
        # (folder, days kept locally): finished raw day folders older than that move there once a day.
        self.archive = archive
        self.explicit_symbols = symbols
        self.asset_count = asset_count
        self.add_symbols = tuple(s.upper() for s in add_symbols)
        self.remove_symbols = frozenset(s.upper() for s in remove_symbols)
        self.insts: dict[str, InstrumentId] = {}
        self.names: dict[str, dict] = {}
        self.catalog: dict[str, dict] = {}
        self.catalog_received_at = None
        self.rules_received_at = None
        self.catalog_source = "SYNTHETIC" if demo else "UNAVAILABLE"
        self.books: dict[str, dict[str, BookSide | None]] = {}
        self.depth_ref: dict[str, str] = {}
        self.side_refs = {}
        self.tops = {}
        self.written: dict[str, tuple] = {}
        self.trades: dict[str, deque] = {}
        self.last_trade_ts = {}
        self.universe = {"mode": "explicit", "requested_assets": None, "selected_assets": [], "observed_markets": 0}
        self.rest_rate = RestRate(monotonic=self._monotonic)
        self.seeding: set[str] = set()
        self.connected_shards: set[int] = set()
        self.units = UnitWatch()
        from .loop_lag import LoopLag
        self.loop_lag = LoopLag()  # How late the event loop wakes, i.e. time spent in synchronous work
        self._pending_writes: deque[tuple] = deque()
        self._ws_index_transaction = False
        self.status = {"connected": False, "shards": 0, "last_frame": None, "reconnects": 0, "fatal": None,
                       "errors": deque(maxlen=20), "shard_stats": {}, "archived": None, "integrity": None,
                       "write_queue_depth": 0, "write_queue_max_depth": 0, "write_busy_deferrals": 0}
        self.data_quality: dict[str, dict] = {}  # refreshed every 10 minutes from the last day of stored quotes
        if symbols is not None:
            self.configure(symbols)

    def configure(self, symbols: list[str], catalog: dict[str, dict] | None = None):
        symbols = list(dict.fromkeys(s.upper() for s in symbols))
        self.insts = {}
        self.names = {}
        self.books = {s: {"bid": None, "ask": None} for s in symbols}
        self.depth_ref = {}
        self.side_refs = {}
        self.tops = {}
        self.written = {}
        self.trades = {s: deque(maxlen=30) for s in symbols}
        self.last_trade_ts = {}
        for s in symbols:
            m = (catalog or {}).get(s, {})
            base, quote = _value(m, "base_asset", "baseAsset"), _value(m, "quote_asset", "quoteAsset")
            self.insts[s] = InstrumentId.wallex(s, base, quote) if base and quote else InstrumentId.wallex(s)
            self.names[s] = {"en": m.get("name_en") or m.get("enName") or s,
                             "fa": m.get("name_fa") or m.get("faName") or s}
            row = self.db.c.execute("select max(ts_event) from trades where instrument_id=?", (f"wallex:{s}",)).fetchone()
            if row[0]:
                self.last_trade_ts[s] = parse_ts(row[0])
        self.universe["observed_markets"] = len(symbols)
        self.universe["observed_assets"] = list(dict.fromkeys(i.base for i in self.insts.values()))
        self.universe["websocket_shards"] = (len(symbols) + wallex.MAX_CHANNELS // 3 - 1) // (wallex.MAX_CHANNELS // 3)
        if self.universe.get("mode") == "explicit":
            self.universe["selected_assets"] = self.universe["observed_assets"]

    # --- ingestion (shared by live, REST seeding and demo) ---
    def _try_db_write_or_queue(self, op: tuple, fn) -> bool:
        """Execute a loop-thread SQLite write non-blockingly; queue in FIFO order on SQLITE_BUSY."""
        if self._pending_writes or self._publication_active:
            self._enqueue_write(op)
            return False
        timeout = None
        if not self._ws_index_transaction:
            timeout = self.db.c.execute("PRAGMA busy_timeout").fetchone()[0]
            self.db.c.execute("PRAGMA busy_timeout=0")
        try:
            fn()
            return True
        except sqlite3.OperationalError as error:
            if getattr(error, "sqlite_errorcode", 0) & 0xFF != sqlite3.SQLITE_BUSY:
                raise
            self._enqueue_write(op)
            return False
        finally:
            if timeout is not None:
                self.db.c.execute(f"PRAGMA busy_timeout={timeout}")

    def _enqueue_write(self, op: tuple) -> None:
        if len(self._pending_writes) >= MAX_PENDING_WRITES:
            self.status["fatal"] = f"SQLite write queue overflow ({MAX_PENDING_WRITES})"
            raise RuntimeError(self.status["fatal"])
        self._pending_writes.append(op)
        depth = len(self._pending_writes)
        self.status["write_queue_depth"] = depth
        self.status["write_queue_max_depth"] = max(self.status["write_queue_max_depth"], depth)
        self.status["write_busy_deferrals"] += 1

    def flush_pending_writes(self) -> int:
        """Flush queued ingestion writes in strict FIFO order under the current transaction/savepoint."""
        flushed = 0
        while self._pending_writes:
            op = self._pending_writes[0]
            write_queued_observation(self.db, op)
            self._pending_writes.popleft()
            flushed += 1
        self.status["write_queue_depth"] = len(self._pending_writes)
        return flushed

    def quality(self, now, symbol, flag, detail="", *, window_start=None, window_end=None):
        bounded = detail[:500]
        event("quality", at=iso(now), symbol=symbol, flag=flag, detail=bounded)
        self._try_db_write_or_queue(
            ("quality", now, symbol, flag, bounded, window_start, window_end),
            lambda: self.db.add_quality(now, symbol, flag, bounded, window_start=window_start, window_end=window_end),
        )
        if flag == "SOURCE_ERROR":
            self.status["errors"].appendleft(f"{iso(now)} {symbol or ''} {detail}"[:300])

    def handle_frame(self, raw: str, now: datetime):
        self.status["last_frame"] = now
        if raw.strip() == "{}":
            return  # server ping
        ref = self.seg.write("ws", raw, now)
        self._apply_frame(raw, now, now, ref)

    def _apply_frame(self, raw, received, now, ref, *, epoch=None, accepted_after=-1, positions=None):
        for index, line in enumerate(raw.split("\n")):
            if not line.strip() or line.strip() == "{}":
                continue
            channel = None
            try:
                m = loads(line)
                if not isinstance(m, dict):
                    raise ValueError("websocket message must be a JSON object")
                if "error" in m:
                    self.quality(now, None, "SOURCE_ERROR", "ws command error " + json.dumps(m["error"], default=str))
                    continue
                if index <= accepted_after:
                    continue
                if positions is not None:
                    positions.acknowledge(m, received)
                push = m.get("push") or {}
                if not isinstance(push, dict) or not isinstance(push.get("channel", ""), str):
                    raise ValueError("invalid WebSocket push envelope")
                channel = push.get("channel", "")
                p = wallex.parse_channel(channel)
                if not p or p[1] not in self.books or "pub" not in push:
                    continue
                if epoch is not None and self._market_epochs.get(p[1]) != epoch:
                    continue
                publication = push["pub"]
                if positions is not None and not positions.accept(channel, publication, received):
                    continue
                if not isinstance(publication, dict):
                    raise ValueError("invalid WebSocket publication envelope")
                data = publication.get("data", {})
                if p[0] == "depth":
                    self.on_depth(p[1], p[2], levels(data["message"] if isinstance(data, dict) else data),
                                  now, ref, received=received, epoch=epoch)
                else:
                    if not isinstance(data, dict):
                        raise ValueError("trade publication data must be an object")
                    self.on_trade(p[1], data, now, ref, received=received, epoch=epoch)
            except (ValueError, KeyError, TypeError, ArithmeticError) as e:
                if positions is not None and channel is not None:
                    positions.reject_payload(channel, received)
                self.quality(now, None, "SOURCE_ERROR", f"unparseable frame: {type(e).__name__}: {e}")

    def on_depth(self, sym, side, lv, now, ref, *, received=None, epoch=None):
        at = received or now
        previous = self.books[sym][side]
        if previous is not None and previous.ts > at:
            return
        self.books[sym][side] = BookSide(lv, at, ts_recv=at, connection_epoch=epoch)
        self.depth_ref[sym] = ref
        self.side_refs[sym, side] = ref

    def on_trade(self, sym, d, now, ref, *, received=None, epoch=None):
        trade = TradeTick.wallex(sym, d, now)
        if epoch is not None or received is not None and received != now:
            trade = replace(trade, ts_recv=received or now, connection_epoch=epoch)
        self._record_trade(trade, ref)

    async def _archive_frames(self, frames):
        async with self.market_write_lock:
            return await self.seg.write_batch_async(frames)

    async def _archive_one(self, source, raw, received):
        (ref,) = await self._archive_frames(((source, raw, received),))
        return ref

    async def _publish_ws_frames(self, frames, *, epoch=None, accepted_after=-1, positions=None):
        if not frames:
            return True
        ingress = {"connection_epoch": epoch, "accepted_after_line": accepted_after}
        async with self.market_write_lock:
            refs = await self.seg.write_batch_async(("ws", raw, at, ingress) for raw, at in frames)
            while not self._has_ingestion_headroom():
                await self._publish_locked(self._now_utc())
                if not self._has_ingestion_headroom():
                    await asyncio.sleep(.025)
            return self._index_frames(frames, refs, epoch, accepted_after, positions)

    def _index_frames(self, frames, refs, epoch, accepted_after, positions):
        available = self._now_utc()
        with self._index_ws_batch():
            for (raw, received), ref in zip(frames, refs, strict=True):
                try:
                    self._apply_frame(raw, received, max(received, available), ref,
                                      epoch=epoch, accepted_after=accepted_after, positions=positions)
                except PublicationGap as error:
                    end = max(available, frames[-1][1], received)
                    affected = [symbol for symbol, current in self._market_epochs.items() if current == epoch]
                    for symbol in affected:
                        self.quality(end, symbol, "GAP", f"WebSocket sequence gap at {ref}: {error}",
                                     window_start=min(error.start, received), window_end=end)
                    self._stop_epoch(epoch, affected, end)
                    return False
        return True

    @contextmanager
    def _index_ws_batch(self):
        conn = self.db.c
        timeout = conn.execute("PRAGMA busy_timeout").fetchone()[0]
        conn.execute("PRAGMA busy_timeout=0")
        conn.execute("SAVEPOINT ws_index_batch")
        self._ws_index_transaction = True
        try:
            yield
            conn.execute("RELEASE ws_index_batch")
        except BaseException:
            conn.execute("ROLLBACK TO ws_index_batch")
            conn.execute("RELEASE ws_index_batch")
            raise
        finally:
            self._ws_index_transaction = False
            conn.execute(f"PRAGMA busy_timeout={timeout}")

    async def _stream_ws(self, ws, messages, stats, *, epoch=None, positions=None):
        async with aclosing(receive_batches(messages)) as batches:
            async for batch in batches:
                frames = []
                terminal = False
                for msg, received in batch:
                    if msg.type == aiohttp.WSMsgType.TEXT:
                        if "{}" in msg.data.split("\n"):
                            await ws.send_str("{}")
                        stats["last_frame"] = self.status["last_frame"] = received
                        if msg.data.strip() != "{}":
                            frames.append((msg.data, received))
                    elif msg.type == aiohttp.WSMsgType.ERROR:
                        terminal = True
                        break
                contiguous = await self._publish_ws_frames(frames, epoch=epoch, positions=positions)
                if terminal or not contiguous:
                    return

    def _record_trade(self, t: TradeTick, ref: str):
        # Identical prints stay: the official API has no trade id in /v1/trades or SYMBOL@trade (checked 2026-11-08).
        sym = t.symbol
        self._try_db_write_or_queue(("trade", t, ref), lambda: self.db.add_trade(t, ref))
        self.trades[sym].appendleft(t)
        if sym not in self.last_trade_ts or t.ts_event > self.last_trade_ts[sym]:
            self.last_trade_ts[sym] = t.ts_event

    def _seed_trades(self, symbol, rows, now, ref, previous, *, received_at=None, epoch=None):
        ticks = sorted((TradeTick.wallex(symbol, row, now) for row in reversed(rows)), key=lambda t: t.ts_event)
        if not ticks:
            return
        if previous and ticks[0].ts_event > previous:
            self.quality(now, symbol, "GAP", f"REST trades do not cover {iso(previous)} to {iso(ticks[0].ts_event)}",
                         window_start=previous, window_end=max(ticks[0].ts_event, now))
        first = ticks[0].ts_event
        existing = self.db.c.execute(
            "SELECT ts_event, price, qty, aggressor FROM trades WHERE instrument_id=? AND ts_event BETWEEN ? AND ?",
            (f"wallex:{symbol}", iso(first), iso(ticks[-1].ts_event)),
        )
        # Overlap counts are estimates without venue trade IDs. Match multiplicities so distinct or repeated
        # prints in the same second can survive, while an unchanged REST batch does not add duplicate rows.
        overlap = Counter((at, Decimal(price), Decimal(qty), side) for at, price, qty, side in existing)
        last_ev = ticks[-1].ts_event
        for op in self._pending_writes:
            if op[0] == "trade":
                qt = op[1]
                if qt.symbol == symbol and first <= qt.ts_event <= last_ev:
                    overlap[(iso(qt.ts_event), qt.price, qt.qty, qt.aggressor)] += 1
        for tick in ticks:
            key = (iso(tick.ts_event), tick.price, tick.qty, tick.aggressor)
            if overlap[key]:
                overlap[key] -= 1
            else:
                if received_at is not None:
                    tick = replace(tick, ts_recv=received_at, connection_epoch=epoch)
                self._record_trade(tick, ref)

    def tick(self, now: datetime):
        if self._publication_active:
            raise RuntimeError("a collector publication is already running")
        self._accept_publication(now, write_publication_tick(self.db, self._publication_image(now)))

    def _publication_image(self, now):
        books = tuple(PublicationBook(
            self.insts[sym], sides["bid"], sides["ask"], self.depth_ref.get(sym),
            (self.side_refs.get((sym, "bid")), self.side_refs.get((sym, "ask"))),
            self.tops.get(sym), self.written.get(sym),
        ) for sym, sides in self.books.items())
        return PublicationImage(now, books, tuple(self._pending_writes), copy.deepcopy(self.units), self.lim,
                                self.depth_levels, self.status.get("publication_delayed_since"),
                                bool(self.status.get("clock_paused")))

    def _accept_publication(self, now, result):
        self.status["clock_paused"] = result.clock_paused
        if not result.clock_paused:
            self.tops, self.written, self.units = result.tops, result.written, result.units
            for _ in range(result.flushed):
                self._pending_writes.popleft()
            self.status["write_queue_depth"] = len(self._pending_writes)
            self.status.pop("publication_delayed_since", None)
        for symbol, flag, detail in result.quality:
            event("quality", at=iso(now), symbol=symbol, flag=flag, detail=detail)

    def _write_publication(self, image):
        db = MarketDB(self.db_path, publication_writer=True)
        with closing(db.c):
            return write_publication_tick(db, image)

    async def publish_tick(self, now: datetime | None = None):
        """Publish a coherent tick without running its database transaction on the event loop."""
        async with self.market_write_lock:
            await self._publish_locked(now if now is not None else self._now_utc())

    async def _publish_locked(self, at):
        image = self._publication_image(at)
        self._publication_active = True
        try:
            await self._drain_publication(image)
        finally:
            self._publication_active = False

    async def _drain_publication(self, image):
        operation = asyncio.create_task(asyncio.to_thread(self._write_publication, image))
        cancelled = False
        while True:
            try:
                self._accept_publication(image.at, await asyncio.shield(operation))
                break
            except asyncio.CancelledError:
                if operation.cancelled():
                    raise
                cancelled = True
            except sqlite3.OperationalError as error:
                if getattr(error, "sqlite_errorcode", 0) & 0xFF != sqlite3.SQLITE_BUSY:
                    raise
                self.status.setdefault("publication_delayed_since", iso(image.at))
                break
        if cancelled:
            raise asyncio.CancelledError
