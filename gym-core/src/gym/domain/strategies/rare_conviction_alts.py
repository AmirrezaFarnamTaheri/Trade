"""Family 4 — Rare-Event Alts Controller (4-Tier Domain Gate, Safe Weights & Barriers, v5.1 §5.2)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal
from enum import StrEnum

from ..execution.workflows import BarrierSpec
from ..forecasts.proposals import SignalProvenance, ThesisForecast

IGNITION_18_CRYPTO: tuple[str, ...] = (
    "BTCUSDT",
    "ETHUSDT",
    "SOLUSDT",
    "XRPUSDT",
    "BNBUSDT",
    "DOGEUSDT",
    "ADAUSDT",
    "LINKUSDT",
    "LTCUSDT",
    "BCHUSDT",
    "TRXUSDT",
    "AAVEUSDT",
    "AVAXUSDT",
    "NEARUSDT",
    "UNIUSDT",
    "ATOMUSDT",
    "DOTUSDT",
    "FILUSDT",
)


@dataclass(frozen=True, slots=True)
class BellmanStoppingDecision:
    wait_value_bps: float
    should_hold: bool
    min_edge_bps: float


def expand_bellman_interactions(vec10: list[float]) -> list[float]:
    """Expand 10 base optimal-stopping features with 6 nonlinear interaction terms (pure stdlib).

    Base indices:
      0: age, 1: upnl, 2: mfe, 3: giveback_ratio, 4: upper_wick,
      5: vol_ratio, 6: bar_ret_z, 7: rel_btc, 8: hours_to_eod, 9: entry_gru
    """
    if len(vec10) != 10:
        raise ValueError(f"expected 10 base features, got {len(vec10)}")
    age, upnl, mfe, gb, wick, vol_r, ret_z, rel_btc, hrs_eod, _gru = vec10
    return [
        *vec10,
        mfe * wick,
        mfe * gb,
        gb * max(0.0, 1.5 - vol_r),
        upnl * vol_r,
        age * (1.0 - hrs_eod),
        ret_z * rel_btc,
    ]


def evaluate_bellman_continuation(
    vec10: list[float],
    weights16: list[float],
    *,
    bias_bps: float = 0.0,
    min_edge_bps: float = 0.0,
) -> BellmanStoppingDecision:
    """Evaluate E[Hold - ExitNow] in bps over the 16-feature Bellman state without runtime numpy."""
    feats = expand_bellman_interactions(vec10)
    if len(weights16) != len(feats):
        raise ValueError(f"expected {len(feats)} Bellman weights, got {len(weights16)}")
    wait_bps = bias_bps + sum(f * w for f, w in zip(feats, weights16, strict=True))
    return BellmanStoppingDecision(
        wait_value_bps=wait_bps,
        should_hold=wait_bps >= min_edge_bps,
        min_edge_bps=min_edge_bps,
    )


class DomainGateTier(StrEnum):
    CORRUPT_OR_STALE_DATA = "CORRUPT_OR_STALE_DATA"
    EXTRAPOLATION_OUTSIDE_FEATURE_BOUNDS = "EXTRAPOLATION_OUTSIDE_FEATURE_BOUNDS"
    RARE_REPRESENTED_IGNITION_TAIL = "RARE_REPRESENTED_IGNITION_TAIL"
    UNSEEN_MACRO_REGIME = "UNSEEN_MACRO_REGIME"


@dataclass(frozen=True, slots=True)
class RareAltsConfig:
    engine_id: str = "rare-conviction-alts"
    strategy_id: str = "ignition-episode-barrier"
    min_calibrated_prob: Decimal = Decimal("0.55")
    min_expected_net_bps: Decimal = Decimal("45")
    default_stop_loss_pct: Decimal = Decimal("0.04")
    default_take_profit_pct: Decimal = Decimal("0.09")
    max_holding_seconds: int = 16 * 3600
    topk: int = 4
    dropout_n: int = 1


def classify_domain_gate(
    *,
    data_valid: bool,
    within_feature_bounds: bool,
    mahalanobis_d2: float | None,
    regime_represented: bool,
    tail_d2_threshold: float = 18.0,
) -> tuple[DomainGateTier, float]:
    """Never blindly reject valid rare ignition tails via blanket Mahalanobis filtering (v5.1 §8)."""
    if not data_valid:
        return DomainGateTier.CORRUPT_OR_STALE_DATA, 0.0
    if not within_feature_bounds:
        return DomainGateTier.EXTRAPOLATION_OUTSIDE_FEATURE_BOUNDS, 0.0
    if not regime_represented:
        # Unknown macro regime applies an explicit uncertainty haircut rather than zeroing valid triggers
        return DomainGateTier.UNSEEN_MACRO_REGIME, 0.65
    if mahalanobis_d2 is not None and mahalanobis_d2 > tail_d2_threshold:
        return DomainGateTier.RARE_REPRESENTED_IGNITION_TAIL, 0.90
    return DomainGateTier.RARE_REPRESENTED_IGNITION_TAIL, 1.0


def logistic_calibrated_prob(linear_score: float, *, platt_a: float = 1.0, platt_b: float = 0.0) -> Decimal:
    raw = platt_a * linear_score + platt_b
    if not math.isfinite(raw):
        raise ValueError("calibrated probability requires a finite linear score")
    z = max(-30.0, min(30.0, raw))
    p = 1.0 / (1.0 + math.exp(-z))
    return Decimal(str(round(p, 6)))


def _finite_decimal(value: object) -> bool:
    return isinstance(value, Decimal) and value.is_finite()


def _price_on_tick(price: Decimal, tick: Decimal | None) -> Decimal | None:
    """Rest a protective level on the instrument tick grid without bettering the declared level."""
    if not price.is_finite():
        return None
    if tick is None:
        return price.quantize(Decimal("0.00000001"))
    if not _finite_decimal(tick) or tick <= 0:
        return None
    return (price / tick).to_integral_value(rounding=ROUND_DOWN) * tick


def topk_dropout_select(
    ranked_candidates: tuple[str, ...],
    held_symbols: set[str],
    *,
    k: int = 4,
    n_drop: int = 1,
) -> tuple[str, ...]:
    """Qlib TopkDropout rank hysteresis: keep top-ranked holdings unless pushed below k."""
    if not ranked_candidates:
        return tuple(sorted(held_symbols))
    rank_pos = {sym: idx for idx, sym in enumerate(ranked_candidates)}
    kept = [s for s in sorted(held_symbols, key=lambda s: rank_pos.get(s, 10**6))]
    drop_candidates = [s for s in kept[max(0, len(kept) - n_drop) :] if rank_pos.get(s, 10**6) >= k]
    selected = [s for s in kept if s not in set(drop_candidates)]
    for sym in ranked_candidates:
        if len(selected) >= k:
            break
        if sym not in selected:
            selected.append(sym)
    return tuple(selected[:k])


class RareConvictionAltsController:
    """Evaluates purged episode ignition models and emits barrier-managed ThesisForecasts."""

    def __init__(self, config: RareAltsConfig | None = None):
        self.config = config or RareAltsConfig()

    def evaluate_episode(
        self,
        *,
        provenance: SignalProvenance,
        instrument_id: str,
        thesis_id: str,
        calibrated_brier_ref: str,
        entry_price: Decimal,
        linear_score: float,
        payoff_given_event_bps: Decimal,
        loss_given_false_pos_bps: Decimal,
        fee_round_trip_bps: Decimal,
        data_valid: bool = True,
        within_feature_bounds: bool = True,
        mahalanobis_d2: float | None = None,
        regime_represented: bool = True,
        platt_a: float = 1.0,
        platt_b: float = 0.0,
        expires_at_ns: int = 0,
        as_of_ns: int | None = None,
        tick_size: Decimal | None = None,
    ) -> ThesisForecast | None:
        cfg = self.config
        if not _finite_decimal(entry_price) or entry_price <= 0:
            return None
        if type(expires_at_ns) is not int or expires_at_ns <= 0:
            return None
        if not math.isfinite(float(linear_score)):
            return None
        if not all(
            _finite_decimal(value)
            for value in (payoff_given_event_bps, loss_given_false_pos_bps, fee_round_trip_bps)
        ):
            return None
        if mahalanobis_d2 is not None and not math.isfinite(mahalanobis_d2):
            return None
        # Expiry is checked against the decision clock and the configured holding bound, not against 0.
        if as_of_ns is not None:
            if type(as_of_ns) is not int or expires_at_ns <= as_of_ns:
                return None
            if expires_at_ns - as_of_ns > cfg.max_holding_seconds * 1_000_000_000:
                return None
        tier, haircut = classify_domain_gate(
            data_valid=data_valid,
            within_feature_bounds=within_feature_bounds,
            mahalanobis_d2=mahalanobis_d2,
            regime_represented=regime_represented,
        )
        if tier in (DomainGateTier.CORRUPT_OR_STALE_DATA, DomainGateTier.EXTRAPOLATION_OUTSIDE_FEATURE_BOUNDS):
            return None

        prob = logistic_calibrated_prob(linear_score, platt_a=platt_a, platt_b=platt_b)
        haircut_dec = Decimal(str(haircut))
        raw_ev = prob * payoff_given_event_bps * haircut_dec - (Decimal(1) - prob) * abs(loss_given_false_pos_bps)
        net_ev = raw_ev - fee_round_trip_bps
        if prob < cfg.min_calibrated_prob or net_ev < cfg.min_expected_net_bps:
            return None

        stop_px = _price_on_tick(entry_price * (Decimal(1) - cfg.default_stop_loss_pct), tick_size)
        target_px = _price_on_tick(entry_price * (Decimal(1) + cfg.default_take_profit_pct), tick_size)
        if stop_px is None or target_px is None or not (Decimal(0) < stop_px < entry_price < target_px):
            return None
        barrier = BarrierSpec(stop_price=stop_px, target_price=target_px, expire_at_ns=expires_at_ns)
        return ThesisForecast(
            provenance=provenance,
            instrument_id=instrument_id,
            thesis_id=thesis_id,
            event_prob=prob,
            calibrated_brier_ref=calibrated_brier_ref,
            payoff_given_event_bps=payoff_given_event_bps,
            loss_given_false_pos_bps=loss_given_false_pos_bps,
            expected_time_to_barrier_s=cfg.max_holding_seconds // 2,
            barrier_spec=barrier,
            domain_gate_status=tier.value,
        )

    def evaluate_continuation(
        self,
        vec10: list[float],
        weights16: list[float],
        *,
        bias_bps: float = 0.0,
        min_edge_bps: float = 0.0,
    ) -> BellmanStoppingDecision:
        """Score optimal-stopping continuation vs exit-now in bps."""
        return evaluate_bellman_continuation(vec10, weights16, bias_bps=bias_bps, min_edge_bps=min_edge_bps)
