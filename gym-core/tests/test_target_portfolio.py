from dataclasses import replace

import pytest

from gym.domain.target_portfolio import (
    HistoricalTargetReturn,
    NormalizedTargetProblem,
    TargetAsset,
    TargetDualWitness,
    bootstrap_target_scenarios,
    conditioned_target_covariance_root,
    floor_covariance_root,
)
from gym.domain.target_portfolio_planner import TargetPortfolioPlanner


def _spot_target():
    asset = TargetAsset("venue:BTC", "venue", "btc", .2, .1, .4, 1000, .01, .01, .001, 0, .04, 100_000)
    return NormalizedTargetProblem(
        (asset,), 10_000, .1, 1, .9, (("venue", 5000),), (("btc", .8),), (), (), (), (), 0, 0, 0,
    )


def test_target_certificate_requires_feasible_point_and_binding_dual():
    problem = _spot_target()
    witness = TargetDualWitness((0, .09, 0, 0, 0), (0,), 0, (.01,), (), ())
    assert problem.certify((.4,), witness).accepted
    assert problem.certify((.401,), witness).primal_residual == pytest.approx(.001)
    failed = problem.certify((.39,), witness)
    assert failed.complementary_slackness == pytest.approx(.0009)
    assert not failed.accepted
    assert not problem.certify((.4,), replace(witness, trade_gradient=(.011,))).accepted


def test_native_planner_certifies_or_holds_with_a_reason():
    problem = _spot_target()
    planner = TargetPortfolioPlanner()
    target = planner.plan(problem)
    assert target.status == "CERTIFIED_TARGET"
    assert target.weights == pytest.approx((.4,))
    assert target.certificate.accepted
    assert target == planner.plan(problem)

    impossible = replace(problem, max_gross_weight=.05)
    hold = planner.plan(impossible)
    assert hold.status == "HOLD_CURRENT_OR_MONOTONE_REDUCE"
    assert hold.weights == (.2,) and hold.certificate is None
    assert hold.reason == "INFEASIBLE_TARGET_CONSTRAINTS"

    limited = planner.plan(problem, pivot_limit=1)
    assert limited.status == "HOLD_CURRENT_OR_MONOTONE_REDUCE"
    assert limited.reason == "LINEAR_PIVOT_LIMIT"

    uninvested = replace(problem.assets[0], current_weight=0, locked_base_value_quote=0, expected_return=-.1)
    flat = planner.plan(replace(problem, assets=(uninvested,)))
    assert flat.weights == (0.0,)
    assert flat.certificate.accepted


def test_target_tail_averages_fractional_observation_and_keeps_loss_sign():
    problem = replace(_spot_target(), scenarios=((-.50,), (-.20,)) + ((.10,),) * 21, cvar_aversion=2)
    result = problem.evaluate((.2,))
    assert result.cvar_penalty == pytest.approx(2 * (.10 + .15 * .04) / 1.15)
    all_gains = replace(problem, scenarios=((.10,),) * 23)
    assert all_gains.evaluate((.2,)).cvar_penalty == pytest.approx(-.04)


def test_target_rejects_missing_scope_and_ragged_covariance():
    problem = _spot_target()
    with pytest.raises(ValueError, match="each scope"):
        replace(problem, venue_cash_quote=())
    with pytest.raises(ValueError, match="asset universe"):
        replace(problem, covariance_root=((.2, .1),))
    with pytest.raises(ValueError, match="finite"):
        problem.evaluate((float("nan"),))


def test_scenario_replay_uses_only_aligned_receipts_available_at_the_cutoff():
    history = [HistoricalTargetReturn(period, available, (r, (1 + r) ** 2 - 1))
               for period, available, r in ((10, 10, .05), (20, 20, .06), (30, 55, .50),
                                            (40, 40, .1), (50, 50, -.2))]
    controls = {"period_ns": 10, "horizon_periods": 2, "count": 30, "mean_block_length": 1e12, "seed": 13}
    first = bootstrap_target_scenarios(history, 50, **controls)
    assert first == bootstrap_target_scenarios(history[3:], 50, **controls)
    for primary, linked in first.scenarios:
        assert primary == pytest.approx((1.1 * .8) - 1)
        assert linked == pytest.approx((1 + primary) ** 2 - 1)
    later = bootstrap_target_scenarios(history, 55, **controls)
    assert later.source_sha256 != first.source_sha256
    assert later.scenarios != first.scenarios
    with pytest.raises(ValueError, match="one resolved vintage"):
        bootstrap_target_scenarios([*history, history[-1]], 55, **controls)


def test_covariance_floor_changes_only_the_small_eigenmode():
    root = floor_covariance_root(((.04, .04), (.04, .04)), .25)
    large = tuple(x + y for x, y in root)
    small = tuple(x - y for x, y in root)
    assert sum(x * x for x in large) == pytest.approx(.16)
    assert sum(x * x for x in small) == pytest.approx(.02)
    assert sum(x * y for x, y in zip(large, small, strict=True)) == pytest.approx(0, abs=1e-14)


def test_covariance_conditioning_handles_single_asset_and_constant_columns():
    single = conditioned_target_covariance_root(((-.1,), (0,), (.1,)), .2)
    assert single[0][0] ** 2 == pytest.approx(.01)
    with_constant = conditioned_target_covariance_root(((-.1, 0), (0, 0), (.1, 0)), .2)
    assert sum(x**2 for x, _ in with_constant) == pytest.approx(.01)
    assert sum(y**2 for _, y in with_constant) == pytest.approx(.001)
