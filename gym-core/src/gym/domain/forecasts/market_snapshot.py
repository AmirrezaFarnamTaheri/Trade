"""The decision-time snapshot contract shared by the replay and forward adapters.

B1 of the consolidation plan. Before this contract the same point-in-time question was answered
twice: `adapters/candle_reader.py` selected bar revisions with `fetched_at <= cutoff`, while
`services/data_portal.py` selected them with `fetched_at < as_of` and coerced a NULL volume with
`dec(...)`, which raises. Two adapters, two answers, and one of them unable to represent unknown
activity at all.

This module owns the *rules and the records*. It deliberately holds no database access: the queries
live in `adapters/decision_snapshot.py`, because the `domain` layer is not allowed to know about
SQLite (`tests/test_architecture.py`).

The rules declared here, once, for both adapters:

1. Revision selection — for a bar slot, the latest revision archived at or before the cutoff is the
   one the decision could have seen. The comparison is inclusive: a revision received exactly at the
   cutoff was known at the cutoff.
2. Bar observability — a bar is usable only when `max(ts_avail, revision_received_at) <= cutoff`.
   A bar whose data arrived late is usable from its receipt, never earlier.
3. Corrections — a revision archived after the cutoff cannot change an earlier decision, because it
   is filtered out of that decision's query. `revision_count` counts only revisions visible to the
   cutoff.
4. Volume — `None` means activity was never observed; `Decimal(0)` means a zero was observed. They
   are never merged.
5. Quotes — the latest stored top at or before the cutoff. Qualification reuses
   `gym.domain.bars.qualified`; a quote older than the policy's `max_quote_age_s` is reported as stale
   and does not qualify the decision.
6. Abstention — a snapshot that cannot support a decision reports why through `gap_reasons` and
   `historical_eligible`, rather than substituting a neighbouring observation.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from datetime import datetime
from decimal import Decimal
from types import MappingProxyType

from ..bars import qualified
from ..model import BookTop
from ..strategy import digest

GAP_INSTRUMENT_UNKNOWN = "INSTRUMENT_UNKNOWN"
GAP_MISSING_BAR = "MISSING_BAR"
GAP_BAR_NOT_CLOSED = "BAR_NOT_CLOSED"
GAP_LATE_FIRST_RECEIPT = "LATE_FIRST_RECEIPT"
GAP_REVISED_AFTER_CUTOFF = "REVISED_AFTER_CUTOFF"
GAP_UNKNOWN_VOLUME = "UNKNOWN_VOLUME"
GAP_MISSING_QUOTE = "MISSING_QUOTE"
GAP_STALE_QUOTE = "STALE_QUOTE"
GAP_UNQUALIFIED_QUOTE = "UNQUALIFIED_QUOTE"
GAP_INSUFFICIENT_FEATURES = "INSUFFICIENT_FEATURES"

#: Gaps that make a snapshot unusable for a decision, in report order.
BLOCKING_GAPS = (
    GAP_INSTRUMENT_UNKNOWN,
    GAP_MISSING_BAR,
    GAP_MISSING_QUOTE,
    GAP_STALE_QUOTE,
    GAP_UNQUALIFIED_QUOTE,
    GAP_INSUFFICIENT_FEATURES,
)

FEATURE_CLOSE = "close"
FEATURE_VOLUME = "volume"
FEATURE_WARMUP = "warmup"


@dataclass(frozen=True, slots=True)
class InputPolicy:
    """The single declared policy for late, stale and incomplete decision-time inputs."""

    max_quote_age_s: int = 120
    min_bars: int = 1
    require_volume_known: bool = False

    def __post_init__(self) -> None:
        if type(self.max_quote_age_s) is not int or self.max_quote_age_s < 0:
            raise ValueError("nonnegative quote age budget required")
        if type(self.min_bars) is not int or self.min_bars < 0:
            raise ValueError("nonnegative bar minimum required")

    def blocking_gaps(self) -> tuple[str, ...]:
        """Gaps that stop a decision. A specific gap is reported before the aggregate it causes."""
        if not self.require_volume_known:
            return BLOCKING_GAPS
        return (GAP_INSTRUMENT_UNKNOWN, GAP_MISSING_BAR, GAP_UNKNOWN_VOLUME, GAP_MISSING_QUOTE,
                GAP_STALE_QUOTE, GAP_UNQUALIFIED_QUOTE, GAP_INSUFFICIENT_FEATURES)


@dataclass(frozen=True, slots=True)
class CandleObservation:
    """One bar revision with the three clocks kept apart (bar close, first receipt, revision receipt)."""

    symbol: str
    instrument_id: str
    resolution: str
    ts_start: datetime
    ts_avail: datetime
    first_received_at: datetime
    revision_received_at: datetime
    revision_count: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal | None
    bar_source: str = "NATIVE"

    def __post_init__(self) -> None:
        if not self.symbol or not self.instrument_id:
            raise ValueError("complete instrument identity required")
        if type(self.revision_count) is not int or self.revision_count < 1:
            raise ValueError("a selected revision must have been received at least once")
        if self.ts_avail <= self.ts_start:
            raise ValueError("a bar becomes observable only after its start")

    @property
    def volume_known(self) -> bool:
        """True when the venue reported a volume, including an observed zero."""
        return self.volume is not None

    @property
    def late_first_receipt(self) -> bool:
        """True when the bar was first archived after its own closing time."""
        return self.first_received_at > self.ts_avail

    @property
    def revised(self) -> bool:
        """True when the decision selected a revision other than the first archived one."""
        return self.revision_count > 1

    def observable_at(self, decision_cut: datetime) -> bool:
        """A bar is usable only when the selected revision had been archived by the decision cut."""
        return max(self.ts_avail, self.revision_received_at) <= decision_cut


@dataclass(frozen=True, slots=True)
class QuoteSnapshot:
    """One stored top, with its receipt time and age at the decision cutoff."""

    symbol: str
    instrument_id: str
    received_at: datetime
    bid: Decimal | None
    ask: Decimal | None
    bid_qty: Decimal | None
    ask_qty: Decimal | None
    flags: frozenset[str]

    def age_s(self, decision_cut: datetime) -> float:
        return (decision_cut - self.received_at).total_seconds()

    def is_qualified(self) -> bool:
        """Reuse the domain qualification rule instead of restating it here."""
        top = BookTop(self.symbol, self.received_at, self.bid, self.ask, self.bid_qty, self.ask_qty, self.flags)
        return qualified(top)


def feature_availability(bars: tuple[CandleObservation, ...], policy: InputPolicy) -> Mapping[str, bool]:
    """Declared feature set a decision can rely on, given the bars it could see."""
    return {
        FEATURE_CLOSE: bool(bars) and all(bar.close > 0 for bar in bars),
        FEATURE_VOLUME: bool(bars) and all(bar.volume_known for bar in bars),
        FEATURE_WARMUP: len(bars) >= policy.min_bars,
    }


def describe_gaps(
    bars: tuple[CandleObservation, ...],
    quote: QuoteSnapshot | None,
    availability: Mapping[str, bool],
    cutoff: datetime,
    policy: InputPolicy,
    *,
    dropped: int = 0,
) -> tuple[str, ...]:
    """Name every reason this snapshot cannot drive a decision, specific gaps before aggregates."""
    gaps = []
    if dropped:
        gaps.append(GAP_BAR_NOT_CLOSED)
    if not bars:
        gaps.append(GAP_MISSING_BAR)
    if any(bar.late_first_receipt for bar in bars):
        gaps.append(GAP_LATE_FIRST_RECEIPT)
    if any(bar.revised for bar in bars):
        gaps.append(GAP_REVISED_AFTER_CUTOFF)
    if any(not bar.volume_known for bar in bars):
        gaps.append(GAP_UNKNOWN_VOLUME)
    if quote is None:
        gaps.append(GAP_MISSING_QUOTE)
    else:
        if quote.age_s(cutoff) > policy.max_quote_age_s:
            gaps.append(GAP_STALE_QUOTE)
        if not quote.is_qualified():
            gaps.append(GAP_UNQUALIFIED_QUOTE)
    if not all(availability.values()):
        gaps.append(GAP_INSUFFICIENT_FEATURES)
    return tuple(gaps)


@dataclass(frozen=True, slots=True)
class DecisionSnapshot:
    """Everything one decision was allowed to know, with its gaps named and digested."""

    slot_key: str
    venue: str
    symbol: str
    resolution: str
    cutoff: datetime
    policy: InputPolicy
    bars: tuple[CandleObservation, ...]
    quote: QuoteSnapshot | None
    feature_availability: Mapping[str, bool]
    gap_reasons: tuple[str, ...]
    snapshot_id: str = field(init=False)

    def __post_init__(self) -> None:
        if not self.slot_key or not self.venue or not self.symbol:
            raise ValueError("complete slot and instrument identity required")
        if type(self.policy) is not InputPolicy:
            raise ValueError("declared input policy required")
        if any(type(bar) is not CandleObservation for bar in self.bars):
            raise ValueError("immutable bar observations required")
        if any(not bar.observable_at(self.cutoff) for bar in self.bars):
            raise ValueError("snapshot carries a bar that was not observable at its cutoff")
        if len({bar.ts_start for bar in self.bars}) != len(self.bars):
            raise ValueError("one bar per slot required")
        object.__setattr__(self, "feature_availability", MappingProxyType(dict(self.feature_availability)))
        object.__setattr__(self, "gap_reasons", tuple(dict.fromkeys(self.gap_reasons)))
        object.__setattr__(self, "snapshot_id", digest(_canonical(self)))

    @property
    def historical_eligible(self) -> bool:
        blocking = set(self.policy.blocking_gaps())
        return not any(reason in blocking for reason in self.gap_reasons)

    def abstention(self) -> str | None:
        """The first blocking gap, or None when the snapshot supports a decision."""
        for reason in self.policy.blocking_gaps():
            if reason in self.gap_reasons:
                return reason
        return None


def _canonical(snapshot: DecisionSnapshot) -> dict:
    return {
        "slot_key": snapshot.slot_key,
        "venue": snapshot.venue,
        "symbol": snapshot.symbol,
        "resolution": snapshot.resolution,
        "cutoff": snapshot.cutoff,
        "policy": asdict(snapshot.policy),
        "bars": [asdict(bar) for bar in snapshot.bars],
        "quote": None if snapshot.quote is None else asdict(snapshot.quote),
        "feature_availability": dict(snapshot.feature_availability),
        "gap_reasons": list(snapshot.gap_reasons),
    }
