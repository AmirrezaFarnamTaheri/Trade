"""Immutable intent and price evidence for a sale-dependent spot buy."""

import re
from dataclasses import asdict, dataclass
from decimal import Decimal

from ..instruments.quanta import AssetScaleSpec
from ..strategy import digest

CONTINGENT_BUY_PLAN = "CONTINGENT_BUY_PLAN"
PLAN_PREFIX = "contingent-buy:"


@dataclass(frozen=True, slots=True)
class ContingentBuyPlan:
    order_id: str
    frame_id: str
    instrument_id: str
    base: AssetScaleSpec
    quote: AssetScaleSpec
    desired_quanta: int
    price_limit: Decimal
    original_cash_quanta: int
    deadline_ns: int
    max_book_age_ms: int
    sale_order_ids: tuple[str, ...]

    def __post_init__(self):
        if type(self.sale_order_ids) is not tuple or not 1 <= len(self.sale_order_ids) <= 32:
            raise ValueError("contingent buys require up to 32 sale orders")
        if any(type(v) is not str or not re.fullmatch(r"[A-Za-z0-9:._-]{1,128}", v)
               for v in (self.order_id, self.frame_id, self.instrument_id, *self.sale_order_ids)):
            raise ValueError("invalid contingent-buy identity")
        if tuple(sorted(set(self.sale_order_ids))) != self.sale_order_ids or self.order_id in self.sale_order_ids:
            raise ValueError("contingent buys require ordered, distinct sale orders")
        if (type(self.base) is not AssetScaleSpec or type(self.quote) is not AssetScaleSpec
                or self.base.asset == self.quote.asset or ":" not in self.instrument_id):
            raise ValueError("contingent buy requires an instrument and two distinct denominations")
        if any(type(v) is not int or not 0 <= v <= 2**63 - 1
               for v in (self.desired_quanta, self.original_cash_quanta, self.deadline_ns, self.max_book_age_ms)):
            raise ValueError("invalid contingent-buy quantity, budget or clock")
        if not self.desired_quanta or not self.deadline_ns or self.max_book_age_ms > 60_000:
            raise ValueError("contingent buy requires a positive quantity and bounded book age")
        if (type(self.price_limit) is not Decimal or not self.price_limit.is_finite() or self.price_limit <= 0
                or abs(self.price_limit.as_tuple().exponent) > 64 or self.price_limit.adjusted() > 63):
            raise ValueError("contingent buy requires a bounded positive price ceiling")

    @property
    def key(self):
        return PLAN_PREFIX + self.order_id

    @property
    def sha256(self):
        return digest(self.body())

    def body(self):
        return {"order_id": self.order_id, "frame_id": self.frame_id, "instrument_id": self.instrument_id,
                "base": asdict(self.base), "quote": asdict(self.quote), "desired_quanta": str(self.desired_quanta),
                "price_limit": format(self.price_limit, "f"), "original_cash_quanta": str(self.original_cash_quanta),
                "deadline_ns": str(self.deadline_ns), "max_book_age_ms": self.max_book_age_ms,
                "sale_order_ids": list(self.sale_order_ids)}

    @classmethod
    def from_body(cls, body):
        return cls(body["order_id"], body["frame_id"], body["instrument_id"], AssetScaleSpec(**body["base"]),
                   AssetScaleSpec(**body["quote"]), int(body["desired_quanta"]), Decimal(body["price_limit"]),
                   int(body["original_cash_quanta"]), int(body["deadline_ns"]), body["max_book_age_ms"],
                   tuple(body["sale_order_ids"]))
