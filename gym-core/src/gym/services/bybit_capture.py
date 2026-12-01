"""Supervise Bybit public depth and index archived reconstructed books."""

import asyncio
import json
import sqlite3
from contextlib import aclosing, closing
from dataclasses import replace

import aiohttp

from ..adapters.bybit_depth import DEPTH, apply_depth_update
from ..adapters.bybit_trades import parse_depth_trades
from ..adapters.global_feed import SYMBOLS
from ..adapters.store import MarketDB
from ..domain.model import (
    EVENT_CLOCK_PROVEN,
    BookSide,
    BookTop,
    InstrumentId,
    book_top,
    now_utc,
)
from .ws_batches import receive_batches

STREAM_ROOT = "wss://stream.bybit.com/v5/public"
RECEIVE_TIMEOUT_S = 45
_DECODE_ERRORS = (ValueError, KeyError, TypeError, AttributeError, ArithmeticError)


def _allocate_epoch(path, at):
    db = MarketDB(path, publication_writer=True)
    with closing(db.c):
        db.c.execute("PRAGMA busy_timeout=250")
        return db.allocate_connection_epoch(0, at)


async def _heartbeat(socket):
    while True:
        await asyncio.sleep(20)
        await socket.send_json({"op": "ping"})


async def _messages(socket):
    while True:
        async with asyncio.timeout(RECEIVE_TIMEOUT_S):
            message = await socket.receive()
        if message.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
            return
        if message.type == aiohttp.WSMsgType.TEXT:
            yield message


class BybitDepthCapture:
    def __init__(self, collector, category):
        if category not in ("spot", "linear"):
            raise ValueError("unsupported Bybit depth category")
        self.collector = collector
        self.category = category
        self.venue = "bybit" if category == "spot" else "bybit-linear"
        self.source = f"ws:bybit:{category}"
        self.depth_levels = collector.depth_levels or 20
        kind = "SPOT" if category == "spot" else "LINEAR"
        self.topics = {
            f"orderbook.{DEPTH}.{symbol}": InstrumentId(self.venue, symbol, symbol.removesuffix("USDT"), "USDT", kind)
            for symbol in sorted(SYMBOLS)
        }
        self.trade_topics = {f"publicTrade.{item.symbol}": item for item in self.topics.values()}

    async def run(self, session):
        delay = 1
        while True:
            while not self.collector._has_ingestion_headroom():
                await asyncio.sleep(.1)
            started = now_utc()
            try:
                await self._connect(session)
            except (aiohttp.ClientError, OSError, sqlite3.OperationalError, *_DECODE_ERRORS) as error:
                self.collector.quality(now_utc(), None, "SOURCE_ERROR",
                                       f"bybit depth {self.category}: {type(error).__name__}: {error}")
            if (now_utc() - started).total_seconds() >= RECEIVE_TIMEOUT_S:
                delay = 1
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)

    async def _connect(self, session):
        async with session.ws_connect(f"{STREAM_ROOT}/{self.category}", max_msg_size=500_000) as socket:
            epoch = await asyncio.to_thread(_allocate_epoch, self.collector.db_path, now_utc())
            await socket.send_json({"op": "subscribe", "args": [*self.topics, *self.trade_topics]})
            states = {}
            boundary = "DROP"
            heartbeat = asyncio.create_task(_heartbeat(socket))
            try:
                async with aclosing(receive_batches(_messages(socket))) as batches:
                    async for batch in batches:
                        await self._batch(batch, states, epoch)
            except asyncio.CancelledError:
                boundary = "GAP"
                raise
            finally:
                heartbeat.cancel()
                await asyncio.gather(heartbeat, return_exceptions=True)
                if states:
                    end = now_utc()
                    gaps = tuple((boundary, self.topics[topic], min(state.received, end), end, epoch,
                                  "Bybit depth connection ended") for topic, state in states.items())
                    self.collector._commit_public_observation(("bybit_depth", gaps))

    async def _batch(self, batch, states, epoch):
        frames = tuple((self.source, message.data, received) for message, received in batch if message.data.strip())
        if not frames:
            return
        refs = await self.collector._archive_frames(frames)
        proposed, records, error = await asyncio.to_thread(self._decode, frames, refs, dict(states), epoch)
        if not self.collector._has_ingestion_headroom():
            raise ValueError("Bybit depth suspended for primary write backlog")
        states.update(proposed)
        if records:
            self.collector._commit_public_observation(("bybit_depth", tuple(records)))
        if error is not None:
            raise error

    def _decode(self, frames, refs, states, epoch):
        records = []
        try:
            for (_, raw, received), ref in zip(frames, refs, strict=True):
                self._frame(raw, received, ref, epoch, states, records)
        except _DECODE_ERRORS as error:
            return states, records, error
        return states, records, None

    def _frame(self, raw, received, ref, epoch, states, records):
        message = json.loads(raw)
        if type(message) is not dict:
            raise ValueError("invalid Bybit depth message")
        if message.get("op") == "subscribe" and message.get("success") is not True:
            raise ValueError("Bybit rejected a public depth subscription")
        topic = message.get("topic")
        if type(topic) is not str:
            return
        if topic in self.trade_topics:
            instrument = self.trade_topics[topic]
            trades = tuple(parse_depth_trades(message, instrument.symbol, received, epoch))
            records.extend(("TRADE", instrument, trade, ref) for trade in trades)
            return
        if topic not in self.topics:
            return
        instrument = self.topics[topic]
        previous = states.get(topic)
        state = apply_depth_update(previous, message, instrument.symbol, received)
        sides = [BookSide(list(levels), received, ts_event=state.event, ts_pub=state.published,
                          ts_recv=received, provider_seq=state.update_id, connection_epoch=epoch,
                          clock_status=EVENT_CLOCK_PROVEN) for levels in (state.bids, state.asks)]
        top = book_top(instrument.symbol, *sides, received, self.collector.lim)
        depth = json.dumps([[[str(p), str(q)] for p, q in levels[:self.depth_levels]]
                            for levels in (state.bids, state.asks)], separators=(",", ":"))
        if previous is not None and message["type"] == "snapshot":
            records.append(("GAP", instrument, min(previous.received, received), received, epoch,
                            "Bybit supplied a replacement depth snapshot"))
        records.append(("BOOK", instrument, top, ref, depth))
        states[topic] = state


def write_bybit_depth(db, operation):
    _, records = operation
    db.c.execute("SAVEPOINT bybit_depth")
    try:
        available = now_utc()
        for record in records:
            _write_record(db, record, available)
        db.c.execute("RELEASE bybit_depth")
    except BaseException:
        db.c.execute("ROLLBACK TO bybit_depth")
        db.c.execute("RELEASE bybit_depth")
        raise


def _write_record(db, record, available):
    if record[0] == "TRADE":
        _, instrument, trade, ref = record
        try:
            db.add_trade(replace(trade, ts_avail=max(available, trade.ts_avail)), ref, venue=instrument.venue)
        except ValueError as error:
            if str(error) != "conflicting economics for a venue trade identity":
                raise
            _write_record(db, ("DROP", instrument, trade.ts_recv, trade.ts_recv, trade.connection_epoch,
                               "Bybit repeated a trade ID with conflicting economics"), available)
        return
    if record[0] in ("GAP", "DROP"):
        kind, instrument, start, end, epoch, detail = record
        at = max(end, available)
        db.add_quality(at, instrument.symbol, "GAP", detail, window_start=start, window_end=end,
                       venue=instrument.venue)
        if kind == "DROP":
            db.add_quality(at, instrument.symbol, "QUALITY_DROP_DETECTED", detail, window_start=start,
                           window_end=end, venue=instrument.venue)
        db.add_book_top(BookTop(instrument.symbol, at, None, None, None, None,
                               frozenset(("GAP", "STALE")), connection_epoch=epoch), None, venue=instrument.venue)
        return
    _, instrument, top, ref, depth = record
    at = max(top.ts_avail, available)
    if not db.c.execute("SELECT 1 FROM instruments WHERE instrument_id=?",
                        (f"{instrument.venue}:{instrument.symbol}",)).fetchone():
        db.upsert_instrument(instrument, {"en": instrument.symbol, "fa": instrument.symbol},
                             {"base_asset": instrument.base, "quote_asset": instrument.quote}, "ws:bybit", at)
    db.add_book_top(replace(top, ts_avail=at), ref, depth, side_refs=(ref, ref), venue=instrument.venue)
