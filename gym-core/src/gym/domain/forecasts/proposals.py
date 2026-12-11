"""Typed, immutable economic proposals from the unprivileged controllers."""

from dataclasses import dataclass
from decimal import Decimal

from ..accounting.double_entry_ledger import JournalPosting
from ..accounting.lot_projection import LotEvent
from ..decision_contracts import DecisionContext
from ..execution.feasibility import AssetReservation, OrderSide
from ..execution.workflows import BarrierSpec as BarrierSpec
from .decision_frame import _check_sha256


def _tuple_of(values, element_type):
    if type(values) is not tuple or any(type(value) is not element_type for value in values):
        raise ValueError(f"immutable tuple of {element_type.__name__} required")


@dataclass(frozen=True, slots=True)
class SignalProvenance:
    engine_id: str
    strategy_id: str
    model_version: str
    config_sha256: str
    frame_id: str
    feature_snapshot_sha256: str
    qualification_receipt_sha256: str

    def __post_init__(self):
        for value in (self.config_sha256, self.frame_id, self.feature_snapshot_sha256, self.qualification_receipt_sha256):
            _check_sha256(value)


@dataclass(frozen=True, slots=True)
class DirectionalForecast:
    provenance: SignalProvenance
    instrument_id: str
    horizon_seconds: int
    mu_net_bps: Decimal
    sigma_bps: Decimal
    downside_sigma_bps: Decimal
    skew_hint: Decimal
    scaled_forecast_20: Decimal
    confidence_interval_90: tuple[Decimal, Decimal]
    decay_half_life_s: int
    context: DecisionContext | None = None

    def __post_init__(self):
        _tuple_of(self.confidence_interval_90, Decimal)
        if len(self.confidence_interval_90) != 2:
            raise ValueError("confidence interval requires two endpoints")
        if self.context is not None:
            if type(self.context) is not DecisionContext:
                raise ValueError("typed decision context required")
            self.context.validate_scope(self.provenance.frame_id, self.instrument_id)
            self.context.timing.validate_horizon(self.horizon_seconds)


@dataclass(frozen=True, slots=True)
class QuoteLevelSpec:
    side: OrderSide
    limit_price: Decimal
    qty_quanta: int


@dataclass(frozen=True, slots=True)
class MakerQuoteProposal:
    provenance: SignalProvenance
    venue_id: str
    account_id: str
    instrument_id: str
    levels: tuple[QuoteLevelSpec, ...]
    post_only_required: bool
    min_quote_lifetime_ms: int
    cancel_drift_bps: Decimal
    stp_mode: str
    assumed_inventory_quanta: int
    expected_net_edge_bps: Decimal

    def __post_init__(self):
        _tuple_of(self.levels, QuoteLevelSpec)


@dataclass(frozen=True, slots=True)
class RouteLegSpec:
    venue_id: str
    account_id: str
    instrument_id: str
    side: OrderSide
    limit_price: Decimal
    qty_quanta: int


@dataclass(frozen=True, slots=True)
class ArbitrageOpportunity:
    provenance: SignalProvenance
    route_id: str
    legs: tuple[RouteLegSpec, ...]
    max_leg_skew_ms: int
    expected_cycle_net_quote: Decimal
    replenishment_cost_quote: Decimal
    max_unhedged_notional_quote: Decimal
    max_unhedged_seconds: int
    recovery_reservation: tuple[AssetReservation, ...]
    unwind_policy: str

    def __post_init__(self):
        _tuple_of(self.legs, RouteLegSpec)
        _tuple_of(self.recovery_reservation, AssetReservation)


@dataclass(frozen=True, slots=True)
class ThesisForecast:
    provenance: SignalProvenance
    instrument_id: str
    thesis_id: str
    event_prob: Decimal
    calibrated_brier_ref: str
    payoff_given_event_bps: Decimal
    loss_given_false_pos_bps: Decimal
    expected_time_to_barrier_s: int
    barrier_spec: BarrierSpec
    domain_gate_status: str


@dataclass(frozen=True, slots=True)
class TargetExposure:
    provenance: SignalProvenance
    venue_id: str
    account_id: str
    instrument_id: str
    target_weight: Decimal
    no_trade_band_width: Decimal
    urgency: str
    allow_buffer_edge: bool
    uncertainty_radius_bps: Decimal
    context: DecisionContext | None = None

    def __post_init__(self):
        if self.context is not None:
            if type(self.context) is not DecisionContext:
                raise ValueError("typed decision context required")
            self.context.validate_scope(self.provenance.frame_id, self.instrument_id, self.venue_id, self.account_id)


@dataclass(frozen=True, slots=True)
class CapitalBudgetRequest:
    engine_id: str
    pool_id: str
    venue_id: str
    account_id: str
    asset: str
    requested_quanta: int
    expected_lock_seconds: int
    expected_net_wealth_quote: Decimal
    lease_ttl_seconds: int


@dataclass(frozen=True, slots=True)
class ProtectiveExitRequest:
    provenance: SignalProvenance
    venue_id: str
    account_id: str
    instrument_id: str
    lot_booking_policy: str
    target_lot_id: str | None
    reduce_quanta: int
    reason_code: str
    breach_reduction_only: bool


@dataclass(frozen=True, slots=True)
class ReservationReceipt:
    tx_seq: int
    tx_sha256: str
    intent_id: str
    reservations: tuple[AssetReservation, ...]
    lease_id: str
    expires_at_ns: int

    def __post_init__(self):
        _check_sha256(self.tx_sha256)
        _tuple_of(self.reservations, AssetReservation)


@dataclass(frozen=True, slots=True)
class SettlementReceipt:
    tx_seq: int
    tx_sha256: str
    obs_event_id: str
    intent_id: str
    fill_id: str | None
    settled_postings: tuple[JournalPosting, ...]
    lot_events: tuple[LotEvent, ...]
    order_settlement_state: str

    def __post_init__(self):
        _check_sha256(self.tx_sha256)
        _tuple_of(self.settled_postings, JournalPosting)
        _tuple_of(self.lot_events, LotEvent)
