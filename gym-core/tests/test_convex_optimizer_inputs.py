"""Invalid forecasts and constraints cannot enter the PAPER allocation solver."""

from dataclasses import replace
from math import inf, nan

import pytest

from gym.domain.convex_optimizer import (
    OptimizationProblem,
    forecast_to_expected_return_bps,
    portfolio_utility,
    solve_convex_portfolio,
)


def problem():
    return OptimizationProblem(
        ("BTC", "ETH"), (0.02, 0.015), (0.2, 0.1),
        ((0.04, 0.01), (0.01, 0.03)), (0.001, 0.001), (0.002, 0.002),
    )


@pytest.mark.parametrize("forecast, ic, vol", [
    (nan, 0.1, 200), (inf, 0.1, 200), (-inf, 0.1, 200),
    (10, nan, 200), (10, 0.1, inf), (10, 0.1, -200), (20, 1e308, 1e308),
])
def test_invalid_forecast_inputs_never_produce_a_target_return(forecast, ic, vol):
    with pytest.raises(ValueError):
        forecast_to_expected_return_bps(forecast, ic, vol)


def test_finite_forecast_clamping_and_signed_ic_are_unchanged():
    assert forecast_to_expected_return_bps(30, 0.1, 200) == 40
    assert forecast_to_expected_return_bps(-30, 0.1, 200) == -40
    assert forecast_to_expected_return_bps(10, -0.1, 200) == -20
    assert forecast_to_expected_return_bps(10, 0.1, 0) == 0


@pytest.mark.parametrize("change", [
    {"symbols": ("BTC", "BTC")},
    {"expected_returns": (0.02,)},
    {"expected_returns": (0.02, 0.015, 0.01)},
    {"expected_returns": (nan, 0.015)},
    {"current_weights": (-0.2, 0.1)},
    {"covariance": ((0.04, 0.01),)},
    {"covariance": ((0.04, nan), (nan, 0.03))},
    {"covariance": ((0.04, 0.02), (0.01, 0.03))},
    {"covariance": ((0.01, 0.02), (0.02, 0.01))},
    {"covariance": ((-0.01, 0), (0, 0.03))},
    {"l1_fee_costs": (-0.001, 0.001)},
    {"l2_impact_costs": (0.002, -0.001)},
    {"risk_aversion": -1},
    {"max_weight": nan},
    {"cash_buffer": -0.1},
    {"reserved_open_weight": -0.1},
    {"underlying_groups": {"crypto": (0, 0)}},
    {"issuer_groups": {"issuer": (-1,)}},
    {"issuer_groups": {"issuer": (2,)}},
    {"issuer_groups": {"issuer": (True,)}},
    {"max_issuer_weight": -0.1},
    {"trade_weight_limits": (True, 0.2)},
])
def test_invalid_problem_is_rejected_before_projection(change):
    with pytest.raises(ValueError):
        solve_convex_portfolio(replace(problem(), **change), max_iter=8)


@pytest.mark.parametrize("kwargs", [{"tol": nan}, {"tol": 0}, {"max_iter": -1}, {"max_iter": True}])
def test_invalid_convergence_controls_are_rejected(kwargs):
    with pytest.raises(ValueError):
        solve_convex_portfolio(problem(), **kwargs)


def test_zero_risk_and_empty_universe_remain_valid():
    empty = OptimizationProblem((), (), (), (), (), ())
    assert solve_convex_portfolio(empty).converged
    p = replace(problem(), covariance=((0, 0), (0, 0)), l1_fee_costs=(0, 0), l2_impact_costs=(0, 0),
                max_weight=0.5, cash_buffer=0.2)
    result = solve_convex_portfolio(p)
    assert result.converged
    assert result.weights == pytest.approx((0.5, 0.3), abs=1e-5)


@pytest.mark.parametrize("covariance", [((0.01, -0.01), (-0.01, 0.01)),
                                        ((0.01, 0.01), (0.01, 0.01)),
                                        ((0.04, 0.010000000000000002), (0.01, 0.03))])
def test_rank_deficient_and_nearly_symmetric_covariances_remain_usable(covariance):
    p = replace(problem(), covariance=covariance, underlying_groups={"crypto": (0, 1)},
                max_underlying_weight=0.5, issuer_groups={"issuer": (0,)}, max_issuer_weight=0.3)
    result = solve_convex_portfolio(p)
    assert result.converged
    assert all(0 <= weight <= p.max_weight + 1e-9 for weight in result.weights)
    assert result.weights[0] <= 0.3 + 1e-9 and sum(result.weights) <= 0.5 + 1e-9
    assert portfolio_utility(result.weights, p) >= portfolio_utility(p.current_weights, p) - 1e-8


def test_zero_iteration_budget_returns_an_explicitly_unconverged_candidate():
    assert not solve_convex_portfolio(problem(), max_iter=0).converged


def test_finite_coefficients_that_overflow_solver_arithmetic_are_rejected():
    p = replace(problem(), covariance=((1e308, 0), (0, 1e308)))
    with pytest.raises(ValueError):
        solve_convex_portfolio(p, max_iter=8)
