"""Restart-safe simulated order lifecycle with independent cancellation and settlement."""

import re
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from ..instruments.quanta import AssetScaleSpec
from .capital import validate_lease_id

MAKER_REFRESH_TRIGGERED = "MAKER_REFRESH_TRIGGERED"


class OrderEventKind(StrEnum):
    ADMIT = "ADMIT"
    VOID_UNSENT = "VOID_UNSENT"
    BEGIN_SEND = "BEGIN_SEND"
    NOT_SENT = "NOT_SENT"
    DELIVERY_UNKNOWN = "DELIVERY_UNKNOWN"
    WORKING = "WORKING"
    BEGIN_CANCEL = "BEGIN_CANCEL"
    CANCEL_NOT_SENT = "CANCEL_NOT_SENT"
    CANCEL_UNKNOWN = "CANCEL_UNKNOWN"
    CANCEL_ACK = "CANCEL_ACK"
    FILL = "FILL"
    TERMINAL = "TERMINAL"
    REJECTED = "REJECTED"
    SETTLED = "SETTLED"


class OrderLifecycle(StrEnum):
    INTENT_LOGGED = "INTENT_LOGGED"
    SUBMITTING = "SUBMITTING"
    NOT_SENT = "NOT_SENT"
    WORKING = "WORKING"
    UNKNOWN = "UNKNOWN"
    TERMINAL_REPORTED = "TERMINAL_REPORTED"
    REJECTED = "REJECTED"
    CLOSED = "CLOSED"


class CancelLifecycle(StrEnum):
    NONE = "NONE"
    SUBMITTING = "SUBMITTING"
    NOT_SENT = "NOT_SENT"
    UNKNOWN = "UNKNOWN"
    ACKNOWLEDGED = "ACKNOWLEDGED"


class OrderSettlement(StrEnum):
    UNVERIFIED = "UNVERIFIED"
    PENDING = "PENDING"
    SETTLED = "SETTLED"


class EconomicEffect(StrEnum):
    NONE = "NONE"
    NONE_OBSERVED = "NONE_OBSERVED"
    PARTIAL = "PARTIAL"
    FULL = "FULL"


def validate_maker_ladder_id(ladder_id):
    if not isinstance(ladder_id, str) or not re.fullmatch(r"[a-zA-Z0-9._-]{1,100}", ladder_id):
        raise ValueError("stable maker ladder ID required")


def maker_order_ids(ladder_id):
    validate_maker_ladder_id(ladder_id)
    return tuple(f"maker:{ladder_id}:{index}" for index in range(6))


@dataclass(frozen=True, slots=True)
class MakerOrderTerms:
    ladder_id: str
    min_quote_lifetime_ms: int
    cancel_drift_bps: Decimal
    stp_mode: str = "STP_CANCEL_OLDEST"
    replaces_ladder_id: str | None = None
    instrument_id: str | None = None
    reference_mid: Decimal | None = None

    def __post_init__(self):
        validate_maker_ladder_id(self.ladder_id)
        if self.replaces_ladder_id is not None:
            validate_maker_ladder_id(self.replaces_ladder_id)
            if self.replaces_ladder_id == self.ladder_id:
                raise ValueError("replacement ladder requires a new identity")
        if type(self.min_quote_lifetime_ms) is not int or self.min_quote_lifetime_ms < 250:
            raise ValueError("maker ladder requires a 250 ms minimum quote lifetime")
        if (type(self.cancel_drift_bps) is not Decimal or not self.cancel_drift_bps.is_finite()
                or self.cancel_drift_bps < 0 or self.stp_mode != "STP_CANCEL_OLDEST"):
            raise ValueError("maker ladder requires a nonnegative cancel drift and cancel-oldest STP")
        if (self.instrument_id is None) != (self.reference_mid is None):
            raise ValueError("maker refresh needs both market and admission midpoint")
        if self.reference_mid is not None and (
            type(self.instrument_id) is not str or ":" not in self.instrument_id or
            type(self.reference_mid) is not Decimal or not self.reference_mid.is_finite() or self.reference_mid <= 0
        ):
            raise ValueError("maker refresh requires an exact positive admission midpoint")


@dataclass(frozen=True, slots=True)
class ArbitrageOrderTerms:
    attempt_id: str
    route_id: str
    leg_index: int
    instrument_id: str
    recovery_lease_id: str
    recovery_qty_quanta: int
    recovery_limit_price: Decimal
    observed_through: datetime
    max_leg_skew_ms: int
    max_unhedged_seconds: int
    max_unhedged_notional_quote: Decimal
    unwind_policy: str
    reporting_asset: str | None = None
    reporting_marks: tuple[tuple[str, Decimal], ...] = ()

    def __post_init__(self):
        validate_lease_id(self.attempt_id)
        validate_lease_id(self.recovery_lease_id)
        if any(not isinstance(value, str) or not value.strip() for value in (self.route_id, self.instrument_id, self.unwind_policy)):
            raise ValueError("arbitrage terms require route, instrument and unwind policy")
        if type(self.leg_index) is not int or not 0 <= self.leg_index < 6:
            raise ValueError("arbitrage leg index is outside the route")
        if (type(self.recovery_qty_quanta) is not int or self.recovery_qty_quanta <= 0
                or type(self.recovery_limit_price) is not Decimal or not self.recovery_limit_price.is_finite()
                or self.recovery_limit_price <= 0):
            raise ValueError("arbitrage recovery requires positive size and exact limit")
        if (not isinstance(self.observed_through, datetime) or self.observed_through.utcoffset() is None
                or type(self.max_leg_skew_ms) is not int or self.max_leg_skew_ms < 0
                or type(self.max_unhedged_seconds) is not int or self.max_unhedged_seconds <= 0
                or type(self.max_unhedged_notional_quote) is not Decimal or not self.max_unhedged_notional_quote.is_finite()
                or self.max_unhedged_notional_quote < 0):
            raise ValueError("arbitrage terms require exact observation and hedge limits")
        self._validate_marks()

    def _validate_marks(self):
        names = tuple(name for name, _ in self.reporting_marks)
        if self.reporting_asset is None and not names:
            return
        if names != tuple(sorted(set(names))) or self.reporting_asset not in names:
            raise ValueError("arbitrage reporting marks require unique ordered assets and a reporting currency")
        if any(not name or type(mark) is not Decimal or not mark.is_finite() or mark <= 0
               for name, mark in self.reporting_marks) or dict(self.reporting_marks)[self.reporting_asset] != 1:
            raise ValueError("arbitrage marks must be finite positive decimals with a unit reporting mark")


@dataclass(frozen=True, slots=True)
class SpotOrderTerms:
    base: AssetScaleSpec
    quote: AssetScaleSpec
    side: str
    limit_price: Decimal | None = None
    proceeds_on_settlement: bool = False
    maker: MakerOrderTerms | None = None
    arbitrage: ArbitrageOrderTerms | None = None

    def __post_init__(self):
        if type(self.base) is not AssetScaleSpec or type(self.quote) is not AssetScaleSpec or self.base.asset == self.quote.asset:
            raise ValueError("spot order requires distinct base and quote scales")
        if self.side not in ("BUY", "SELL"):
            raise ValueError("invalid spot order side")
        if type(self.proceeds_on_settlement) is not bool or (self.proceeds_on_settlement and self.side != "SELL"):
            raise ValueError("settlement-gated proceeds require a spot sale")
        if self.limit_price is not None and (
            type(self.limit_price) is not Decimal or not self.limit_price.is_finite() or self.limit_price <= 0
        ):
            raise ValueError("positive exact limit price required")
        if self.maker is not None and (type(self.maker) is not MakerOrderTerms or self.limit_price is None):
            raise ValueError("post-only maker terms require an exact limit price")
        if self.arbitrage is not None and (type(self.arbitrage) is not ArbitrageOrderTerms
                                           or self.limit_price is None or self.maker is not None):
            raise ValueError("arbitrage terms require an exact marketable limit")


@dataclass(frozen=True, slots=True)
class OrderEvent:
    order_id: str
    kind: OrderEventKind
    quantity_quanta: int | None = None
    fills_receipt_sha256: str | None = None
    balance_receipt_sha256: str | None = None
    terms: SpotOrderTerms | None = None
    protective_lot_id: str | None = None
    barrier_trigger_sha256: str | None = None
    contingent_buy_sha256: str | None = None
    quote_available_at_ns: int | None = None

    def __post_init__(self):
        if not isinstance(self.order_id, str) or not self.order_id.strip() or len(self.order_id) > 128:
            raise ValueError("order identity required")
        if type(self.kind) is not OrderEventKind:
            raise ValueError("typed order event required")
        needs_qty = self.kind in (OrderEventKind.ADMIT, OrderEventKind.FILL, OrderEventKind.TERMINAL, OrderEventKind.SETTLED)
        if (needs_qty and (type(self.quantity_quanta) is not int or self.quantity_quanta < 0)
                or (not needs_qty and self.quantity_quanta is not None)):
            raise ValueError("invalid event quantity")
        if self.kind in (OrderEventKind.ADMIT, OrderEventKind.FILL) and not self.quantity_quanta:
            raise ValueError("positive order quantity required")
        if type(self.terms) is not SpotOrderTerms if self.kind == OrderEventKind.ADMIT else self.terms is not None:
            raise ValueError("spot contract terms must be pinned at admission")
        if self.protective_lot_id is not None and (
            self.kind != OrderEventKind.ADMIT or self.terms.side != "SELL"
            or not isinstance(self.protective_lot_id, str) or not 1 <= len(self.protective_lot_id) <= 128
            or self.protective_lot_id.strip() != self.protective_lot_id
        ):
            raise ValueError("a protective spot exit must sell a named lot at admission")
        if self.barrier_trigger_sha256 is not None and (
            self.protective_lot_id is None or not isinstance(self.barrier_trigger_sha256, str)
            or not re.fullmatch(r"[0-9a-f]{64}", self.barrier_trigger_sha256)
        ):
            raise ValueError("a barrier digest requires a named protective lot")
        if self.contingent_buy_sha256 is not None or self.quote_available_at_ns is not None:
            if (self.kind != OrderEventKind.ADMIT or self.terms.side != "BUY"
                    or type(self.contingent_buy_sha256) is not str or not re.fullmatch(r"[0-9a-f]{64}", self.contingent_buy_sha256)
                    or type(self.quote_available_at_ns) is not int or not 0 < self.quote_available_at_ns <= 2**63 - 1):
                raise ValueError("a contingent buy admission requires its plan digest and quote availability time")
        proofs = self.fills_receipt_sha256, self.balance_receipt_sha256
        if self.kind == OrderEventKind.SETTLED:
            if any(not isinstance(proof, str) or not re.fullmatch(r"[0-9a-f]{64}", proof)
                   or proof == "0" * 64 for proof in proofs) or proofs[0] == proofs[1]:
                raise ValueError("independent balance and fill receipts required")
        elif any(proof is not None for proof in proofs):
            raise ValueError("settlement receipts require a settlement event")


@dataclass(frozen=True, slots=True)
class ParentSettlement:
    order_id: str
    transaction_sha256: str

    def __post_init__(self):
        if not isinstance(self.order_id, str) or not self.order_id.strip() or len(self.order_id) > 128:
            raise ValueError("parent order identity required")
        if (not isinstance(self.transaction_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", self.transaction_sha256)
                or self.transaction_sha256 == "0" * 64):
            raise ValueError("parent settlement transaction digest required")


def require_parent_settlement(child, requirement, parent, actual_sha256):
    if child.terms.side != "BUY":
        raise ValueError("sale settlement may only fund a buy")
    if (parent is None or parent.lifecycle != OrderLifecycle.CLOSED or parent.settlement != OrderSettlement.SETTLED
            or not parent.filled_quanta or parent.terms.side != "SELL" or parent.terms.quote != child.terms.quote
            or actual_sha256 != requirement.transaction_sha256):
        raise ValueError("parent sell has no matching positive-fill settlement in the same quote denomination")


_ACTIVE = {OrderLifecycle.SUBMITTING, OrderLifecycle.WORKING, OrderLifecycle.UNKNOWN}
_TERMINAL = {OrderLifecycle.TERMINAL_REPORTED, OrderLifecycle.REJECTED}


@dataclass(frozen=True, slots=True)
class OrderAttempt:
    order_id: str
    requested_quanta: int
    terms: SpotOrderTerms
    filled_quanta: int = 0
    lifecycle: OrderLifecycle = OrderLifecycle.INTENT_LOGGED
    effect: EconomicEffect = EconomicEffect.NONE
    settlement: OrderSettlement = OrderSettlement.UNVERIFIED
    cancellation: CancelLifecycle = CancelLifecycle.NONE
    send_attempts: int = 0
    cancel_attempts: int = 0
    terminal_reported_quanta: int | None = None
    protective_lot_id: str | None = None


def apply_order_event(previous: OrderAttempt | None, event: OrderEvent) -> OrderAttempt:
    if previous is None:
        if event.kind != OrderEventKind.ADMIT:
            raise ValueError("order must be durably admitted before further effects")
        return OrderAttempt(event.order_id, event.quantity_quanta, event.terms, protective_lot_id=event.protective_lot_id)
    if previous.order_id != event.order_id:
        raise ValueError("order identity cannot change")
    kind = event.kind
    if kind in {OrderEventKind.BEGIN_SEND, OrderEventKind.NOT_SENT, OrderEventKind.DELIVERY_UNKNOWN, OrderEventKind.WORKING}:
        return _send(previous, kind)
    if kind in {OrderEventKind.BEGIN_CANCEL, OrderEventKind.CANCEL_NOT_SENT, OrderEventKind.CANCEL_UNKNOWN, OrderEventKind.CANCEL_ACK}:
        return _cancel(previous, kind)
    return _effect(previous, event)


def _send(state, kind):
    lifecycle = state.lifecycle
    if kind == OrderEventKind.BEGIN_SEND:
        if (lifecycle, state.send_attempts) in (
            (OrderLifecycle.INTENT_LOGGED, 0), (OrderLifecycle.NOT_SENT, 1),
        ):
            return replace(state, lifecycle=OrderLifecycle.SUBMITTING, send_attempts=state.send_attempts + 1)
    elif kind == OrderEventKind.WORKING and lifecycle in _ACTIVE:
        return replace(state, lifecycle=OrderLifecycle.WORKING)
    elif lifecycle == OrderLifecycle.SUBMITTING:
        successor = {
            OrderEventKind.NOT_SENT: OrderLifecycle.NOT_SENT,
            OrderEventKind.DELIVERY_UNKNOWN: OrderLifecycle.UNKNOWN,
        }.get(kind)
        if successor is not None:
            return replace(state, lifecycle=successor)
    raise ValueError("unsafe submission or retry transition")


def _cancel(state, kind):
    current = state.cancellation
    if kind == OrderEventKind.BEGIN_CANCEL:
        if (state.lifecycle in {OrderLifecycle.WORKING, OrderLifecycle.UNKNOWN}
                and state.filled_quanta < state.requested_quanta
                and (current, state.cancel_attempts) in ((CancelLifecycle.NONE, 0), (CancelLifecycle.NOT_SENT, 1))):
            return replace(state, cancellation=CancelLifecycle.SUBMITTING, cancel_attempts=state.cancel_attempts + 1)
    elif kind == OrderEventKind.CANCEL_ACK and state.lifecycle != OrderLifecycle.CLOSED:
        if current in (CancelLifecycle.SUBMITTING, CancelLifecycle.UNKNOWN, CancelLifecycle.ACKNOWLEDGED):
            return replace(state, cancellation=CancelLifecycle.ACKNOWLEDGED)
    elif current == CancelLifecycle.SUBMITTING and state.lifecycle != OrderLifecycle.CLOSED:
        successor = {
            OrderEventKind.CANCEL_NOT_SENT: CancelLifecycle.NOT_SENT,
            OrderEventKind.CANCEL_UNKNOWN: CancelLifecycle.UNKNOWN,
        }.get(kind)
        if successor is not None:
            return replace(state, cancellation=successor)
    raise ValueError("unsafe cancellation transition")


def _effect(state, event):
    kind, qty = event.kind, event.quantity_quanta
    if kind == OrderEventKind.VOID_UNSENT and state.lifecycle in {OrderLifecycle.INTENT_LOGGED, OrderLifecycle.NOT_SENT}:
        return replace(state, lifecycle=OrderLifecycle.CLOSED, terminal_reported_quanta=0,
                       settlement=OrderSettlement.SETTLED, effect=EconomicEffect.NONE_OBSERVED)
    if kind == OrderEventKind.FILL:
        ceiling = state.requested_quanta if state.terminal_reported_quanta is None else state.terminal_reported_quanta
        cumulative = state.filled_quanta + qty
        if state.lifecycle not in _ACTIVE | {OrderLifecycle.TERMINAL_REPORTED} or cumulative > ceiling:
            raise ValueError("fill exceeds the live or reported terminal quantity")
        return replace(state, filled_quanta=cumulative,
                       effect=EconomicEffect.FULL if cumulative == state.requested_quanta else EconomicEffect.PARTIAL)
    if kind == OrderEventKind.TERMINAL and state.lifecycle in _ACTIVE:
        if state.filled_quanta <= qty <= state.requested_quanta:
            return replace(state, lifecycle=OrderLifecycle.TERMINAL_REPORTED, terminal_reported_quanta=qty,
                           settlement=OrderSettlement.PENDING)
    if kind == OrderEventKind.REJECTED and state.lifecycle in {OrderLifecycle.SUBMITTING, OrderLifecycle.UNKNOWN}:
        if state.filled_quanta == 0:
            return replace(state, lifecycle=OrderLifecycle.REJECTED, terminal_reported_quanta=0,
                           settlement=OrderSettlement.PENDING, effect=EconomicEffect.NONE_OBSERVED)
    if kind == OrderEventKind.SETTLED and state.lifecycle in _TERMINAL:
        if state.terminal_reported_quanta == state.filled_quanta == qty:
            return replace(state, lifecycle=OrderLifecycle.CLOSED, settlement=OrderSettlement.SETTLED,
                           effect=state.effect if qty else EconomicEffect.NONE_OBSERVED)
    raise ValueError("event requires matching live order or verified terminal settlement")
