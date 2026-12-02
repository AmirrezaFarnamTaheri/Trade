"""Unit-normalized single-period spot target objective and feasible set."""

from dataclasses import dataclass
from decimal import Decimal
from itertools import starmap
from math import copysign, fsum, hypot, isfinite, prod, sqrt
from operator import mul
from random import Random
from statistics import variance

from .covariance_models import ledoit_wolf_constant_correlation
from .statistical_inference import stationary_block_indices
from .strategy import digest


def _number(value):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError("target inputs must be finite real numbers")
    return value


def _nonnegative(*values):
    if any(_number(value) < 0 for value in values):
        raise ValueError("target bounds and cost coefficients must be nonnegative")


def _vector(values, size):
    vector = tuple(map(_number, values))
    if len(vector) != size:
        raise ValueError("target vector must match the asset universe")
    return vector


def _dot(left, right):
    return fsum(starmap(mul, zip(left, right, strict=True)))


def _limits(entries, required):
    limits = tuple((key, _number(cap)) for key, cap in entries)
    if {key for key, _ in limits} != required or len(limits) != len(required):
        raise ValueError("target limits must cover each scope exactly once")
    _nonnegative(*(cap for _, cap in limits))
    return limits


@dataclass(frozen=True, slots=True)
class TargetAsset:
    instrument_id: str
    venue: str
    issuer: str
    current_weight: float
    expected_return: float
    max_weight: float
    locked_base_value_quote: float
    buy_cost: float
    sell_cost: float
    taker_fee: float
    impact_coefficient: float
    horizon_volatility: float
    volume_quote: float
    holding_cost: float = 0.0

    def __post_init__(self):
        if any(type(key) is not str or not key for key in (self.instrument_id, self.venue, self.issuer)):
            raise ValueError("target assets require instrument, venue and issuer identifiers")
        _number(self.expected_return)
        _nonnegative(self.current_weight, self.max_weight, self.locked_base_value_quote, self.buy_cost,
                     self.sell_cost, self.taker_fee, self.impact_coefficient, self.horizon_volatility, self.holding_cost)
        if _number(self.volume_quote) <= 0 or self.max_weight > 1:
            raise ValueError("spot target requires positive horizon volume and an asset cap at most one")


@dataclass(frozen=True, slots=True)
class TargetEvaluation:
    expected_return: float
    forecast_uncertainty: float
    variance_penalty: float
    cvar_penalty: float
    linear_trade_cost: float
    impact_cost: float
    holding_cost: float
    cash_weight: float
    turnover: float
    venue_buy_spend_quote: tuple[tuple[str, float], ...]
    primal_residual: float

    @property
    def utility(self):
        return fsum((self.expected_return, -self.forecast_uncertainty, -self.variance_penalty,
                     -self.cvar_penalty, -self.linear_trade_cost, -self.impact_cost, -self.holding_cost))


@dataclass(frozen=True, slots=True)
class TargetDualWitness:
    linear: tuple[float, ...]
    venue_cash: tuple[float, ...]
    turnover: float
    trade_gradient: tuple[float, ...]
    scenario_probabilities: tuple[float, ...]
    forecast_direction: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class TargetCertificate:
    primal_residual: float
    dual_residual: float
    stationarity: float
    complementary_slackness: float

    @property
    def accepted(self):
        return (all(map(isfinite, (self.primal_residual, self.dual_residual, self.stationarity,
                                   self.complementary_slackness)))
                and max(self.primal_residual, self.dual_residual) <= 1e-8
                and max(self.stationarity, self.complementary_slackness) <= 1e-6)


@dataclass(frozen=True, slots=True)
class NormalizedTargetProblem:
    """Use reporting quote values for NAV, venue cash, locked inventory and volume.

    Each covariance root is oriented so that its transpose times itself is the
    covariance matrix. Scenarios contain aligned, equal-mass horizon returns.
    """

    assets: tuple[TargetAsset, ...]
    nav_quote: float
    min_cash_weight: float
    max_gross_weight: float
    max_turnover: float
    venue_cash_quote: tuple[tuple[str, float], ...]
    issuer_caps: tuple[tuple[str, float], ...]
    factor_limits: tuple[tuple[tuple[float, ...], float], ...]
    covariance_root: tuple[tuple[float, ...], ...]
    forecast_covariance_root: tuple[tuple[float, ...], ...]
    scenarios: tuple[tuple[float, ...], ...]
    variance_aversion: float
    cvar_aversion: float
    forecast_radius: float

    def __post_init__(self):
        assets = tuple(self.assets)
        if not assets or not all(isinstance(asset, TargetAsset) for asset in assets):
            raise ValueError("target problem requires typed assets")
        if len({asset.instrument_id for asset in assets}) != len(assets):
            raise ValueError("target instruments must be unique")
        _nonnegative(self.min_cash_weight, self.max_gross_weight, self.max_turnover, self.variance_aversion,
                     self.cvar_aversion, self.forecast_radius)
        if _number(self.nav_quote) <= 0 or max(self.min_cash_weight, self.max_gross_weight) > 1:
            raise ValueError("spot target requires positive NAV and cash and gross limits at most one")
        object.__setattr__(self, "assets", assets)
        object.__setattr__(self, "venue_cash_quote", _limits(self.venue_cash_quote, {a.venue for a in assets}))
        object.__setattr__(self, "issuer_caps", _limits(self.issuer_caps, {a.issuer for a in assets}))
        for field in ("scenarios", "covariance_root", "forecast_covariance_root"):
            object.__setattr__(self, field, tuple(_vector(row, len(assets)) for row in getattr(self, field)))
        factors = tuple((_vector(row, len(assets)), _number(cap)) for row, cap in self.factor_limits)
        _nonnegative(*(cap for _, cap in factors))
        object.__setattr__(self, "factor_limits", factors)
        if self.cvar_aversion and not self.scenarios:
            raise ValueError("CVaR penalty requires observed horizon scenarios")
        if (self.variance_aversion and not self.covariance_root
                or self.forecast_radius and not self.forecast_covariance_root):
            raise ValueError("enabled covariance penalties require a supplied root")

    def evaluate(self, asset_weights):
        weights = _vector(asset_weights, len(self.assets))
        deltas = tuple(w - asset.current_weight for w, asset in zip(weights, self.assets, strict=True))
        gross = fsum(abs(w) for w in weights)
        cash = 1 - fsum(weights)
        turnover = fsum(abs(z) for z in deltas)
        spend = self._venue_spend(deltas)
        residual = self._constraint_residual(weights, gross, cash, turnover, spend)
        result = TargetEvaluation(
            fsum(w * a.expected_return for w, a in zip(weights, self.assets, strict=True)),
            self.forecast_radius * hypot(*(_dot(row, weights) for row in self.forecast_covariance_root)),
            self.variance_aversion * fsum(_dot(row, weights) ** 2 for row in self.covariance_root),
            self.cvar_aversion * _cvar95(-_dot(row, weights) for row in self.scenarios),
            fsum(max(z, 0) * a.buy_cost + max(-z, 0) * a.sell_cost
                 for z, a in zip(deltas, self.assets, strict=True)),
            fsum(a.impact_coefficient * a.horizon_volatility * abs(z) ** 1.5 * sqrt(self.nav_quote / a.volume_quote)
                 for z, a in zip(deltas, self.assets, strict=True)),
            fsum(w * a.holding_cost for w, a in zip(weights, self.assets, strict=True)),
            cash, turnover, spend, residual,
        )
        _number(result.utility)
        _number(residual)
        return result

    def _venue_spend(self, deltas):
        by_venue = {venue: [] for venue, _ in self.venue_cash_quote}
        for delta, asset in zip(deltas, self.assets, strict=True):
            by_venue[asset.venue].append(self.nav_quote * max(0, delta) * (1 + asset.taker_fee))
        return tuple((venue, fsum(amounts)) for venue, amounts in by_venue.items())

    def _constraint_residual(self, weights, gross, cash, turnover, spend):
        violations = [0.0, gross - self.max_gross_weight, self.min_cash_weight - cash, turnover - self.max_turnover]
        by_issuer = {issuer: [] for issuer, _ in self.issuer_caps}
        for weight, asset in zip(weights, self.assets, strict=True):
            violations.extend((asset.locked_base_value_quote / self.nav_quote - weight, weight - asset.max_weight))
            by_issuer[asset.issuer].append(weight)
        violations.extend(fsum(by_issuer[issuer]) - cap for issuer, cap in self.issuer_caps)
        violations.extend(abs(_dot(row, weights)) - cap for row, cap in self.factor_limits)
        violations.extend((amount - cap) / self.nav_quote
                          for (_, amount), (_, cap) in zip(spend, self.venue_cash_quote, strict=True))
        return max(violations)

    def linear_constraints(self):
        """Dense rows for a solver and verifier, each using row @ w <= bound.

        Gross uses the sum under the explicit nonnegative inventory bounds.
        """
        size = len(self.assets)
        rows = []
        for i, asset in enumerate(self.assets):
            unit = tuple(float(i == j) for j in range(size))
            rows.extend(((tuple(-n for n in unit), -asset.locked_base_value_quote / self.nav_quote),
                         (unit, asset.max_weight)))
        rows.extend((((1.0,) * size, self.max_gross_weight), ((1.0,) * size, 1 - self.min_cash_weight)))
        rows.extend((tuple(float(a.issuer == issuer) for a in self.assets), cap) for issuer, cap in self.issuer_caps)
        for row, cap in self.factor_limits:
            rows.extend(((row, cap), (tuple(-n for n in row), cap)))
        return tuple(rows)

    def certify(self, asset_weights, dual: TargetDualWitness):
        """Check solver-supplied KKT evidence in reporting-weight units."""
        size = len(self.assets)
        weights = _vector(asset_weights, size)
        measures = self.evaluate(weights)
        rows = self.linear_constraints()
        linear = _vector(dual.linear, len(rows))
        cash = _vector(dual.venue_cash, len(self.venue_cash_quote))
        turnover = _number(dual.turnover)
        gradient = _vector(dual.trade_gradient, size)
        risk = _risk_witness(self, weights, dual)
        trades = self._trade_witness(weights, gradient, cash, turnover)
        dual_residual = max(0.0, -min((*linear, *cash, turnover)), risk[1], trades[1])
        slackness = [abs(price * (_dot(row, weights) - cap)) for price, (row, cap) in zip(linear, rows, strict=True)]
        slackness.extend(abs(price * (amount - cap) / self.nav_quote) for price, (_, amount), (_, cap)
                         in zip(cash, measures.venue_buy_spend_quote, self.venue_cash_quote, strict=True))
        stationarity = max(abs(fsum((*terms, *(price * row[i] for price, (row, _) in zip(linear, rows, strict=True)))))
                           for i, terms in enumerate(zip(risk[0], trades[0], strict=True)))
        return TargetCertificate(measures.primal_residual, dual_residual, stationarity,
                                 max(*slackness, abs(turnover * (measures.turnover - self.max_turnover)), risk[2]))

    def _trade_witness(self, weights, gradient, cash, turnover):
        venue_price = {venue: price for (venue, _), price in zip(self.venue_cash_quote, cash, strict=True)}
        derivatives = []
        residuals = [0.0]
        for w, a, slope in zip(weights, self.assets, gradient, strict=True):
            delta = w - a.current_weight
            sell = -a.sell_cost - turnover
            buy = a.buy_cost + turnover + venue_price[a.venue] * (1 + a.taker_fee)
            lower = buy if delta > 0 else sell
            upper = sell if delta < 0 else buy
            residuals.extend((lower - slope, slope - upper))
            impact = 1.5 * a.impact_coefficient * a.horizon_volatility * sqrt(self.nav_quote / a.volume_quote)
            derivatives.append(slope + impact * (sqrt(delta) if delta >= 0 else -sqrt(-delta)))
        return derivatives, max(residuals)


def _risk_witness(problem, weights, dual):
    scenarios = problem.scenarios if problem.cvar_aversion else ()
    probabilities = _vector(dual.scenario_probabilities, len(scenarios))
    direction = _vector(dual.forecast_direction, len(problem.forecast_covariance_root))
    forecast = tuple(_dot(row, weights) for row in problem.forecast_covariance_root)
    variance = tuple(_dot(row, weights) for row in problem.covariance_root)
    losses = tuple(-_dot(row, weights) for row in scenarios)
    probability_residual = max(0.0, -min(probabilities), max(probabilities) - 20 / len(probabilities),
                               abs(fsum(probabilities) - 1)) if probabilities else 0.0
    residual = max(probability_residual, hypot(*direction) - problem.forecast_radius)
    support = max(abs(problem.forecast_radius * hypot(*forecast) - _dot(direction, forecast)),
                  problem.cvar_aversion * abs(_cvar95(losses) - _dot(probabilities, losses)))
    active_tail = tuple((probability, row) for probability, row in zip(probabilities, scenarios, strict=True) if probability)
    gradient = []
    for i, asset in enumerate(problem.assets):
        gradient.append(fsum((asset.holding_cost - asset.expected_return,
                              2 * problem.variance_aversion * _dot(variance, (row[i] for row in problem.covariance_root)),
                              _dot(direction, (row[i] for row in problem.forecast_covariance_root)),
                              -problem.cvar_aversion * fsum(probability * row[i] for probability, row in active_tail))))
    return gradient, residual, support


def _cvar95(losses):
    ordered = sorted(losses, reverse=True)
    if not ordered:
        return 0.0
    whole, remainder = divmod(len(ordered), 20)
    partial = ordered[whole] * remainder if remainder else 0.0
    return (20 * fsum(ordered[:whole]) + partial) / len(ordered)


@dataclass(frozen=True, slots=True)
class HistoricalTargetReturn:
    period_end_ns: int
    available_ns: int
    returns: tuple[float, ...]

    def __post_init__(self):
        returns = tuple(map(_number, self.returns))
        if not returns or min(returns) < -1:
            raise ValueError("historical spot returns must be nonempty and at least minus one")
        if (type(self.period_end_ns) is not int or type(self.available_ns) is not int
                or not 0 <= self.period_end_ns <= self.available_ns):
            raise ValueError("historical returns cannot become available before period end")
        object.__setattr__(self, "returns", returns)


@dataclass(frozen=True, slots=True)
class TargetScenarioSet:
    decision_ns: int
    source_sha256: str
    period_ns: int
    horizon_periods: int
    mean_block_length: float
    seed: int
    scenarios: tuple[tuple[float, ...], ...]


def bootstrap_target_scenarios(history, decision_ns, *, period_ns, horizon_periods, count, mean_block_length, seed):
    """Resample synchronized joint returns strictly from the known contiguous history."""
    if (any(type(value) is not int or value <= 0 for value in (period_ns, horizon_periods, count))
            or type(decision_ns) is not int or decision_ns < 0 or type(seed) is not int
            or _number(mean_block_length) < 1):
        raise ValueError("invalid target scenario controls")
    rows = sorted((row for row in history if row.available_ns <= decision_ns), key=lambda row: row.period_end_ns)
    if any(a.period_end_ns == b.period_end_ns for a, b in zip(rows, rows[1:])):
        raise ValueError("target history requires one resolved vintage per known period")
    first = 0
    for i, (a, b) in enumerate(zip(rows, rows[1:]), start=1):
        if b.period_end_ns - a.period_end_ns != period_ns:
            first = i
    rows = rows[first:]
    if len(rows) < max(2, horizon_periods):
        raise ValueError("insufficient contiguous target return history")
    size = len(rows[0].returns)
    if any(len(row.returns) != size for row in rows):
        raise ValueError("target history requires one aligned asset universe")
    source = digest([(row.period_end_ns, row.available_ns, row.returns) for row in rows])
    rng = Random(seed)
    scenarios = []
    for _ in range(count):
        path = stationary_block_indices(rng, len(rows), horizon_periods, mean_block_length)
        scenarios.append(tuple(_number(prod(1 + rows[i].returns[j] for i in path) - 1) for j in range(size)))
    return TargetScenarioSet(decision_ns, source, period_ns, horizon_periods, mean_block_length, seed, tuple(scenarios))


def conditioned_target_covariance_root(aligned_returns, eigen_floor_ratio):
    """Apply constant-correlation Ledoit–Wolf shrinkage and floor its eigenvalues."""
    rows = [tuple(Decimal(str(_number(value))) for value in row) for row in aligned_returns]
    if len(rows) < 3 or not rows[0] or any(len(row) != len(rows[0]) for row in rows):
        raise ValueError("covariance requires at least three aligned return observations")
    columns = tuple(zip(*rows, strict=True))
    varying = tuple(i for i, col in enumerate(columns) if min(col) != max(col))
    covariance = [[0.0] * len(columns) for _ in columns]
    if len(varying) == 1:
        i = varying[0]
        covariance[i][i] = float(variance(columns[i]))
    elif varying:
        model = ledoit_wolf_constant_correlation([tuple(row[i] for i in varying) for row in rows])
        for i, values in zip(varying, model["covariance"], strict=True):
            for j, value in zip(varying, values, strict=True):
                covariance[i][j] = float(value)
    return floor_covariance_root(covariance, eigen_floor_ratio)


def floor_covariance_root(covariance, eigen_floor_ratio):
    """Factor a symmetric covariance after clipping eigenvalues at ratio × trace / size."""
    rows = tuple(covariance)
    size = len(rows)
    matrix = tuple(_vector(row, size) for row in rows)
    if not size or not 0 < _number(eigen_floor_ratio) <= 1:
        raise ValueError("a nonempty covariance and a positive floor ratio at most one are required")
    if any(matrix[i][i] < 0 or any(matrix[i][j] != matrix[j][i] for j in range(i)) for i in range(size)):
        raise ValueError("covariance must be symmetric with a nonnegative diagonal")
    scale = max(abs(value) for row in matrix for value in row)
    if scale == 0:
        return matrix
    scaled = [[value / scale for value in row] for row in matrix]
    floor = eigen_floor_ratio * fsum(scaled[i][i] for i in range(size)) / size
    eigenvalues, vectors = _symmetric_eigenvectors(scaled)
    return tuple(tuple(sqrt(max(value, floor)) * sqrt(scale) * coordinate for coordinate in vector)
                 for value, vector in zip(eigenvalues, vectors, strict=True))


def _symmetric_eigenvectors(matrix):
    """Cyclic Jacobi sweeps in a fixed row order on a unit-scaled symmetric matrix."""
    size = len(matrix)
    vectors = [[float(i == j) for j in range(size)] for i in range(size)]
    for _ in range(50):
        changed = False
        for i in range(size):
            for j in range(i + 1, size):
                if abs(matrix[i][j]) > 1e-14:
                    _jacobi_rotate(matrix, vectors, i, j)
                    changed = True
        if not changed:
            return tuple(matrix[i][i] for i in range(size)), vectors
    raise ArithmeticError("covariance eigensolver did not converge")


def _jacobi_rotate(matrix, vectors, i, j):
    cross = matrix[i][j]
    ratio = (matrix[j][j] - matrix[i][i]) / (2 * cross)
    tangent = copysign(1, ratio) / (abs(ratio) + hypot(1, ratio))
    cosine = 1 / hypot(1, tangent)
    sine = tangent * cosine
    matrix[i][i] -= tangent * cross
    matrix[j][j] += tangent * cross
    matrix[i][j] = matrix[j][i] = 0.0
    for k in range(len(matrix)):
        if k not in (i, j):
            left, right = matrix[i][k], matrix[j][k]
            matrix[i][k] = matrix[k][i] = cosine * left - sine * right
            matrix[j][k] = matrix[k][j] = sine * left + cosine * right
        left, right = vectors[i][k], vectors[j][k]
        vectors[i][k] = cosine * left - sine * right
        vectors[j][k] = sine * left + cosine * right
