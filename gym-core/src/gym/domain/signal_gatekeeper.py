"""Power-calibrated validation, path-preserving nulls, causality check & Track B v2 journal (spec §6.5)."""
from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from statistics import mean, stdev

from .quant_v3_gates import compute_deflated_sharpe_ratio
from .statistical_inference import sequential_e_process


def deflated_sharpe_probability(sharpe: float, n_obs: int, n_trials: int, *, skew: float = 0.0,
                               kurt: float = 3.0, trial_sharpe_variance: float | None = None) -> float:
    """Compatibility name for the canonical, explicitly parameterized DSR."""
    return compute_deflated_sharpe_ratio(sharpe, n_obs, n_trials, skew=skew, kurtosis=kurt,
                                        trial_sharpe_variance=trial_sharpe_variance)


@dataclass(frozen=True)
class PowerSimulationResult:
    replications: int
    dsr_pass_rate: float
    e_process_pass_rate: float | None
    meets_80pct_power: bool
    joint_pass_rate: float
    undefined_dsr_replications: int = 0


def simulate_joint_gate_power(
    daily_block_returns: list[float],
    *,
    edge_bps_per_step: float,
    horizon_steps: int,
    n_trials: int = 21,
    replications: int = 400,
    dsr_threshold: float = 0.95,
    e_lower_bound: float | None = None,
    e_threshold: float = 20.0,
    seed: int = 42,
    trial_sharpe_variance: float | None = None,
) -> PowerSimulationResult:
    """Conditional IID resampling of supplied block returns; count simultaneous success.

    Trial dispersion is an explicit scenario assumption, never estimated from
    sample length. A supplied e-process bound must be justified independently of
    these historical observations. This simulation establishes no market power.
    DSR uses Gaussian moment assumptions; zero-dispersion draws cannot pass and
    any undefined draw makes the power target unavailable for acceptance.
    """
    if len(daily_block_returns) < 5 or type(horizon_steps) is not int or horizon_steps < 5:
        raise ValueError("need >= 5 historical return blocks and horizon_steps >= 5")
    if type(replications) is not int or replications < 1:
        raise ValueError("replications must be a positive integer")
    if not all(math.isfinite(x) for x in [*daily_block_returns, edge_bps_per_step, dsr_threshold, e_threshold]):
        raise ValueError("power simulation inputs must be finite")
    if not 0 < dsr_threshold <= 1 or e_threshold <= 1:
        raise ValueError("invalid probability or e-process threshold")
    if e_lower_bound is not None and (not math.isfinite(e_lower_bound) or not 0 < e_lower_bound <= 1):
        raise ValueError("the independently justified loss-floor magnitude must be finite and in (0, 1]")
    compute_deflated_sharpe_ratio(0.0, horizon_steps, n_trials, trial_sharpe_variance=trial_sharpe_variance)
    rng = random.Random(seed)
    mean_hist = mean(daily_block_returns)
    centered = [r - mean_hist for r in daily_block_returns]
    if not all(math.isfinite(x) for x in centered):
        raise ValueError("centered block returns must remain finite")
    shift = edge_bps_per_step / 10000.0

    dsr_passes = 0
    e_passes = 0
    joint_passes = 0
    undefined_dsr = 0
    for _ in range(replications):
        sample = [rng.choice(centered) + shift for _ in range(horizon_steps)]
        mean_s, std_s = mean(sample), stdev(sample)
        if not math.isfinite(mean_s) or not math.isfinite(std_s):
            raise ValueError("resampled moments must remain finite")
        if std_s == 0:
            undefined_dsr += 1
            dsr_ok = False
        else:
            dsr = deflated_sharpe_probability(mean_s / std_s, horizon_steps, n_trials,
                                             trial_sharpe_variance=trial_sharpe_variance)
            dsr_ok = dsr >= dsr_threshold
        e_ok = True
        if dsr_ok:
            dsr_passes += 1
        if e_lower_bound is not None:
            e_res = sequential_e_process(sample, lower_bound=e_lower_bound, alpha=1.0 / e_threshold)
            e_ok = bool(e_res.get("rejected_null"))
            if e_ok:
                e_passes += 1
        joint_passes += int(dsr_ok and e_ok)

    dsr_rate = dsr_passes / replications
    e_rate = (e_passes / replications) if e_lower_bound is not None else None
    joint_rate = joint_passes / replications
    return PowerSimulationResult(replications, dsr_rate, e_rate, not undefined_dsr and joint_rate >= 0.80,
                                 joint_rate, undefined_dsr)


@dataclass(frozen=True)
class PlaceboTestResult:
    observed_metric: float
    null_mean: float
    null_std: float
    p_value: float
    monte_carlo_se: float
    replications: int


def run_path_preserving_placebo(
    real_returns: list[float],
    signal_positions: list[float],
    *,
    replications: int = 500,
    seed: int = 42,
) -> PlaceboTestResult:
    """Keep real market return path intact and circularly shift signals across days (500+ replications)."""
    n = len(real_returns)
    if n != len(signal_positions) or n < 5:
        raise ValueError("need >= 5 aligned observations for placebo test")
    if type(replications) is not int or replications < 1:
        raise ValueError("replications must be a positive integer")
    if not all(math.isfinite(x) for x in [*real_returns, *signal_positions]):
        raise ValueError("placebo returns and positions must be finite")
    rets = real_returns[:n]
    sigs = signal_positions[:n]
    observed = sum(r * s for r, s in zip(rets, sigs, strict=True))

    rng = random.Random(seed)
    null_vals: list[float] = []
    ge_count = 0
    for _ in range(replications):
        shift = rng.randrange(1, n)
        shifted = sigs[shift:] + sigs[:shift]
        val = sum(r * s for r, s in zip(rets, shifted, strict=True))
        null_vals.append(val)
        if val >= observed:
            ge_count += 1

    p_val = (ge_count + 1) / (replications + 1)
    mc_se = math.sqrt(p_val * (1.0 - p_val) / replications)
    mean_null = sum(null_vals) / replications
    var_null = sum((x - mean_null) ** 2 for x in null_vals) / max(1, replications - 1)
    return PlaceboTestResult(observed, mean_null, math.sqrt(var_null), p_val, mc_se, replications)


def check_causality_perturbation(
    signal_fn: Callable[[list[float]], list[float]],
    prices: list[float],
    *,
    cutoff_index: int,
    perturbation_factor: float = 1.5,
) -> bool:
    """Return True iff perturbing prices strictly after cutoff_index leaves decisions <= cutoff_index unchanged."""
    if not (0 <= cutoff_index < len(prices) - 1):
        raise ValueError("cutoff_index must leave at least one future element to perturb")
    base = signal_fn(list(prices))
    perturbed_prices = list(prices)
    for i in range(cutoff_index + 1, len(perturbed_prices)):
        perturbed_prices[i] = perturbed_prices[i] * perturbation_factor
    pert = signal_fn(perturbed_prices)
    return all(abs(base[i] - pert[i]) <= 1e-12 for i in range(cutoff_index + 1))


@dataclass(frozen=True)
class MixJournalV2Entry:
    schema: str
    as_of: str
    start_date: str
    earliest_release: str
    min_substantive_rebalances: int
    symbol: str
    intended_size_usdt: str
    displayed_depth_usdt: str
    fee_vintage: str
    missed_qty_usdt: str
    tracking_error_bps: str
    status: str                           # "RECORDED" | "SKIPPED_BAND" | "MISSING_DATA"


def build_mix_journal_v2_entry(
    *,
    as_of: datetime,
    cohort_start: datetime,
    symbol: str,
    intended_size_usdt: Decimal,
    displayed_depth_usdt: Decimal,
    fee_vintage: str,
    missed_qty_usdt: Decimal,
    tracking_error_bps: Decimal,
    status: str = "RECORDED",
    min_substantive_rebalances: int = 4,
) -> MixJournalV2Entry:
    """Create a versioned Track B v2 shortfall entry enforcing earliest_release >= cohort_start + 90d."""
    earliest = cohort_start + timedelta(days=90)
    return MixJournalV2Entry(
        schema="mix-journal-v2/1",
        as_of=as_of.isoformat(),
        start_date=cohort_start.isoformat(),
        earliest_release=earliest.isoformat(),
        min_substantive_rebalances=min_substantive_rebalances,
        symbol=symbol,
        intended_size_usdt=str(intended_size_usdt),
        displayed_depth_usdt=str(displayed_depth_usdt),
        fee_vintage=fee_vintage,
        missed_qty_usdt=str(missed_qty_usdt),
        tracking_error_bps=str(tracking_error_bps),
        status=status,
    )


@dataclass(frozen=True)
class SealedOperationalHealth:
    cohort_name: str
    as_of: datetime
    earliest_release: datetime
    mature_for_scoring: bool
    recorded_days: int
    missing_days: int
    status: str                           # "IMMATURE_AT_CHECKPOINT" | "READY_FOR_CUSTODIAN_RELEASE"


def operational_health_check_sealed_window(
    cohort_name: str,
    *,
    as_of: datetime,
    earliest_release: datetime,
    expected_days: int,
    recorded_days: int,
) -> SealedOperationalHealth:
    """Inspect only operational continuity while a forward scoring window is open (never interim PnL)."""
    mature = as_of >= earliest_release
    missing = max(0, expected_days - recorded_days)
    status = "READY_FOR_CUSTODIAN_RELEASE" if mature else "IMMATURE_AT_CHECKPOINT"
    return SealedOperationalHealth(cohort_name, as_of, earliest_release, mature, recorded_days, missing, status)
