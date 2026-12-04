"""Family 3 — Majors Swing Controller (pysystemtrade FDM Pipeline & Volatility Sizing, v5.1 §5.2)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from ..forecasts.proposals import DirectionalForecast, SignalProvenance, TargetExposure

BEAR_MAJORS_4: tuple[str, ...] = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT")
BEAR_MAJORS_4_PLUS_GOLD: tuple[str, ...] = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XAUTUSDT")


@dataclass(frozen=True, slots=True)
class BearMajorsConfig:
    """Configuration for calm daily bear-regime shorting on liquid isolated-margin majors."""

    label: str = "S1_BEAR_MAJORS4"
    symbols: tuple[str, ...] = BEAR_MAJORS_4
    breadth_max: float = 0.30
    s1_max: float = -0.25
    use_inv_vol: bool = True
    use_accel_vbottom_exit: bool = True
    accel_exit_max: float = 0.12
    gross_short_budget: float = 1.00
    margin_leverage: float = 2.0
    stop_bps: float = 1500.0
    rebal_band: float = 0.08
    leg_fee_bps: float = 16.0
    max_single_weight: float = 0.90


def compute_daily_vol_and_kaufman_er(
    panel_1d: dict[str, list[Any]],
    symbols: tuple[str, ...],
    *,
    vol_window: int = 20,
    er_window: int = 14,
) -> tuple[dict[str, dict[datetime, float]], dict[str, dict[datetime, float]]]:
    """Compute strictly causal 20d annualized realized volatility and 14d Kaufman Efficiency Ratio."""
    ann_vol: dict[str, dict[datetime, float]] = {}
    kaufman_er: dict[str, dict[datetime, float]] = {}
    sqrt_yr = math.sqrt(365.0)
    for sym in symbols:
        bars = panel_1d.get(sym, [])
        cs = [float(b.close) for b in bars]
        rets = [0.0] + [(cs[i] / cs[i - 1] - 1.0) if cs[i - 1] > 0 else 0.0 for i in range(1, len(cs))]
        v_map: dict[datetime, float] = {}
        er_map: dict[datetime, float] = {}
        for i, b in enumerate(bars):
            if i >= vol_window:
                win = rets[i - vol_window + 1 : i + 1]
                mu = sum(win) / vol_window
                sd = math.sqrt(sum((r - mu) ** 2 for r in win) / max(1, vol_window - 1))
                v_map[b.ts_avail] = max(0.10, sd * sqrt_yr)
            if i >= er_window:
                net_chg = abs(cs[i] - cs[i - er_window])
                path_len = sum(abs(cs[j] - cs[j - 1]) for j in range(i - er_window + 1, i + 1))
                er_map[b.ts_avail] = net_chg / max(path_len, 1e-9)
        ann_vol[sym] = v_map
        kaufman_er[sym] = er_map
    return ann_vol, kaufman_er


def evaluate_calm_bear_short_signal(
    day_sigs: dict[str, Any],
    day_accel: dict[str, float],
    daily_breadth: float,
    cfg: BearMajorsConfig | None = None,
) -> dict[str, float]:
    """Compute signed negative target notional weights for calm daily bear-regime shorting."""
    c = cfg or BearMajorsConfig()
    if daily_breadth > c.breadth_max or c.gross_short_budget <= 0.0:
        return {}
    raw: dict[str, float] = {}
    for sym in c.symbols:
        sig = day_sigs.get(sym)
        if sig is None or sig.s1_trend is None or sig.s1_trend > c.s1_max:
            continue
        if c.use_accel_vbottom_exit and (day_accel.get(sym, 0.0) or 0.0) > c.accel_exit_max:
            continue
        if c.use_inv_vol:
            yz = max(0.015, float(sig.yang_zhang_vol))
            raw[sym] = abs(float(sig.s1_trend)) / yz
        else:
            raw[sym] = 1.0
    if not raw:
        return {}
    tot = sum(raw.values())
    denom_scale = max(1.0, min(3.0, float(len(c.symbols))))
    eff_gross = c.gross_short_budget * min(1.0, len(raw) / denom_scale)
    return {sym: -min(c.max_single_weight, eff_gross * (val / tot)) for sym, val in raw.items()}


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


def _finite_number(value: object) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def _invalid_input_reason(
    *,
    raw_signals: dict[str, float | None],
    signal_scalers: dict[str, float],
    signal_weights: dict[str, float],
    signal_corr: list[list[float]] | None,
    ann_vol: float,
    downside_ann_vol: float,
    perp_funding_z: float,
) -> str | None:
    """Name the first nonfinite or malformed input instead of emitting a scaled forecast from it."""
    for name, value in sorted(raw_signals.items()):
        if value is not None and not _finite_number(value):
            return f"INVALID_SIGNAL:{name}"
    for name, value in sorted({**signal_scalers, **signal_weights}.items()):
        if not _finite_number(value):
            return f"INVALID_WEIGHT:{name}"
    for name, value in (
        ("ann_vol", ann_vol),
        ("downside_ann_vol", downside_ann_vol),
        ("perp_funding_z", perp_funding_z),
    ):
        if not _finite_number(value):
            return f"INVALID_INPUT:{name}"
    if signal_corr is not None and not all(
        isinstance(row, list) and all(_finite_number(entry) for entry in row) for row in signal_corr
    ):
        return "INVALID_INPUT:signal_corr"
    return None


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
        invalid = _invalid_input_reason(
            raw_signals=raw_signals,
            signal_scalers=signal_scalers,
            signal_weights=signal_weights,
            signal_corr=signal_corr,
            ann_vol=ann_vol,
            downside_ann_vol=downside_ann_vol,
            perp_funding_z=perp_funding_z,
        )
        if invalid is not None:
            return self._abstain(provenance, venue_id, account_id, instrument_id, invalid)
        available_names = [n for n in sorted(signal_weights) if raw_signals.get(n) is not None]
        if not available_names:
            return self._abstain(provenance, venue_id, account_id, instrument_id, "MISSING_SIGNALS")
        if ann_vol <= 1e-6:
            return self._abstain(provenance, venue_id, account_id, instrument_id, "ZERO_VOLATILITY")

        raw_w_sum = sum(max(0.0, signal_weights[n]) for n in available_names)
        if raw_w_sum <= 1e-12:
            return self._abstain(provenance, venue_id, account_id, instrument_id, "ZERO_WEIGHT")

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

    def _abstain(self, provenance, venue_id, account_id, instrument_id, reason: str):
        """Flat exposure with an explicit abstention reason (no new risk, distinguishable from flat)."""
        zero = Decimal(0)
        f = DirectionalForecast(
            provenance, instrument_id, self.config.horizon_seconds,
            zero, Decimal("100"), Decimal("100"), zero, zero, (Decimal("-164.5"), Decimal("164.5")),
            self.config.decay_half_life_s, reason,
        )
        t = TargetExposure(provenance, venue_id, account_id, instrument_id, zero, self.config.no_trade_band_width, "NORMAL", True, Decimal("25"), reason)
        return f, t

    def propose_calm_bear_short(
        self,
        *,
        provenance: SignalProvenance,
        venue_id: str,
        account_id: str,
        day_sigs: dict[str, Any],
        day_accel: dict[str, float],
        daily_breadth: float,
        bear_config: BearMajorsConfig | None = None,
        margin_authority_enabled: bool = False,
    ) -> list[TargetExposure]:
        """Emit gated calm bear-regime short targets; disarmed unless margin authority is enabled."""
        if not margin_authority_enabled:
            return []
        cfg = bear_config or BearMajorsConfig()
        signed_weights = evaluate_calm_bear_short_signal(day_sigs, day_accel, daily_breadth, cfg)
        return [
            TargetExposure(
                provenance=provenance,
                venue_id=venue_id,
                account_id=account_id,
                instrument_id=f"{venue_id}:{sym}",
                target_weight=Decimal(str(round(w, 6))),
                no_trade_band_width=self.config.no_trade_band_width,
                urgency="NORMAL",
                allow_buffer_edge=True,
                uncertainty_radius_bps=Decimal("32"),
            )
            for sym, w in sorted(signed_weights.items())
        ]
