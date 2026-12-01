"""Family 3 — Majors Swing Controller (pysystemtrade FDM Pipeline & Volatility Sizing, v5.1 §5.2)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal

from ..forecasts.proposals import DirectionalForecast, SignalProvenance, TargetExposure


@dataclass(frozen=True, slots=True)
class MajorsSwingConfig:
    engine_id: str = "majors-swing"
    strategy_id: str = "majors-ewmac-ols-fdm"
    fdm_cap: float = 2.5
    correlation_shrinkage: float = 0.25
    min_effective_sample: int = 60
    max_forecast: float = 20.0
    annual_vol_target: float = 0.25
    no_trade_band_width: Decimal = Decimal("0.032")
    decay_half_life_s: int = 5 * 86_400
    horizon_seconds: int = 86_400


def _conditioned_fdm(
    weights: list[float],
    corr_matrix: list[list[float]] | None,
    *,
    shrinkage: float,
    cap: float,
    sample_count: int,
    min_eff_sample: int,
) -> float:
    k = len(weights)
    if k <= 1 or corr_matrix is None or sample_count < min_eff_sample:
        return 1.0
    quad = 0.0
    for i in range(k):
        for j in range(k):
            c_ij = 1.0 if i == j else max(-0.95, min(0.95, corr_matrix[i][j]))
            c_shrunk = (1.0 - shrinkage) * c_ij + (shrinkage if i == j else 0.0)
            quad += weights[i] * weights[j] * c_shrunk
    if quad <= 1e-6:
        return cap
    return min(cap, max(1.0, 1.0 / math.sqrt(quad)))


class MajorsSwingController:
    """Combines EWMAC, Accel, OLS Slope*R2, and Global Perp Funding/OI with Conditioned FDM."""

    def __init__(self, config: MajorsSwingConfig | None = None):
        self.config = config or MajorsSwingConfig()

    def build_forecast_and_target(
        self,
        *,
        provenance: SignalProvenance,
        venue_id: str,
        account_id: str,
        instrument_id: str,
        raw_signals: dict[str, float | None],
        signal_scalers: dict[str, float],
        signal_weights: dict[str, float],
        signal_corr: list[list[float]] | None,
        sample_count: int,
        ann_vol: float,
        downside_ann_vol: float,
        perp_funding_z: float = 0.0,
        use_downside_vol_challenger: bool = False,
    ) -> tuple[DirectionalForecast, TargetExposure]:
        """Scale raw forecasts into [-20, +20], apply conditioned FDM, and emit TargetExposure."""
        cfg = self.config
        available_names = [n for n in sorted(signal_weights) if raw_signals.get(n) is not None]
        if not available_names or ann_vol <= 1e-6:
            return self._neutral(provenance, venue_id, account_id, instrument_id)

        raw_w_sum = sum(max(0.0, signal_weights[n]) for n in available_names)
        if raw_w_sum <= 1e-12:
            return self._neutral(provenance, venue_id, account_id, instrument_id)

        norm_w = [max(0.0, signal_weights[n]) / raw_w_sum for n in available_names]
        scaled_f = [
            max(-cfg.max_forecast, min(cfg.max_forecast, float(raw_signals[n]) * signal_scalers.get(n, 1.0)))
            for n in available_names
        ]
        # Submatrix aligned with available signals
        all_names = sorted(signal_weights)
        idx_map = {n: i for i, n in enumerate(all_names)}
        sub_corr = None
        if signal_corr is not None and len(signal_corr) == len(all_names):
            sub_corr = [[signal_corr[idx_map[ni]][idx_map[nj]] for nj in available_names] for ni in available_names]

        fdm = _conditioned_fdm(
            norm_w,
            sub_corr,
            shrinkage=cfg.correlation_shrinkage,
            cap=cfg.fdm_cap,
            sample_count=sample_count,
            min_eff_sample=cfg.min_effective_sample,
        )
        # Penalize crowded positive perpetual funding longs subtly when aligned
        funding_adj = 1.0 - 0.15 * max(0.0, min(2.0, perp_funding_z)) if sum(w * f for w, f in zip(norm_w, scaled_f, strict=True)) > 0 else 1.0
        combined_f = max(-cfg.max_forecast, min(cfg.max_forecast, fdm * sum(w * f for w, f in zip(norm_w, scaled_f, strict=True)) * funding_adj))

        eff_vol = max(0.05, downside_ann_vol if use_downside_vol_challenger and downside_ann_vol > 0 else ann_vol)
        daily_sigma_bps = Decimal(str(round((ann_vol / math.sqrt(365.0)) * 10_000.0, 2)))
        downside_bps = Decimal(str(round((eff_vol / math.sqrt(365.0)) * 10_000.0, 2)))
        mu_net_bps = Decimal(str(round((combined_f / 10.0) * float(daily_sigma_bps) * 0.08, 2)))

        # Spot-only target weight in [0, 1]: negative forecasts map cleanly to flat (0) on spot
        raw_spot_weight = max(0.0, min(1.0, (combined_f / 10.0) * (cfg.annual_vol_target / eff_vol) * 0.5))
        weight_dec = Decimal(str(round(raw_spot_weight, 6)))
        ci_half = daily_sigma_bps * Decimal("1.645")
        forecast = DirectionalForecast(
            provenance=provenance,
            instrument_id=instrument_id,
            horizon_seconds=cfg.horizon_seconds,
            mu_net_bps=mu_net_bps,
            sigma_bps=daily_sigma_bps,
            downside_sigma_bps=downside_bps,
            skew_hint=Decimal(str(round(combined_f / 20.0, 4))),
            scaled_forecast_20=Decimal(str(round(combined_f, 4))),
            confidence_interval_90=(mu_net_bps - ci_half, mu_net_bps + ci_half),
            decay_half_life_s=cfg.decay_half_life_s,
        )
        target = TargetExposure(
            provenance=provenance,
            venue_id=venue_id,
            account_id=account_id,
            instrument_id=instrument_id,
            target_weight=weight_dec,
            no_trade_band_width=cfg.no_trade_band_width,
            urgency="NORMAL",
            allow_buffer_edge=True,
            uncertainty_radius_bps=ci_half * Decimal("0.25"),
        )
        return forecast, target

    def _neutral(self, provenance, venue_id, account_id, instrument_id):
        zero = Decimal(0)
        f = DirectionalForecast(
            provenance, instrument_id, self.config.horizon_seconds,
            zero, Decimal("100"), Decimal("100"), zero, zero, (Decimal("-164.5"), Decimal("164.5")),
            self.config.decay_half_life_s,
        )
        t = TargetExposure(provenance, venue_id, account_id, instrument_id, zero, self.config.no_trade_band_width, "NORMAL", True, Decimal("25"))
        return f, t
