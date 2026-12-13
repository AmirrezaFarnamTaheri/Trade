"""Apply preregistered single-series diagnostics to verified prospective paper returns."""

from fractions import Fraction
from itertools import pairwise
from math import ceil, isfinite
from statistics import variance

from ..domain.bars import BarSpec
from ..domain.market_models import fields, instant
from ..domain.performance import deflated_sharpe, return_moments
from ..domain.statistical_inference import bartlett_hac_mean, hansen_spa
from ..domain.strategy import digest


def freeze_inference_plan(plan):
    reference = type(plan) is dict and "benchmark_candidate_index" in plan
    fields(plan, "hac_lags mean_block_length simulations seed" + (" benchmark_candidate_index" if reference else ""))
    bounds = {
        "hac_lags": (1, 64), "mean_block_length": (2, 64),
        "simulations": (99, 4999), "seed": (0, 2**32 - 1),
    }
    for key, (lo, hi) in bounds.items():
        if type(plan[key]) is not int or not lo <= plan[key] <= hi:
            raise ValueError(f"{key} must be an integer from {lo} to {hi}")
    if reference and (type(plan["benchmark_candidate_index"]) is not int or not 0 <= plan["benchmark_candidate_index"] <= 3):
        raise ValueError("benchmark candidate index must identify one frozen comparison candidate")
    return {**plan, "benchmark": "FROZEN_COMPARISON_CANDIDATE" if reference else "HOLD_QUOTE_CASH",
            "clock": "REGULAR_OBSERVED_DECISION_INTERVALS"}


def _matched_return_panel(plan, size, returns, assessment, candidate_attempt_ids):
    ids = assessment["attempt_ids"]
    if (type(returns) is not dict or type(ids) is not list or len(ids) != len(set(ids))
            or set(ids) != returns.keys() or not ids):
        raise ValueError("return panel must cover exactly the registered distinct attempts")
    if any(len(returns[key]) != size for key in ids):
        raise ValueError("return panel must match every declared observation interval")
    try:
        # Subtract exact values before conversion; preserve small matched differences.
        exact = {key: tuple(Fraction(value) for value in returns[key]) for key in ids}
        if any(value <= -1 or not isfinite(float(value)) for row in exact.values() for value in row):
            raise ValueError("return panel contains impossible or nonfinite equity returns")
    except (TypeError, ValueError, OverflowError, ZeroDivisionError) as error:
        raise ValueError("return panel contains invalid equity returns") from error
    benchmark = None
    if "benchmark_candidate_index" in plan:
        index = plan["benchmark_candidate_index"]
        if not 0 <= index < len(returns) or len(returns) < 2:
            raise ValueError("benchmark index outside the frozen return panel")
        if (type(candidate_attempt_ids) not in (tuple, list)
                or len(candidate_attempt_ids) != len(returns)
                or any(type(key) is not str for key in candidate_attempt_ids)
                or set(candidate_attempt_ids) != returns.keys()):
            raise ValueError("benchmark requires the explicit frozen candidate identity order")
        benchmark = candidate_attempt_ids[index]
        baseline = exact[benchmark]
        exact = {key: tuple(left - right for left, right in zip(row, baseline, strict=True))
                 for key, row in exact.items() if key != benchmark}
    return {key: [float(value) for value in row] for key, row in exact.items()}, benchmark


def governed_inference(config, equity_times, returns, assessment, *, candidate_attempt_ids=None):
    plan = config["inference_plan"]
    size = len(equity_times) - 1
    result = {
        "schema": "prospective-inference/1", "plan_sha256": digest(plan),
        "assessment_sha256": assessment["assessment_sha256"], "periods": size,
        "status": "INSUFFICIENT_COVERAGE", "independent_final_evidence": False, "funded_authority": False,
    }
    if size < max(20, 2 * plan["hac_lags"] + 1, plan["mean_block_length"] + 1):
        return result
    step = BarSpec(config["resolution"]).step
    timestamps = tuple(instant(stamp) for stamp in equity_times)
    if any(right - left != step for left, right in pairwise(timestamps)):
        return {**result, "status": "NONCONTIGUOUS_DECISION_CLOCK"}
    arrays, benchmark = _matched_return_panel(plan, size, returns, assessment, candidate_attempt_ids)
    moments = {key: _scale_free_moments(values) for key, values in arrays.items()}
    sharpes = [mean / std for mean, std, _, _ in moments.values() if std > 0]
    sharpe_variance = variance(sharpes) if len(sharpes) >= 2 else 0.0
    exact_trials = Fraction(assessment["effective_trials"])
    deflation_trials = ceil(exact_trials)
    rows = {}
    for key, (mean, std, skew, kurtosis) in moments.items():
        sharpe = mean / std if std > 0 else None
        probability = None
        if sharpe is not None and len(sharpes) == len(arrays) and (deflation_trials == 1 or sharpe_variance > 0):
            probability = deflated_sharpe(sharpe, size, skew, kurtosis, deflation_trials, sharpe_variance)
        rows[key] = {"per_period_sharpe": sharpe, "dsr_iid_probability": probability,
                     "hac_mean_excess_return": bartlett_hac_mean(arrays[key], plan["hac_lags"])}
    return {
        **result, "status": "DIAGNOSTIC_ONLY", "benchmark": plan["benchmark"],
        **({"benchmark_attempt_id": benchmark, "return_basis": "MATCHED_CANDIDATE_MINUS_CONTROL"} if benchmark else {}),
        "effective_trials_exact": str(exact_trials), "dsr_rounded_up_trials": deflation_trials,
        "trial_sharpe_variance": sharpe_variance, "candidates": rows,
        "spa": (hansen_spa(arrays, simulations=plan["simulations"], seed=plan["seed"],
                           block_length=plan["mean_block_length"]) if len(arrays) >= 2 else
                {"status": "NOT_APPLICABLE_SINGLE_CHALLENGER", "candidates": 1}),
    }


def _scale_free_moments(values):
    scale = max(map(abs, values)) or 1.0
    return return_moments([value / scale for value in values])
