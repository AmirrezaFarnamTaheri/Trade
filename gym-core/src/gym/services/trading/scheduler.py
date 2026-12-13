"""Market and deadline dispatch for protective workflows on simulated accounts."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from heapq import heapify, heappop, heappush

from ...adapters.persistence.barrier_triggers import barrier_instrument
from ...adapters.persistence.financial_store import (
    AdmissionsFrozenError,
    LedgerReceipt,
    StaleAdmissionError,
)
from ...domain.accounting.double_entry_ledger import LedgerScope
from ...domain.accounting.order_attempt import SpotOrderTerms
from ...domain.bars import qualified
from ...domain.execution.feasibility import (
    FeasibilityBook,
    OrderFeasibilityRequest,
    OrderSide,
    evaluate_order_feasibility,
)
from ...domain.execution.workflows import BarrierTrigger, epoch_ns
from ...domain.instruments.quanta import AssetScaleSpec
from ...domain.model import BookTop, QualityLimits
from ...domain.spot_risk import (
    SpotGrossRiskPolicy,
    SpotRiskDenied,
    SpotRiskInputsUnavailable,
)
from .workflow_oms import WorkflowOMS

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
DEADLINE_TICK_NS = 100_000_000
_MAX_QUOTE_AGE_NS = int(QualityLimits().stale_s * 1_000_000_000)


def _tick_at(expiry_ns):
    ticks = (expiry_ns + DEADLINE_TICK_NS - 1) // DEADLINE_TICK_NS
    return _EPOCH + timedelta(milliseconds=ticks * 100)


@dataclass(frozen=True, slots=True)
class BarrierExitIntent:
    order_id: str
    frame_id: str
    capital_lease_id: str
    terms: SpotOrderTerms
    request: OrderFeasibilityRequest
    scales: Mapping[str, AssetScaleSpec]
    risk_policy: SpotGrossRiskPolicy | None = None
    portfolio_scope_revisions: tuple[tuple[LedgerScope, int], ...] = ()


@dataclass(frozen=True, slots=True)
class BarrierAction:
    trigger: BarrierTrigger
    status: str
    receipt: LedgerReceipt | None = None
    rejection_code: str | None = None


class PositionBarrierScheduler:
    """Index active barriers by instrument and deadline from one scoped journal snapshot."""

    def __init__(self, oms: WorkflowOMS, *, start_at: datetime, plan_exit=None):
        epoch_ns(start_at)
        self.oms = oms
        self.plan_exit = plan_exit
        self._at = start_at
        self._seq = None
        self._refresh()
        if self._at != start_at:
            raise ValueError("scheduler start precedes the simulated journal")

    def _refresh(self):
        if self._seq == self.oms.store.scope_sequence(self.oms.scope):
            return
        snapshot = self.oms.store.barrier_schedule(self.oms.scope)
        if snapshot.through is not None:
            self._at = max(self._at, snapshot.through)
        self._seq = snapshot.scope_seq
        self._instruments, self._triggers, self._deadlines = {}, {}, []
        for state in snapshot.positions:
            identity = state.lot.identity
            instrument = barrier_instrument(self.oms.scope, identity)
            self._instruments.setdefault(instrument, []).append(identity.lot_id)
            if state.trigger is None:
                self._deadlines.append((_tick_at(identity.barrier.expire_at_ns), identity.lot_id))
            else:
                self._triggers[identity.lot_id] = state.trigger
        heapify(self._deadlines)

    def next_deadline(self):
        self._refresh()
        return max(self._at, self._deadlines[0][0]) if self._deadlines else None

    def clock_and_instruments(self):
        self._refresh()
        return self._at, frozenset(self._instruments)

    def on_timer(self, at):
        epoch_ns(at)
        self._refresh()
        if at < self._at:
            raise ValueError("scheduler event precedes its known clock")
        self._at = at
        actions = []
        while self._deadlines and self._deadlines[0][0] <= at:
            due, lot_id = heappop(self._deadlines)
            if lot_id in self._triggers:
                continue
            try:
                trigger = self.oms.evaluate_protective_barrier(lot_id, at=at)
            except Exception:
                # The caller can retry after a concurrent scope change or interrupted write.
                heappush(self._deadlines, (due, lot_id))
                raise
            if trigger is not None:
                self._triggers[lot_id] = trigger
                actions.append(BarrierAction(trigger, "TRIGGERED"))
        return actions

    def on_book(self, instrument_id, book, *, at):
        actions = self.on_timer(at)
        if not self._valid_price_input(instrument_id, book, at):
            return actions
        for lot_id in self._instruments.get(instrument_id, ()):
            trigger = self._triggers.get(lot_id)
            if trigger is None:
                trigger = self.oms.evaluate_protective_barrier(lot_id, at=at, instrument_id=instrument_id, book=book)
                if trigger is None:
                    continue
                self._triggers[lot_id] = trigger
                actions.append(BarrierAction(trigger, "TRIGGERED"))
            if self.plan_exit is not None:
                action = self._try_exit(instrument_id, lot_id, trigger, book, at)
                if action is not None:
                    actions.append(action)
        return actions

    def _valid_price_input(self, instrument_id, book, at):
        if not isinstance(instrument_id, str):
            raise ValueError("scheduler book requires a venue instrument identity")
        prefix, separator, symbol = instrument_id.partition(":")
        return (separator == ":" and prefix == self.oms.scope.venue_id and type(book) is BookTop
                and book.symbol == symbol and qualified(book)
                and 0 <= epoch_ns(at) - epoch_ns(book.ts_avail) <= _MAX_QUOTE_AGE_NS)

    def _try_exit(self, instrument, lot_id, trigger, book, at):
        state = self.oms.store.barrier_state(self.oms.scope, lot_id)
        if state.lot is None or not state.lot.open_quanta or self.oms.store.has_unsettled_protective_exit(self.oms.scope, lot_id):
            return None
        intent = self.plan_exit(state, trigger, book, at)
        if intent is None:
            return None
        if (type(intent) is not BarrierExitIntent or intent.request.side != OrderSide.SELL
                or intent.request.rules.instrument_id != instrument):
            raise ValueError("the exit planner must return a sell for the triggering instrument")
        if any(qty is None or not qty.is_finite() or qty <= 0 for qty in (book.bid_qty, book.ask_qty)):
            return BarrierAction(trigger, "EXIT_DEFERRED", rejection_code="MISSING_TOP_SIZE")
        age_ns = epoch_ns(at) - epoch_ns(book.ts_avail)
        age_ms = (age_ns + 999_999) // 1_000_000
        visible = FeasibilityBook(((book.bid, book.bid_qty),), ((book.ask, book.ask_qty),), age_ms)
        envelope = evaluate_order_feasibility(replace(intent.request, book=visible))
        if not envelope.feasible:
            return BarrierAction(trigger, "EXIT_DEFERRED", rejection_code=envelope.rejection_code)
        try:
            receipt = self.oms.admit_barrier_exit(intent.order_id, lot_id, intent.frame_id, intent.terms, envelope,
                                                intent.scales, capital_lease_id=intent.capital_lease_id, at=at,
                                                risk_policy=intent.risk_policy,
                                                portfolio_scope_revisions=intent.portfolio_scope_revisions)
        except StaleAdmissionError:
            return BarrierAction(trigger, "EXIT_DEFERRED", rejection_code="SCOPED_STATE_CHANGED")
        except AdmissionsFrozenError:
            return BarrierAction(trigger, "EXIT_DEFERRED", rejection_code="ACCOUNT_FROZEN")
        except (SpotRiskDenied, SpotRiskInputsUnavailable):
            return BarrierAction(trigger, "EXIT_DEFERRED", rejection_code="RISK_REVALIDATION_FAILED")
        return BarrierAction(trigger, "EXIT_ADMITTED", receipt=receipt)
