"""Deterministic protective position barriers on known spot book observations."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from ..bars import qualified
from ..model import BookTop, QualityLimits

PROTECTIVE_BARRIER_TRIGGER = "PROTECTIVE_BARRIER_TRIGGER"
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MAX_AGE_NS = int(QualityLimits().stale_s * 1_000_000_000)


def epoch_ns(value):
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("barrier requires an aware clock")
    delta = value - _EPOCH
    return (delta.days * 86_400 + delta.seconds) * 1_000_000_000 + delta.microseconds * 1000


@dataclass(frozen=True, slots=True)
class BarrierSpec:
    stop_price: Decimal
    target_price: Decimal
    expire_at_ns: int

    def __post_init__(self):
        if any(type(price) is not Decimal or not price.is_finite() or price <= 0
               for price in (self.stop_price, self.target_price)) or self.stop_price == self.target_price:
            raise ValueError("barrier requires positive distinct stop and target prices")
        if type(self.expire_at_ns) is not int or not 0 < self.expire_at_ns <= 2**63 - 1:
            raise ValueError("barrier expiry requires a positive int64 epoch timestamp")

    def body(self):
        return {"stop_price": format(self.stop_price, "f"), "target_price": format(self.target_price, "f"),
                "expire_at_ns": str(self.expire_at_ns)}

    @classmethod
    def from_body(cls, body):
        return cls(Decimal(body["stop_price"]), Decimal(body["target_price"]), int(body["expire_at_ns"]))


@dataclass(frozen=True, slots=True)
class BarrierQuote:
    instrument_id: str
    available_at_ns: int
    bid: Decimal
    ask: Decimal

    def __post_init__(self):
        if (not isinstance(self.instrument_id, str) or not self.instrument_id
                or type(self.available_at_ns) is not int or self.available_at_ns <= 0):
            raise ValueError("barrier quote requires an instrument and positive known time")
        if (type(self.bid) is not Decimal or type(self.ask) is not Decimal
                or not qualified(BookTop(self.instrument_id, _EPOCH, self.bid, self.ask, None, None, frozenset()))):
            raise ValueError("barrier quote requires a qualified non-crossed spread")

    def body(self):
        return {"instrument_id": self.instrument_id, "available_at_ns": str(self.available_at_ns),
                "bid": format(self.bid, "f"), "ask": format(self.ask, "f")}

    @classmethod
    def from_body(cls, body):
        return cls(body["instrument_id"], int(body["available_at_ns"]), Decimal(body["bid"]), Decimal(body["ask"]))


@dataclass(frozen=True, slots=True)
class BarrierTrigger:
    lot_id: str
    reason: str
    triggered_at_ns: int
    quote: BarrierQuote | None

    def __post_init__(self):
        if not isinstance(self.lot_id, str) or not 1 <= len(self.lot_id) <= 128 or not self.lot_id.strip():
            raise ValueError("barrier trigger requires a named lot")
        if type(self.triggered_at_ns) is not int or self.triggered_at_ns <= 0:
            raise ValueError("barrier trigger requires an exact positive time")
        if (self.reason not in ("STOP", "TARGET", "EXPIRY")
                or type(self.quote) is not (type(None) if self.reason == "EXPIRY" else BarrierQuote)):
            raise ValueError("price and time barriers require their respective evidence")

    @property
    def key(self):
        return "protective-barrier:" + self.lot_id

    def body(self):
        return {"lot_id": self.lot_id, "reason": self.reason, "triggered_at_ns": str(self.triggered_at_ns),
                "quote": self.quote.body() if self.quote is not None else None}

    @classmethod
    def from_body(cls, body):
        quote = None if body["quote"] is None else BarrierQuote.from_body(body["quote"])
        return cls(body["lot_id"], body["reason"], int(body["triggered_at_ns"]), quote)


class PositionBarrierWorkflow:
    @staticmethod
    def evaluate(identity, instrument_id, quote, at_ns):
        barrier = identity.barrier
        if barrier is None or identity.position_side != "LONG":
            return None
        if at_ns >= barrier.expire_at_ns:
            return BarrierTrigger(identity.lot_id, "EXPIRY", at_ns, None)
        if quote is None or quote.instrument_id != instrument_id or not 0 <= at_ns - quote.available_at_ns <= _MAX_AGE_NS:
            return None
        if quote.bid <= barrier.stop_price:
            return BarrierTrigger(identity.lot_id, "STOP", at_ns, quote)
        if quote.bid >= barrier.target_price:
            return BarrierTrigger(identity.lot_id, "TARGET", at_ns, quote)
        return None
