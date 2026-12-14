"""Deferred, cost-aware comparison of a few portfolio trajectories; not an optimizer."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class MultiPeriodStep:
    step_idx: int
    weights: tuple[float, ...]
    expected_return: float
    variance_penalty: float
    transaction_cost: float
    net_utility: float


@dataclass(frozen=True, slots=True)
class MultiPeriodTrajectoryResult:
    horizon: int
    steps: tuple[MultiPeriodStep, ...]
    total_utility: float
    first_step_weights: tuple[float, ...]
    selected_candidate: str
    candidate_utilities: tuple[tuple[str, float], ...]
    method: str = "BOUNDED_HEURISTIC_COMPARISON"
    optimality_certified: bool = False
    funded_authority: bool = False
    risk_model: str = "DIAGONAL_COVARIANCE"

    def __post_init__(self) -> None:
        if self.optimality_certified is not False or self.funded_authority is not False:
            raise ValueError("deferred trajectory heuristics cannot certify optimality or funded authority")


def _validated_covariance_root(root, diagonal):
    """Use the target planner's R.T @ R convention and one consistent diagonal."""
    if root is None:
        return None
    if not isinstance(root, (tuple, list)) or not root or any(
            not isinstance(row, (tuple, list)) or len(row) != len(diagonal)
            or any(type(value) not in (int, float) or not math.isfinite(value) for value in row)
            for row in root):
        raise ValueError("covariance root requires finite rows matching the asset universe")
    normalized = tuple(tuple(row) for row in root)
    if any(not math.isclose(math.hypot(*column), math.sqrt(variance), rel_tol=1e-10, abs_tol=0.0)
           for column, variance in zip(zip(*normalized, strict=True), diagonal, strict=True)):
        raise ValueError("covariance root does not match the supplied marginal variances")
    return normalized


def _portfolio_variance(weights, diagonal, root):
    if root is None:
        return math.fsum(value * weight ** 2 for value, weight in zip(diagonal, weights, strict=True))
    return math.fsum(math.fsum(value * weight for value, weight in zip(row, weights, strict=True)) ** 2
                     for row in root)


def evaluate_multiperiod_challenger(
    *,
    current_weights: tuple[float, ...],
    forecast_returns: tuple[float, ...],
    forecast_decay_per_step: tuple[float, ...],
    covariance_diag: tuple[float, ...],
    linear_cost_bps: tuple[float, ...],
    impact_coeffs: tuple[float, ...],
    nav_quote: float,
    volume_quote: tuple[float, ...],
    horizon: int = 3,
    gamma_var: float = 1.0,
    max_step_turnover: float = 0.25,
    covariance_root: tuple[tuple[float, ...], ...] | None = None,
) -> MultiPeriodTrajectoryResult:
    """Evaluate glide, cash-glide and hold-current candidates on one net objective.

    The existing forecast/variance glide remains a heuristic. Costs select among
    these explicitly bounded candidates; no global or local optimality is
    claimed. Cash is the residual of the long-only simplex, turnover is the
    aggregate L1 change per step, and there is no invented terminal liquidation.
    An optional covariance root scores all candidates using R.T @ R; the
    forecast glide still uses the marginal variances to generate its target.
    Without a root, the original diagonal risk approximation is preserved.
    """
    if type(horizon) is not int or horizon < 1 or not math.isfinite(nav_quote) or nav_quote <= 0:
        raise ValueError("positive horizon and NAV required")
    n = len(current_weights)
    vectors = (current_weights, forecast_returns, forecast_decay_per_step, covariance_diag,
               linear_cost_bps, impact_coeffs, volume_quote)
    if not n or any(len(values) != n or any(not math.isfinite(v) for v in values) for values in vectors):
        raise ValueError("finite, equally sized nonempty trajectory inputs required")
    if any(w < 0 for w in current_weights) or math.fsum(current_weights) > 1:
        raise ValueError("current weights must lie in the long-only simplex")
    if (any(not 0 <= d <= 1 for d in forecast_decay_per_step)
            or any(v < 0 for v in (*covariance_diag, *linear_cost_bps, *impact_coeffs))
            or any(v <= 0 for v in volume_quote)
            or not math.isfinite(gamma_var) or gamma_var < 0
            or not math.isfinite(max_step_turnover) or not 0 <= max_step_turnover <= 2):
        raise ValueError("invalid decay, risk, cost, volume or turnover assumptions")
    root = _validated_covariance_root(covariance_root, covariance_diag)

    def candidate(kind: str) -> tuple[MultiPeriodStep, ...]:
        prev = current_weights
        steps = []
        for h in range(horizon):
            cur_mu = [forecast_returns[i] * forecast_decay_per_step[i] ** h for i in range(n)]
            if kind == "HOLD_CURRENT":
                target = list(prev)
            elif kind == "CASH_GLIDE":
                target = [0.0] * n
            else:
                target = [max(0.0, cur_mu[i] / max(1e-8, 2 * gamma_var * covariance_diag[i]))
                          for i in range(n)]
                if any(not math.isfinite(w) for w in target):
                    raise ValueError("trajectory target overflowed its finite numerical contract")
                total = math.fsum(target)
                if total > 1:
                    target = [w / total for w in target]
            delta = [(target[i] - prev[i]) / (horizon - h) for i in range(n)]
            turnover = math.fsum(abs(d) for d in delta)
            fraction = min(1.0, max_step_turnover / turnover) if turnover else 1.0
            weights = tuple(max(0.0, prev[i] + fraction * delta[i]) for i in range(n))
            total = math.fsum(weights)
            if total > 1:
                # Only a floating-point boundary correction: both endpoints
                # were feasible, so this convex combination is mathematically feasible.
                weights = tuple(w / total for w in weights)
            actual_delta = [weights[i] - prev[i] for i in range(n)]
            cost = math.fsum(
                linear_cost_bps[i] / 10_000 * abs(actual_delta[i])
                + impact_coeffs[i] * abs(actual_delta[i]) ** 1.5 * math.sqrt(nav_quote / volume_quote[i])
                for i in range(n)
            )
            expected = math.fsum(cur_mu[i] * weights[i] for i in range(n))
            variance = gamma_var * _portfolio_variance(weights, covariance_diag, root)
            utility = expected - variance - cost
            if not all(math.isfinite(v) for v in (cost, expected, variance, utility)):
                raise ValueError("trajectory arithmetic overflowed its finite numerical contract")
            steps.append(MultiPeriodStep(h, weights, expected, variance, cost, utility))
            prev = weights
        return tuple(steps)

    candidates = {name: candidate(name) for name in ("HOLD_CURRENT", "CASH_GLIDE", "FORECAST_GLIDE")}
    utilities = {name: math.fsum(s.net_utility for s in steps) for name, steps in candidates.items()}
    if any(not math.isfinite(value) for value in utilities.values()):
        raise ValueError("trajectory utility overflowed its finite numerical contract")
    selected = max(utilities, key=utilities.__getitem__)  # Ties retain HOLD_CURRENT first.
    steps = candidates[selected]
    return MultiPeriodTrajectoryResult(
        horizon=horizon,
        steps=steps,
        total_utility=utilities[selected],
        first_step_weights=steps[0].weights,
        selected_candidate=selected,
        candidate_utilities=tuple(utilities.items()),
        risk_model="FULL_COVARIANCE_ROOT" if root is not None else "DIAGONAL_COVARIANCE",
    )
