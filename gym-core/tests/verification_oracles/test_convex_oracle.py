from dataclasses import replace
from random import Random

import pytest

from gym.domain.convex_optimizer import (
    OptimizationProblem,
    portfolio_utility,
    solve_convex_portfolio,
)
from gym.domain.target_portfolio import (
    NormalizedTargetProblem,
    TargetAsset,
    TargetDualWitness,
    conditioned_target_covariance_root,
    floor_covariance_root,
)
from gym.domain.target_portfolio_planner import TargetPortfolioPlanner

cp = pytest.importorskip("cvxpy")
np = pytest.importorskip("numpy")


def test_legacy_admm_objective_matches_cvxpy_on_matched_three_asset_problem():
    problem = OptimizationProblem(
        ("BTC", "ETH", "XAUT"), (0.02, 0.014, 0.008), (0.25, 0.18, 0.16),
        ((0.02, 0.007, 0.0), (0.007, 0.03, 0.001), (0.0, 0.001, 0.009)),
        (0.0008, 0.0008, 0.0010), (0.005, 0.004, 0.004),
        max_weight=0.4, cash_buffer=0.20, reserved_open_weight=0.05,
        underlying_groups={"crypto": (0, 1)}, max_underlying_weight=0.52,
        trade_weight_limits=(0.22, 0.18, 0.14),
    )
    weights = cp.Variable(3)
    trades = weights - np.array(problem.current_weights)
    utility = (
        np.array(problem.expected_returns) @ weights
        - 0.5 * problem.risk_aversion * cp.quad_form(weights, np.array(problem.covariance))
        - np.array(problem.l1_fee_costs) @ cp.abs(trades)
        - 0.5 * np.array(problem.l2_impact_costs) @ cp.square(trades)
    )
    oracle = cp.Problem(cp.Maximize(utility), [
        weights >= 0, weights <= problem.max_weight,
        cp.sum(weights) <= 1 - problem.cash_buffer - problem.reserved_open_weight,
        cp.sum(weights[:2]) <= problem.max_underlying_weight,
        cp.abs(trades) <= np.array(problem.trade_weight_limits),
    ])
    oracle.solve(solver="CLARABEL")
    assert oracle.status == cp.OPTIMAL
    actual = solve_convex_portfolio(problem)
    assert actual.converged
    assert abs(portfolio_utility(actual.weights, problem) - oracle.value) <= 1e-6
    assert min(actual.weights) >= -1e-8 and max(actual.weights) <= 0.4 + 1e-8
    assert sum(actual.weights) <= 0.75 + 1e-8 and sum(actual.weights[:2]) <= 0.52 + 1e-8
    for weight, initial, cap in zip(actual.weights, problem.current_weights, problem.trade_weight_limits, strict=True):
        assert abs(weight - initial) <= cap + 1e-8


def _normalized_problem():
    assets = (
        TargetAsset("venue-a:BTC", "venue-a", "crypto", .25, .055, .39, 1500, .002, .003, .001, .2, .06, 200_000),
        TargetAsset("venue-a:ETH", "venue-a", "crypto", .20, .04, .42, 0, .002, .004, .002, .3, .04, 130_000),
        TargetAsset("venue-b:XAUT", "venue-b", "gold", .08, .022, .26, 500, .004, .007, .004, .2, .03, 57_000, .001),
    )
    scenarios = [(.025, -.012, .008)] * 21 + [(-.08, -.04, -.01), (-.02, -.09, -.004)]
    return NormalizedTargetProblem(
        assets, 10_000, .18, .77, .31, (("venue-a", 450), ("venue-b", 650)),
        (("crypto", .50), ("gold", .24)), (((1, .6, -.4), .40), ((-.4, .3, -.8), .19)),
        ((.13, .022, 0), (0, .12, .01), (0, 0, .06)), ((.008, .004, 0), (0, .006, .004)),
        scenarios, 1.4, .22, .4,
    )


def _oracle_constraints(weights, buy, sell, problem):
    assets = problem.assets
    constraints = [
        weights >= np.array([a.locked_base_value_quote for a in assets]) / problem.nav_quote,
        weights <= np.array([a.max_weight for a in assets]),
        cp.sum(weights) <= 1 - problem.min_cash_weight,
        cp.norm1(weights) <= problem.max_gross_weight,
        cp.sum(buy + sell) <= problem.max_turnover,
    ]
    constraints.extend(cp.abs(np.array(row) @ weights) <= cap for row, cap in problem.factor_limits)
    for venue, cap in problem.venue_cash_quote:
        buy_cost = np.array([1 + a.taker_fee if a.venue == venue else 0 for a in assets])
        constraints.append(buy_cost @ buy <= cap / problem.nav_quote)
    for issuer, cap in problem.issuer_caps:
        indicator = np.array([int(a.issuer == issuer) for a in assets])
        constraints.append(indicator @ weights <= cap)
    return constraints


def _wide_problem(size):
    rng = Random(31)
    assets = tuple(TargetAsset(str(i), str(i % 2), str(i % 3), .42 / size, rng.uniform(.015, .065),
                               .35, 0, .002, .003, .001, .2, .06, 200_000) for i in range(size))
    roots = tuple(tuple(.12 * (i == j) for j in range(size)) for i in range(size))
    scenarios = tuple(tuple(rng.uniform(-.10, .10) for _ in range(size)) for _ in range(64))
    return NormalizedTargetProblem(assets, 10_000, .18, .77, .31, (("0", 3000), ("1", 3000)),
                                   (("0", .5), ("1", .5), ("2", .5)), (), roots, roots, scenarios, 1.4, .11, .073)


@pytest.mark.parametrize("surface", ["base", "cash_and_turnover", "locked", "tail_loss", 12, 20])
def test_normalized_spot_target_value_and_feasible_set_match_independent_oracle(surface):
    problem = _wide_problem(surface) if isinstance(surface, int) else _normalized_problem()
    if surface == "cash_and_turnover":
        problem = replace(problem, max_turnover=.035, venue_cash_quote=(("venue-a", 125), ("venue-b", 160)))
    if surface == "locked":
        locked_asset = replace(problem.assets[0], locked_base_value_quote=2700)
        problem = replace(problem, assets=(locked_asset, *problem.assets[1:]), issuer_caps=(("crypto", .39), ("gold", .24)))
    if surface == "tail_loss":
        problem = replace(problem, scenarios=((-.45, -.40, .004), (-.25, -.30, -.03), (-.10, -.10, 0), *problem.scenarios))
    assets = problem.assets
    weights = cp.Variable(len(assets))
    threshold = cp.Variable()
    excess = cp.Variable(len(problem.scenarios), nonneg=True)
    buy = cp.Variable(len(assets), nonneg=True)
    sell = cp.Variable(len(assets), nonneg=True)
    delta = weights - np.array([a.current_weight for a in assets])
    trade_link = delta == buy - sell
    tail_link = -np.array(problem.scenarios) @ weights - threshold <= excess
    tail = threshold + 20 / len(problem.scenarios) * cp.sum(excess)
    depth = np.array([a.impact_coefficient * a.horizon_volatility / np.sqrt(a.volume_quote) for a in assets])
    score = (
        np.array([a.expected_return - a.holding_cost for a in assets]) @ weights
        - problem.forecast_radius * cp.norm(np.array(problem.forecast_covariance_root) @ weights, 2)
        - problem.variance_aversion * cp.sum_squares(np.array(problem.covariance_root) @ weights)
        - problem.cvar_aversion * tail
        - np.array([a.buy_cost for a in assets]) @ buy
        - np.array([a.sell_cost for a in assets]) @ sell
        - np.sqrt(problem.nav_quote) * depth @ cp.power(cp.abs(delta), 1.5)
    )
    constraints = _oracle_constraints(weights, buy, sell, problem)
    oracle = cp.Problem(cp.Maximize(score), [*constraints, trade_link, tail_link])
    oracle.solve(solver="CLARABEL", tol_gap_abs=1e-9, tol_gap_rel=1e-9, tol_feas=1e-9)
    assert oracle.status == cp.OPTIMAL
    candidate = tuple(map(float, weights.value))
    result = problem.evaluate(candidate)
    assert result.primal_residual <= 1e-8
    assert result.utility == pytest.approx(oracle.value, abs=1e-8)
    native = TargetPortfolioPlanner().plan(problem)
    assert native.status == "CERTIFIED_TARGET", (surface, native.reason, native.iterations)
    assert native.evaluation.utility == pytest.approx(oracle.value, abs=1e-6)
    assert oracle.value <= native.evaluation.utility + native.relaxation_gap + 1e-8
    assert native.certificate.accepted
    assert native.evaluation.primal_residual <= 1e-8
    if isinstance(surface, int):
        return

    offset = 5 + len(problem.factor_limits)
    linear = tuple(value for pair in zip(constraints[0].dual_value, constraints[1].dual_value, strict=True)
                   for value in pair) + (constraints[3].dual_value, constraints[2].dual_value)
    linear += tuple(constraint.dual_value for constraint in constraints[offset + len(problem.venue_cash_quote):])
    for (row, _), factor in zip(problem.factor_limits, constraints[5:offset], strict=True):
        price = factor.dual_value
        linear += (price, 0) if np.array(row) @ candidate >= 0 else (0, price)
    projection = np.array(problem.forecast_covariance_root) @ candidate
    witness = TargetDualWitness(
        tuple(map(float, linear)),
        tuple(float(c.dual_value) for c in constraints[offset:offset + len(problem.venue_cash_quote)]),
        float(constraints[4].dual_value), tuple(map(float, trade_link.dual_value)),
        tuple(map(float, tail_link.dual_value / problem.cvar_aversion)),
        tuple(map(float, problem.forecast_radius * projection / np.linalg.norm(projection))),
    )
    candidate = tuple(a.current_weight if abs(w - a.current_weight) < 1e-8 else w
                      for w, a in zip(candidate, assets, strict=True))
    certificate = problem.certify(candidate, witness)
    assert certificate.accepted, certificate
    assert not problem.certify(candidate, replace(witness, forecast_direction=(0.0, 0.0))).accepted
    assert not problem.certify(candidate, replace(witness, scenario_probabilities=(0.0,) * len(problem.scenarios))).accepted

    for candidate in ((.25, .20, .08), (.21, .22, .13), (.1, .30, .08), (.35, .10, .09), (.30, .30, .24)):
        weights.value = np.array(candidate)
        change = weights.value - np.array([a.current_weight for a in assets])
        buy.value, sell.value = np.maximum(0, change), np.maximum(0, -change)
        violation = max(float(np.max(constraint.violation())) for constraint in constraints)
        assert problem.evaluate(candidate).primal_residual == pytest.approx(violation, abs=1e-12)


def test_target_capital_scaling_and_venue_buy_reservations():
    problem = _normalized_problem()
    weights = (.15, .26, .12)  # A larger sell at venue A cannot fund the simultaneous buy.
    original = problem.evaluate(weights)
    assert dict(original.venue_buy_spend_quote)["venue-a"] == pytest.approx(601.2)
    assert original.primal_residual == pytest.approx(.01512)
    larger = replace(problem, nav_quote=problem.nav_quote * 4,
                     assets=tuple(replace(a, locked_base_value_quote=a.locked_base_value_quote * 4) for a in problem.assets),
                     venue_cash_quote=tuple((venue, cash * 4) for venue, cash in problem.venue_cash_quote))
    assert larger.evaluate(weights).impact_cost == pytest.approx(original.impact_cost * 2)
    assert larger.evaluate(weights).primal_residual == pytest.approx(original.primal_residual)
    equally_deep = replace(larger, assets=tuple(replace(a, volume_quote=a.volume_quote * 4) for a in larger.assets))
    assert equally_deep.evaluate(weights).utility == pytest.approx(original.utility)


def test_covariance_eigenvalue_floor_matches_independent_decomposition():
    rng = np.random.default_rng(108)
    observations = rng.normal(0, .04, (80, 5))
    observations[:, 4] = observations[:, 0] + observations[:, 3]
    sample = np.cov(observations, rowvar=False)
    for covariance in (sample, np.zeros((5, 5)), np.diag([.01, .01, .03, .04, .06])):
        # Match the estimator's symmetric input contract regardless of NumPy's accumulation order.
        covariance = (covariance + covariance.T) / 2
        values, vectors = np.linalg.eigh(covariance)
        expected = (vectors * np.maximum(.25 * np.trace(covariance) / len(vectors), values)) @ vectors.T
        root = np.array(floor_covariance_root(covariance.tolist(), .25))
        assert root.T @ root == pytest.approx(expected, abs=1e-12)
    conditioned = np.array(conditioned_target_covariance_root(observations.tolist(), .25))
    assert np.min(np.linalg.eigvalsh(conditioned.T @ conditioned)) >= .25 * np.trace(sample) / len(sample) - 1e-12
