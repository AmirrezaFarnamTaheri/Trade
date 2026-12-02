"""Archive and index positioned public Nobitex spot streams."""

import asyncio
import json
import sqlite3
from contextlib import aclosing, closing
from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256

import aiohttp

from ..adapters import nobitex
from ..adapters.positioned_publications import PositionedPublications, PublicationGap
from ..adapters.store import MarketDB
from ..domain.model import (
    BookSide,
    BookTop,
    InstrumentId,
    TradeTick,
    book_top,
    now_utc,
    parse_ts,
)
from .ws_batches import receive_batches

PUBLIC_SYMBOLS = ("BTCIRT", "ETHIRT", "USDTIRT", "BTCUSDT", "ETHUSDT")
RECEIVE_TIMEOUT_S = 45
RAW_SOURCE = "ws:nobitex"


def _instrument(wire_symbol):
    quote = "TMN" if wire_symbol.endswith("IRT") else "USDT"
    base = wire_symbol.removesuffix("IRT" if quote == "TMN" else "USDT")
    return InstrumentId("nobitex", base + quote, base, quote)


def _epoch(path, at):
    db = MarketDB(path, publication_writer=True)
    with closing(db.c):
        return db.allocate_connection_epoch(0, at)


class NobitexCapture:
    def __init__(self, collector):
        self.collector = collector
        self.channels = {
            f"public:{kind}-{symbol}": _instrument(symbol)
            for symbol in PUBLIC_SYMBOLS for kind in ("orderbook", "trades")
        }
        self.depth_levels = collector.depth_levels or 20

    async def run(self, session):
        delay = 1
        while True:
            while not self.collector._has_ingestion_headroom():
                await asyncio.sleep(.1)
            started = now_utc()
            try:
                await self._connect(session)
            except (aiohttp.ClientError, OSError, ValueError, sqlite3.OperationalError) as error:
                self.collector.quality(now_utc(), None, "SOURCE_ERROR", f"nobitex: {type(error).__name__}: {error}")
            if (now_utc() - started).total_seconds() >= RECEIVE_TIMEOUT_S:
                delay = 1
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)

    async def _connect(self, session):
        async with session.ws_connect(nobitex.NOBITEX_WS_URL, max_msg_size=2_000_000) as socket:
            started = now_utc()
            epoch = await asyncio.to_thread(_epoch, self.collector.db_path, started)
            wire = _NobitexConnection(self.channels, epoch, self.collector.lim, self.depth_levels)
            await socket.send_json({"id": 1, "connect": {}})
            dropped = True
            try:
                async with aclosing(receive_batches(_messages(socket))) as batches:
                    async for batch in batches:
                        await self._batch(socket, wire, batch)
            except PublicationGap as error:
                wire.gap_start = error.start
                wire.disconnect_reason = str(error)
            except asyncio.CancelledError:
                dropped = False
                raise
            finally:
                if wire.observed:
                    end = now_utc()
                    operation = ("nobitex_gap", wire.gaps(end), epoch, end, wire.disconnect_reason, dropped)
                    self.collector._commit_public_observation(operation)

    async def _batch(self, socket, wire, batch):
        frames = []
        for message, received in batch:
            if message.data.strip() == "{}":
                await socket.send_str("{}")
            elif message.data.strip():
                frames.append((RAW_SOURCE, message.data, received))
        if not frames:
            return
        refs = await self.collector._archive_frames(frames)
        for (_, raw, received), ref in zip(frames, refs, strict=True):
            for line in raw.splitlines():
                if line.strip():
                    await self._line(socket, wire, line, received, ref)

    async def _line(self, socket, wire, raw, received, ref):
        message = json.loads(raw)
        if type(message) is not dict:
            raise ValueError("Nobitex response must be a JSON object")
        if "error" in message:
            raise ValueError("Nobitex rejected a public command")
        if message.get("id") == 1 and type(message.get("connect")) is dict and not wire.connected:
            wire.connected = True
            for number, channel in wire.commands.items():
                await socket.send_json({"id": number, "subscribe": {"channel": channel}})
        elif type(message.get("subscribe")) is dict:
            wire.acknowledge(message, received)
        elif "push" in message:
            update = wire.publication(message, received)
            if update is not None:
                instrument, row, depth = update
                channel = message["push"]["channel"]
                previous = wire.observed.get(channel)
                if not self.collector._has_ingestion_headroom():
                    wire.observed.setdefault(channel, (instrument, received))
                    raise PublicationGap(channel, previous[1] if previous else received,
                                         "Nobitex suspended for primary write backlog")
                self.collector._commit_public_observation(("nobitex_update", instrument, row, ref, depth))
                wire.observed[channel] = (instrument, received)


async def _messages(socket):
    while True:
        async with asyncio.timeout(RECEIVE_TIMEOUT_S):
            message = await socket.receive()
        if message.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
            return
        if message.type == aiohttp.WSMsgType.TEXT:
            yield message


class _NobitexConnection:
    def __init__(self, channels, epoch, limits, depth_levels):
        self.channels, self.epoch, self.limits, self.depth_levels = channels, epoch, limits, depth_levels
        self.commands = dict(enumerate(channels, start=2))
        self.positions = PositionedPublications(channels)
        self.epochs, self.observed = {}, {}
        self.connected = False
        self.gap_start = None
        self.disconnect_reason = "Nobitex connection ended"

    def gaps(self, end):
        starts = {}
        for instrument, received in self.observed.values():
            starts[instrument] = min(starts.get(instrument, end), received, self.gap_start or end)
        return tuple(starts.items())

    def acknowledge(self, message, received):
        number = message.get("id")
        channel = self.commands.get(number) if type(number) is int else None
        state = message["subscribe"]
        epoch = state.get("epoch")
        if not self.connected or channel is None or channel in self.epochs:
            return
        if (not (state.get("positioned") is True or state.get("recoverable") is True)
                or type(epoch) is not str or not 1 <= len(epoch) <= 128):
            raise PublicationGap(channel, received, "Nobitex subscription did not establish its position")
        self.positions.acknowledge(message, received)
        self.epochs[channel] = epoch

    def publication(self, message, received):
        push = message["push"]
        if type(push) is not dict:
            raise ValueError("invalid Nobitex push")
        channel, pub = push.get("channel"), push.get("pub")
        if type(channel) is not str or channel not in self.epochs:
            return None
        offset = pub.get("offset") if type(pub) is dict else None
        if type(offset) is not int or not 0 <= offset < 2**63:
            self.positions.reject_payload(channel, received)
        if not self.positions.accept(channel, pub, received):
            return None
        instrument = self.channels[channel]
        try:
            kind, snapshot = nobitex.parse_nobitex_centrifugo_push(message, received)
            if kind == "ORDERBOOK":
                return instrument, self._book(snapshot, received, offset), _depth(snapshot, self.depth_levels)
            if kind == "TRADE":
                return instrument, self._trade(snapshot, channel, received, offset), None
        except (ValueError, KeyError, TypeError, ArithmeticError) as error:
            raise PublicationGap(channel, received, "invalid Nobitex market payload") from error
        raise PublicationGap(channel, received, "incomplete Nobitex market payload")

    def _book(self, snapshot, received, offset):
        event = snapshot.ts_event
        side = {"ts_event": event if event and event <= received else None, "ts_recv": received,
                "provider_seq": offset, "connection_epoch": self.epoch}
        return book_top(snapshot.symbol, BookSide(list(snapshot.bid_levels), received, **side),
                        BookSide(list(snapshot.ask_levels), received, **side), received, self.limits)

    def _trade(self, snapshot, channel, received, offset):
        stamp = snapshot.ts_event_ms
        if (not 0 < stamp < 253_402_300_800_000 or snapshot.side not in ("BUY", "SELL")
                or not snapshot.price.is_finite() or not snapshot.volume.is_finite()):
            raise ValueError("invalid Nobitex trade clock, direction or economics")
        event = datetime.fromtimestamp(stamp // 1000, UTC).replace(microsecond=stamp % 1000 * 1000)
        identity = sha256(f"{channel}:{self.epochs[channel]}:{offset}".encode()).hexdigest()
        return TradeTick(snapshot.symbol, event if event <= received else None, received, snapshot.price,
                         snapshot.volume, snapshot.side, ts_recv=received, provider_seq=offset,
                         connection_epoch=self.epoch, trade_id=identity)


def _depth(snapshot, limit):
    return json.dumps([[[str(p), str(q)] for p, q in side[:limit]]
                       for side in (snapshot.bid_levels, snapshot.ask_levels)], separators=(",", ":"))


def write_nobitex_observation(db, operation):
    db.c.execute("SAVEPOINT nobitex_observation")
    try:
        _write_observation(db, operation)
        db.c.execute("RELEASE nobitex_observation")
    except BaseException:
        db.c.execute("ROLLBACK TO nobitex_observation")
        db.c.execute("RELEASE nobitex_observation")
        raise


def _write_observation(db, operation):
    if operation[0] == "nobitex_gap":
        _, gaps, epoch, end, detail, dropped = operation
        available = max(end, now_utc())
        for instrument, start in gaps:
            db.add_quality(available, instrument.symbol, "GAP", detail,
                           window_start=start, window_end=end, venue=instrument.venue)
            if dropped:
                db.add_quality(available, instrument.symbol, "QUALITY_DROP_DETECTED", detail,
                               window_start=start, window_end=end, venue=instrument.venue)
            db.add_book_top(BookTop(instrument.symbol, available, None, None, None, None,
                                   frozenset(("GAP", "STALE")), connection_epoch=epoch), None, venue=instrument.venue)
        return
    _, instrument, row, ref, depth = operation
    available = max(row.ts_avail, now_utc())
    if not db.c.execute("SELECT 1 FROM instruments WHERE instrument_id=?",
                        (f"{instrument.venue}:{instrument.symbol}",)).fetchone():
        db.upsert_instrument(instrument, {"en": instrument.symbol, "fa": instrument.symbol},
                             {"base_asset": instrument.base, "quote_asset": instrument.quote}, RAW_SOURCE, available)
    record = replace(row, ts_avail=available)
    if isinstance(record, TradeTick):
        _write_trade(db, instrument, record, ref)
    else:
        db.add_book_top(record, ref, depth, side_refs=(ref, ref), venue=instrument.venue)


def _write_trade(db, instrument, record, ref):
    try:
        db.add_trade(record, ref, venue=instrument.venue)
    except ValueError as error:
        if str(error) != "conflicting economics for a venue trade identity":
            raise
        prior = db.c.execute(
            "SELECT ts_avail FROM trades WHERE instrument_id=? AND trade_id=?",
            (f"{instrument.venue}:{instrument.symbol}", record.trade_id),
        ).fetchone()
        if prior is None:
            raise
        end = record.ts_avail
        start = min(parse_ts(prior[0]), end)
        _write_observation(db, ("nobitex_gap", ((instrument, start),), record.connection_epoch, end,
                               f"Nobitex trade identity conflicts with an earlier receipt at {ref}", True))
