"""Multi-period candidate comparisons must account for shared portfolio risk."""

from dataclasses import replace
from math import fsum, sqrt

import pytest

from gym.domain.portfolio.multiperiod_challenger import evaluate_multiperiod_challenger


def evaluate(**overrides):
    inputs = {
        "current_weights": (0.2, 0.2), "forecast_returns": (0.12, 0.12),
        "forecast_decay_per_step": (1.0, 1.0), "covariance_diag": (0.1, 0.1),
        "linear_cost_bps": (0.0, 0.0), "impact_coeffs": (0.0, 0.0),
        "nav_quote": 10_000.0, "volume_quote": (100_000.0, 100_000.0),
        "horizon": 1, "max_step_turnover": 1.0,
    }
    return evaluate_multiperiod_challenger(**(inputs | overrides))


def test_positive_correlation_changes_selected_trajectory():
    sigma = sqrt(0.1)
    diagonal = evaluate()
    coupled = evaluate(covariance_root=((sigma, sigma),))
    assert diagonal.selected_candidate == "FORECAST_GLIDE"
    assert coupled.selected_candidate == "HOLD_CURRENT"
    assert coupled.first_step_weights == (0.2, 0.2)
    assert coupled.steps[0].variance_penalty == pytest.approx(0.016)
    assert dict(coupled.candidate_utilities)["FORECAST_GLIDE"] == pytest.approx(0.02)
    assert coupled.risk_model == "FULL_COVARIANCE_ROOT"
    assert not coupled.optimality_certified and not coupled.funded_authority


def test_negative_correlation_recognizes_offsetting_exposure():
    sigma = sqrt(0.1)
    result = evaluate(covariance_root=((sigma, -sigma),))
    assert result.selected_candidate == "FORECAST_GLIDE"
    assert result.first_step_weights == pytest.approx((0.5, 0.5))
    assert result.steps[0].variance_penalty == pytest.approx(0.0)
    assert result.total_utility == pytest.approx(0.12)


def test_diagonal_root_matches_legacy_comparison():
    sigma = sqrt(0.1)
    controls = {"horizon": 4, "linear_cost_bps": (15.0, 25.0),
                "impact_coeffs": (0.2, 0.4), "forecast_decay_per_step": (0.8, 0.6)}
    legacy = evaluate(**controls)
    explicit = evaluate(**controls, covariance_root=((sigma, 0.0), (0.0, sigma)))
    assert legacy.risk_model == "DIAGONAL_COVARIANCE"
    assert explicit.selected_candidate == legacy.selected_candidate
    assert explicit.first_step_weights == legacy.first_step_weights
    assert dict(explicit.candidate_utilities) == pytest.approx(dict(legacy.candidate_utilities))
    assert explicit.total_utility == pytest.approx(legacy.total_utility)
    for first, second in zip(explicit.steps, legacy.steps, strict=True):
        assert first.weights == second.weights
        assert first.variance_penalty == pytest.approx(second.variance_penalty)
        assert first.transaction_cost == second.transaction_cost


@pytest.mark.parametrize("root", [(), ((0.1,),), ((0.1, 0.2, 0.3),), ((float("nan"), 0.1),),
                                  ((float("inf"), 0.1),), ((True, 0.1),), ((0.1, 0.1),)])
def test_invalid_or_inconsistent_roots_are_rejected(root):
    with pytest.raises(ValueError, match="covariance root"):
        evaluate(covariance_root=root)


def test_zero_diagonal_cannot_hide_small_nonzero_root_exposure():
    with pytest.raises(ValueError, match="covariance root"):
        evaluate(covariance_diag=(0.0, 0.1), covariance_root=((1e-12, sqrt(0.1)),))


def test_rectangular_root_is_scored_against_independent_quadratic_oracle():
    root = ((0.1, 0.2), (-0.3, 0.1), (0.05, 0.15))
    matrix = tuple(tuple(fsum(row[i] * row[j] for row in root) for j in range(2)) for i in range(2))
    result = evaluate(covariance_diag=(matrix[0][0], matrix[1][1]), covariance_root=root,
                      gamma_var=1.7, horizon=5, max_step_turnover=0.15,
                      forecast_decay_per_step=(0.9, 0.8), linear_cost_bps=(20.0, 40.0),
                      impact_coeffs=(0.01, 0.03))
    previous = (0.2, 0.2)
    for step in result.steps:
        weights = step.weights
        expected_risk = 1.7 * fsum(weights[i] * matrix[i][j] * weights[j]
                                   for i in range(2) for j in range(2))
        assert step.variance_penalty == pytest.approx(expected_risk)
        assert step.net_utility == pytest.approx(step.expected_return - expected_risk - step.transaction_cost)
        assert fsum(abs(a - b) for a, b in zip(previous, weights, strict=True)) <= 0.15 + 1e-12
        assert all(w >= 0 for w in weights) and fsum(weights) <= 1 + 1e-12
        previous = weights
    assert result.total_utility == pytest.approx(fsum(step.net_utility for step in result.steps))


def test_legacy_default_remains_a_noncertified_research_comparison():
    result = evaluate()
    assert result.selected_candidate == "FORECAST_GLIDE"
    assert result.method == "BOUNDED_HEURISTIC_COMPARISON"
    with pytest.raises(ValueError, match="cannot certify"):
        replace(result, optimality_certified=True)
