"""Apply preregistered single-series diagnostics to verified prospective paper returns."""

from fractions import Fraction
from itertools import pairwise
from math import ceil
from statistics import variance

from ..domain.bars import BarSpec
from ..domain.market_models import fields, instant
from ..domain.performance import deflated_sharpe, return_moments
from ..domain.statistical_inference import bartlett_hac_mean, hansen_spa
from ..domain.strategy import digest


def freeze_inference_plan(plan):
    fields(plan, "hac_lags mean_block_length simulations seed")
    bounds = {
        "hac_lags": (1, 64), "mean_block_length": (2, 64),
        "simulations": (99, 4999), "seed": (0, 2**32 - 1),
    }
    for key, (lo, hi) in bounds.items():
        if type(plan[key]) is not int or not lo <= plan[key] <= hi:
            raise ValueError(f"{key} must be an integer from {lo} to {hi}")
    return {**plan, "benchmark": "HOLD_QUOTE_CASH", "clock": "REGULAR_OBSERVED_DECISION_INTERVALS"}


def governed_inference(config, equity_times, returns, assessment):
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
    # Cash has zero return in the frozen quote numeraire.
    arrays = {key: [float(value) for value in returns[key]] for key in assessment["attempt_ids"]}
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
        "effective_trials_exact": str(exact_trials), "dsr_rounded_up_trials": deflation_trials,
        "trial_sharpe_variance": sharpe_variance, "candidates": rows,
        "spa": hansen_spa(arrays, simulations=plan["simulations"], seed=plan["seed"],
                          block_length=plan["mean_block_length"]),
    }


def _scale_free_moments(values):
    scale = max(map(abs, values)) or 1.0
    return return_moments([value / scale for value in values])
