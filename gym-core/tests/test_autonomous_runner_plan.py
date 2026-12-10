"""Frozen plans cannot silently change source, request or delivery work identities."""

import copy
from datetime import UTC, datetime

import pytest

from gym.services.autonomous_paper import prepare_autonomous_paper_research
from gym.services.autonomous_runner_plan import (
    SCHEMA,
    preflight,
    register_plan,
    validate_plan,
)
from tests.test_autonomous_paper import native_fixture, request


def prepared_plan(tmp_path, *, jobs=1):
    source, root = tmp_path / "source", tmp_path / "runs"
    native_fixture(source).c.close()
    rows = []
    for index in range(jobs):
        value = request()
        value["request_id"] = f"prepared-job-{index}"
        receipt = prepare_autonomous_paper_research(root, value, market_root=source)
        rows.append({"job_id": f"job-{index}", "not_before": "2020-01-01T00:00:00Z",
                     **{key: receipt[key] for key in ("registration_id", "request_sha256", "source_sha256")}})
    return root, {"schema": SCHEMA, "runner_id": "bounded-runner", "jobs": rows,
                  "max_jobs": 16, "wall_seconds": 120, "worker_seconds": 60}


def test_frozen_plan_key_is_idempotent_and_source_pins_are_checked(tmp_path):
    root, value = prepared_plan(tmp_path)
    assert validate_plan(value, "demo") == value
    plan = register_plan(root, value, "demo")
    assert plan == register_plan(root, value, "demo")
    state, = preflight(root, value, "demo").values()
    assert state["result_id"] is None and state["current_engine_matches"]
    changed = copy.deepcopy(value)
    changed["jobs"][0]["source_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="different plan"):
        register_plan(root, changed, "demo")
    with pytest.raises(ValueError, match="request/source pins"):
        preflight(root, changed, "demo")


@pytest.mark.parametrize("patch", [{"jobs": []}, {"max_jobs": True}, {"worker_seconds": 601},
                                  {"wall_seconds": 3601}, {"runner_id": "../other"}])
def test_runner_rejects_unbounded_or_ambiguous_jobs(tmp_path, patch):
    _, value = prepared_plan(tmp_path)
    value.update(patch)
    with pytest.raises(ValueError):
        validate_plan(value, "demo")


def test_duplicate_registration_and_naive_time_are_rejected(tmp_path):
    _, value = prepared_plan(tmp_path)
    other = copy.deepcopy(value["jobs"][0])
    other["job_id"] = "alias"
    value["jobs"].append(other)
    with pytest.raises(ValueError, match="distinct"):
        validate_plan(value, "demo")
    value["jobs"].pop()
    value["jobs"][0]["not_before"] = datetime.now(UTC).replace(tzinfo=None).isoformat()
    with pytest.raises(ValueError):
        validate_plan(value, "demo")
