"""Family 1 — Inventory-Aware Market Making Controller & Scheduled Replanner (v5.1 §5.2)."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_DOWN, ROUND_UP, Decimal, localcontext
from enum import StrEnum

from ..execution.feasibility import FeasibilityBook, OrderSide, VenueInstrumentRules
from ..forecasts.proposals import MakerQuoteProposal, QuoteLevelSpec, SignalProvenance
from ..instruments.quanta import AssetScaleSpec
from ..quote_hazard import isotonic_pava
from ..quoting_policy import (
    AvellanedaStoikovQuotingPolicy,
    FixedOffsetQuotingPolicy,
    KillSwitchDecision,
    KillSwitchEvaluator,
    KillSwitchState,
)


class MakerModelVariant(StrEnum):
    FIXED_OFFSET_CONTROL = "FIXED_OFFSET_CONTROL"
    AVELLANEDA_STOIKOV = "AVELLANEDA_STOIKOV"
    GLFT_HAZARD = "GLFT_HAZARD"
    ISOTONIC_PAVA_HAZARD = "ISOTONIC_PAVA_HAZARD"


@dataclass(frozen=True, slots=True)
class MakerSpecialistConfig:
    engine_id: str = "maker-quoting"
    strategy_id: str = "maker-as-glft"
    model_version: str = "1"
    variant: MakerModelVariant = MakerModelVariant.GLFT_HAZARD
    levels_per_side: int = 2
    level_step_bps: Decimal = Decimal("8")
    base_half_spread_bps: Decimal = Decimal("14")
    risk_aversion_gamma: Decimal = Decimal("1.2")
    glft_k: Decimal = Decimal("0.04")
    max_inventory_weight: Decimal = Decimal("0.40")
    min_quote_lifetime_ms: int = 500
    cancel_drift_bps: Decimal = Decimal("12")
    order_notional_quote: Decimal = Decimal("25")
    min_expected_edge_bps: Decimal = Decimal("2.0")

    def __post_init__(self) -> None:
        if not 1 <= self.levels_per_side <= 3:
            raise ValueError("levels_per_side in 1..3 keeps total ladder <= 6")
        if self.min_quote_lifetime_ms < 250:
            raise ValueError("min_quote_lifetime_ms must be >= 250")


def _glft_optimal_half_spread_bps(gamma: Decimal, sigma_bps: Decimal, k: Decimal, tau: Decimal) -> Decimal:
    """Closed-form GLFT asymptotic optimal half-spread: 1/k + (gamma * sigma^2 * tau) / 2 in bps."""
    k_f = max(0.005, float(k))
    inv_term = (1.0 / k_f) * 0.25  # scaled to bps offset
    risk_term = 0.5 * float(gamma) * (float(sigma_bps) ** 2) * float(tau) / 100.0
    return Decimal(str(round(max(2.0, inv_term + risk_term), 4)))


def _quantize_price(px: Decimal, tick: Decimal, rounding: str) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = 64
        units = (px / tick).to_integral_value(rounding=rounding)
        return units * tick


def _pava_best_offset_bps(
    offsets_bps: tuple[Decimal, ...],
    raw_fill_rates: list[float],
    fee_bps: Decimal,
) -> Decimal:
    monotone_probs = isotonic_pava(raw_fill_rates, decreasing=True)
    best_offset = offsets_bps[0]
    best_ev = float("-inf")
    for offset, prob in zip(offsets_bps, monotone_probs, strict=True):
        net_bps = float(offset) - float(fee_bps)
        ev = prob * net_bps
        if ev > best_ev:
            best_ev = ev
            best_offset = offset
    return best_offset


class MakerSpecialistController:
    """Emits post-only MakerQuoteProposal ladders with kill-switch & coupled inventory skew."""

    def __init__(self, config: MakerSpecialistConfig | None = None, kill_switch: KillSwitchEvaluator | None = None):
        self.config = config or MakerSpecialistConfig()
        self.kill_switch = kill_switch or KillSwitchEvaluator()

    def propose(
        self,
        *,
        provenance: SignalProvenance,
        venue_id: str,
        account_id: str,
        rules: VenueInstrumentRules,
        book: FeasibilityBook,
        inventory_quanta: int,
        target_inventory_quanta: int,
        max_inventory_quanta: int,
        sigma_horizon_bps: Decimal,
        kill_state: KillSwitchState,
        empirical_fill_rates: tuple[tuple[Decimal, ...], list[float]] | None = None,
    ) -> tuple[MakerQuoteProposal | None, KillSwitchDecision]:
        """Generate a valid resting quote ladder, or abstain when KillSwitch trips or net edge < threshold."""
        decision = self.kill_switch.evaluate(kill_state)
        if decision.halted or not book.bids or not book.asks or max_inventory_quanta <= 0:
            return None, decision

        best_bid = max(px for px, _ in book.bids)
        best_ask = min(px for px, _ in book.asks)
        if best_bid >= best_ask:
            return None, KillSwitchDecision(True, (*decision.reasons, "CROSSED_BOOK"))

        micro = (best_bid + best_ask) / Decimal(2)
        inv_weight = Decimal(inventory_quanta - target_inventory_quanta) / Decimal(max_inventory_quanta)
        half_spread = self._select_half_spread_bps(rules, sigma_horizon_bps, empirical_fill_rates)
        levels = self._build_levels(micro, best_bid, best_ask, inv_weight, half_spread, rules, inventory_quanta)
        if not levels:
            return None, decision

        fee_bps = rules.maker_fee_rate * Decimal(10_000)
        expected_edge = half_spread - fee_bps
        if expected_edge < self.config.min_expected_edge_bps:
            return None, decision

        proposal = MakerQuoteProposal(
            provenance=provenance,
            venue_id=venue_id,
            account_id=account_id,
            instrument_id=rules.instrument_id,
            levels=tuple(levels),
            post_only_required=True,
            min_quote_lifetime_ms=self.config.min_quote_lifetime_ms,
            cancel_drift_bps=self.config.cancel_drift_bps,
            stp_mode="STP_CANCEL_OLDEST",
            assumed_inventory_quanta=max(0, inventory_quanta),
            expected_net_edge_bps=expected_edge,
        )
        return proposal, decision

    def _select_half_spread_bps(self, rules, sigma_horizon_bps, empirical_fill_rates):
        cfg = self.config
        if cfg.variant == MakerModelVariant.ISOTONIC_PAVA_HAZARD and empirical_fill_rates is not None:
            offsets, rates = empirical_fill_rates
            if offsets and len(offsets) == len(rates):
                return _pava_best_offset_bps(offsets, rates, rules.maker_fee_rate * Decimal(10_000))
        if cfg.variant == MakerModelVariant.GLFT_HAZARD:
            return max(cfg.base_half_spread_bps, _glft_optimal_half_spread_bps(cfg.risk_aversion_gamma, sigma_horizon_bps, cfg.glft_k, Decimal(1)))
        return cfg.base_half_spread_bps

    def _build_levels(self, micro, best_bid, best_ask, inv_weight, half_spread, rules, inventory_quanta):
        cfg = self.config
        sigma_frac = Decimal("0.01")
        if cfg.variant == MakerModelVariant.FIXED_OFFSET_CONTROL:
            policy = FixedOffsetQuotingPolicy(half_spread, cfg.max_inventory_weight)
            pair = policy.quote(micro, max(Decimal(0), inv_weight))
        else:
            policy = AvellanedaStoikovQuotingPolicy(half_spread, cfg.max_inventory_weight, cfg.risk_aversion_gamma)
            pair = policy.quote(micro, inv_weight, sigma_frac)

        reservation = pair.reservation_price
        base_scale = AssetScaleSpec(rules.base_asset, rules.base_exponent)
        step_units = rules.qty_step_quanta
        raw_qty_q = base_scale.quanta((cfg.order_notional_quote / micro).quantize(Decimal(1).scaleb(-rules.base_exponent), rounding=ROUND_DOWN))
        qty_q = max(rules.min_qty_quanta, (raw_qty_q // step_units) * step_units)
        if qty_q <= 0:
            return []

        levels: list[QuoteLevelSpec] = []
        seen: set[tuple[OrderSide, Decimal]] = set()
        for idx in range(cfg.levels_per_side):
            mult = (half_spread + Decimal(idx) * cfg.level_step_bps) / Decimal(10_000)
            if not pair.inventory_capped_buy:
                bid_px = min(_quantize_price(reservation * (Decimal(1) - mult), rules.price_tick, ROUND_DOWN), best_ask - rules.price_tick)
                if bid_px > 0 and (OrderSide.BUY, bid_px) not in seen:
                    seen.add((OrderSide.BUY, bid_px))
                    levels.append(QuoteLevelSpec(OrderSide.BUY, bid_px, qty_q))
            if inventory_quanta >= qty_q:
                ask_px = max(_quantize_price(reservation * (Decimal(1) + mult), rules.price_tick, ROUND_UP), best_bid + rules.price_tick)
                if ask_px > 0 and (OrderSide.SELL, ask_px) not in seen:
                    seen.add((OrderSide.SELL, ask_px))
                    levels.append(QuoteLevelSpec(OrderSide.SELL, ask_px, qty_q))
        return levels


def make_scheduled_maker_replanner(
    *,
    oms,
    lease_id: str,
    controller: MakerSpecialistController,
    archive_builder,
    config_sha256: str,
    feature_sha256: str,
    qualification_sha256: str,
    target_inventory_quanta: int = 0,
    max_inventory_quanta: int = 100_000_000,
    inventory_penalty: Decimal = Decimal("0.5"),
    operating_cost_quote: Decimal = Decimal("0.01"),
):
    """Build a scheduled replanner callback compatible with MarketWorkflowRunner(maker_replanner=...)."""

    def _replan(ladder_id: str, instrument_id: str, book, rules: VenueInstrumentRules, at: datetime):
        frame_digest = hashlib.sha256(
            f"maker-replan|{ladder_id}|{instrument_id}|{at.isoformat()}".encode()
        ).hexdigest()
        prov = SignalProvenance(
            controller.config.engine_id,
            controller.config.strategy_id,
            controller.config.model_version,
            config_sha256,
            frame_digest,
            feature_sha256,
            qualification_sha256,
        )
        fbook = FeasibilityBook(((book.bid, book.bid_qty),), ((book.ask, book.ask_qty),), 0)
        base = AssetScaleSpec(rules.base_asset, rules.base_exponent)
        held = sum(lot.open_quanta for lot in oms.store.lots(oms.scope) if lot.identity.holding_asset == base.asset)
        kstate = KillSwitchState(as_of=at, quote_age_s=0.0, shard_connected=True, uncertain_cancel_active=False)
        proposal, _ = controller.propose(
            provenance=prov,
            venue_id=oms.scope.venue_id,
            account_id=oms.scope.account_id,
            rules=rules,
            book=fbook,
            inventory_quanta=held,
            target_inventory_quanta=target_inventory_quanta,
            max_inventory_quanta=max_inventory_quanta,
            sigma_horizon_bps=Decimal(str(round(math.sqrt(24.0) * 10.0, 2))),
            kill_state=kstate,
        )
        if proposal is None:
            return None
        archive = archive_builder(proposal, rules, fbook, at)
        return oms.plan_maker_ladder(
            proposal,
            lease_id,
            rules,
            fbook,
            at=at,
            max_book_age_ms=5000,
            archive=archive,
            target_inventory_quanta=target_inventory_quanta,
            inventory_penalty=inventory_penalty,
            operating_cost_quote=operating_cost_quote,
        )

    return _replan
