from copy import deepcopy

import pytest

from gym.domain.task_value import evaluate_task_value


def task_case():
    costs = dict.fromkeys(("hourly_labor", "data", "compute", "operations", "review", "incidents", "migration", "capital"), "0")
    costs["hourly_labor"] = "60"
    return {"task_family": "thesis-monitor", "currency": "USD", "period": "synthetic-month-1", "evidence_basis": "SYNTHETIC",
            "quality_floor": "0.8", "max_quality_loss": "0",
            "baseline_costs": deepcopy(costs), "candidate_costs": {**costs, "compute": "2", "review": "1"},
            "tasks": [{"task_id": "case-1", "independent_unit": "issuer-1", "evidence_ref": "fixture:case-1",
                       "baseline_minutes": "10", "candidate_minutes": "4", "baseline_quality": "0.9", "candidate_quality": "0.9"}]}


def test_paired_full_cost_matches_independent_hand_calculation():
    report = evaluate_task_value(task_case())
    assert report["baseline"]["total_cost"] == "10.000000"
    assert report["candidate"]["total_cost"] == "7.000000"
    assert report["incremental_value"] == "3.000000"
    assert report["minutes_saved"] == "6"
    assert report["status"] == "LOWER_DECLARED_COST"
    assert not report["adoption_qualified"] and not report["funded_authority"]


def test_unknown_cost_or_quality_never_silently_becomes_zero():
    case = task_case()
    case["candidate_costs"]["incidents"] = None
    case["tasks"][0]["candidate_quality"] = None
    result = evaluate_task_value(case)
    assert result["status"] == "INCOMPLETE_INPUTS" and result["incremental_value"] is None
    assert result["missing"] == ["candidate_costs.incidents", "tasks.case-1.candidate_quality"]


def test_faster_candidate_fails_quality_and_repeated_units_are_not_independent():
    case = task_case()
    case["tasks"][0]["candidate_quality"] = "0.79"
    case["tasks"].append({**case["tasks"][0], "task_id": "case-2"})
    result = evaluate_task_value(case)
    assert result["status"] == "QUALITY_GATE_FAILED"
    assert result["failed_quality_tasks"] == ["case-1", "case-2"]
    assert result["paired_tasks"] == 2 and result["declared_independent_units"] == 1


@pytest.mark.parametrize("value", [True, 1, "NaN", "Infinity", "-1", "1e1000", "invalid"])
def test_invalid_costs_are_refused(value):
    case = task_case()
    case["candidate_costs"]["compute"] = value
    with pytest.raises(ValueError):
        evaluate_task_value(case)


def test_inputs_are_immutable_and_duplicate_task_ids_rejected():
    case = task_case()
    before = deepcopy(case)
    evaluate_task_value(case)
    assert case == before
    case["tasks"].append(deepcopy(case["tasks"][0]))
    with pytest.raises(ValueError, match="unique"):
        evaluate_task_value(case)
