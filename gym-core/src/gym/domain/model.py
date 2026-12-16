"""Instruments, ticks, book tops and quality flags. Exact decimals only."""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

TEHRAN = ZoneInfo("Asia/Tehran")
QUOTES = ("TMN", "USDT")
EVENT_CLOCK_UNPROVEN = "EVENT_CLOCK_UNPROVEN"
EVENT_CLOCK_PROVEN = "EVENT_CLOCK_PROVEN"


def now_utc() -> datetime:
    return datetime.now(UTC)


def decimal_text(value) -> str | None:
    return None if value is None else str(value)


def canonical_json(value) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False, separators=(",", ":"))


def nonnegative_decimal(value, label: str, *, positive: bool = False) -> Decimal:
    if type(value) not in (str, int, Decimal):
        raise ValueError("invalid " + label)
    try:
        number = Decimal(value)
    except (ValueError, ArithmeticError):
        raise ValueError("invalid " + label) from None
    if not number.is_finite() or number < 0 or (positive and number == 0):
        raise ValueError("invalid " + label)
    return number


def loads(text: str):
    """JSON with every number parsed exactly from its raw text, never through float."""
    return json.loads(text, parse_float=Decimal, parse_int=Decimal)


def strict_loads(raw, what: str = "JSON", *, max_depth: int | None = None):
    """Operator/API JSON: duplicate keys and non-finite numbers are errors, never silently resolved."""
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate {what} field")
            result[key] = value
        return result

    def reject(_):
        raise ValueError(f"{what} numbers must be finite")

    def finite_float(value):
        result = float(value)
        if not math.isfinite(result):
            reject(value)
        return result

    try:
        result = json.loads(raw, object_pairs_hook=unique, parse_constant=reject, parse_float=finite_float)
    except RecursionError:
        raise ValueError(f"invalid {what}: nesting exceeds the JSON parser limit") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError(f"invalid {what}") from None
    if max_depth is not None:
        stack = [(result, 1)]
        while stack:
            value, depth = stack.pop()
            if isinstance(value, (dict, list)):
                if depth > max_depth:
                    raise ValueError(f"invalid {what}: nesting exceeds {max_depth} containers")
                children = value.values() if isinstance(value, dict) else value
                stack.extend((child, depth + 1) for child in children if isinstance(child, (dict, list)))
    return result


def dec(x) -> Decimal:
    if isinstance(x, float):
        raise TypeError("float rejected: prices and amounts must be exact decimals")
    return x if isinstance(x, Decimal) else Decimal(str(x))


def parse_ts(s: str) -> datetime:
    if not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}"
        r"(?::[0-9]{2}(?:\.[0-9]+)?)?(?:Z|[+-][0-9]{2}:[0-9]{2})?", s
    ):
        raise ValueError(f"timestamp must use a padded ISO calendar date and time: {s!r}")
    t = datetime.fromisoformat(s)
    if t.tzinfo is None:
        raise ValueError(f"ambiguous timestamp without zone: {s!r}")
    return t.astimezone(UTC)


def parse_observation_time(value: str) -> datetime:
    """Require an exact, representable UTC instant for availability and journal comparisons."""
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})", value
    ):
        raise ValueError("observation time must be zoned ISO with at most six fractional digits")
    if not value.endswith("Z") and (int(value[-5:-3]) > 23 or int(value[-2:]) > 59):
        raise ValueError("observation time has an invalid UTC offset")
    try:
        return datetime.fromisoformat(value).astimezone(UTC)
    except (ValueError, OverflowError) as exc:
        raise ValueError("observation time is invalid or outside the UTC range") from exc


def iso(t: datetime | None) -> str | None:
    # Fixed width so stored timestamps sort correctly as text.
    return None if t is None else t.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


@dataclass(frozen=True)
class InstrumentId:
    venue: str
    symbol: str
    base: str
    quote: str
    kind: str = "SPOT"

    @classmethod
    def wallex(cls, symbol: str, base: str | None = None, quote: str | None = None) -> InstrumentId:
        if base is None or quote is None:
            quote = next((q for q in QUOTES if symbol.endswith(q)), symbol[-3:])
            base = symbol[: -len(quote)]
        return cls("wallex", symbol, base, quote)


@dataclass(frozen=True)
class CurrencyUnit:
    code: str
    unit_epoch: int
    rials_per_unit: int
    effective_from: str
    evidence: str


# Wallex quotes IRT legs in toman. A redenomination opens a new epoch; it never rewrites stored rows.
TOMAN = CurrencyUnit("TMN", 1, 10, "2020-01-01T00:00:00Z", "Wallex quotes IRT legs in toman (1 TMN = 10 IRR)")


@dataclass(frozen=True)
class TradeTick:
    symbol: str
    ts_event: datetime | None
    ts_avail: datetime
    price: Decimal
    qty: Decimal
    aggressor: str  # BUY | SELL
    ts_pub: datetime | None = None
    ts_recv: datetime | None = None
    provider_seq: int | None = None
    connection_epoch: int | None = None
    clock_status: str = EVENT_CLOCK_UNPROVEN
    clock_skew_bound_ms: int | None = None
    trade_id: str | None = None

    @classmethod
    def wallex(cls, symbol: str, d: dict, ts_avail: datetime) -> TradeTick:
        # developers.wallex.ir (socket-trade): isBuyOrder=true means the resting maker order was the buy, so the
        # aggressor sold. Collected data agrees: BUY-aggressor prints sat at/above the prior ask 5.7x as often as at the bid.
        return cls(symbol, parse_ts(d["timestamp"]), ts_avail, dec(d["price"]), dec(d["quantity"]),
                   "SELL" if d["isBuyOrder"] else "BUY", ts_recv=ts_avail)


Levels = list[tuple[Decimal, Decimal]]


def levels(rows: list[dict]) -> Levels:
    return [(dec(r["price"]), dec(r["quantity"])) for r in rows]


@dataclass(frozen=True)
class BookSide:
    levels: Levels
    ts: datetime  # receipt time of the full-side snapshot
    ts_event: datetime | None = None
    ts_pub: datetime | None = None
    ts_recv: datetime | None = None
    provider_seq: int | None = None
    connection_epoch: int | None = None
    clock_status: str = EVENT_CLOCK_UNPROVEN
    clock_skew_bound_ms: int | None = None


@dataclass(frozen=True)
class BookTop:
    symbol: str
    ts_avail: datetime
    bid: Decimal | None
    ask: Decimal | None
    bid_qty: Decimal | None
    ask_qty: Decimal | None
    flags: frozenset[str]
    # Observed levels when the collector stored them: (bids best-first, asks best-first) of (price, qty).
    depth: tuple | None = None
    ts_event: datetime | None = None
    ts_pub: datetime | None = None
    ts_recv: datetime | None = None
    provider_seq: int | None = None
    connection_epoch: int | None = None
    clock_status: str = EVENT_CLOCK_UNPROVEN
    clock_skew_bound_ms: int | None = None

    @property
    def spread(self) -> Decimal | None:
        return None if self.bid is None or self.ask is None else self.ask - self.bid

    @property
    def spread_bps(self) -> Decimal | None:
        s = self.spread
        if s is None or not (self.bid + self.ask) > 0:
            return None
        return (s / ((self.bid + self.ask) / 2) * 10000).quantize(Decimal("0.01"))

    def key(self):
        return (self.bid, self.ask, self.bid_qty, self.ask_qty, self.flags)


@dataclass(frozen=True)
class QualityLimits:
    stale_s: float = 120
    wide_bps: Decimal = Decimal(200)
    thin_levels: int = 3


def _book_instant(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ValueError("book timestamp requires a timezone")
    return value.astimezone(UTC)


def book_top(symbol: str, bid: BookSide | None, ask: BookSide | None, now: datetime,
             lim: QualityLimits = QualityLimits()) -> BookTop:
    now = _book_instant(now)
    flags: set[str] = set()
    best: dict[str, tuple[Decimal, Decimal] | None] = {}
    for name, side, pick in (("bid", bid, max), ("ask", ask, min)):
        if side is None or not 0 <= (now - _book_instant(side.ts)).total_seconds() <= lim.stale_s:
            flags.add("STALE")
        if side is None or not side.levels:
            best[name] = None
            continue
        if any(not (p.is_finite() and q.is_finite()) for p, q in side.levels):
            flags.add("NON_FINITE")
            best[name] = None
            continue
        if any(p <= 0 or q <= 0 for p, q in side.levels):
            flags.add("NON_POSITIVE")
        if len(side.levels) < lim.thin_levels:
            flags.add("THIN_BOOK")
        best[name] = pick(side.levels, key=lambda lv: lv[0])
    b, a = best["bid"], best["ask"]
    top = BookTop(symbol, now, b and b[0], a and a[0], b and b[1], a and a[1], frozenset())
    if b and a:
        if b[0] > a[0]:
            flags.add("CROSSED")
        elif b[0] == a[0]:
            flags.add("ZERO_SPREAD")
        elif top.spread_bps is not None and top.spread_bps > lim.wide_bps:
            flags.add("WIDE_SPREAD")
    return BookTop(symbol, now, top.bid, top.ask, top.bid_qty, top.ask_qty, frozenset(flags), **_book_clocks(bid, ask))


def _book_clocks(bid, ask):
    if bid is None or ask is None:
        return {}
    result = {}
    for field in ("ts_event", "ts_pub", "ts_recv"):
        left, right = getattr(bid, field), getattr(ask, field)
        if left is not None and right is not None:
            result[field] = max(_book_instant(left), _book_instant(right))
    if bid.clock_skew_bound_ms is not None and ask.clock_skew_bound_ms is not None:
        result["clock_skew_bound_ms"] = max(bid.clock_skew_bound_ms, ask.clock_skew_bound_ms)
    if bid.connection_epoch == ask.connection_epoch and bid.connection_epoch is not None:
        result["connection_epoch"] = bid.connection_epoch
        if bid.provider_seq == ask.provider_seq:
            result["provider_seq"] = bid.provider_seq
    if "ts_event" in result and bid.clock_status == ask.clock_status == EVENT_CLOCK_PROVEN:
        result["clock_status"] = EVENT_CLOCK_PROVEN
    return result
