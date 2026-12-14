"""Convex single-period trade optimizer with exact ADMM + Dykstra projection (spec §4.3 & v2 §1)."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from math import fsum, isfinite, sqrt
from numbers import Real

from .execution.feasibility import estimate_quote_limited_lots
from .instruments.lot_math import quote_spend_multiplier
from .venue_contracts import InstrumentMaster


def forecast_to_expected_return_bps(
    forecast: float,
    ic_prior: float,
    horizon_vol_bps: float,
) -> float:
    """Map continuous forecast in [-20, +20] to expected horizon gross return in bps."""
    forecast, ic_prior, horizon_vol_bps = map(float, (forecast, ic_prior, horizon_vol_bps))
    if not all(map(isfinite, (forecast, ic_prior, horizon_vol_bps))) or horizon_vol_bps < 0:
        raise ValueError("forecast inputs must be finite with nonnegative horizon volatility")
    clamped = max(-20.0, min(20.0, forecast))
    expected = (clamped / 10.0) * ic_prior * horizon_vol_bps
    if not isfinite(expected):
        raise ValueError("expected return exceeds the finite numerical contract")
    return expected


@dataclass(frozen=True)
class OptimizationProblem:
    symbols: tuple[str, ...]
    expected_returns: tuple[float, ...]     # decimal gross horizon returns (e.g. 0.0020 = +20 bps)
    current_weights: tuple[float, ...]
    covariance: tuple[tuple[float, ...], ...]
    l1_fee_costs: tuple[float, ...]         # tau_i per unit |w_i - w_i^0|
    l2_impact_costs: tuple[float, ...]      # kappa_i per unit 0.5*(w_i - w_i^0)^2
    risk_aversion: float = 2.0
    max_weight: float = 0.35
    cash_buffer: float = 0.05
    reserved_open_weight: float = 0.0
    underlying_groups: dict[str, tuple[int, ...]] | None = None
    max_underlying_weight: float = 0.40
    issuer_groups: dict[str, tuple[int, ...]] | None = None
    max_issuer_weight: float = 0.30
    trade_weight_limits: tuple[float, ...] | None = None


@dataclass(frozen=True)
class OptimizationResult:
    weights: tuple[float, ...]
    iterations: int
    admm_splitting_residual: float
    converged: bool


def portfolio_utility(weights: tuple[float, ...] | list[float], problem: OptimizationProblem) -> float:
    """Exact net utility maximized by the solver: mu^T w - 0.5*lambda*w^T Sigma w - L1 - L2."""
    n = len(weights)
    ret_term = sum(problem.expected_returns[i] * weights[i] for i in range(n))
    risk_term = 0.5 * problem.risk_aversion * sum(
        weights[i] * problem.covariance[i][j] * weights[j]
        for i in range(n)
        for j in range(n)
    )
    l1_term = sum(problem.l1_fee_costs[i] * abs(weights[i] - problem.current_weights[i]) for i in range(n))
    l2_term = 0.5 * sum(problem.l2_impact_costs[i] * (weights[i] - problem.current_weights[i]) ** 2 for i in range(n))
    return ret_term - risk_term - l1_term - l2_term


def _soft_threshold(value: float, threshold: float) -> float:
    if value > threshold:
        return value - threshold
    if value < -threshold:
        return value + threshold
    return 0.0


def _project_box_and_sum_le(vec: list[float], upper: float, max_sum: float) -> list[float]:
    """Exact Euclidean projection onto {0 <= z_i <= upper, sum(z) <= max_sum}."""
    clipped = [max(0.0, min(upper, v)) for v in vec]
    if sum(clipped) <= max_sum + 1e-15:
        return clipped
    if max_sum <= 0.0:
        return [0.0] * len(vec)
    # Find shift nu >= 0 such that sum(clip(v_i - nu, 0, upper)) == max_sum via bisection
    lo = 0.0
    hi = max(vec) if vec else 0.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        s = sum(max(0.0, min(upper, v - mid)) for v in vec)
        if s > max_sum:
            lo = mid
        else:
            hi = mid
    return [max(0.0, min(upper, v - hi)) for v in vec]


def _project_group_cap(vec: list[float], indices: tuple[int, ...], cap: float) -> list[float]:
    """Exact Euclidean projection onto halfspace sum_{i in indices} z_i <= cap."""
    s = sum(vec[i] for i in indices)
    if s <= cap + 1e-15 or not indices:
        return vec
    out = vec[:]
    shift = (s - cap) / len(indices)
    for i in indices:
        out[i] -= shift
    return out


class InfeasibleTradeBounds(ValueError):
    """The existing inventory cannot reach the requested risk caps this slot."""


def _trade_box(problem):
    limits = problem.trade_weight_limits
    if limits is None:
        return None
    if len(limits) != len(problem.symbols) or any(not isfinite(x) or x < 0 for x in limits):
        raise ValueError("trade-weight limits must be finite, nonnegative and aligned")
    lower = [max(0.0, w-limit) for w, limit in zip(problem.current_weights, limits, strict=True)]
    upper = [min(problem.max_weight, w+limit) for w, limit in zip(problem.current_weights, limits, strict=True)]
    if any(lo > hi + 1e-14 for lo, hi in zip(lower, upper, strict=True)):
        raise InfeasibleTradeBounds("trade bounds cannot meet the asset cap")
    return lower, upper


def _project_trade_box(vec, box, max_sum):
    lower, upper = box
    if sum(lower) > max_sum + 1e-14:
        raise InfeasibleTradeBounds("trade bounds cannot meet the gross cap")
    clipped = [min(hi, max(lo, value)) for value, lo, hi in zip(vec, lower, upper, strict=True)]
    if sum(clipped) <= max_sum + 1e-15:
        return clipped
    left, right = 0.0, max(value-lo for value, lo in zip(vec, lower, strict=True))
    for _ in range(60):
        mid = (left + right) / 2
        clipped = [min(hi, max(lo, value-mid)) for value, lo, hi in zip(vec, lower, upper, strict=True)]
        if sum(clipped) > max_sum:
            left = mid
        else:
            right = mid
    return [min(hi, max(lo, value-right)) for value, lo, hi in zip(vec, lower, upper, strict=True)]


def _enforce_group_caps(weights, caps, box):
    floors = box[0] if box is not None else [0.0] * len(weights)
    for indices, cap in caps:
        floor = sum(floors[i] for i in indices)
        if floor > cap + 1e-14:
            raise InfeasibleTradeBounds("trade bounds cannot meet the group cap")
        excess = sum(weights[i] for i in indices) - floor
        if excess > 0 and floor + excess > cap:
            ratio = max(0.0, cap-floor) / excess
            for i in indices:
                weights[i] = floors[i] + (weights[i] - floors[i]) * ratio
    return weights


def _project_disjoint_caps(vec, box, max_sum, caps):
    lower, upper = box
    if any(sum(lower[i] for i in group) > cap + 1e-14 for group, cap in caps):
        raise InfeasibleTradeBounds("trade bounds cannot meet the group cap")

    def shifted(offset):
        values = [v-offset for v in vec]
        result = _project_trade_box(values, box, float("inf"))
        for indices, cap in caps:
            group = ([lower[i] for i in indices], [upper[i] for i in indices])
            projected = _project_trade_box([values[i] for i in indices], group, cap)
            for i, weight in zip(indices, projected, strict=True):
                result[i] = weight
        return result

    initial = shifted(0.0)
    if sum(initial) <= max_sum + 1e-15:
        return initial
    if sum(lower) > max_sum + 1e-14:
        raise InfeasibleTradeBounds("trade bounds cannot meet the gross cap")
    lo, hi = 0.0, max(value-floor for value, floor in zip(vec, lower, strict=True))
    for _ in range(60):
        mid = (lo + hi) / 2
        if sum(shifted(mid)) > max_sum:
            lo = mid
        else:
            hi = mid
    return shifted(hi)


def _correction_stable(before, after):
    return all(abs(a-b) < 1e-11 for p, q in zip(before, after, strict=True)
               for a, b in zip(p, q, strict=True))


def _project_feasible(vec: list[float], problem: OptimizationProblem) -> list[float]:
    """Dykstra's alternating projection onto box + total budget + underlying/issuer group caps."""
    max_sum = max(0.0, 1.0 - problem.cash_buffer - problem.reserved_open_weight)
    caps: list[tuple[tuple[int, ...], float]] = []
    if problem.underlying_groups:
        for grp in problem.underlying_groups.values():
            if grp:
                caps.append((grp, problem.max_underlying_weight))
    if problem.issuer_groups:
        for grp in problem.issuer_groups.values():
            if grp:
                caps.append((grp, problem.max_issuer_weight))
    box = _trade_box(problem)

    def project_box(values):
        if box is not None:
            return _project_trade_box(values, box, max_sum)
        return _project_box_and_sum_le(values, problem.max_weight, max_sum)

    if not caps:
        return project_box(vec)
    indices = [i for group, _ in caps for i in group]
    if box is not None and len(indices) == len(set(indices)):
        return _project_disjoint_caps(vec, box, max_sum, caps)

    n = len(vec)
    x = vec[:]
    n_sets = 1 + len(caps)
    increments = [[0.0] * n for _ in range(n_sets)]
    for _ in range(40 if box is None else 160):
        prev = x[:]
        prev_increments = increments[:]
        # Set 0: box + total sum
        y0 = [x[i] + increments[0][i] for i in range(n)]
        x = project_box(y0)
        increments[0] = [y0[i] - x[i] for i in range(n)]
        # Group cap halfspaces
        for idx_c, (grp, cap) in enumerate(caps, start=1):
            yc = [x[i] + increments[idx_c][i] for i in range(n)]
            x = _project_group_cap(yc, grp, cap)
            increments[idx_c] = [yc[i] - x[i] for i in range(n)]
        if max(abs(x[i] - prev[i]) for i in range(n)) < 1e-11 and (
            box is None or _correction_stable(prev_increments, increments)
        ):
            break
    return _enforce_group_caps(project_box(x), caps, box)


def _finite_real(value):
    try:
        return isinstance(value, Real) and not isinstance(value, bool) and isfinite(value)
    except OverflowError:
        return False


def _validate_covariance(matrix, size):
    if (len(matrix) != size or any(len(row) != size for row in matrix)
            or any(not _finite_real(value) for row in matrix for value in row)):
        raise ValueError("covariance must be finite and aligned with the asset universe")
    if any(matrix[i][i] < 0 for i in range(size)):
        raise ValueError("covariance variances must be nonnegative")
    scale = max((abs(value) for row in matrix for value in row), default=0.0)
    if not scale:
        return
    # Scale before checking symmetry and testing a Cholesky factorization of
    # the tolerance-shifted covariance. The shift is a numerical validation
    # tolerance only; it is not applied to the optimization objective.
    tolerance = 1e-12
    normalized = [[value / scale for value in row] for row in matrix]
    if any(abs(normalized[i][j] - normalized[j][i]) > tolerance
           for i in range(size) for j in range(i)):
        raise ValueError("covariance must be symmetric")
    factor = [[0.0] * size for _ in range(size)]
    for i in range(size):
        for j in range(i + 1):
            value = (normalized[i][j] + normalized[j][i]) / 2 - fsum(
                factor[i][k] * factor[j][k] for k in range(j))
            if i == j:
                pivot = value + tolerance
                if not isfinite(pivot) or pivot <= 0:
                    raise ValueError("covariance must be positive semidefinite within numerical tolerance")
                factor[i][j] = sqrt(pivot)
            else:
                factor[i][j] = value / factor[j][j]


def _validate_problem(problem, max_iter, tol):
    size = len(problem.symbols)
    if (any(type(symbol) is not str or not symbol for symbol in problem.symbols)
            or len(set(problem.symbols)) != size):
        raise ValueError("optimizer symbols must be unique nonempty identifiers")
    if type(max_iter) is not int or max_iter < 0 or not _finite_real(tol) or tol <= 0:
        raise ValueError("invalid optimizer iteration budget or tolerance")
    vectors = (problem.expected_returns, problem.current_weights, problem.l1_fee_costs, problem.l2_impact_costs)
    if problem.trade_weight_limits is not None:
        vectors += (problem.trade_weight_limits,)
    if any(len(vector) != size or any(not _finite_real(value) for value in vector) for vector in vectors):
        raise ValueError("optimizer vectors must be finite and aligned with the asset universe")
    bounds = (problem.risk_aversion, problem.max_weight, problem.cash_buffer, problem.reserved_open_weight,
              problem.max_underlying_weight, problem.max_issuer_weight)
    if (any(not _finite_real(value) or value < 0 for value in bounds)
            or any(value < 0 for vector in vectors[1:] for value in vector)):
        raise ValueError("spot weights, costs, risk aversion and bounds must be nonnegative")
    for groups in (problem.underlying_groups, problem.issuer_groups):
        if groups is None:
            continue
        if not isinstance(groups, Mapping) or any(
            not isinstance(indices, Sequence)
            or any(type(i) is not int or not 0 <= i < size for i in indices)
            or len(set(indices)) != len(indices) for indices in groups.values()
        ):
            raise ValueError("concentration groups require distinct in-range asset indices")
    _validate_covariance(problem.covariance, size)


def solve_convex_portfolio(
    problem: OptimizationProblem,
    *,
    max_iter: int = 400,
    tol: float = 1e-7,
) -> OptimizationResult:
    """Solve convex L1/L2 trade optimization via ADMM splitting L1/quadratic from feasibility projection."""
    _validate_problem(problem, max_iter, tol)
    n = len(problem.symbols)
    if n == 0:
        return OptimizationResult((), 0, 0.0, True)

    diag_scale = sum(problem.risk_aversion * problem.covariance[i][i] + problem.l2_impact_costs[i] for i in range(n)) / n
    if not isfinite(diag_scale):
        raise ValueError("optimizer curvature exceeds the finite numerical contract")
    rho = max(0.05, diag_scale)

    z = _project_feasible(list(problem.current_weights), problem)
    w = z[:]
    u = [0.0] * n  # scaled dual variable

    residual = float("inf")
    iters = 0
    for iters in range(1, max_iter + 1):
        # Unconstrained L1 coordinate descent avoids binding-simplex stalls.
        for _ in range(6):
            for i in range(n):
                denom = problem.risk_aversion * problem.covariance[i][i] + problem.l2_impact_costs[i] + rho
                cross = sum(problem.covariance[i][j] * w[j] for j in range(n) if j != i)
                w0 = problem.current_weights[i]
                g0 = (
                    problem.risk_aversion * (cross + problem.covariance[i][i] * w0)
                    - problem.expected_returns[i]
                    + rho * (w0 - z[i] + u[i])
                )
                if not isfinite(denom) or not isfinite(g0):
                    raise ValueError("optimizer arithmetic exceeds the finite numerical contract")
                step = _soft_threshold(-g0, problem.l1_fee_costs[i]) / denom
                w[i] = w0 + step
                if not isfinite(w[i]):
                    raise ValueError("optimizer weight exceeds the finite numerical contract")

        z_prev = z
        candidate = [w[i] + u[i] for i in range(n)]
        if not all(map(isfinite, candidate)):
            raise ValueError("optimizer projection input exceeds the finite numerical contract")
        z = _project_feasible(candidate, problem)

        for i in range(n):
            u[i] += w[i] - z[i]
        r_primal = max(abs(w[i] - z[i]) for i in range(n))
        r_dual = rho * max(abs(z[i] - z_prev[i]) for i in range(n))
        residual = max(r_primal, r_dual)
        if not all(map(isfinite, (*z, *u, r_primal, r_dual))):
            raise ValueError("optimizer residual exceeds the finite numerical contract")
        if residual < tol:
            return OptimizationResult(tuple(z), iters, residual, True)

    return OptimizationResult(tuple(z), iters, residual, residual < tol)


@dataclass(frozen=True)
class VerifiedOrderPlan:
    symbol: str
    side: str                       # "BUY" | "SELL" | "HOLD"
    delta_qty: Decimal
    estimated_notional: Decimal
    skipped_reason: str | None = None


def verify_post_solve_orders(
    symbols: tuple[str, ...],
    target_weights: tuple[float, ...],
    current_weights: tuple[float, ...],
    equity_quote: Decimal,
    free_cash_quote: Decimal,
    prices: dict[str, Decimal],
    displayed_exit_depth_qty: dict[str, Decimal],
    instruments: dict[str, InstrumentMaster],
    taker_fee_rate: Decimal,
) -> list[VerifiedOrderPlan]:
    """Convert weights to floored Decimal lots and enforce native cash, min_notional, and displayed exit depth."""
    plans: list[VerifiedOrderPlan] = []
    remaining_cash = free_cash_quote
    for sym, tw, cw in zip(symbols, target_weights, current_weights, strict=True):
        inst = instruments[sym]
        px = prices.get(sym, Decimal(0))
        if px <= 0:
            plans.append(VerifiedOrderPlan(sym, "HOLD", Decimal(0), Decimal(0), "NO_VALID_PRICE"))
            continue
        delta_w = Decimal(str(round(tw - cw, 8)))
        if delta_w == 0:
            plans.append(VerifiedOrderPlan(sym, "HOLD", Decimal(0), Decimal(0), None))
            continue
        side = "BUY" if delta_w > 0 else "SELL"
        buy = side == "BUY"
        depth = None if buy else displayed_exit_depth_qty.get(sym, Decimal(0))
        if depth is not None and depth <= 0:
            plans.append(VerifiedOrderPlan(sym, "HOLD", Decimal(0), Decimal(0), "INSUFFICIENT_EXIT_DEPTH"))
            continue
        raw_qty, _ = estimate_quote_limited_lots(
            abs(Fraction(delta_w)) * Fraction(equity_quote) / Fraction(px), px, depth,
            inst.qty_decimals, buy=buy, fee_rate=taker_fee_rate, fee_mode="quote",
            cash=remaining_cash if buy else None,
        )
        notional = raw_qty * px
        if not raw_qty or raw_qty < inst.min_qty or notional < inst.min_notional:
            plans.append(VerifiedOrderPlan(sym, "HOLD", Decimal(0), Decimal(0), "BELOW_MIN_LOT_OR_NOTIONAL"))
            continue
        if buy:
            remaining_cash -= notional * quote_spend_multiplier(taker_fee_rate, buy=True, fee_mode="quote")
        plans.append(VerifiedOrderPlan(sym, side, raw_qty, notional, None))
    return plans


def simple_no_trade_band_allocator(
    current_weights: tuple[float, ...],
    desired_weights: tuple[float, ...],
    *,
    band: float = 0.10,
) -> tuple[float, ...]:
    """Simple fixed-band benchmark allocator on identical forecasts."""
    return tuple(
        dw if abs(dw - cw) >= band else cw
        for cw, dw in zip(current_weights, desired_weights, strict=True)
    )
