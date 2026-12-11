"""Multidimensional Qualification, R01-R18 Statistical Gates, Family Benchmarks & 8-Mode Degradation."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from enum import StrEnum
from itertools import pairwise
from statistics import NormalDist

from ...domain.accounting.capital import StrategyStop
from ...domain.market_models import instant
from ...domain.statistical_inference import bartlett_hac_mean, paired_baseline_uplift

FAMILY_NULL_BENCHMARKS: dict[str, tuple[str, ...]] = {
    "MAKER": ("no_quote", "fixed_offset", "inventory_neutral"),
    "ARBITRAGE": ("no_route", "fixed_threshold", "replenishment_adjusted"),
    "MAJORS_SWING": ("reference_spot_v1_frozen", "buy_and_hold", "exposure_matched_trend"),
    "RARE_ALTS": ("matched_prevalence_random_episodes", "deterministic_breakout"),
    "DEFENSIVE_MACRO": ("cash", "static_gold_usdt_split"),
    "TREASURY": ("static_venue_buffers",),
    "META_ALLOCATOR": ("reference_spot_v1_frozen", "equal_weight", "equal_risk"),
}

EIGHT_ATTRIBUTION_FACTORS = (
    "Forecast",
    "Allocation",
    "Execution",
    "Risk",
    "Universe",
    "Financing",
    "Routing",
    "Interaction",
)


class DegradationMode(StrEnum):
    PRE_COST_ALPHA_DECAY = "PRE_COST_ALPHA_DECAY"
    EXECUTION_SHORTFALL_RISE = "EXECUTION_SHORTFALL_RISE"
    CALIBRATION_DRIFT = "CALIBRATION_DRIFT"
    CROSS_ENGINE_CORRELATION_SPIKE = "CROSS_ENGINE_CORRELATION_SPIKE"
    FILL_RATE_COLLAPSE = "FILL_RATE_COLLAPSE"
    OPPORTUNITY_DROUGHT = "OPPORTUNITY_DROUGHT"
    RISK_MODEL_MISSPECIFICATION = "RISK_MODEL_MISSPECIFICATION"
    FEATURE_OOD_SHIFT = "FEATURE_OOD_SHIFT"


@dataclass(frozen=True, slots=True)
class QualificationRecord:
    """Six independent qualification dimensions (replaces single E0-E6 linear gate, v5.1 §9.1)."""

    strategy_id: str
    family_id: str
    research_evidence: str       # EXPLORATORY | REGISTERED | INDEPENDENTLY_EVALUATED
    prospective_evidence: str    # NOT_STARTED | ACCUMULATING | INSUFFICIENT | ESTABLISHED
    economic_qualification: str  # NOT_ESTABLISHED | QUALIFIED | FAILED
    operational_integration: str # DESIGNED | IMPLEMENTED | VERIFIED
    host_certification: str      # PENDING | CERTIFIED | EXPIRED
    owner_authorization: str     # DISARMED | SEPARATELY_AUTHORIZED | REVOKED
    evidence_badge: str = "E2"

    def __post_init__(self) -> None:
        if self.family_id not in FAMILY_NULL_BENCHMARKS:
            raise ValueError(f"unsupported strategy family {self.family_id!r}")
        if self.owner_authorization not in {"DISARMED", "SEPARATELY_AUTHORIZED", "REVOKED"}:
            raise ValueError("invalid owner_authorization")

    @property
    def eligible_for_paper_allocator(self) -> bool:
        return (
            self.research_evidence == "INDEPENDENTLY_EVALUATED"
            and self.economic_qualification == "QUALIFIED"
            and self.operational_integration == "VERIFIED"
        )

    @property
    def eligible_for_custody_consideration(self) -> bool:
        return (
            self.eligible_for_paper_allocator
            and self.prospective_evidence == "ESTABLISHED"
            and self.host_certification == "CERTIFIED"
            and self.owner_authorization == "SEPARATELY_AUTHORIZED"
        )


def _normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def compute_ex_ante_power(
    *,
    effective_n: float,
    target_per_period_sharpe: float = 0.04,
    alpha: float = 0.05,
) -> dict[str, float]:
    """Compute ex-ante MDE Sharpe and statistical power (R01)."""
    if (not all(math.isfinite(x) for x in (effective_n, target_per_period_sharpe, alpha))
            or not 0 < alpha < 0.5):
        raise ValueError("power inputs must be finite and alpha must be between zero and one half")
    if effective_n <= 2.0 or target_per_period_sharpe <= 0.0:
        return {"effective_n": effective_n, "mde_sharpe": float("inf"), "power": 0.0}
    z_crit = NormalDist().inv_cdf(1 - alpha / 2)
    se = 1.0 / math.sqrt(effective_n)
    mde = (z_crit + 0.841621) * se  # 80% power threshold
    power = 1.0 - _normal_cdf(z_crit - (target_per_period_sharpe / se))
    return {"effective_n": effective_n, "mde_sharpe": mde, "power": max(0.0, min(1.0, power))}


def estimate_effective_sample_size(
    *,
    estimand_kind: str,
    raw_count: int,
    returns: list[float] | None = None,
    hac_lags: int = 8,
    cross_sectional_corr: float = 0.0,
    cross_sectional_n: int = 1,
) -> float:
    """Dependence-aware effective sample size tailored to estimand (R02, R07)."""
    if raw_count <= 0:
        return 0.0
    if estimand_kind == "EPISODE_CLUSTERED":
        return float(raw_count)
    if estimand_kind == "PANEL_CROSS_SECTIONAL":
        denom = max(1.0, 1.0 + max(0.0, cross_sectional_corr) * max(0, cross_sectional_n - 1))
        return float(raw_count) / denom
    if estimand_kind == "TIME_SERIES_HAC" and returns and len(returns) >= 4:
        mu = sum(returns) / len(returns)
        var = sum((r - mu) ** 2 for r in returns) / len(returns)
        if var <= 1e-12:
            return float(raw_count)
        lrv = bartlett_hac_mean(returns, min(hac_lags, max(1, len(returns) // 4)))["long_run_variance"]
        ratio = max(1.0, lrv / var)
        return max(1.0, len(returns) / ratio)
    return float(raw_count)


@dataclass(frozen=True, slots=True)
class QualificationEvidenceInput:
    strategy_id: str
    family_id: str
    estimand_kind: str
    common_timestamps: tuple[str, ...]
    net_returns_by_cost_bps: dict[int, tuple[float, ...]]
    benchmark_returns: dict[str, tuple[float, ...]]
    abstention_count: int
    total_opportunities: int
    dsr_probability: float
    placebo_p_value: float
    queue_uncertainty_ci_low_bps: float
    leave_one_out_pass: bool
    parameter_plateau_pass: bool
    subperiod_pass: bool
    missing_data_policy_sha256: str
    regime_policy_sha256: str
    custodian_signature_verified: bool
    factor_attribution_bps: dict[str, float]
    min_economic_edge_bps: float = 5.0
    min_power: float = 0.80
    target_per_period_sharpe: float = 0.04


def _finite(value) -> bool:
    return type(value) in (float, int) and math.isfinite(value)


def _sample_errors(ev: QualificationEvidenceInput) -> list[str]:
    errors = []
    n = len(ev.common_timestamps)
    if n < 20:
        errors.append("R06_INSUFFICIENT_COMMON_SAMPLE")
    try:
        stamps = tuple(instant(value) for value in ev.common_timestamps)
        if not stamps or any(left >= right for left, right in pairwise(stamps)):
            errors.append("R06_CLOCK_NOT_STRICTLY_ORDERED_UNIQUE")
    except (ValueError, TypeError):
        errors.append("R06_INVALID_COMMON_CLOCK")
    for cost in (16, 40, 65):
        if cost not in ev.net_returns_by_cost_bps:
            errors.append(f"MISSING_COST_SURFACE:{cost}")
    for name in FAMILY_NULL_BENCHMARKS[ev.family_id]:
        if name not in ev.benchmark_returns:
            errors.append(f"MISSING_FAMILY_BENCHMARK:{name}")
    for name, values in [*ev.net_returns_by_cost_bps.items(), *ev.benchmark_returns.items()]:
        if not values or len(values) != n or any(not _finite(x) for x in values):
            errors.append(f"R06_INVALID_OR_UNALIGNED_SERIES:{name}")
    return errors


def _declaration_errors(ev: QualificationEvidenceInput) -> list[str]:
    errors = []
    for name in ("dsr_probability", "placebo_p_value", "min_power"):
        value = getattr(ev, name)
        if not _finite(value) or not 0 <= value <= 1:
            errors.append(f"INVALID_PROBABILITY:{name}")
    for name in ("queue_uncertainty_ci_low_bps", "min_economic_edge_bps", "target_per_period_sharpe"):
        if not _finite(getattr(ev, name)):
            errors.append(f"NONFINITE_STATISTIC:{name}")
    if _finite(ev.min_economic_edge_bps) and ev.min_economic_edge_bps < 0:
        errors.append("INVALID_ECONOMIC_THRESHOLD")
    if _finite(ev.target_per_period_sharpe) and ev.target_per_period_sharpe <= 0:
        errors.append("INVALID_TARGET_EFFECT")
    if ev.min_power == 0:
        errors.append("INVALID_POWER_THRESHOLD")
    for name in ("missing_data_policy_sha256", "regime_policy_sha256"):
        value = getattr(ev, name)
        if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
            errors.append(f"INVALID_POLICY_DIGEST:{name}")
    return errors


def _record_errors(ev: QualificationEvidenceInput) -> list[str]:
    errors = []
    if ev.estimand_kind not in {"EPISODE_CLUSTERED", "PANEL_CROSS_SECTIONAL", "TIME_SERIES_HAC"}:
        errors.append("UNKNOWN_ESTIMAND")
    counts = (ev.abstention_count, ev.total_opportunities)
    if any(type(x) is not int for x in counts) or not 0 <= counts[0] <= counts[1] or counts[1] <= 0:
        errors.append("INVALID_OPPORTUNITY_COUNTS")
    if set(ev.factor_attribution_bps) != set(EIGHT_ATTRIBUTION_FACTORS):
        errors.append("R15_MISSING_ATTRIBUTION_FACTORS")
    if any(not _finite(x) for x in ev.factor_attribution_bps.values()):
        errors.append("R15_NONFINITE_ATTRIBUTION")
    for name in ("custodian_signature_verified", "leave_one_out_pass", "parameter_plateau_pass", "subperiod_pass"):
        if type(getattr(ev, name)) is not bool:
            errors.append(f"INVALID_BOOLEAN:{name}")
    return errors


def _paired_benchmarks(ev, primary):
    strategy = dict(zip(ev.common_timestamps, primary, strict=True))
    return {
        name: paired_baseline_uplift(
            strategy, dict(zip(ev.common_timestamps, ev.benchmark_returns[name], strict=True)),
            simulations=199, seed=20261201, block_length=4,
        )
        for name in FAMILY_NULL_BENCHMARKS[ev.family_id]
    }


def evaluate_strategy_qualification(ev: QualificationEvidenceInput) -> dict:
    """Diagnose supplied evidence without treating caller assertions as verified receipts.

    This legacy scorecard has no artifact/custody binding. Even passing checks
    remain NOT_ESTABLISHED; the prospective receipt/release workflow owns those
    claims. Invalid, missing or misaligned inputs are refused before arithmetic.
    """
    if ev.family_id not in FAMILY_NULL_BENCHMARKS:
        raise ValueError("unknown strategy family")
    invalid = _sample_errors(ev) + _declaration_errors(ev) + _record_errors(ev)
    if invalid:
        return {"strategy_id": ev.strategy_id, "family_id": ev.family_id,
                "verdict": "NOT_ESTABLISHED", "diagnostic_status": "INVALID_EVIDENCE",
                "funded_authority": False, "independent_final_evidence": False, "failures": invalid}

    primary = list(ev.net_returns_by_cost_bps.get(40, ()))
    n_obs = len(primary)
    n_eff = estimate_effective_sample_size(estimand_kind=ev.estimand_kind, raw_count=n_obs, returns=primary)
    power_stats = compute_ex_ante_power(
        effective_n=n_eff,
        target_per_period_sharpe=ev.target_per_period_sharpe,
    )

    mean_40 = (sum(primary) / n_obs * 10_000.0) if n_obs else 0.0
    abstention_rate = (ev.abstention_count / ev.total_opportunities) if ev.total_opportunities > 0 else 1.0
    paired = _paired_benchmarks(ev, primary)

    failures: list[str] = []
    if not ev.custodian_signature_verified:
        failures.append("R18_MISSING_CUSTODIAN_SIGNATURE")
    for name, result in paired.items():
        if result["status"] != "POSITIVE_EXPLORATORY":
            failures.append(f"BENCHMARK_UPLIFT_NOT_ESTABLISHED:{name}")
    if ev.dsr_probability < 0.95:
        failures.append("R03_DSR_BELOW_0.95")
    if ev.placebo_p_value >= 0.05:
        failures.append("R08_PLACEBO_P_TOO_HIGH")
    if ev.queue_uncertainty_ci_low_bps <= 0.0:
        failures.append("R09_QUEUE_CI_INCLUDES_ZERO")
    if not ev.parameter_plateau_pass or not ev.subperiod_pass:
        failures.append("R11_STABILITY_FAILED")
    if not ev.leave_one_out_pass:
        failures.append("R12_R13_LEAVE_ONE_OUT_FAILED")
    if mean_40 < ev.min_economic_edge_bps:
        failures.append("R17_INSUFFICIENT_ECONOMIC_EDGE")

    if power_stats["power"] < ev.min_power or n_obs < 20:
        failures.append("R01_INSUFFICIENT_SAMPLE_OR_POWER")

    return {
        "strategy_id": ev.strategy_id,
        "family_id": ev.family_id,
        "verdict": "NOT_ESTABLISHED",
        "diagnostic_status": "CHECKS_FAILED" if failures else "CHECKS_PASSED_UNBOUND",
        "qualification_requirement": "Verified prospective artifacts and independent release; this caller-supplied scorecard is diagnostic only.",
        "independent_final_evidence": False,
        "funded_authority": False,
        "r01_power": power_stats,
        "r02_effective_n": n_eff,
        "r03_dsr": ev.dsr_probability,
        "r05_missing_data_policy_sha256": ev.missing_data_policy_sha256,
        "r06_common_sample_count": len(ev.common_timestamps),
        "r09_queue_ci_low_bps": ev.queue_uncertainty_ci_low_bps,
        "r10_regime_policy_sha256": ev.regime_policy_sha256,
        "r16_abstention_rate": abstention_rate,
        "r16_conditional_edge_bps": mean_40,
        "r16_unconditional_edge_bps": mean_40 * max(0.0, 1.0 - abstention_rate),
        "r17_economic_edge_40bp_bps": mean_40,
        "r18_custodian_verified": ev.custodian_signature_verified,
        "spa": None,
        "paired_benchmarks": paired,
        "benchmark_comparison_scope": "Unadjusted exploratory paired bootstrap; no joint family-level qualification claim.",
        "cost_surfaces_bps": {
            c: (sum(v) / len(v) * 10_000.0 if v else None) for c, v in sorted(ev.net_returns_by_cost_bps.items())
        },
        "attribution_8_factor_bps": dict(ev.factor_attribution_bps),
        "failures": failures,
    }


@dataclass(frozen=True, slots=True)
class DegradationObservation:
    pre_cost_edge_bps: float
    execution_shortfall_bps: float
    expected_shortfall_bps_baseline: float
    calibration_brier: float
    max_calibration_brier: float
    cross_engine_corr: float
    max_cross_engine_corr: float
    fill_rate: float
    min_fill_rate: float
    signals_per_day: float
    min_signals_per_day: float
    var_breach_ratio: float
    max_var_breach_ratio: float
    feature_ood_rate: float
    max_feature_ood_rate: float


def diagnose_degradation(
    strategy_id: str,
    obs: DegradationObservation,
    *,
    protective_engine_id: str = "protective-barrier",
    protective_rank: int = 3,
) -> tuple[tuple[DegradationMode, ...], StrategyStop | None]:
    """Run all 8 automated degradation checks; emit StrategyStop(SUSPENDED) on breach without retraining."""
    modes: list[DegradationMode] = []
    if obs.pre_cost_edge_bps <= 0.0:
        modes.append(DegradationMode.PRE_COST_ALPHA_DECAY)
    if obs.execution_shortfall_bps > obs.expected_shortfall_bps_baseline * 1.5:
        modes.append(DegradationMode.EXECUTION_SHORTFALL_RISE)
    if obs.calibration_brier > obs.max_calibration_brier:
        modes.append(DegradationMode.CALIBRATION_DRIFT)
    if obs.cross_engine_corr > obs.max_cross_engine_corr:
        modes.append(DegradationMode.CROSS_ENGINE_CORRELATION_SPIKE)
    if obs.fill_rate < obs.min_fill_rate:
        modes.append(DegradationMode.FILL_RATE_COLLAPSE)
    if obs.signals_per_day < obs.min_signals_per_day:
        modes.append(DegradationMode.OPPORTUNITY_DROUGHT)
    if obs.var_breach_ratio > obs.max_var_breach_ratio:
        modes.append(DegradationMode.RISK_MODEL_MISSPECIFICATION)
    if obs.feature_ood_rate > obs.max_feature_ood_rate:
        modes.append(DegradationMode.FEATURE_OOD_SHIFT)
    stop = (
        StrategyStop(strategy_id, "SUSPENDED", protective_engine_id, protective_rank)
        if modes
        else None
    )
    return tuple(modes), stop
