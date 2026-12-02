"""Deferred Multi-Period Portfolio Lookahead Challenger (Cvxportfolio Pattern, v5.1 §12.3)."""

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
) -> MultiPeriodTrajectoryResult:
    """Solve a smooth multi-period trajectory over horizon H planning forecast decay and future lock costs."""
    if horizon < 1 or nav_quote <= 0:
        raise ValueError("positive horizon and NAV required")
    n = len(current_weights)
    w_traj = [list(current_weights) for _ in range(horizon)]
    steps: list[MultiPeriodStep] = []
    # Coordinate-ascent gradual glide toward decaying long-only simplex targets
    for h in range(horizon):
        prev = current_weights if h == 0 else tuple(w_traj[h - 1])
        cur_mu = [forecast_returns[i] * (forecast_decay_per_step[i] ** h) for i in range(n)]
        raw_tgt = [max(0.0, cur_mu[i] / max(1e-8, 2.0 * gamma_var * covariance_diag[i])) for i in range(n)]
        s = sum(raw_tgt)
        if s > 1.0:
            raw_tgt = [x / s for x in raw_tgt]
        # Glide smoothly across remaining horizon steps (H - h) respecting turnover cap
        rem_h = max(1, horizon - h)
        step_w = []
        tcost = 0.0
        for i in range(n):
            delta = (raw_tgt[i] - prev[i]) / rem_h
            delta = max(-max_step_turnover, min(max_step_turnover, delta))
            w_i = max(0.0, prev[i] + delta)
            step_w.append(w_i)
            lin = (linear_cost_bps[i] / 10_000.0) * abs(delta)
            imp = impact_coeffs[i] * (abs(delta) ** 1.5) * math.sqrt(nav_quote / max(1.0, volume_quote[i]))
            tcost += lin + imp
        tot_w = sum(step_w)
        if tot_w > 1.0:
            step_w = [x / tot_w for x in step_w]
        w_traj[h] = step_w
        er = sum(cur_mu[i] * step_w[i] for i in range(n))
        vp = gamma_var * sum(covariance_diag[i] * (step_w[i] ** 2) for i in range(n))
        u = er - vp - tcost
        steps.append(MultiPeriodStep(h, tuple(step_w), er, vp, tcost, u))
    return MultiPeriodTrajectoryResult(
        horizon=horizon,
        steps=tuple(steps),
        total_utility=sum(s.net_utility for s in steps),
        first_step_weights=steps[0].weights,
    )
