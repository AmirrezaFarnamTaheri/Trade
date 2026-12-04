"""C2/C3: the frozen comparison plan and pinned replay verification."""

from datetime import UTC, datetime, timedelta

import pytest

from gym.services.evidence_protocol import (
    ComparisonPlan,
    check_comparison_inputs,
    digest_payload,
    verify_pinned_replay,
)

START = datetime(2026, 1, 1, tzinfo=UTC)
END = datetime(2026, 4, 1, tzinfo=UTC)


def _plan(**overrides) -> ComparisonPlan:
    base = dict(
        strategy_id="champion-v2",
        primary_benchmark="reference_spot_v1_frozen",
        required_controls=("reference_spot_v1_frozen", "equal_weight"),
        test_from=START,
        test_to=END,
        sample_unit="DAY",
        min_net_effect_bps=12.0,
        min_power=0.80,
        trial_count=21,
        executable_cost_bps=16,
        fill_fidelity="EXECUTABLE_DEPTH",
    )
    return ComparisonPlan(**{**base, **overrides})


def test_a_plan_is_frozen_by_its_identity_and_rejects_structural_gaps():
    plan = _plan()
    assert plan.plan_id == _plan().plan_id
    assert plan.plan_id != _plan(min_net_effect_bps=13.0).plan_id
    assert plan.as_record()["trial_count"] == 21

    for change in (
        {"primary_benchmark": "buy_and_hold"},
        {"required_controls": ("reference_spot_v1_frozen", "reference_spot_v1_frozen")},
        {"test_to": START},
        {"test_from": datetime(2026, 1, 1)},  # noqa: DTZ001 - the naive window must be rejected
        {"sample_unit": "FORTNIGHT"},
        {"min_net_effect_bps": 0.0},
        {"min_power": 1.0},
        {"trial_count": 0},
        {"executable_cost_bps": -1},
        {"fill_fidelity": "VIBES"},
    ):
        with pytest.raises(ValueError, match="invalid comparison plan"):
            _plan(**change)


def test_a_ready_comparison_passes_and_each_gap_is_named():
    dates = [START + timedelta(days=i) for i in range(10)]
    controls = {name: dates for name in _plan().required_controls}
    args = dict(candidate_dates=dates, control_dates=controls, available_fill_fidelity="EXECUTABLE_DEPTH")
    plan = _plan()

    assert check_comparison_inputs(plan, **args) == []
    assert check_comparison_inputs(plan, **{**args, "candidate_dates": []}) == ["NO_CANDIDATE_SAMPLE"]
    assert "MISALIGNED_CONTROL:equal_weight" in check_comparison_inputs(
        plan, **{**args, "control_dates": {"reference_spot_v1_frozen": dates, "equal_weight": dates[:3]}}
    )
    assert "NO_CONTROL_SAMPLE:equal_weight" in check_comparison_inputs(
        plan, **{**args, "control_dates": {"reference_spot_v1_frozen": dates}}
    )
    assert "SAMPLE_OUTSIDE_REGISTERED_WINDOW" in check_comparison_inputs(
        plan, **{**args, "candidate_dates": [*dates, END + timedelta(days=1)],
                 "control_dates": {name: [*dates, END + timedelta(days=1)] for name in plan.required_controls}}
    )
    assert "WINDOW_ALREADY_SEEN" in check_comparison_inputs(
        plan, **{**args, "consumed_windows": [(START - timedelta(days=5), START + timedelta(days=5))]}
    )
    assert "FILL_FIDELITY_UNAVAILABLE" in check_comparison_inputs(
        plan, **{**args, "available_fill_fidelity": "BAR_CLOSE"}
    )


def test_a_pinned_replay_must_reproduce_its_digest():
    payload = {"decision_sha256": "a" * 64, "valuation": {"nav": "1018"}, "receipts": [1, 2, 3]}
    stable = verify_pinned_replay(lambda: dict(payload))
    assert stable.identical is True and len(set(stable.digests)) == 1
    assert stable.payload_digest == digest_payload(payload)
    assert stable.record()["identical"] is True

    counter = {"n": 0}

    def drifting() -> dict:
        counter["n"] += 1
        return {"decision_sha256": "a" * 64, "valuation": {"nav": str(1018 + counter["n"])}}

    broken = verify_pinned_replay(drifting)
    assert broken.identical is False
    assert "valuation" in broken.mismatched_keys
    assert "decision_sha256" not in broken.mismatched_keys

    with pytest.raises(ValueError):
        verify_pinned_replay(lambda: payload, runs=1)


def test_digest_ignores_key_order_and_spacing():
    assert digest_payload({"a": 1, "b": [2, 3]}) == digest_payload({"b": [2, 3], "a": 1})
    assert digest_payload({"a": 1}) != digest_payload({"a": 2})
