"""WebSocket sharding, Bybit/Nobitex reference collectors, housekeeping, and demo feeds."""
from __future__ import annotations

import json
import random
import sqlite3
import sys
from contextlib import asynccontextmanager, closing
from datetime import datetime, timedelta
from decimal import Decimal

from ..adapters.positioned_publications import PositionedPublications
from ..adapters.store import MARKET_WAL_RETAIN_BYTES, MarketDB, move_raw_days
from ..domain.model import iso, loads
from .bybit_capture import BybitDepthCapture
from .collector_tick import write_queued_observation
from .nobitex_capture import NobitexCapture


def _c():
    return sys.modules[__package__ + ".collector"]


def _normalize_bybit_reference(raw, category, received):
    return _c().global_feed.normalize_bybit_tickers(json.loads(raw), category, received)


class _CollectorStreamsMixin:
    """Streaming, housekeeping, archiving, and synthetic demo feed methods for Collector."""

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
        async with session.ws_connect(_c().wallex.WS, heartbeat=None, receive_timeout=60, max_msg_size=_c().wallex.MAX_BODY) as ws:
            channels = _c().wallex.channels(symbols)
            connect, *subscriptions = _c().wallex.connect_cmds(channels)
            await ws.send_str(connect)
            stats = self.status["shard_stats"].setdefault(shard, {"markets": len(symbols), "reconnects": 0, "last_frame": None})
            seed = None
            epoch = None
            try:
                messages = aiter(ws)
                async for msg in messages:  # 60 s of total silence (pings come every 25 s) raises TimeoutError
                    if msg.type == _c().aiohttp.WSMsgType.TEXT:
                        if "{}" in msg.data.split("\n"):
                            await ws.send_str("{}")  # pong within 8 s or the server closes with 3012
                        stats["last_frame"] = self.status["last_frame"] = _c().now_utc()
                        if msg.data.strip() == "{}":
                            continue
                        received = stats["last_frame"]
                        ack = self._connect_ack(msg.data)
                        if ack is None:
                            await self._publish_ws_frames([(msg.data, received)], accepted_after=msg.data.count("\n"))
                            continue
                        epoch = await _c().asyncio.to_thread(self._new_epoch, shard, received)
                        async with self.market_write_lock:
                            self._start_epoch(epoch, symbols, received)
                        await self._publish_ws_frames([(msg.data, received)], epoch=epoch, accepted_after=ack)
                        for cmd in subscriptions:
                            await ws.send_str(cmd)
                        self.connected_shards.add(shard)
                        stats.update(connected_at=received, connection_epoch=epoch)
                        self.status["connected"] = True
                        self.status["shards"] = len(self.connected_shards)
                        seed = _c().asyncio.create_task(self.seed(session, symbols))
                        await _c().asyncio.sleep(0)
                        await self._stream_ws(ws, messages, stats, epoch=epoch, positions=PositionedPublications(channels))
                        break
                    elif msg.type == _c().aiohttp.WSMsgType.ERROR:
                        break
                return ws.close_code
            finally:
                self.connected_shards.discard(shard)
                self.status["connected"] = bool(self.connected_shards)
                self.status["shards"] = len(self.connected_shards)
                if epoch is not None:
                    async with self.market_write_lock:
                        self._stop_epoch(epoch, symbols, _c().now_utc())
                if seed is not None:
                    if not seed.done():
                        seed.cancel()
                    await _c().asyncio.gather(seed, return_exceptions=True)

    async def _ws_loop(self, session, symbols: list[str], shard: int):
        backoff = 1
        while True:
            started, code = _c().time.monotonic(), None
            try:
                code = await self._ws_once(session, symbols, shard)
            except (TimeoutError, _c().aiohttp.ClientError, OSError) as e:
                self.status["errors"].appendleft(f"{iso(_c().now_utc())} ws[{shard}] {type(e).__name__}: {e}"[:300])
            if code is not None and code >= 3500:
                self.status["fatal"] = f"shard {shard} close code {code}: client-side fault, not retrying"
                self.quality(_c().now_utc(), None, "SOURCE_ERROR", self.status["fatal"])
                return
            backoff = 1 if _c().time.monotonic() - started > 60 else min(backoff * 2, 60)
            self.status["reconnects"] += 1
            _c().event("reconnect", shard=shard, close_code=code, backoff_s=backoff)
            self.status["shard_stats"].setdefault(shard, {"markets": len(symbols), "reconnects": 0, "last_frame": None})["reconnects"] += 1
            await _c().asyncio.sleep(backoff)

    async def _housekeeping(self):
        async with self.publication_checkpoints():
            await self._publication_loop()

    @asynccontextmanager
    async def publication_checkpoints(self, *, interval=2.0):
        """Keep SQLite checkpoint I/O away from the connection publishing market updates."""
        previous, = self.db.c.execute("PRAGMA wal_autocheckpoint").fetchone()
        self.db.c.execute("PRAGMA wal_autocheckpoint=0")
        stop = _c().asyncio.Event()
        checkpointing = _c().asyncio.create_task(self._checkpoint_loop(stop, interval))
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
                await _c().asyncio.wait_for(stop.wait(), interval)
            except TimeoutError:
                await self._maintain(self._checkpoint_market_wal)

    def _checkpoint_market_wal(self):
        uri = self.db_path.resolve().as_uri() + "?mode=rw"
        wal = self.db_path.with_name(self.db_path.name + "-wal")
        try:
            wal_bytes = wal.stat().st_size
        except FileNotFoundError:
            wal_bytes = 0
        truncate_busy = None
        with self._wal_read_gate, closing(sqlite3.connect(uri, uri=True, isolation_level=None, timeout=0)) as db:
            busy, frames, checkpointed = db.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()
            if wal_bytes >= 4 * MARKET_WAL_RETAIN_BYTES:
                # Overlapping readers can starve a non-blocking checkpoint. Give SQLite a short
                # reader gap without waiting on the event loop or holding a publication connection.
                db.execute("PRAGMA busy_timeout=500")
                truncate_busy = bool(db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0])
            elif not busy and frames == checkpointed and wal_bytes > MARKET_WAL_RETAIN_BYTES:
                truncate_busy = bool(db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0])
        self.status["market_wal_checkpoint"] = {
            "busy": bool(busy), "frames": frames, "checkpointed_frames": checkpointed,
            "wal_bytes_before": wal_bytes, "truncate_busy": truncate_busy,
            "at": iso(_c().now_utc()),
        }

    async def _publication_loop(self):
        last_daily, last_quality, background = None, 0.0, set()

        def later(job, *args):
            # Slow file and SQL work runs beside the 2 s publication tick, never in front of it.
            task = _c().asyncio.create_task(self._maintain(job, *args))
            background.add(task)
            task.add_done_callback(background.discard)

        while True:
            await _c().asyncio.sleep(2)
            await self.publish_tick()
            now = _c().now_utc()
            if background:
                continue
            if _c().time.monotonic() - last_quality > 600:
                last_quality = _c().time.monotonic()
                later(self.refresh_quality, now)
            elif last_daily != now.date():
                last_daily = now.date()
                if self.archive:
                    later(self.archive_raw, now)
                later(self.verify_raw, now)

    async def _maintain(self, job, *args):
        try:
            # Jobs run on a worker thread and return quality events; only this loop thread writes them.
            for flag, detail in await _c().asyncio.to_thread(job, *args) or ():
                self.quality(_c().now_utc(), None, flag, detail)
        except Exception as e:  # noqa: BLE001 - maintenance must never stop collection; it is reported instead
            self.quality(_c().now_utc(), None, "MAINTENANCE_FAILED", f"{job.__name__}: {type(e).__name__}: {e}")

    def refresh_quality(self, now: datetime):
        self.data_quality = self.measure_quality(now)

    def measure_quality(self, now: datetime) -> dict:
        from ..adapters.store import MarketDB
        from .data_portal import quality_report
        db = MarketDB(self.db_path, readonly=True, history=False)
        try:
            return quality_report(db, now - timedelta(hours=24), read_gate=self._wal_read_gate)
        finally:
            db.c.close()

    def verify_raw(self, now: datetime):
        """Daily integrity sweep of yesterday's and today's closed segments (older days were checked before)."""
        from ..adapters.store import MarketDB, verify_segments
        roots = [self.seg.root] + ([self.archive[0]] if self.archive else [])
        db = MarketDB(self.db_path, readonly=True, history=False)  # this runs on a worker thread
        try:
            report = verify_segments(db, roots, (now - timedelta(days=1)).strftime("%Y%m%d"))
        finally:
            db.c.close()
        self.status["integrity"] = {"at": iso(now), **{k: v if k == "checked" else len(v) for k, v in report.items()}}
        _c().event("integrity", **self.status["integrity"])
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
            db = MarketDB(self.db_path, readonly=True, history=False)
            try:
                moved = move_raw_days(self.seg.root, folder, before, db=db)
            finally:
                db.c.close()
            self.status["archived"] = {"at": iso(now), "days": moved, "to": str(folder)}
            _c().event("archive", days=moved, to=str(folder))
        except (OSError, ValueError) as e:
            return [("ARCHIVE_FAILED", f"raw archive move: {type(e).__name__}: {e}")]
        return []

    async def _refresh_rest(self, session):
        # Network refresh cannot delay freshness checks or observation heartbeats.
        last_reseed = last_candles = last_catalog = _c().time.monotonic()
        reseed_cursor = candle_cursor = 0
        while True:
            await _c().asyncio.sleep(2)
            symbols = list(self.books)
            if session and symbols and _c().time.monotonic() - last_reseed > 60:
                last_reseed = _c().time.monotonic()
                ordered = symbols[reseed_cursor:] + symbols[:reseed_cursor]
                stale = [s for s in ordered if s not in self.tops or "STALE" in self.tops[s].flags][:_c().RESEED_BATCH]
                reseed_cursor = (reseed_cursor + _c().RESEED_BATCH) % len(symbols)
                if stale:
                    await self.seed(session, stale, trades=False)
            if session and _c().time.monotonic() - last_catalog > _c().CATALOG_REFRESH_S:
                last_catalog = _c().time.monotonic()
                await self.refresh_catalog(session)
            if session and symbols and _c().time.monotonic() - last_candles > _c().CANDLE_REFRESH_S:
                last_candles, now = _c().time.monotonic(), _c().now_utc()
                batch = (symbols[candle_cursor:] + symbols[:candle_cursor])[:_c().CANDLE_BATCH]
                candle_cursor = (candle_cursor + _c().CANDLE_BATCH) % len(symbols)
                for sym in batch:
                    await self.fetch_candles(session, sym, "1min", now - timedelta(hours=2), now)

    async def run(self):
        if self.demo:
            await self._maintain(self.recover_owned_raw, _c().now_utc())
            async with _c().asyncio.TaskGroup() as tasks:
                tasks.create_task(self._housekeeping())
                tasks.create_task(self.loop_lag.run())
                tasks.create_task(self._demo())
            return
        async with (
            _c().aiohttp.ClientSession(timeout=_c().aiohttp.ClientTimeout(total=8), trust_env=False) as reference_session,
            _c().asyncio.TaskGroup() as tasks,
        ):
            tasks.create_task(self._startup_raw_recovery())
            tasks.create_task(self._housekeeping())
            tasks.create_task(self.loop_lag.run())
            tasks.create_task(self._run_wallex())
            tasks.create_task(NobitexCapture(self).run(reference_session))
            for category in _c().global_feed.BYBIT_MARKETS:
                tasks.create_task(self._run_bybit_reference(reference_session, category))
                tasks.create_task(BybitDepthCapture(self, category).run(reference_session))

    async def _startup_raw_recovery(self):
        self.status["raw_recovery_running"] = True
        try:
            await self._maintain(self.recover_owned_raw, _c().now_utc())
        finally:
            self.status["raw_recovery_running"] = False

    async def _run_bybit_reference(self, session, category):
        delay = _c().BYBIT_REFERENCE_INTERVAL_S
        while True:
            try:
                await self._collect_bybit_reference(session, category)
            except (_c().aiohttp.ClientError, OSError, ValueError, KeyError, TypeError, ArithmeticError, sqlite3.Error) as error:
                self.quality(_c().now_utc(), None, "SOURCE_ERROR", f"bybit {category}: {type(error).__name__}: {error}")
                await _c().asyncio.sleep(delay)
                delay = min(delay * 2, _c().BYBIT_REFERENCE_MAX_DELAY_S)
            else:
                delay = _c().BYBIT_REFERENCE_INTERVAL_S
                await _c().asyncio.sleep(delay)

    async def _collect_bybit_reference(self, session, category):
        raw = await _c().global_feed.bybit_ticker_text(session, category)
        received = _c().now_utc()
        ref = await self._archive_one(f"rest:bybit:/v5/market/tickers:{category}", raw, received)
        observations = await _c().asyncio.to_thread(_normalize_bybit_reference, raw, category, received)
        if not observations:
            raise ValueError("no usable reference ticker fields")
        self._commit_public_observation(("bybit_reference", observations, ref, received))

    def _commit_public_observation(self, operation):
        self._try_db_write_or_queue(operation, lambda: write_queued_observation(self.db, operation))

    def _has_ingestion_headroom(self):
        """Reserve the bulk of the shared write queue for primary ingestion."""
        return len(self._pending_writes) < max(1, _c().MAX_PENDING_WRITES // 4)

    async def _run_wallex(self):
        async with _c().wallex.public_session() as session:
            backoff = 2
            while True:
                await self.load_catalog(session)
                if self.insts:
                    break
                self.quality(_c().now_utc(), None, "SOURCE_ERROR", "catalog produced no observable markets; retrying")
                await _c().asyncio.sleep(backoff)
                backoff = min(backoff * 2, 60)
            await self.structured_fees(session)
            symbols = list(self.insts)
            batch_size = _c().wallex.MAX_CHANNELS // 3
            shards = [symbols[i:i + batch_size] for i in range(0, len(symbols), batch_size)]
            async with _c().asyncio.TaskGroup() as tasks:
                tasks.create_task(self._refresh_rest(session))
                for i, batch in enumerate(shards):
                    tasks.create_task(self._ws_loop(session, batch, i + 1))

    def recover_owned_raw(self, now):
        """Recover an interrupted archive only after acquiring its released writer lock."""
        from ..adapters.store import recover_segments

        db = MarketDB(self.db_path)
        try:
            rows = recover_segments(db, self.seg.root, now, apply=True, owned_only=True, read_gate=self._wal_read_gate)
        finally:
            db.c.close()
        if rows:
            _c().event("raw_startup_recovery", segments=len(rows), records=sum(row["records"] for row in rows))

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
                for _, f in list(self.demo_frames(rng, st, _c().now_utc())):
                    self.handle_frame(f, _c().now_utc())
            await _c().asyncio.sleep(1)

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
