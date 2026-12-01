"""Public market-data collector actor: raw segments, change-only book tops, trades, quality."""
from __future__ import annotations

import asyncio
import copy
import json
import random
import sqlite3
import time
from collections import Counter, deque
from contextlib import aclosing, asynccontextmanager, closing, contextmanager
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import aiohttp

from ..adapters import global_feed, wallex
from ..adapters.positioned_publications import PositionedPublications, PublicationGap
from ..adapters.public_venue_metadata import (
    FEE_SCHEDULE,
    MARKET_RULES,
    record_public_venue_metadata,
)
from ..adapters.store import MarketDB, SegmentWriter, move_raw_days
from ..domain.instruments.public_spot import public_market_rule_projection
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
from .bybit_capture import BybitDepthCapture
from .collector_tick import (
    PublicationBook,
    PublicationImage,
    write_publication_tick,
    write_queued_observation,
)
from .event_log import event
from .nobitex_capture import NobitexCapture
from .ws_batches import receive_batches

CATALOG_PATH = "/hector/web/v1/markets"
# The catalogue above carries listing facts but no order limits; those live here (minNotional refused a live
# order with error 1003 on 2026-11-14). Merged into each stored spec so the simulator enforces them.
RULES_PATH = "/v1/markets"
STRUCTURED_FEE_PATH = "/v2/structured-fee"
RULE_KEYS = ("stepSize", "tickSize", "minQty", "minNotional")
CANDLE_REFRESH_S = 60
CATALOG_REFRESH_S = 6 * 3600  # each refresh stores a new version of every market: its row carries price and volume
CANDLE_BATCH = 10
RESEED_BATCH = 5
REST_REQUESTS_PER_SECOND = 4
BYBIT_REFERENCE_INTERVAL_S = 30
BYBIT_REFERENCE_MAX_DELAY_S = 300
MIN_ASSETS = 1
MAX_ASSETS = 500
MAX_PENDING_WRITES = 4096


def _normalize_bybit_reference(raw, category, received):
    return global_feed.normalize_bybit_tickers(json.loads(raw), category, received)


def _value(m: dict, snake: str, camel: str | None = None):
    return m.get(snake) if snake in m else m.get(camel or snake)


def _positive_decimal(value) -> Decimal:
    try:
        n = Decimal(str(value or 0))
    except ArithmeticError:
        return Decimal(0)
    return n if n.is_finite() and n > 0 else Decimal(0)


def parse_asset_count(value: str) -> int | None:
    if value == "all":
        return None
    try:
        count = int(value)
    except (ValueError, TypeError):
        raise ValueError(f"assets must be all or {MIN_ASSETS}..{MAX_ASSETS}") from None
    if not MIN_ASSETS <= count <= MAX_ASSETS:
        raise ValueError(f"assets must be all or {MIN_ASSETS}..{MAX_ASSETS}")
    return count


def select_universe(markets: list[dict], asset_count: int | None) -> tuple[list[str], dict]:
    """Observe all supported spot listings, or rank a bounded non-risky subset."""
    if asset_count is not None and (type(asset_count) is not int or not MIN_ASSETS <= asset_count <= MAX_ASSETS):
        raise ValueError(f"assets must be all or {MIN_ASSETS}..{MAX_ASSETS}")
    active = [m for m in markets if m.get("symbol") and _value(m, "base_asset", "baseAsset")
              and m.get("is_spot") is True and _value(m, "quote_asset", "quoteAsset") in {"TMN", "USDT"}]
    safe = [m for m in active if "isRisky" not in (m.get("flags") or [])]
    fx_market = next((m for m in active if str(m.get("symbol")).upper() == "USDTTMN"), {})
    fx = _positive_decimal(fx_market.get("price"))
    by_base: dict[str, list[dict]] = {}
    candidates = active if asset_count is None else safe
    for m in candidates:
        by_base.setdefault(_value(m, "base_asset", "baseAsset"), []).append(m)
    if asset_count is None and len(by_base) > MAX_ASSETS:
        raise ValueError(f"all-asset collection exceeds capacity {MAX_ASSETS}; select a ranked count or explicit --watch list")

    def score(item):
        base, rows = item
        total = Decimal(0)
        for m in rows:
            volume = _positive_decimal(m.get("quote_volume_24h"))
            quote = _value(m, "quote_asset", "quoteAsset")
            total += volume / fx if quote == "TMN" and fx > 0 else volume if quote == "USDT" else 0
        return -total, base

    ranked = [base for base, _ in sorted(by_base.items(), key=score)]
    if "USDT" in by_base:
        ranked = ["USDT", *(b for b in ranked if b != "USDT")]
    bases = ranked[:asset_count]
    rank = {base: i for i, base in enumerate(bases)}
    selected = sorted(
        (m for m in candidates if _value(m, "base_asset", "baseAsset") in rank),
        key=lambda m: (rank[_value(m, "base_asset", "baseAsset")], 0 if _value(m, "quote_asset", "quoteAsset") == "TMN" else 1),
    )
    symbols = list(dict.fromkeys(str(m["symbol"]).upper() for m in selected))
    return symbols, {
        "mode": "all-spot" if asset_count is None else "ranked-spot",
        "requested_assets": asset_count,
        "selected_assets": bases,
        "available_safe_assets": len({_value(m, "base_asset", "baseAsset") for m in safe}),
        "observed_markets": len(symbols),
        "websocket_shards": (len(symbols) + wallex.MAX_CHANNELS // 3 - 1) // (wallex.MAX_CHANNELS // 3),
        "rest_requests_per_second": REST_REQUESTS_PER_SECOND,
        "excludes": ["not active spot", "unsupported quote"] + (["isRisky"] if asset_count is not None else []),
    }


class RestRate:
    def __init__(self, requests_per_second: int = REST_REQUESTS_PER_SECOND):
        self.floor = 1 / requests_per_second
        self.interval = self.floor
        self.next = 0.0
        self.recover_at = 0.0
        self.lock = asyncio.Lock()

    async def wait(self):
        while True:
            async with self.lock:
                now = time.monotonic()
                delay = self.next - now
                if delay <= 0:
                    self.next = now + self.interval
                    return
            await asyncio.sleep(delay)

    async def penalize(self):
        async with self.lock:
            self.interval = min(self.interval * 2, 5.0)
            self.recover_at = time.monotonic() + 60

    async def reward(self):
        async with self.lock:
            now = time.monotonic()
            if self.interval > self.floor and now >= self.recover_at:
                self.interval = max(self.floor, self.interval / 2)
                self.recover_at = now + 60


class Collector:
    def __init__(self, db: MarketDB, seg: SegmentWriter, symbols: list[str] | None, *, demo: bool = False,
                 lim: QualityLimits = QualityLimits(), asset_count: int | None = None,
                 add_symbols: tuple[str, ...] = (), remove_symbols: tuple[str, ...] = (), depth_levels: int = 0,
                 archive: tuple[Path, int] | None = None):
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
        self.rest_rate = RestRate()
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
                await self._publish_locked(now_utc())
                if not self._has_ingestion_headroom():
                    await asyncio.sleep(.025)
            return self._index_frames(frames, refs, epoch, accepted_after, positions)

    def _index_frames(self, frames, refs, epoch, accepted_after, positions):
        available = now_utc()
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
            await self._publish_locked(now if now is not None else now_utc())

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

    # --- live Wallex ---
    async def rest_text(self, session, path: str, **params) -> str:
        """Conservative global pacing; 429 halves the session rate before retrying."""
        for attempt in range(4):
            await self.rest_rate.wait()
            try:
                response = await wallex.get_text(session, path, **params)
            except aiohttp.ClientResponseError as e:
                if e.status != 429:
                    raise
                await self.rest_rate.penalize()
                if attempt == 3:
                    raise
                retry_after = (e.headers or {}).get("Retry-After")
                try:
                    delay = max(float(retry_after or 0), 2 ** attempt)
                except ValueError:
                    delay = 2 ** attempt
                self.quality(now_utc(), params.get("symbol"), "RATE_LIMIT",
                             f"{path} returned 429; retry in {delay:g}s; interval={self.rest_rate.interval:g}s")
                await asyncio.sleep(delay)
            else:
                await self.rest_rate.reward()
                return response
        raise AssertionError("unreachable")

    def retained_catalog(self, at):
        """Recover observation selection only; metadata versions are not fresh catalogue receipts."""
        rows = self.db.c.execute("""SELECT i.symbol,i.base,i.quote,s.spec FROM instruments i
            JOIN instrument_specs s ON s.instrument_id=i.instrument_id
            WHERE i.venue='wallex' AND s.source=? AND s.valid_from<=?
            AND (s.valid_to IS NULL OR s.valid_to>?) ORDER BY i.symbol LIMIT 1001""",
            ("rest:" + CATALOG_PATH, iso(at), iso(at))).fetchall()
        if (not rows or len(rows) > 1000 or any(type(value) is not str for row in rows for value in row)
                or sum(len(row[3].encode("utf-8")) for row in rows) > wallex.MAX_BODY):
            return []
        result = []
        try:
            for symbol, base, quote, raw in rows:
                row = loads(raw)
                if (not isinstance(row, dict) or row.get("symbol") != symbol or symbol != base + quote
                        or not symbol.isascii() or not symbol.isalnum() or not 2 <= len(symbol) <= 24
                        or _value(row, "base_asset", "baseAsset") != base or _value(row, "quote_asset", "quoteAsset") != quote
                        or type(row.get("is_spot")) is not bool):
                    raise ValueError("retained catalogue identity or eligibility is invalid")
                result.append(row)
        except (ValueError, TypeError):
            self.quality(at, None, "SOURCE_ERROR", "retained catalogue metadata is invalid; selection remains unavailable")
            return []
        return result

    async def load_catalog(self, session):
        received = True
        try:
            raw = await self.rest_text(session, CATALOG_PATH)
            now = now_utc()
            await self._archive_one("rest:" + CATALOG_PATH, raw, now)
            rows = loads(raw)["result"]["markets"]
            if not isinstance(rows, list):
                raise ValueError("catalog markets is not a list")
        except (TimeoutError, aiohttp.ClientError, ValueError, KeyError, TypeError) as e:
            now = now_utc()
            self.quality(now, None, "SOURCE_ERROR", f"catalog: {type(e).__name__}: {e}")
            rows = self.retained_catalog(now)
            if not rows:
                return
            received = False
            self.quality(now, None, "CATALOG_RETAINED", "Observation selection recovered from retained metadata; current catalogue freshness is UNKNOWN")
        catalog = {}
        for m in rows:
            if not isinstance(m, dict) or not isinstance(m.get("symbol"), str) or not m["symbol"].strip():
                self.quality(now, None, "SOURCE_ERROR", "catalog row missing symbol")
                continue
            catalog[m["symbol"].upper()] = m
        rows = list(catalog.values())
        self.catalog, self.catalog_received_at = catalog, now if received else None
        self.catalog_source = "PUBLIC_REST" if received else "RETAINED_METADATA"
        if received:
            rules = await self.trade_rules(session)
            self._store_catalog(catalog, max(now, now_utc()), True, rules)
        if self.explicit_symbols is None:
            symbols, self.universe = select_universe(rows, self.asset_count)
        else:
            symbols = self.explicit_symbols
            self.universe = {"mode": "explicit", "requested_assets": None, "selected_assets": [],
                             "observed_markets": len(symbols), "rest_requests_per_second": REST_REQUESTS_PER_SECOND}
        requested = list(dict.fromkeys(s.upper() for s in [*symbols, *self.add_symbols]))
        missing = list(dict.fromkeys([s for s in requested if s not in catalog]
                                     + [s for s in self.remove_symbols if s not in catalog]))
        for s in missing:
            self.quality(now, s, "SOURCE_ERROR", f"symbol missing from {CATALOG_PATH}")
        symbols = [s for s in requested if s in catalog and s not in self.remove_symbols]
        self.universe["added_markets"] = [s for s in self.add_symbols if s in symbols]
        self.universe["removed_markets"] = [s for s in requested if s in self.remove_symbols and s in catalog]
        self.universe["remove_requests"] = sorted(self.remove_symbols)
        self.universe["custom_note"] = "custom additions are observed only and bypass ranking filters"
        self.configure(symbols, catalog)

    async def trade_rules(self, session) -> dict:
        """Order limits per market, or {} when unreadable (stored specs then keep the limits they had)."""
        try:
            raw = await self.rest_text(session, RULES_PATH)
            received_at = now_utc()
            ref = await self._archive_one("rest:" + RULES_PATH, raw, received_at)
            symbols = loads(raw)["result"]["symbols"]
            parsed = {s.upper(): {k: m[k] for k in RULE_KEYS if m.get(k) not in (None, "")}
                      for s, m in symbols.items() if isinstance(m, dict)}
            await self._capture_public_metadata(MARKET_RULES, received_at, ref, raw,
                                                lambda: public_market_rule_projection(symbols))
            self.rules_received_at = received_at
            return parsed
        except (TimeoutError, aiohttp.ClientError, ValueError, KeyError, TypeError, AttributeError) as e:
            self.quality(now_utc(), None, "SOURCE_ERROR", f"trade rules: {type(e).__name__}: {e}")
            return {}

    async def _capture_public_metadata(self, kind, received_at, raw_ref, raw, project):
        try:
            body = project()
            async with self.market_write_lock:
                conn = self.db.c
                timeout = conn.execute("PRAGMA busy_timeout").fetchone()[0]
                conn.execute("PRAGMA busy_timeout=0")
                try:
                    record_public_venue_metadata(
                        conn, "wallex", kind, received_at=received_at, known_from=max(received_at, now_utc()),
                        raw_ref=raw_ref, raw=raw, body=body,
                    )
                finally:
                    conn.execute(f"PRAGMA busy_timeout={timeout}")
        except (sqlite3.Error, ValueError, TypeError, ArithmeticError) as error:
            self.quality(now_utc(), None, "SOURCE_ERROR", f"metadata {kind}: {type(error).__name__}: {error}")

    def _with_rules(self, symbol, row, rules):
        found = rules.get(symbol)
        if found is not None:
            return {**row, **found}
        # Unreadable or unlisted this time: keep limits already known, but only where the row has none of its own.
        prior = self.db.c.execute("select spec from instrument_specs where instrument_id=? and valid_to is null",
                                  (f"wallex:{symbol}",)).fetchone()
        known = loads(prior[0]) if prior else {}
        return {**{k: known[k] for k in RULE_KEYS if k in known}, **row}

    def _store_catalog(self, catalog, now, received, rules=None):
        for s, m in catalog.items():
            m = self._with_rules(s, m, rules or {}) if received else m
            base, quote = _value(m, "base_asset", "baseAsset"), _value(m, "quote_asset", "quoteAsset")
            if not base or not quote:
                self.quality(now, s, "SOURCE_ERROR", "catalog row missing base/quote")
                continue
            inst = InstrumentId.wallex(s, base, quote)
            names = {"en": m.get("name_en") or m.get("enName") or s,
                     "fa": m.get("name_fa") or m.get("faName") or s}
            if received:
                self.db.upsert_instrument(inst, names, m, "rest:" + CATALOG_PATH, now)

    async def structured_fees(self, session) -> dict | None:
        """Fetch and persist Wallex /v2/structured-fee maker/taker tiers; non-fatal when unreachable."""
        from .market_quality import parse_structured_fee

        try:
            raw = await self.rest_text(session, STRUCTURED_FEE_PATH)
            received_at = now_utc()
            ref = await self._archive_one("rest:" + STRUCTURED_FEE_PATH, raw, received_at)
            payload = loads(raw)
            await self._capture_public_metadata(
                FEE_SCHEDULE, received_at, ref, raw,
                lambda: parse_structured_fee(payload, fetched_at=received_at, named_levels_only=True),
            )
            vintage = parse_structured_fee(payload, fetched_at=received_at)
        except (TimeoutError, aiohttp.ClientError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as e:
            self.quality(now_utc(), None, "SOURCE_ERROR", f"structured fees: {type(e).__name__}: {e}")
            return None
        try:
            target = self.db_path.parent / "structured_fees.json"
            tmp = target.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(vintage, sort_keys=True), encoding="utf-8")
            tmp.replace(target)
        except OSError as e:
            self.quality(now_utc(), None, "SOURCE_ERROR", f"structured fees write: {type(e).__name__}: {e}")
        return vintage

    async def refresh_catalog(self, session):
        """Store the venue's current listing facts. The observed markets stay as chosen at start."""
        try:
            raw = await self.rest_text(session, CATALOG_PATH)
            now = now_utc()
            await self._archive_one("rest:" + CATALOG_PATH, raw, now)
            catalog = {m["symbol"].upper(): m for m in loads(raw)["result"]["markets"]
                       if isinstance(m, dict) and isinstance(m.get("symbol"), str) and m["symbol"].strip()}
        except (TimeoutError, aiohttp.ClientError, ValueError, KeyError, TypeError) as e:
            self.quality(now_utc(), None, "SOURCE_ERROR", f"catalog refresh: {type(e).__name__}: {e}")
            return
        rules = await self.trade_rules(session)
        async with self.market_write_lock:
            self._store_catalog(catalog, max(now, now_utc()), True, rules)
        await self.structured_fees(session)
        self.catalog, self.catalog_received_at, self.catalog_source = catalog, now, "PUBLIC_REST"

    async def seed(self, session, symbols=None, trades=True):
        """Rate-limited REST snapshots after subscribe/reconnect and for a bounded stale batch."""
        for s in symbols or list(self.insts):
            if s in self.seeding:
                continue
            self.seeding.add(s)
            epoch = self._market_epochs.get(s)
            now = now_utc()
            try:
                raw = await self.rest_text(session, "/v1/depth", symbol=s)
                now = now_utc()
                ref = await self._archive_one(f"rest:/v1/depth?symbol={s}", raw, now)
                if epoch != self._market_epochs.get(s):
                    continue
                res = loads(raw)["result"]
                now_available = max(now, now_utc())
                self.on_depth(s, "bid", levels(res["bid"]), now_available, ref, received=now, epoch=epoch)
                self.on_depth(s, "ask", levels(res["ask"]), now_available, ref, received=now, epoch=epoch)
                if trades:
                    prev = self.last_trade_ts.get(s)
                    raw = await self.rest_text(session, "/v1/trades", symbol=s)
                    now = now_utc()
                    ref = await self._archive_one(f"rest:/v1/trades?symbol={s}", raw, now)
                    if epoch != self._market_epochs.get(s):
                        continue
                    rows = loads(raw)["result"]["latestTrades"]
                    self._seed_trades(s, rows, max(now, now_utc()), ref, prev, received_at=now, epoch=epoch)
            except (TimeoutError, aiohttp.ClientError, ValueError, KeyError, TypeError, ArithmeticError) as e:
                self.quality(now, s, "SOURCE_ERROR", f"REST seed: {type(e).__name__}: {e}")
            finally:
                self.seeding.discard(s)

    def _new_epoch(self, shard, at):
        db = MarketDB(self.db_path)
        try:
            return db.allocate_connection_epoch(shard, at)
        finally:
            db.c.close()

    def _clear_book(self, symbol):
        self.books[symbol] = {"bid": None, "ask": None}
        self.depth_ref.pop(symbol, None)
        self.side_refs.pop((symbol, "bid"), None)
        self.side_refs.pop((symbol, "ask"), None)
        self.tops.pop(symbol, None)
        self.written.pop(symbol, None)

    def _start_epoch(self, epoch, symbols, at):
        for symbol in symbols:
            self._clear_book(symbol)
            self._market_epochs[symbol] = epoch
            previous = self._disconnected_at.pop(symbol, None)
            if previous is not None:
                self.quality(at, symbol, "GAP", "WebSocket disconnected until subscription resumed",
                             window_start=min(previous, at), window_end=at)

    def _stop_epoch(self, epoch, symbols, at):
        for symbol in symbols:
            if self._market_epochs.get(symbol) == epoch:
                del self._market_epochs[symbol]
                self._clear_book(symbol)
                self._disconnected_at[symbol] = at
                self.quality(at, symbol, "GAP", "WebSocket disconnected")

    @staticmethod
    def _connect_ack(raw):
        for index, line in enumerate(raw.split("\n")):
            try:
                reply = loads(line)
            except ValueError:
                continue
            if (isinstance(reply, dict) and reply.get("id") == 1
                    and isinstance(reply.get("connect"), dict) and "error" not in reply):
                return index
        return None

    async def _ws_once(self, session, symbols: list[str], shard: int) -> int | None:
        async with session.ws_connect(wallex.WS, heartbeat=None, receive_timeout=60, max_msg_size=wallex.MAX_BODY) as ws:
            channels = wallex.channels(symbols)
            connect, *subscriptions = wallex.connect_cmds(channels)
            await ws.send_str(connect)
            stats = self.status["shard_stats"].setdefault(shard, {"markets": len(symbols), "reconnects": 0, "last_frame": None})
            seed = None
            epoch = None
            try:
                messages = aiter(ws)
                async for msg in messages:  # 60 s of total silence (pings come every 25 s) raises TimeoutError
                    if msg.type == aiohttp.WSMsgType.TEXT:
                        if "{}" in msg.data.split("\n"):
                            await ws.send_str("{}")  # pong within 8 s or the server closes with 3012
                        stats["last_frame"] = self.status["last_frame"] = now_utc()
                        if msg.data.strip() == "{}":
                            continue
                        received = stats["last_frame"]
                        ack = self._connect_ack(msg.data)
                        if ack is None:
                            await self._publish_ws_frames([(msg.data, received)], accepted_after=msg.data.count("\n"))
                            continue
                        epoch = await asyncio.to_thread(self._new_epoch, shard, received)
                        async with self.market_write_lock:
                            self._start_epoch(epoch, symbols, received)
                        await self._publish_ws_frames([(msg.data, received)], epoch=epoch, accepted_after=ack)
                        for cmd in subscriptions:
                            await ws.send_str(cmd)
                        self.connected_shards.add(shard)
                        stats.update(connected_at=received, connection_epoch=epoch)
                        self.status["connected"] = True
                        self.status["shards"] = len(self.connected_shards)
                        seed = asyncio.create_task(self.seed(session, symbols))
                        await asyncio.sleep(0)
                        await self._stream_ws(ws, messages, stats, epoch=epoch, positions=PositionedPublications(channels))
                        break
                    elif msg.type == aiohttp.WSMsgType.ERROR:
                        break
                return ws.close_code
            finally:
                self.connected_shards.discard(shard)
                self.status["connected"] = bool(self.connected_shards)
                self.status["shards"] = len(self.connected_shards)
                if epoch is not None:
                    async with self.market_write_lock:
                        self._stop_epoch(epoch, symbols, now_utc())
                if seed is not None:
                    if not seed.done():
                        seed.cancel()
                    await asyncio.gather(seed, return_exceptions=True)

    async def _ws_loop(self, session, symbols: list[str], shard: int):
        backoff = 1
        while True:
            started, code = time.monotonic(), None
            try:
                code = await self._ws_once(session, symbols, shard)
            except (TimeoutError, aiohttp.ClientError, OSError) as e:
                self.status["errors"].appendleft(f"{iso(now_utc())} ws[{shard}] {type(e).__name__}: {e}"[:300])
            if code is not None and code >= 3500:
                self.status["fatal"] = f"shard {shard} close code {code}: client-side fault, not retrying"
                self.quality(now_utc(), None, "SOURCE_ERROR", self.status["fatal"])
                return
            backoff = 1 if time.monotonic() - started > 60 else min(backoff * 2, 60)
            self.status["reconnects"] += 1
            event("reconnect", shard=shard, close_code=code, backoff_s=backoff)
            self.status["shard_stats"].setdefault(shard, {"markets": len(symbols), "reconnects": 0, "last_frame": None})["reconnects"] += 1
            await asyncio.sleep(backoff)

    async def fetch_candles(self, session, symbol: str, resolution: str, start: datetime, end: datetime) -> int:
        """Venue candles for the trade-bar cross-check; raw responses go to the segment like every other source."""
        try:
            raw = await self.rest_text(session, "/v1/udf/history", symbol=symbol, resolution=wallex.UDF_RESOLUTIONS[resolution],
                                      **{"from": int(start.timestamp()), "to": int(end.timestamp())})
            received = now_utc()
            await self._archive_one("rest:/v1/udf/history", raw, received)
            candles = wallex.parse_udf(raw)
        except (TimeoutError, aiohttp.ClientError, ValueError) as e:
            self.quality(now_utc(), symbol, "SOURCE_ERROR", f"udf history: {type(e).__name__}: {e}")
            self.candle_errors += 1
            return 0
        async with self.market_write_lock:
            self.db.upsert_candles(symbol, resolution, candles, max(received, now_utc()))
        return len(candles)

    async def _housekeeping(self):
        async with self.publication_checkpoints():
            await self._publication_loop()

    @asynccontextmanager
    async def publication_checkpoints(self, *, interval=2.0):
        """Keep SQLite checkpoint I/O away from the connection publishing market updates."""
        previous, = self.db.c.execute("PRAGMA wal_autocheckpoint").fetchone()
        self.db.c.execute("PRAGMA wal_autocheckpoint=0")
        stop = asyncio.Event()
        checkpointing = asyncio.create_task(self._checkpoint_loop(stop, interval))
        try:
            yield
        finally:
            stop.set()
            try:
                await checkpointing
            finally:
                self.db.c.execute(f"PRAGMA wal_autocheckpoint={previous}")

    async def _checkpoint_loop(self, stop, interval):
        while not stop.is_set():
            try:
                await asyncio.wait_for(stop.wait(), interval)
            except TimeoutError:
                await self._maintain(self._checkpoint_market_wal)

    def _checkpoint_market_wal(self):
        uri = self.db_path.resolve().as_uri() + "?mode=rw"
        with closing(sqlite3.connect(uri, uri=True, isolation_level=None, timeout=0)) as db:
            db.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()

    async def _publication_loop(self):
        last_daily, last_quality, background = None, 0.0, set()

        def later(job, *args):
            # Slow file and SQL work runs beside the 2 s publication tick, never in front of it.
            task = asyncio.create_task(self._maintain(job, *args))
            background.add(task)
            task.add_done_callback(background.discard)

        while True:
            await asyncio.sleep(2)
            await self.publish_tick()
            now = now_utc()
            if background:
                continue
            if time.monotonic() - last_quality > 600:
                last_quality = time.monotonic()
                later(self.refresh_quality, now)
            elif last_daily != now.date():
                last_daily = now.date()
                if self.archive:
                    later(self.archive_raw, now)
                later(self.verify_raw, now)

    async def _maintain(self, job, *args):
        try:
            # Jobs run on a worker thread and return quality events; only this loop thread writes them.
            for flag, detail in await asyncio.to_thread(job, *args) or ():
                self.quality(now_utc(), None, flag, detail)
        except Exception as e:  # noqa: BLE001 - maintenance must never stop collection; it is reported instead
            self.quality(now_utc(), None, "MAINTENANCE_FAILED", f"{job.__name__}: {type(e).__name__}: {e}")

    def refresh_quality(self, now: datetime):
        self.data_quality = self.measure_quality(now)

    def measure_quality(self, now: datetime) -> dict:
        from ..adapters.store import MarketDB
        from .data_portal import quality_report
        db = MarketDB(self.db_path, readonly=True)
        try:
            return quality_report(db, now - timedelta(hours=24))
        finally:
            db.c.close()

    def verify_raw(self, now: datetime):
        """Daily integrity sweep of yesterday's and today's closed segments (older days were checked before)."""
        from ..adapters.store import MarketDB, verify_segments
        roots = [self.seg.root] + ([self.archive[0]] if self.archive else [])
        db = MarketDB(self.db_path, readonly=True)  # this runs on a worker thread
        try:
            report = verify_segments(db, roots, (now - timedelta(days=1)).strftime("%Y%m%d"))
        finally:
            db.c.close()
        self.status["integrity"] = {"at": iso(now), **{k: v if k == "checked" else len(v) for k, v in report.items()}}
        event("integrity", **self.status["integrity"])
        live = self.seg.path.relative_to(self.seg.root).as_posix() if self.seg.w else None
        return ([("SEGMENT_CORRUPT", f"{seg_id} no longer matches its manifest hash") for seg_id in report["mismatched"]]
                + [("SEGMENT_UNCLOSED", f"{seg_id} was opened but never closed; its tail has no manifest hash")
                   for seg_id in report["unclosed"] if seg_id != live]
                + [("SEGMENT_UNREGISTERED", f"{seg_id} is on disk with no manifest row") for seg_id in report["unregistered"]])

    def archive_raw(self, now: datetime):
        """Move finished raw day folders older than the kept days; a failure is reported, never fatal."""
        folder, keep = self.archive
        before = (now - timedelta(days=keep)).strftime("%Y%m%d")
        try:
            db = MarketDB(self.db_path, readonly=True)
            try:
                moved = move_raw_days(self.seg.root, folder, before, db=db)
            finally:
                db.c.close()
            self.status["archived"] = {"at": iso(now), "days": moved, "to": str(folder)}
            event("archive", days=moved, to=str(folder))
        except (OSError, ValueError) as e:
            return [("ARCHIVE_FAILED", f"raw archive move: {type(e).__name__}: {e}")]
        return []

    async def _refresh_rest(self, session):
        # Network refresh cannot delay freshness checks or observation heartbeats.
        last_reseed = last_candles = last_catalog = time.monotonic()
        reseed_cursor = candle_cursor = 0
        while True:
            await asyncio.sleep(2)
            symbols = list(self.books)
            if session and symbols and time.monotonic() - last_reseed > 60:
                last_reseed = time.monotonic()
                ordered = symbols[reseed_cursor:] + symbols[:reseed_cursor]
                stale = [s for s in ordered if s not in self.tops or "STALE" in self.tops[s].flags][:RESEED_BATCH]
                reseed_cursor = (reseed_cursor + RESEED_BATCH) % len(symbols)
                if stale:
                    await self.seed(session, stale, trades=False)
            if session and time.monotonic() - last_catalog > CATALOG_REFRESH_S:
                last_catalog = time.monotonic()
                await self.refresh_catalog(session)
            if session and symbols and time.monotonic() - last_candles > CANDLE_REFRESH_S:
                last_candles, now = time.monotonic(), now_utc()
                batch = (symbols[candle_cursor:] + symbols[:candle_cursor])[:CANDLE_BATCH]
                candle_cursor = (candle_cursor + CANDLE_BATCH) % len(symbols)
                for sym in batch:
                    await self.fetch_candles(session, sym, "1min", now - timedelta(hours=2), now)

    async def run(self):
        await self._maintain(self.recover_owned_raw, now_utc())
        if self.demo:
            async with asyncio.TaskGroup() as tasks:
                tasks.create_task(self._housekeeping())
                tasks.create_task(self.loop_lag.run())
                tasks.create_task(self._demo())
            return
        async with (
            aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8), trust_env=False) as reference_session,
            asyncio.TaskGroup() as tasks,
        ):
            tasks.create_task(self._housekeeping())
            tasks.create_task(self.loop_lag.run())
            tasks.create_task(self._run_wallex())
            tasks.create_task(NobitexCapture(self).run(reference_session))
            for category in global_feed.BYBIT_MARKETS:
                tasks.create_task(self._run_bybit_reference(reference_session, category))
                tasks.create_task(BybitDepthCapture(self, category).run(reference_session))

    async def _run_bybit_reference(self, session, category):
        delay = BYBIT_REFERENCE_INTERVAL_S
        while True:
            try:
                await self._collect_bybit_reference(session, category)
            except (aiohttp.ClientError, OSError, ValueError, KeyError, TypeError, ArithmeticError, sqlite3.Error) as error:
                self.quality(now_utc(), None, "SOURCE_ERROR", f"bybit {category}: {type(error).__name__}: {error}")
                await asyncio.sleep(delay)
                delay = min(delay * 2, BYBIT_REFERENCE_MAX_DELAY_S)
            else:
                delay = BYBIT_REFERENCE_INTERVAL_S
                await asyncio.sleep(delay)

    async def _collect_bybit_reference(self, session, category):
        raw = await global_feed.bybit_ticker_text(session, category)
        received = now_utc()
        ref = await self._archive_one(f"rest:bybit:/v5/market/tickers:{category}", raw, received)
        observations = await asyncio.to_thread(_normalize_bybit_reference, raw, category, received)
        if not observations:
            raise ValueError("no usable reference ticker fields")
        self._commit_public_observation(("bybit_reference", observations, ref, received))

    def _commit_public_observation(self, operation):
        self._try_db_write_or_queue(operation, lambda: write_queued_observation(self.db, operation))

    def _has_ingestion_headroom(self):
        """Reserve the bulk of the shared write queue for primary ingestion."""
        return len(self._pending_writes) < max(1, MAX_PENDING_WRITES // 4)

    async def _run_wallex(self):
        async with wallex.public_session() as session:
            backoff = 2
            while True:
                await self.load_catalog(session)
                if self.insts:
                    break
                self.quality(now_utc(), None, "SOURCE_ERROR", "catalog produced no observable markets; retrying")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 60)
            await self.structured_fees(session)
            symbols = list(self.insts)
            batch_size = wallex.MAX_CHANNELS // 3
            shards = [symbols[i:i + batch_size] for i in range(0, len(symbols), batch_size)]
            async with asyncio.TaskGroup() as tasks:
                tasks.create_task(self._refresh_rest(session))
                for i, batch in enumerate(shards):
                    tasks.create_task(self._ws_loop(session, batch, i + 1))

    def recover_owned_raw(self, now):
        """Recover an interrupted archive only after acquiring its released writer lock."""
        from ..adapters.store import recover_segments

        db = MarketDB(self.db_path)
        try:
            rows = recover_segments(db, self.seg.root, now, apply=True, owned_only=True)
        finally:
            db.c.close()
        if rows:
            event("raw_startup_recovery", segments=len(rows), records=sum(row["records"] for row in rows))

    # --- demo: synthetic Wallex-shaped frames through the same ingestion path ---
    def demo_frames(self, rng: random.Random, st: dict, now: datetime):
        """USDT legs random-walk with slowly changing drift; TMN legs follow USDT price x USDTTMN with a small premium."""
        px = st.setdefault("px", {"USDTTMN": Decimal(273500), "BTCUSDT": Decimal(76950), "ETHUSDT": Decimal(2240)})
        st["n"] = st.get("n", 0) + 1
        if st["n"] % 720 == 1:
            st["mu"] = {s: rng.gauss(0, 0.00001) for s in px}
        for s in px:
            px[s] *= 1 + Decimal(rng.gauss(st["mu"][s], 0.0002)).quantize(Decimal("1e-7"))
        for s, inst in self.insts.items():
            usd = px.get(inst.base + "USDT")
            mid = px.get(s) or (usd * px["USDTTMN"] * (1 + Decimal(rng.gauss(0, 0.0003))).quantize(Decimal("1e-7")) if usd else None)
            if mid is None:
                continue
            tick = Decimal(1) if inst.quote == "TMN" else Decimal("0.01")
            half = (mid * Decimal("0.0007")).quantize(tick)
            for side, sign in (("buyDepth", -1), ("sellDepth", 1)):
                lv = [((mid + sign * (half + tick * k * 3)).quantize(tick), Decimal(rng.randint(1, 900)) / 100) for k in range(10)]
                msg = ",".join(f'{{"price":{p},"quantity":{q},"sum":{p * q}}}' for p, q in lv)
                yield s, f'{{"push":{{"channel":"orderbook:{s}@{side}","pub":{{"data":{{"message":[{msg}]}}}}}}}}'
            if rng.random() < 0.4:
                buy = rng.random() < 0.5
                p = (mid + (-half if buy else half)).quantize(tick)
                d = json.dumps({"isBuyOrder": buy, "price": str(p), "quantity": str(Decimal(rng.randint(1, 500)) / 100),
                                "timestamp": iso(now.replace(microsecond=0))[:19] + "Z"})
                yield s, f'{{"push":{{"channel":"public:{s}@trade","pub":{{"data":{d}}}}}}}'

    async def _demo(self):
        rng, st = random.Random(7), {}
        self.status["connected"] = True
        while True:
            async with self.market_write_lock:
                for _, f in list(self.demo_frames(rng, st, now_utc())):
                    self.handle_frame(f, now_utc())
            await asyncio.sleep(1)

    def demo_history(self, start: datetime, end: datetime, closed, step: timedelta = timedelta(seconds=10)):
        """Synthetic past for the demo store. A pair the rules close goes silent, as the venue's book does."""
        rng, st, t = random.Random(11), {}, start
        self.db.c.execute("begin")
        while t < end:
            for s, f in list(self.demo_frames(rng, st, t)):
                if not closed(s, t):
                    self.handle_frame(f, t)
            self.tick(t)
            t += step
        self.db.c.execute("commit")
