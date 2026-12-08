"""A result observation cannot manufacture a completed registered attempt."""
import pytest

from gym.services.experiment_registry import ExperimentRegistry


def define(registry, label="fixture"):
    parent = registry.append("EXPERIMENT", None, {"definition": {"hypothesis": label}})["id"]
    attempt = registry.append("ATTEMPT", parent, {"state": "RESULT_PENDING"})["id"]
    return parent, attempt


def test_orphan_result_cannot_hide_a_registered_pending_attempt(tmp_path):
    with ExperimentRegistry(tmp_path, store="live") as registry:
        define(registry)
        registry.append("RESULT", None, {"attempt_id": "unregistered", "state": "COMPLETED"})
        progress = registry.progress({"limit": 10})
    assert progress["registered_attempts"] == 1
    assert progress["unreported_attempts"] == 1
    assert progress["completed"] == 0
    assert progress["terminal_states"] == {}
    assert progress["unlinked_result_records"] == 1
    assert progress["result_observations_by_state"] == {"COMPLETED": 1}


def test_wrong_parent_result_cannot_replace_valid_failed_outcome(tmp_path):
    with ExperimentRegistry(tmp_path, store="live") as registry:
        parent, attempt = define(registry)
        registry.append("RESULT", parent, {"attempt_id": attempt, "state": "FAILED"})
        other = registry.append("EXPERIMENT", None, {"definition": {"hypothesis": "different"}})["id"]
        registry.append("RESULT", other, {"attempt_id": attempt, "state": "COMPLETED"})
        progress = registry.progress({"limit": 10})
    assert progress["terminal_states"] == {"FAILED": 1}
    assert progress["completed"] == 0 and progress["unreported_attempts"] == 0
    assert progress["unlinked_result_records"] == 1


def test_repeated_outcomes_retain_negative_observations_without_counting_extra_trials(tmp_path):
    with ExperimentRegistry(tmp_path, store="live") as registry:
        parent, attempt = define(registry)
        registry.append("RESULT", parent, {"attempt_id": attempt, "state": "ABORTED"})
        registry.append("RESULT", parent, {"attempt_id": attempt, "state": "FAILED"})
        registry.append("RESULT", parent, {"attempt_id": attempt, "state": "COMPLETED"})
        progress = registry.progress({"limit": 1})
    assert progress["registered_attempts"] == 1 and progress["completed"] == 1
    assert progress["repeated_result_attempts"] == 1
    assert progress["result_observations_by_state"] == {"ABORTED": 1, "COMPLETED": 1, "FAILED": 1}
    assert progress["unlinked_result_records"] == 0
    assert progress["verified_sample"]["results_sampled"] == 1
    assert progress["process_liveness"] == "UNKNOWN" and progress["funded_authority"] is False


def test_cross_store_result_is_unlinked_and_does_not_close_live_attempt(tmp_path):
    with ExperimentRegistry(tmp_path, store="live") as registry:
        parent, attempt = define(registry)
    with ExperimentRegistry(tmp_path, store="demo") as registry:
        registry.append("RESULT", parent, {"attempt_id": attempt, "state": "COMPLETED"})
        demo = registry.progress({"limit": 10})
    with ExperimentRegistry(tmp_path, store="live") as registry:
        live = registry.progress({"limit": 10})
    assert demo["unlinked_result_records"] == 1 and demo["completed"] == 0
    assert live["registered_attempts"] == 1 and live["unreported_attempts"] == 1
    assert live["result_observations_by_state"] == {}


@pytest.mark.parametrize("reserved", ["id", "kind", "parent", "store", "recorded_at", "seq", "events"])
def test_append_cannot_override_reserved_registry_identity_fields(tmp_path, reserved):
    with ExperimentRegistry(tmp_path, store="live") as registry:
        with pytest.raises(ValueError, match="reserved"):
            registry.append("RESEARCH_NOTES", None, {reserved: "forged"})
        assert registry.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0
