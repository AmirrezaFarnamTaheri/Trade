"""Reconstruct Bybit depth from sealed frames and bind it to indexed availability."""

import json
from decimal import Decimal

from ..adapters.bybit_depth import apply_depth_update
from ..adapters.bybit_trades import parse_depth_trades
from ..domain.model import EVENT_CLOCK_PROVEN, iso, parse_ts
from .nobitex_replay_inputs import ReceiptMismatch

BYBIT_VENUES = ("bybit", "bybit-linear")


class BybitReplayReceipts:
    def __init__(self, db, venue, symbol, start, end, *, queue=False):
        self.symbol, self.start, self.end = symbol, start, end
        self.source = "ws:bybit:spot" if venue == "bybit" else "ws:bybit:linear"
        self.topic = f"orderbook.50.{symbol}"
        rows = list(db.bybit_l2_receipts(symbol, iso(start), iso(end), venue))
        if not rows:
            raise ReceiptMismatch("BYBIT_CAPTURE_RECEIPTS_MISSING")
        if len(rows) > 50_000:
            raise ReceiptMismatch("MARKET_OBSERVATION_BOUND_EXCEEDED")
        self.scan_start = min(start, parse_ts(rows[0][1]))
        self.pending = {row[0]: row for row in rows}
        if len(self.pending) != len(rows):
            raise ReceiptMismatch("INVALID_BYBIT_CAPTURE_RECEIPTS")
        self.epoch = self.state = self.last_available = self.opening = None
        self.trades = BybitTradeReceipts(db, venue, symbol, start, end) if queue else None
        self.opening_epoch = None
        if self.trades is not None:
            self.scan_start = min(self.scan_start, self.trades.scan_start)

    def observe(self, ref, received, frame):
        if frame["src"] != self.source:
            return None
        message = json.loads(frame["raw"])
        if self.trades is not None and message.get("topic") == f"publicTrade.{self.symbol}":
            return self.trades.observe(ref, received, frame["seq"], message)
        if message.get("topic") != self.topic:
            return None
        receipt = self.pending.pop(ref, None)
        if receipt is None or receipt[1] != iso(received):
            raise ReceiptMismatch("UNATTESTED_BYBIT_PUBLICATION")
        available, epoch = parse_ts(receipt[2]), receipt[3]
        if type(epoch) is not int or epoch < 1:
            raise ReceiptMismatch("INVALID_BYBIT_CAPTURE_EPOCH")
        if available < received or (self.last_available and available < self.last_available):
            raise ReceiptMismatch("BYBIT_CAPTURE_CLOCK_MISMATCH")
        fresh_anchor = self.epoch != epoch or message["type"] == "snapshot"
        if fresh_anchor and self.state is not None:
            if self.start <= available < self.end:
                raise ReceiptMismatch("BYBIT_DEPTH_CONTINUITY_BOUNDARY")
            if available < self.start:
                self.opening = None
                self.opening_epoch = None
        self.epoch, self.last_available = epoch, available
        previous = None if fresh_anchor else self.state
        if previous is None and message["type"] == "delta":
            self.state = None
            if self.start <= available < self.end:
                raise ReceiptMismatch("BYBIT_OPENING_SNAPSHOT_MISSING")
            return None
        state = apply_depth_update(previous, message, self.symbol, received)
        _verify_depth(state, receipt)
        self.state = state
        row = available, (frame["seq"], 0), ref, (("bid", state.bids), ("ask", state.asks)), ()
        if available < self.start:
            self.opening = row
            self.opening_epoch = epoch
        return row if self.start <= available < self.end else None

    def finish(self):
        if self.pending:
            raise ReceiptMismatch("BYBIT_RECEIPT_FRAME_MISSING")
        if self.trades is not None:
            self.trades.finish(self.opening_epoch)


class BybitTradeReceipts:
    def __init__(self, db, venue, symbol, start, end):
        self.instrument, self.symbol = f"{venue}:{symbol}", symbol
        self.start, self.end = start, end
        rows = list(db.bybit_trade_receipts(symbol, iso(start), iso(end), venue))
        if len(rows) > 50_000:
            raise ReceiptMismatch("MARKET_OBSERVATION_BOUND_EXCEEDED")
        self.scan_start = min(start, parse_ts(rows[0][2])) if rows else start
        self.pending = {row[0]: row for row in rows}
        self.seen = {}
        self.prior_epochs, self.window_epochs = set(), set()

    def observe(self, ref, received, sequence, message):
        prints = []
        at = None
        for trade in parse_depth_trades(message, self.symbol, received, None):
            ident = trade.trade_id
            economics = (iso(trade.ts_event), trade.price, trade.qty, trade.aggressor)
            if ident in self.seen:
                if self.seen[ident] != economics:
                    raise ReceiptMismatch("BYBIT_CONFLICTING_TRADE_IDENTITY")
                continue
            row = self.pending.pop(ident, None)
            if row is None or row[1:3] != (ref, iso(received)):
                raise ReceiptMismatch("UNATTESTED_BYBIT_TRADE")
            available, epoch = parse_ts(row[3]), row[4]
            if (available < received or (at is not None and available != at) or type(epoch) is not int or epoch < 1
                    or row[5:9] != (trade.provider_seq, economics[0], iso(trade.ts_pub), EVENT_CLOCK_PROVEN)
                    or (row[6], Decimal(row[9]), Decimal(row[10]), row[11]) != economics):
                raise ReceiptMismatch("BYBIT_TRADE_RECEIPT_MISMATCH")
            self.seen[ident] = economics
            at = available
            if available < self.start:
                self.prior_epochs.add(epoch)
            elif available < self.end:
                self.window_epochs.add(epoch)
                prints.append((self.instrument, row[6], row[3], row[9], row[10], row[11], ident))
        return (at, (sequence, 0), ref, (), tuple(prints)) if prints else None

    def finish(self, opening_epoch):
        if self.pending:
            raise ReceiptMismatch("BYBIT_TRADE_RECEIPT_FRAME_MISSING")
        if opening_epoch not in self.prior_epochs:
            raise ReceiptMismatch("BYBIT_QUEUE_TRADE_INPUTS_UNAVAILABLE")
        if self.window_epochs - {opening_epoch}:
            raise ReceiptMismatch("BYBIT_TRADE_CONTINUITY_BOUNDARY")


def _verify_depth(state, receipt):
    clocks = receipt[4:8]
    if clocks != (state.update_id, iso(state.event), iso(state.published), EVENT_CLOCK_PROVEN):
        raise ReceiptMismatch("BYBIT_CAPTURE_CLOCK_MISMATCH")
    best = state.bids[0][0], state.asks[0][0], state.bids[0][1], state.asks[0][1]
    if best != tuple(Decimal(value) for value in receipt[8:12]):
        raise ReceiptMismatch("BYBIT_DEPTH_RECEIPT_MISMATCH")
    captured = json.loads(receipt[12])
    if not isinstance(captured, list) or len(captured) != 2:
        raise ReceiptMismatch("BYBIT_DEPTH_RECEIPT_MISMATCH")
    for side, levels in zip(captured, (state.bids, state.asks), strict=True):
        if not 1 <= len(side) <= 20 or tuple((Decimal(p), Decimal(q)) for p, q in side) != levels[:len(side)]:
            raise ReceiptMismatch("BYBIT_DEPTH_RECEIPT_MISMATCH")
