"""Family 2 — Relative-Value, XEMM & Cross-Venue / TMN Arbitrage Controller (v5.1 §5.2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from ..execution.feasibility import (
    AssetReservation,
    FeasibilityBook,
    OrderSide,
    VenueInstrumentRules,
)
from ..forecasts.proposals import ArbitrageOpportunity, RouteLegSpec, SignalProvenance
from ..instruments.quanta import AssetScaleSpec
from ..kalman_models import KalmanBasisFilter


@dataclass(frozen=True, slots=True)
class ArbitrageEdgeSpec:
    """Complete 8-property operational & economic edge contract (v5.1 §8)."""

    venue_id: str
    account_id: str
    rules: VenueInstrumentRules
    book: FeasibilityBook
    observed_at: datetime
    settlement_delay_ms: int
    leg_failure_prob: Decimal
    replenishment_cost_quote: Decimal


@dataclass(frozen=True, slots=True)
class RelativeValueArbConfig:
    engine_id: str = "relative-value-arb"
    strategy_id: str = "xemm-tmn-usdt-arb"
    min_net_edge_bps: Decimal = Decimal("18")
    max_leg_skew_ms: int = 1500
    max_unhedged_seconds: int = 45
    recovery_slippage_cushion_bps: Decimal = Decimal("45")


def _walk_executable_hedge_vwap(levels: tuple[tuple[Decimal, Decimal], ...], qty: Decimal) -> Decimal | None:
    remaining = qty
    notional = Decimal(0)
    for px, avail in levels:
        if avail <= 0:
            continue
        take = min(remaining, avail)
        notional += px * take
        remaining -= take
        if remaining <= 0:
            return notional / qty
    return None


class RelativeValueArbController:
    """Identifies size-walked L2 XEMM / cross-venue / TMN convergence opportunities with recovery reserve."""

    def __init__(self, config: RelativeValueArbConfig | None = None):
        self.config = config or RelativeValueArbConfig()
        self._kalman = KalmanBasisFilter()

    def evaluate_two_leg_route(
        self,
        *,
        provenance: SignalProvenance,
        route_id: str,
        as_of: datetime,
        primary: ArbitrageEdgeSpec,
        hedge: ArbitrageEdgeSpec,
        primary_side: OrderSide,
        base_qty_quanta: int,
        fx_rate_primary_to_quote: Decimal = Decimal(1),
        fx_rate_hedge_to_quote: Decimal = Decimal(1),
        sustainable_inventory_ok: bool = True,
    ) -> ArbitrageOpportunity | None:
        """Price a passive/executable primary leg against a depth-walked hedge book."""
        if base_qty_quanta <= 0 or not sustainable_inventory_ok:
            return None
        if abs((primary.observed_at - hedge.observed_at).total_seconds() * 1000.0) > self.config.max_leg_skew_ms:
            return None

        base = AssetScaleSpec(primary.rules.base_asset, primary.rules.base_exponent)
        qty_dec = base.amount(base_qty_quanta)
        hedge_side = OrderSide.SELL if primary_side == OrderSide.BUY else OrderSide.BUY

        p_levels = primary.book.asks if primary_side == OrderSide.BUY else primary.book.bids
        h_levels = hedge.book.bids if hedge_side == OrderSide.SELL else hedge.book.asks
        p_vwap = _walk_executable_hedge_vwap(p_levels, qty_dec)
        h_vwap = _walk_executable_hedge_vwap(h_levels, qty_dec)
        if p_vwap is None or h_vwap is None:
            return None

        p_quote = p_vwap * fx_rate_primary_to_quote
        h_quote = h_vwap * fx_rate_hedge_to_quote
        gross_edge = (h_quote - p_quote) * qty_dec if primary_side == OrderSide.BUY else (p_quote - h_quote) * qty_dec

        fee_cost = (p_quote * max(Decimal(0), primary.rules.taker_fee_rate) + h_quote * max(Decimal(0), hedge.rules.taker_fee_rate)) * qty_dec
        replenish = primary.replenishment_cost_quote + hedge.replenishment_cost_quote
        expected_unwind_loss = h_quote * qty_dec * hedge.leg_failure_prob * (self.config.recovery_slippage_cushion_bps / Decimal(10_000))
        net_quote = gross_edge - fee_cost - replenish - expected_unwind_loss

        notional_quote = max(p_quote, h_quote) * qty_dec
        if notional_quote <= 0 or (net_quote / notional_quote) * Decimal(10_000) < self.config.min_net_edge_bps:
            return None

        legs = (
            RouteLegSpec(primary.venue_id, primary.account_id, primary.rules.instrument_id, primary_side, p_vwap, base_qty_quanta),
            RouteLegSpec(hedge.venue_id, hedge.account_id, hedge.rules.instrument_id, hedge_side, h_vwap, base_qty_quanta),
        )
        # Pre-reserve recovery capacity on primary venue to flatten leg-1 if leg-2 fails
        recovery_res = self._recovery_reserve(primary, primary_side, p_vwap, base_qty_quanta)
        return ArbitrageOpportunity(
            provenance=provenance,
            route_id=route_id,
            legs=legs,
            max_leg_skew_ms=self.config.max_leg_skew_ms,
            expected_cycle_net_quote=net_quote,
            replenishment_cost_quote=replenish,
            max_unhedged_notional_quote=notional_quote,
            max_unhedged_seconds=self.config.max_unhedged_seconds,
            recovery_reservation=(recovery_res,),
            unwind_policy="HEDGE_ON_ALTERNATE_VENUE_OR_CROSS_UNWIND",
        )

    def _recovery_reserve(self, primary: ArbitrageEdgeSpec, primary_side: OrderSide, px: Decimal, qty_quanta: int) -> AssetReservation:
        if primary_side == OrderSide.BUY:
            return AssetReservation(primary.venue_id, primary.account_id, primary.rules.base_asset, qty_quanta, 0)
        quote_scale = AssetScaleSpec(primary.rules.quote_asset, primary.rules.quote_exponent)
        base = AssetScaleSpec(primary.rules.base_asset, primary.rules.base_exponent)
        unwind_px = px * (Decimal(1) + self.config.recovery_slippage_cushion_bps / Decimal(10_000))
        needed_quote = quote_scale.quanta(base.amount(qty_quanta) * unwind_px)
        fee_q = int(needed_quote * max(Decimal(0), primary.rules.taker_fee_rate)) + 1
        return AssetReservation(primary.venue_id, primary.account_id, primary.rules.quote_asset, needed_quote, fee_q)

    def kalman_update(
        self,
        *,
        as_of: datetime,
        coin_tmn_mid: Decimal,
        coin_usdt_mid: Decimal,
        peer_fx_center: Decimal,
    ):
        return self._kalman.update(
            as_of=as_of,
            coin_tmn_mid=coin_tmn_mid,
            coin_usdt_mid=coin_usdt_mid,
            peer_fx_center=peer_fx_center,
        )
