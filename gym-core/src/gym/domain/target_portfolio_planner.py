"""Deterministic certified optimization of the normalized spot target."""

from dataclasses import dataclass
from math import copysign, fsum, hypot, sqrt

from .target_linear_program import TargetLinearProgramError, TargetRelaxationLP
from .target_portfolio import (
    NormalizedTargetProblem,
    TargetCertificate,
    TargetDualWitness,
    TargetEvaluation,
    _dot,
)


@dataclass(frozen=True, slots=True)
class TargetPlan:
    status: str
    weights: tuple[float, ...]
    evaluation: TargetEvaluation
    certificate: TargetCertificate | None
    dual: TargetDualWitness | None
    iterations: int
    reason: str | None
    relaxation_gap: float | None = None


@dataclass(frozen=True, slots=True)
class _SupportingPlane:
    gradient: tuple[float, ...]
    intercept: float
    probabilities: tuple[tuple[int, float], ...]
    direction: tuple[float, ...]
    anchor_penalty: float


def _tail_support(problem, weights):
    if not problem.cvar_aversion:
        return (), 0.0
    losses = tuple(-_dot(row, weights) for row in problem.scenarios)
    order = sorted(range(len(losses)), key=losses.__getitem__, reverse=True)
    whole, remainder = divmod(len(losses), 20)
    probabilities = [(index, 20 / len(losses)) for index in order[:whole]]
    if remainder:
        probabilities.append((order[whole], remainder / len(losses)))
    return tuple(probabilities), problem.cvar_aversion * fsum(losses[i] * p for i, p in probabilities)


def _support(problem, weights, shift):
    probabilities, tail = _tail_support(problem, weights)
    projected = tuple(_dot(row, weights) for row in problem.forecast_covariance_root)
    length = hypot(*projected)
    direction = tuple(problem.forecast_radius * p / length if length else 0.0 for p in projected)
    tail_slopes = tuple((-problem.cvar_aversion * p, problem.scenarios[i]) for i, p in probabilities)
    projections = tuple(_dot(row, weights) for row in problem.covariance_root)
    variance = problem.variance_aversion * fsum(value ** 2 for value in projections)
    slopes = (*tail_slopes, *zip(direction, problem.forecast_covariance_root, strict=True),
              *zip((2 * problem.variance_aversion * value for value in projections), problem.covariance_root, strict=True))
    gradient = []
    impacts = []
    for i, (w, asset) in enumerate(zip(weights, problem.assets, strict=True)):
        delta = w - asset.current_weight
        impact = asset.impact_coefficient * asset.horizon_volatility * sqrt(problem.nav_quote / asset.volume_quote)
        impacts.append(impact * abs(delta) ** 1.5)
        gradient.append(fsum(price * row[i] for price, row in slopes) + copysign(1.5 * impact * sqrt(abs(delta)), delta))
    penalty = fsum((variance, tail, problem.forecast_radius * length, fsum(impacts), shift))
    return _SupportingPlane(tuple(gradient), penalty - _dot(gradient, weights), probabilities, direction, penalty)


class _Relaxation:
    def __init__(self, problem):
        self.problem = problem
        assets = problem.assets
        self.size = len(assets)
        self.linear = problem.linear_constraints()
        self.cash_count = len(problem.venue_cash_quote)
        # The auxiliary risk penalty must be positive, including when CVaR is a gain.
        largest_gain = max((max(0.0, *row) for row in problem.scenarios), default=0.0)
        self.shift = 1 + problem.cvar_aversion * largest_gain
        self.objective = (*[a.expected_return - a.holding_cost for a in assets],
                          *[-a.buy_cost for a in assets], *[-a.sell_cost for a in assets], -1.0)
        self.rows = self._rows()
        self.cuts = []

    def _rows(self):
        size = self.size
        zeros = (0.0,) * size
        rows = [((*row, *zeros, *zeros, 0.0), cap) for row, cap in self.linear]
        for venue, cash in self.problem.venue_cash_quote:
            fees = (1 + a.taker_fee if a.venue == venue else 0.0 for a in self.problem.assets)
            rows.append(((*zeros, *fees, *zeros, 0.0), cash / self.problem.nav_quote))
        rows.append(((*zeros, *((1.0,) * (2 * size)), 0.0), self.problem.max_turnover))
        for i, a in enumerate(self.problem.assets):
            unit = tuple(float(i == j) for j in range(size))
            opposite = tuple(-x for x in unit)
            rows.extend((((*unit, *opposite, *zeros, 0.0), a.current_weight),
                         ((*opposite, *zeros, *opposite, 0.0), -a.current_weight)))
        return rows

    def add_plane(self, plane):
        self.cuts.append(plane)
        self.rows.append(((*plane.gradient, *((0.0,) * (2 * self.size)), -1.0), -plane.intercept))

    def prune_planes(self, lp):
        cut_start = len(self.rows) - len(self.cuts)
        removed = lp.prune_inactive(range(cut_start, len(self.rows) - 8))
        if removed:
            self.rows = [row for i, row in enumerate(self.rows) if i not in removed]
            self.cuts = [cut for i, cut in enumerate(self.cuts, start=cut_start) if i not in removed]

    def upper_bound(self, prices):
        # A convex combination of supporting planes eliminates the epigraph
        # variable. Positive residuals are bounded by the decision box.
        cut_start = len(self.rows) - len(self.cuts)
        cut_prices = tuple(max(0.0, price) for price in prices[cut_start:])
        total = fsum(cut_prices)
        if total <= 0:
            return float("inf")
        multipliers = (*[max(0.0, price) for price in prices[:cut_start]],
                       *[price / total for price in cut_prices])
        bounds = (*[asset.max_weight for asset in self.problem.assets],
                  *([self.problem.max_turnover] * (2 * self.size)))
        bound = fsum(price * cap for price, (_, cap) in zip(multipliers, self.rows, strict=True))
        correction = fsum(limit * max(0.0, self.objective[i] - fsum(
            price * row[i] for price, (row, _) in zip(multipliers, self.rows, strict=True)
        )) for i, limit in enumerate(bounds))
        return fsum((self.shift, bound, correction))

    def witness(self, weights, prices):
        linear_end = len(self.linear)
        cash_end = linear_end + self.cash_count
        link_start = cash_end + 1
        cut_start = link_start + 2 * self.size
        linear = list(prices[:linear_end])
        gradient = []
        for i, (w, asset) in enumerate(zip(weights, self.problem.assets, strict=True)):
            if w == 0 and asset.locked_base_value_quote == 0:
                # The LP also has an implicit nonnegative variable bound.
                reduced_cost = fsum(price * row[i] for price, (row, _) in zip(prices, self.rows, strict=True)) - self.objective[i]
                linear[2 * i] += max(0.0, reduced_cost)
            gradient.append(prices[link_start + 2 * i] - prices[link_start + 2 * i + 1])
        probabilities, direction = self._blend_support(prices[cut_start:])
        return TargetDualWitness(tuple(linear), tuple(prices[linear_end:cash_end]), prices[cash_end],
                                 tuple(gradient), probabilities, direction)

    def _blend_support(self, cut_prices):
        n = len(self.problem.scenarios) if self.problem.cvar_aversion else 0
        probabilities = [0.0] * n
        for price, cut in zip(cut_prices, self.cuts, strict=True):
            for index, probability in cut.probabilities:
                probabilities[index] += price * probability
        direction = tuple(fsum(price * cut.direction[i] for price, cut in zip(cut_prices, self.cuts, strict=True))
                          for i in range(len(self.problem.forecast_covariance_root)))
        return tuple(probabilities), direction


class TargetPortfolioPlanner:
    """Solve the exact spot model using supporting planes and verify before release."""

    def plan(self, problem: NormalizedTargetProblem, *, max_iterations=96, pivot_limit=4096):
        if any(type(n) is not int or n <= 0 for n in (max_iterations, pivot_limit)):
            raise ValueError("positive integer planner limits are required")
        current = tuple(a.current_weight for a in problem.assets)
        stage = _Relaxation(problem)
        plane = _support(problem, current, stage.shift)
        lp = None
        for iteration in range(1, max_iterations + 1):
            stage.add_plane(plane)
            try:
                if lp is None:
                    lp = TargetRelaxationLP(stage.objective, stage.rows, pivot_limit=pivot_limit)
                else:
                    lp.add_constraint(*stage.rows[-1])
                values, prices = lp.solution()
            except TargetLinearProgramError as error:
                return _hold(problem, current, iteration, str(error))
            weights = tuple(w0 if abs(w - w0) <= 1e-10 else w for w, w0 in zip(values[:stage.size], current, strict=True))
            plane = _support(problem, weights, stage.shift)
            # Canonical buys and sells minimize the nonnegative linear costs.
            # The epigraph difference is a cheap screen before certification.
            if plane.anchor_penalty - values[-1] <= 1e-7:
                evaluation = problem.evaluate(weights)
                gap = stage.upper_bound(prices) - evaluation.utility
                dual = stage.witness(weights, prices)
                certificate = problem.certify(weights, dual)
                if certificate.accepted and -1e-8 <= gap <= 1e-7:
                    return TargetPlan("CERTIFIED_TARGET", weights, evaluation, certificate, dual, iteration, None, max(0.0, gap))
            stage.prune_planes(lp)
        return _hold(problem, current, max_iterations, "TARGET_NOT_CERTIFIED")


def _hold(problem, current, iterations, reason):
    return TargetPlan("HOLD_CURRENT_OR_MONOTONE_REDUCE", current, problem.evaluate(current), None, None, iterations, reason)
