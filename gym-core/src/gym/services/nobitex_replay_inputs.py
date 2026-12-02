"""Match archived Nobitex publications to the collector's verified receipt rows."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256

from ..adapters.nobitex import parse_nobitex_centrifugo_push
from ..domain.model import iso, parse_ts


class ReceiptMismatch(ValueError):
    """The archived feed and its indexed receipts do not agree."""


class NobitexReplayReceipts:
    def __init__(self, db, symbol, start, end):
        self.instrument = f"nobitex:{symbol}"
        self.symbol = symbol
        self.cutoff = end
        wire = symbol[:-3] + "IRT" if symbol.endswith("TMN") else symbol
        self.channels = {f"public:orderbook-{wire}": "ORDERBOOK", f"public:trades-{wire}": "TRADE"}
        self.pending = {}
        self.accepted = {}
        self.last_available = {}
        positions = {}
        epochs = set()
        for row in db.nobitex_l2_receipts(symbol, iso(start), iso(end)):
            kind, ref, offset, epoch, received, available, *_ = row
            position = kind, offset
            if (not ref or type(offset) is not int or offset < 0 or type(epoch) is not int or epoch < 1
                    or position in positions or parse_ts(available) < parse_ts(received)):
                raise ReceiptMismatch("INVALID_CAPTURE_RECEIPTS")
            self.pending[kind, ref, offset] = row
            positions[position] = epoch
            epochs.add(epoch)
        if len(epochs) > 1:
            raise ReceiptMismatch("CAPTURE_CONNECTION_GAP")
        if len(self.pending) > 50_000:
            raise ReceiptMismatch("MARKET_OBSERVATION_BOUND_EXCEEDED")
        for kind in self.channels.values():
            offsets = sorted(offset for channel, offset in positions if channel == kind)
            if offsets and offsets[-1] - offsets[0] + 1 != len(offsets):
                raise ReceiptMismatch("CAPTURE_OFFSET_GAP")

    def observations(self, ref, received, frame):
        if frame["src"] != "ws:nobitex":
            return
        for index, line in enumerate(frame["raw"].splitlines()):
            if not line.strip():
                continue
            message = json.loads(line)
            push = message.get("push", {})
            kind = self.channels.get(push.get("channel"))
            if kind is None or "pub" not in push:
                continue
            pub = push["pub"]
            offset = pub.get("offset")
            if type(offset) is not int or not 0 <= offset < 2**63:
                raise ReceiptMismatch("INVALID_NOBITEX_PUBLICATION_OFFSET")
            identity = sha256(json.dumps(pub, sort_keys=True, separators=(",", ":")).encode()).digest()
            receipt = self.pending.pop((kind, ref, offset), None)
            position = kind, offset
            if receipt is None:
                if self.accepted.get(position) == identity:
                    continue
                raise ReceiptMismatch("UNATTESTED_NOBITEX_PUBLICATION")
            if receipt[4] != iso(received):
                raise ReceiptMismatch("NOBITEX_RECEIPT_CLOCK_MISMATCH")
            self.accepted[position] = identity
            parsed_kind, snapshot = parse_nobitex_centrifugo_push(message, received)
            if kind != parsed_kind or snapshot.symbol != self.symbol:
                raise ReceiptMismatch("NOBITEX_CAPTURE_SCOPE_MISMATCH")
            available = parse_ts(receipt[5])
            prior = self.last_available.get(kind)
            if prior and (offset != prior[0] + 1 or available < prior[1]):
                raise ReceiptMismatch("NOBITEX_CAPTURE_ORDER_MISMATCH")
            self.last_available[kind] = offset, available
            depth, trades = self._evidence(kind, receipt, snapshot, received, available)
            if available < self.cutoff:
                yield available, (frame["seq"], index), ref, depth, trades

    def _evidence(self, kind, receipt, snapshot, received, available):
        if kind == "ORDERBOOK":
            depth = (("bid", snapshot.bid_levels), ("ask", snapshot.ask_levels))
            _verify_book(receipt, snapshot, received, depth)
            return depth, ()
        raw_event = datetime.fromtimestamp(snapshot.ts_event_ms // 1000, UTC).replace(
            microsecond=snapshot.ts_event_ms % 1000 * 1000,
        )
        event = iso(raw_event) if raw_event <= received else None
        if ((event, snapshot.price, snapshot.volume, snapshot.side)
                != (receipt[6], Decimal(receipt[7]), Decimal(receipt[8]), receipt[9]) or not receipt[12]):
            raise ReceiptMismatch("NOBITEX_TRADE_RECEIPT_MISMATCH")
        return (), ((self.instrument, event, iso(available), receipt[7], receipt[8], receipt[9]),)

    def finish(self):
        if self.pending:
            raise ReceiptMismatch("NOBITEX_RECEIPT_FRAME_MISSING")


def _verify_book(receipt, snapshot, received, depth):
    event = snapshot.ts_event
    expected = snapshot.bid, snapshot.ask, snapshot.bid_qty, snapshot.ask_qty
    if (receipt[6] != (iso(event) if event and event <= received else None)
            or expected != tuple(Decimal(value) for value in receipt[7:11])):
        raise ReceiptMismatch("NOBITEX_BOOK_RECEIPT_MISMATCH")
    captured = json.loads(receipt[11])
    if len(captured) != 2:
        raise ReceiptMismatch("NOBITEX_BOOK_RECEIPT_MISMATCH")
    for subset, (_, levels) in zip(captured, depth, strict=True):
        if not 1 <= len(subset) <= 20 or tuple((Decimal(p), Decimal(q)) for p, q in subset) != levels[:len(subset)]:
            raise ReceiptMismatch("NOBITEX_BOOK_RECEIPT_MISMATCH")
