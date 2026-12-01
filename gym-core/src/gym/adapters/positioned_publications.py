"""Continuity checks for explicitly positioned Centrifugo subscriptions."""

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from hashlib import sha256


class PublicationGap(RuntimeError):
    def __init__(self, channel, start, detail):
        super().__init__(f"{channel}: {detail}")
        self.channel = channel
        self.start = start


@dataclass(frozen=True, slots=True)
class _Position:
    offset: int
    received: datetime
    digest: bytes | None = None


def _wire_offset(value):
    # The shared market parser preserves JSON integers as Decimal.
    if type(value) is Decimal and value.is_finite() and value.as_tuple().exponent == 0 and 0 <= value < 2**64:
        return int(value)
    return value if type(value) is int and 0 <= value < 2**64 else None


class PositionedPublications:
    def __init__(self, channels):
        self._channels = dict(enumerate(channels, start=2))
        self._positions = {}

    def acknowledge(self, reply, received):
        command = _wire_offset(reply.get("id"))
        if command is None or "subscribe" not in reply:
            return
        channel = self._channels.pop(command, None)
        state = reply["subscribe"]
        if channel is None or type(state) is not dict:
            return
        if state.get("positioned") is not True and state.get("recoverable") is not True:
            return
        offset, epoch = _wire_offset(state.get("offset", 0)), state.get("epoch")
        if offset is None or type(epoch) is not str or not epoch:
            raise PublicationGap(channel, received, "invalid positioned subscription receipt")
        # A new collector connection owns a new tracker. Offsets never cross connection epochs.
        self._positions[channel] = _Position(offset, received)

    def accept(self, channel, publication, received):
        previous = self._positions.get(channel)
        if previous is None:
            return True
        offset = _wire_offset(publication.get("offset")) if type(publication) is dict else None
        if offset is None:
            raise PublicationGap(channel, previous.received, "missing or invalid publication offset")
        fingerprint = sha256(json.dumps(publication, sort_keys=True, separators=(",", ":"), default=str).encode()).digest()
        if offset == previous.offset and (previous.digest is None or fingerprint == previous.digest):
            return False
        if offset != previous.offset + 1:
            raise PublicationGap(channel, previous.received, f"expected offset {previous.offset + 1}, received {offset}")
        self._positions[channel] = _Position(offset, received, fingerprint)
        return True

    def reject_payload(self, channel, received):
        if channel in self._positions:
            raise PublicationGap(channel, received, "unparseable positioned publication")
