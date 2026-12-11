"""Frozen information parity, trajectory counting and reproducibility witnesses."""

import pytest

from gym.domain.rl_inventory import InventorySpec, InventoryState, feasible_actions
from gym.services.rl_challenger import SCHEMA, _rollout, evaluate_rl_study


def request():
    return {"schema": SCHEMA, "training_seeds": [3], "training_episodes": 16,
            "validation_seed": 701, "validation_paths": 8,
            "evaluation_seed": 901, "evaluation_paths": 8, "q_epochs": 2,
            "spec": {"horizon": 3, "initial_inventory": 2}}


@pytest.fixture(scope="module")
def study():
    return evaluate_rl_study(request())


def test_shared_observations_and_complete_fit_census(study):
    trials = study["trial_census"]
    assert len(trials) == 3
    assert {row["algorithm"] for row in trials} == {"Q", "EMPIRICAL_DP", "EMPIRICAL_MPC"}
    assert len({row["training_observation_sha256"] for row in trials}) == 1
    assert {row["training_observations"] for row in trials} == {48}
    assert all(row["value_updates"] <= row["update_budget"] and not row["selected"] for row in trials)
    assert not study["registered_default_profile"] and not study["funded_authority"]
    for row in study["training_runs"][0]["observations"]:
        assert set(row) == {"episode", "state", "action", "filled", "next", "reward"}
        assert row["state"][4] != 3 and row["next"][4] != 3


def test_policy_records_never_inflate_independent_trajectory_units(study):
    assert study["unique_evaluation_path_units"] == 5 * 8
    assert study["episode_policy_record_count"] == 5 * 8 * 8
    assert len({row["path_id"] for row in study["evaluation_paths"]}) == 40
    assert all(row["independent_path_units"] == 8 for row in study["paired_comparisons"])
    assert all(row["constraint_violations"] == 0 for row in study["episode_policy_records"])


def test_unseen_support_and_terminal_risk_are_retained(study):
    fitted = {"Q", "EMPIRICAL_DP", "EMPIRICAL_MPC"}
    shifted = [row for row in study["episode_policy_records"] if row["case"] == "unseen_liquidity_state" and row["policy"] in fitted]
    assert all(row["unsupported_steps"] >= 1 for row in shifted)
    halted = [row for row in study["episode_policy_records"] if row["case"] == "terminal_halt" and row["policy"] == "WAIT"]
    assert all(row["remaining_inventory"] == 2 and row["remaining_debt"] == 253 for row in halted)
    assert all(row["cash_before_debt"] == 0 and row["terminal_marked_inventory"] == 190 for row in halted)
    protected = [row for row in study["episode_policy_records"] if row["case"] == "protected_inventory"]
    assert all(row["remaining_inventory"] >= 1 for row in protected)


@pytest.mark.parametrize("cash", [0, 300])
def test_terminal_debt_diagnostics_never_perform_a_repayment(cash, study):
    spec = InventorySpec(horizon=1, initial_inventory=1, initial_cash_quanta=cash)
    row = _rollout(spec, "nominal", "debt-basis", {"markets": [0, 0], "fill_digits": [0]},
                   "WAIT", None, None, retain_trace=True)
    assert row["cash_before_debt"] == row["trace"][-1]["next"][2] == cash
    assert row["gross_debt"] == 251
    assert row["cash_after_debt"] == max(0, cash - 251)
    assert row["remaining_debt"] == max(0, 251 - cash)
    assert row["debt_settlement_performed"] is False
    assert study["debt_settlement_performed"] is False
    assert row["terminal_debt_diagnostic_basis"] == study["terminal_debt_diagnostic_basis"] == (
        "HYPOTHETICAL_FULL_CASH_REPAYMENT_WITHOUT_SETTLEMENT"
    )


def test_no_final_path_can_select_or_change_the_frozen_fits(study):
    rerun = evaluate_rl_study({**request(), "evaluation_seed": 902})
    assert study["trial_census"] == rerun["trial_census"]
    assert study["policy_freeze_before_final_paths_sha256"] == rerun["policy_freeze_before_final_paths_sha256"]
    assert study["evaluation_paths"] != rerun["evaluation_paths"]
    same = evaluate_rl_study(request())
    assert study["episode_policy_records"] == same["episode_policy_records"]
    assert study["paired_comparisons"] == same["paired_comparisons"]


def test_q_selects_only_observed_state_action_pairs(study):
    artifact = study["training_runs"][0]
    supported = {(tuple(row["state"]), row["action"]) for row in artifact["observations"]}
    assert all((tuple(state), action) in supported for state, action in artifact["policies"]["Q"])


@pytest.mark.parametrize("changes", [
    {"training_seeds": [3, 3]}, {"evaluation_seed": 3}, {"validation_seed": 3},
    {"validation_seed": 901}, {"training_seeds": [True]},
    {"training_episodes": 0}, {"validation_paths": 1}, {"evaluation_paths": True}, {"q_epochs": 0},
    {"schema": "unknown"}, {"live": True}, {"spec": {"initial_inventory": 1.5}},
])
def test_invalid_or_leaky_protocol_is_rejected_before_fitting(changes):
    with pytest.raises(ValueError):
        evaluate_rl_study({**request(), **changes})


def test_validation_cohort_is_disjoint_and_used_before_final_holdout(study):
    assert study["cohort_roles"] == {
        "training": "FIT_ONLY",
        "validation": "Q_CHECKPOINT_SELECTION_AND_DIAGNOSTICS",
        "final_test": "FROZEN_POLICY_EVALUATION_ONLY",
    }
    assert study["validation_seed"] == 701
    assert study["validation_seed"] not in {*study["request"]["training_seeds"], study["request"]["evaluation_seed"]}
    validation = study["validation_paths"]
    final_test = study["evaluation_paths"]
    assert len(validation) == study["request"]["validation_paths"]
    assert not ({row["path_sha256"] for row in validation} & {row["path_sha256"] for row in final_test})
    assert len({row["path_sha256"] for row in validation}) == len(validation)
    q_trial = next(row for row in study["trial_census"] if row["algorithm"] == "Q")
    assert 1 <= q_trial["selected_epoch"] <= study["request"]["q_epochs"]
    assert q_trial["selection"] == "BEST_MEAN_VALIDATION_UTILITY_EARLIEST_EPOCH_TIE_BREAK"
    selection = study["training_runs"][0]["validation_selection"]
    history = selection["history"]
    best = max(row["mean_validation_utility"] for row in history)
    assert selection["mean_validation_utility"] == best
    assert selection["selected_epoch"] == next(row["epoch"] for row in history
                                                if row["mean_validation_utility"] == best)
    assert len(study["validation_policy_records"]) == 3 * len(validation)
    assert all(row["constraint_violations"] == 0 for row in study["validation_policy_records"])
    spec = InventorySpec(**study["spec"])
    for row in study["validation_policy_records"]:
        for step in row.get("trace", []):
            state = InventoryState(*step["state"])
            assert step["action"] in feasible_actions(spec, state)


def test_validation_selection_is_deterministic_and_final_test_cannot_change_it(study):
    rerun = evaluate_rl_study({**request(), "evaluation_seed": 902})
    first = study["training_runs"][0]["validation_selection"]
    second = rerun["training_runs"][0]["validation_selection"]
    assert first == second
    assert study["policy_freeze_before_final_paths_sha256"] == rerun["policy_freeze_before_final_paths_sha256"]
    assert study["validation_paths"] == rerun["validation_paths"]
    assert study["evaluation_paths"] != rerun["evaluation_paths"]
