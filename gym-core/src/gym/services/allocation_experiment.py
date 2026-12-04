"""D1 allocation experiment: risk-weighted tilt against a feasibility baseline (dated, net of cost).

The comparison is only admissible on a common dated calendar. Weights and cash are exact fractions, so
a tilt can never look better by leaving a rounding residual unallocated. The tilt is fitted on the
first half and scored on the second, and adoption is refused unless the out-of-sample gain clears the
declared threshold.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction

MIN_SESSIONS = 20


@dataclass(frozen=True, slots=True)
class AllocationComparison:
    baseline_net_bps: float
    tilted_net_bps: float
    delta_bps: float
    fit_sessions: int
    scored_sessions: int
    weights: dict[str, Fraction]
    cash: Fraction
    adopt: bool
    reasons: tuple[str, ...]

    def record(self) -> dict:
        return {
            "schema": "allocation-comparison/1",
            "baseline_net_bps": self.baseline_net_bps,
            "tilted_net_bps": self.tilted_net_bps,
            "delta_bps": self.delta_bps,
            "fit_sessions": self.fit_sessions,
            "scored_sessions": self.scored_sessions,
            "weights": {name: f"{weight.numerator}/{weight.denominator}" for name, weight in self.weights.items()},
            "cash": f"{self.cash.numerator}/{self.cash.denominator}",
            "adopt": self.adopt,
            "reasons": list(self.reasons),
        }


def _exact_weights(scores: dict[str, float], cap: Fraction) -> tuple[dict[str, Fraction], Fraction]:
    """Normalise positive scores to exact fractions under a cap, with the remainder as cash."""
    total = sum(scores.values())
    if total <= 0:
        raise ValueError("inverse-volatility scores must be positive")
    keys = sorted(scores)
    weights = {key: min(cap, Fraction(scores[key] / total).limit_denominator(10_000)) for key in keys}
    budget = sum(weights.values())
    if budget > 1:
        weights = {key: weight / budget for key, weight in weights.items()}
        budget = Fraction(1)
    return weights, Fraction(1) - budget


def compare_allocation(
    *,
    sessions: tuple[datetime, ...],
    net_returns: dict[str, tuple[float, ...]],
    cost_bps: float = 16.0,
    max_weight: Fraction = Fraction(1, 2),
    min_delta_bps: float = 5.0,
) -> AllocationComparison:
    """Compare a risk-weighted tilt with equal weight on the same dated sessions, net of costs."""
    names = sorted(net_returns)
    length = len(sessions)
    reasons: list[str] = []
    if length < MIN_SESSIONS:
        reasons.append("INSUFFICIENT_SESSIONS")
    if any(len(stream) != length for stream in net_returns.values()):
        reasons.append("MISALIGNED_RETURN_CALENDAR")
    if reasons:
        raise ValueError(",".join(reasons))

    half = length // 2
    fit = {name: net_returns[name][:half] for name in names}
    scored = {name: net_returns[name][half:] for name in names}

    vols: dict[str, float] = {}
    for name in names:
        series = fit[name]
        mean = sum(series) / len(series)
        var = sum((value - mean) ** 2 for value in series) / max(1, len(series) - 1)
        vols[name] = max(math.sqrt(var), 1e-9)
    weights, cash = _exact_weights({name: 1.0 / vols[name] for name in names}, max_weight)
    assert sum(weights.values()) + cash == 1, "weights and cash must conserve the budget exactly"

    cost = cost_bps / 10_000.0
    equal = [sum(scored[name][i] for name in names) / len(names) for i in range(len(scored[names[0]]))]
    tilted = [
        sum(float(weights[name]) * scored[name][i] for name in names) for i in range(len(scored[names[0]]))
    ]
    baseline_net_bps = (sum(equal) / len(equal) - cost) * 10_000.0
    invested = float(sum(weights.values()))
    tilted_net_bps = (sum(tilted) / len(tilted) - cost * invested) * 10_000.0
    delta_bps = tilted_net_bps - baseline_net_bps

    if delta_bps <= min_delta_bps:
        reasons.append("TILT_DOES_NOT_CLEAR_THRESHOLD")
    return AllocationComparison(
        baseline_net_bps=round(baseline_net_bps, 4),
        tilted_net_bps=round(tilted_net_bps, 4),
        delta_bps=round(delta_bps, 4),
        fit_sessions=half,
        scored_sessions=length - half,
        weights=weights,
        cash=cash,
        adopt=not reasons,
        reasons=tuple(reasons),
    )
