"""Independent failure fixtures for the prior audit's false qualification cases."""

import math
from dataclasses import replace

import pytest

from gym.domain.performance import deflated_sharpe
from gym.domain.quant_v3_gates import compute_deflated_sharpe_ratio
from gym.domain.signal_gatekeeper import simulate_joint_gate_power
from gym.services.governance.qualification import (
    compute_ex_ante_power,
    evaluate_strategy_qualification,
)
from tests.test_qualification_gates import _evidence


@pytest.mark.parametrize("field", ["dsr_probability", "placebo_p_value", "queue_uncertainty_ci_low_bps",
                                   "target_per_period_sharpe", "min_power", "min_economic_edge_bps"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite_qualification_statistics_are_refused(field, value):
    result = evaluate_strategy_qualification(replace(_evidence(), **{field: value}))
    assert result["verdict"] == "NOT_ESTABLISHED"
    assert result["diagnostic_status"] == "INVALID_EVIDENCE"
    assert result["failures"] and not result["funded_authority"]


def test_common_clock_and_every_cost_and_benchmark_series_are_required():
    ev = _evidence()
    malformed = [
        replace(ev, common_timestamps=()),
        replace(ev, common_timestamps=tuple(reversed(ev.common_timestamps))),
        replace(ev, common_timestamps=(ev.common_timestamps[0],) * len(ev.common_timestamps)),
        replace(ev, net_returns_by_cost_bps={**ev.net_returns_by_cost_bps, 16: ()}),
        replace(ev, net_returns_by_cost_bps={40: ev.net_returns_by_cost_bps[40]}),
        replace(ev, benchmark_returns={key: (0.0,) for key in ev.benchmark_returns}),
        replace(ev, abstention_count=101),
        replace(ev, min_power=0),
        replace(ev, dsr_probability=1.1),
        replace(ev, custodian_signature_verified="true"),
        replace(ev, missing_data_policy_sha256="not-a-digest"),
    ]
    for candidate in malformed:
        result = evaluate_strategy_qualification(candidate)
        assert result["verdict"] == "NOT_ESTABLISHED" and result["failures"]


def test_benchmark_domination_cannot_be_hidden_by_positive_absolute_returns():
    ev = _evidence()
    result = evaluate_strategy_qualification(replace(
        ev, benchmark_returns={key: tuple(value + 0.01 for value in ev.net_returns_by_cost_bps[40])
                               for key in ev.benchmark_returns},
    ))
    assert result["diagnostic_status"] == "CHECKS_FAILED"
    assert sum(reason.startswith("BENCHMARK_UPLIFT_NOT_ESTABLISHED:") for reason in result["failures"]) == 3


def test_treasury_single_benchmark_is_a_paired_diagnostic_and_never_qualifies_raw_assertions():
    ev = _evidence()
    result = evaluate_strategy_qualification(replace(
        ev, family_id="TREASURY", benchmark_returns={"static_venue_buffers": (0.0,) * len(ev.common_timestamps)},
    ))
    assert set(result["paired_benchmarks"]) == {"static_venue_buffers"}
    assert result["diagnostic_status"] == "CHECKS_PASSED_UNBOUND"
    assert result["verdict"] == "NOT_ESTABLISHED" and result["spa"] is None
    assert not result["independent_final_evidence"]


def test_dsr_matches_the_canonical_published_parameter_example():
    sharpe = 2.5 / math.sqrt(250)
    expected = deflated_sharpe(sharpe, 1250, -3, 10, 100, 0.002)
    result = compute_deflated_sharpe_ratio(sharpe, 1250, 100, skew=-3, kurtosis=10, trial_sharpe_variance=0.002)
    assert result == expected
    assert result < 0.95
    with pytest.raises(ValueError, match="empirical"):
        compute_deflated_sharpe_ratio(sharpe, 1250, 100, skew=-3, kurtosis=10)


@pytest.mark.parametrize("kwargs", [{"trial_sharpe_variance": float("nan")},
                                     {"trial_sharpe_variance": -1},
                                     {"skew": float("nan")}, {"kurtosis": 0},
                                     {"n_trials": 0}, {"n_trials": 1.5}])
def test_invalid_dsr_assumptions_refuse(kwargs):
    params = {"observed_sharpe": 0.2, "n_obs": 250, "n_trials": 50, "trial_sharpe_variance": 0.004}
    with pytest.raises(ValueError):
        compute_deflated_sharpe_ratio(**{**params, **kwargs})


def test_power_alpha_is_used_and_nonfinite_inputs_do_not_pass():
    strict = compute_ex_ante_power(effective_n=100, target_per_period_sharpe=0.2, alpha=0.01)
    loose = compute_ex_ante_power(effective_n=100, target_per_period_sharpe=0.2, alpha=0.1)
    assert strict["power"] < loose["power"]
    with pytest.raises(ValueError):
        compute_ex_ante_power(effective_n=float("nan"))


def test_joint_power_counts_simultaneous_success_not_two_marginal_rates(monkeypatch):
    dsr = iter([1.0, 1.0, 1.0, 1.0, 0.0])
    e_process = iter([False, True, True, True, True])
    monkeypatch.setattr("gym.domain.signal_gatekeeper.deflated_sharpe_probability", lambda *a, **k: next(dsr))
    monkeypatch.setattr("gym.domain.signal_gatekeeper.sequential_e_process", lambda *a, **k: {"rejected_null": next(e_process)})
    result = simulate_joint_gate_power([-0.01, 0.01, 0.0, 0.002, -0.003], edge_bps_per_step=1,
                                      horizon_steps=5, replications=5, e_lower_bound=0.02,
                                      trial_sharpe_variance=0.001)
    assert result.dsr_pass_rate == result.e_process_pass_rate == 0.8
    assert result.joint_pass_rate == 0.6
    assert not result.meets_80pct_power


@pytest.mark.parametrize("value", [0.1, 0.01, 0.001, -0.1, 0.0])
def test_power_cannot_turn_constant_resamples_into_sharpe_evidence(value):
    result = simulate_joint_gate_power([value] * 6, edge_bps_per_step=1,
                                      horizon_steps=20, replications=5, trial_sharpe_variance=0.001)
    assert result.dsr_pass_rate == result.joint_pass_rate == 0
    assert not result.meets_80pct_power
    assert result.undefined_dsr_replications == 5


def test_power_keeps_real_small_variance(monkeypatch):
    observed = []
    monkeypatch.setattr("gym.domain.signal_gatekeeper.deflated_sharpe_probability",
                        lambda sharpe, *a, **k: observed.append(sharpe) or 0.0)
    simulate_joint_gate_power([0.1, math.nextafter(0.1, math.inf)] * 3, edge_bps_per_step=0,
                              horizon_steps=20, replications=5, trial_sharpe_variance=0.001)
    assert len(observed) == 5 and all(math.isfinite(x) for x in observed)


@pytest.mark.parametrize("field", ["expected_edge_bps", "spread_bps", "l2_walk_bps", "fee_bps",
                                   "adverse_selection_bps", "borrow_bps", "margin_multiple"])
@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_shortfall_gate_refuses_nonfinite_costs_and_edge(field, value):
    from gym.domain.quant_v3_gates import pre_trade_implementation_shortfall_gate
    params = {"expected_edge_bps": 100.0, "spread_bps": 1.0, field: value}
    assert pre_trade_implementation_shortfall_gate(**params) == (False, None, None)


def test_shortfall_gate_refuses_overflowed_costs():
    from gym.domain.quant_v3_gates import pre_trade_implementation_shortfall_gate
    assert pre_trade_implementation_shortfall_gate(1e308, spread_bps=1e308, fee_bps=1e308) == (False, None, None)


def test_placebo_refuses_silent_alignment_loss_and_nonfinite_observations():
    from gym.domain.signal_gatekeeper import run_path_preserving_placebo
    for returns, positions, replications in (([0.0] * 6, [1.0] * 5, 10),
                                             ([float("nan")] * 5, [1.0] * 5, 10),
                                             ([0.0] * 5, [1.0] * 5, 0)):
        with pytest.raises(ValueError):
            run_path_preserving_placebo(returns, positions, replications=replications)


def test_score_rank_alias_is_compatible_but_cannot_conflict():
    from gym.domain.strategies.forward_signals import select_leverage_and_collateral
    args = dict(score=0.01, score_is_return=True, base_prob=0.0,
                recent_scores=[x / 1000 for x in range(40)], in_dd_throttle=False)
    assert select_leverage_and_collateral(**args, use_score_rank=True) == select_leverage_and_collateral(**args, use_conformal=True)
    with pytest.raises(ValueError, match="conflicting"):
        select_leverage_and_collateral(**args, use_score_rank=True, use_conformal=False)
