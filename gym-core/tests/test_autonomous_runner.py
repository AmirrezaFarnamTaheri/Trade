"""Runner recovery must preserve committed research identity and financial results."""

import asyncio
import json
import sqlite3
from datetime import timedelta

import pytest

from gym.domain.model import iso, now_utc
from gym.services import autonomous_paper as coordinator
from gym.services import autonomous_runner as runner
from gym.services.process_owner import ProcessOwner
from gym.services.research_process import ResearchProcessFailure
from tests.test_autonomous_runner_plan import prepared_plan


def run(root, value, delivery):
    return asyncio.run(runner.run_autonomous_runner(root, value, delivery_root=delivery))


def no_worker(*_args, **_kwargs):
    pytest.fail("a committed result must be delivered without starting another worker")


def test_real_worker_budget_resume_and_exact_delivery_have_one_result_per_registration(tmp_path):
    root, value = prepared_plan(tmp_path, jobs=2)
    value["max_jobs"] = 1
    delivery = tmp_path / "delivery"
    first = run(root, value, delivery)
    assert first["state"] == "PAUSED_JOB_BUDGET" and first["exit_code"] == 4
    assert [row["state"] for row in first["jobs"]] == ["COMPLETED", "PENDING"]
    saved_file = next(delivery.glob("*.json"))
    original = saved_file.read_bytes()
    second = run(root, value, delivery)
    assert second["state"] == "COMPLETED" and second["jobs_executed"] == 1
    assert second["reports_recovered"] == 1
    third = run(root, value, delivery)
    assert third["state"] == "COMPLETED" and third["jobs_executed"] == 0
    assert third["reports_recovered"] == 2 and saved_file.read_bytes() == original
    with sqlite3.connect(root / "experiments.sqlite3") as connection:
        assert connection.execute("SELECT count(*) FROM events WHERE json_extract(body,'$.record_type')='RESULT'").fetchone() == (2,)
    for path in delivery.glob("*.json"):
        body = json.loads(path.read_text())
        assert body["result"]["report"]["accounts"][0]["conservation"]["status"] == "EXACT"
        assert body["funded_authority"] is body["order_submitted"] is False


def test_lost_worker_acknowledgement_is_reconciled_without_another_trial(tmp_path, monkeypatch):
    root, value = prepared_plan(tmp_path)
    delivery = tmp_path / "delivery"

    async def lose_acknowledgement(root, _action, request, **_kwargs):
        coordinator.resume_autonomous_paper_research(root, request["registration_id"])
        raise ResearchProcessFailure("acknowledgement lost after commit", terminated=True)

    monkeypatch.setattr(runner, "calculate", lose_acknowledgement)
    failed = run(root, value, delivery)
    assert failed["state"] == "RUN_FAILED" and failed["worker_may_have_committed"]
    assert failed["jobs"][0]["state"] == "OUTCOME_UNCERTAIN"
    saved = coordinator.saved_autonomous_paper_result(root, value["jobs"][0]["registration_id"])
    monkeypatch.setattr(runner, "calculate", no_worker)
    recovered = run(root, value, delivery)
    assert recovered["state"] == "COMPLETED" and recovered["reports_recovered"] == 1
    assert recovered["jobs"][0]["record_id"] == saved["record_id"]


def test_delivery_failure_keeps_commit_and_recovers_before_new_work(tmp_path, monkeypatch):
    root, value = prepared_plan(tmp_path)
    delivery = tmp_path / "delivery"
    with monkeypatch.context() as broken:
        broken.setattr(runner, "publish_bundle", lambda *_: (_ for _ in ()).throw(OSError("delivery unavailable")))
        failed = run(root, value, delivery)
    assert failed["state"] == "DELIVERY_FAILED" and failed["exit_code"] == 3
    assert failed["jobs"][0]["state"] == "COMMITTED"
    monkeypatch.setattr(runner, "calculate", no_worker)
    recovered = run(root, value, delivery)
    assert recovered["state"] == "COMPLETED" and recovered["jobs_executed"] == 0
    assert recovered["jobs"][0]["record_id"] == failed["jobs"][0]["record_id"]


def test_damaged_delivery_is_not_overwritten_or_ignored(tmp_path, monkeypatch):
    root, value = prepared_plan(tmp_path, jobs=2)
    value["max_jobs"] = 1
    delivery = tmp_path / "delivery"
    assert run(root, value, delivery)["state"] == "PAUSED_JOB_BUDGET"
    path = next(delivery.glob("*.json"))
    path.write_bytes(b"damaged")
    monkeypatch.setattr(runner, "calculate", no_worker)
    outcome = run(root, value, delivery)
    assert outcome["state"] == "DELIVERY_FAILED" and path.read_bytes() == b"damaged"
    assert [row["state"] for row in outcome["jobs"]] == ["COMMITTED", "PENDING"]
    saved = coordinator.saved_autonomous_paper_result(root, value["jobs"][0]["registration_id"])
    assert outcome["jobs"][0]["record_id"] == saved["record_id"]
    assert coordinator.saved_autonomous_paper_result(root, value["jobs"][1]["registration_id"]) is None


def test_all_pins_are_verified_before_any_job_starts(tmp_path, monkeypatch):
    root, value = prepared_plan(tmp_path, jobs=2)
    value["jobs"][1]["source_sha256"] = "0" * 64
    monkeypatch.setattr(runner, "calculate", no_worker)
    outcome = run(root, value, tmp_path / "delivery")
    assert outcome["state"] == "RUN_FAILED" and "pins" in outcome["error"]
    assert outcome["jobs_executed"] == 0
    assert coordinator.saved_autonomous_paper_result(root, value["jobs"][0]["registration_id"]) is None


def test_only_one_local_runner_owns_the_root(tmp_path, monkeypatch):
    root, value = prepared_plan(tmp_path)
    monkeypatch.setattr(runner, "calculate", no_worker)
    with ProcessOwner(root, "autonomous-runner", store="demo"):
        outcome = run(root, value, tmp_path / "delivery")
    assert outcome["state"] == "RUN_FAILED" and "another local process" in outcome["error"]
    assert outcome["ownership_acquired"] is False


def test_cancellation_awaits_worker_exit_and_preserves_uncertain_registration(tmp_path, monkeypatch):
    root, value = prepared_plan(tmp_path)

    async def scenario():
        started, stopped = asyncio.Event(), asyncio.Event()

        async def worker(*_args, **_kwargs):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        monkeypatch.setattr(runner, "calculate", worker)
        task = asyncio.create_task(runner.run_autonomous_runner(root, value, delivery_root=tmp_path / "delivery"))
        await asyncio.wait_for(started.wait(), 10)
        task.cancel()
        outcome = await task
        assert stopped.is_set() and outcome["state"] == "STOPPED" and outcome["exit_code"] == 130
        assert outcome["worker_may_have_committed"]
        assert outcome["jobs"][0]["registration_id"] == value["jobs"][0]["registration_id"]

    asyncio.run(scenario())


def test_completed_reports_recover_before_unfinished_engine_mismatch_stops_work(tmp_path, monkeypatch):
    root, value = prepared_plan(tmp_path, jobs=2)
    coordinator.resume_autonomous_paper_research(root, value["jobs"][0]["registration_id"])
    monkeypatch.setattr(coordinator, "_engine_identity", lambda: {"engine": "changed"})
    monkeypatch.setattr(runner, "calculate", no_worker)
    outcome = run(root, value, tmp_path / "delivery")
    assert outcome["state"] == "RUN_FAILED" and "registered code/runtime" in outcome["error"]
    assert outcome["reports_recovered"] == 1 and outcome["jobs_executed"] == 0


def test_future_job_stops_at_time_budget_without_claiming_execution(tmp_path, monkeypatch):
    root, value = prepared_plan(tmp_path)
    value["wall_seconds"] = 1
    value["jobs"][0]["not_before"] = iso(now_utc() + timedelta(days=1))
    monkeypatch.setattr(runner, "calculate", no_worker)
    outcome = run(root, value, tmp_path / "delivery")
    assert outcome["state"] == "PAUSED_TIME_BUDGET" and outcome["exit_code"] == 4
    assert outcome["jobs_executed"] == 0 and outcome["jobs"][0]["state"] == "PENDING"


def test_recovery_failure_preserves_every_preflight_commit_and_retries_delivery(tmp_path, monkeypatch):
    root, value = prepared_plan(tmp_path, jobs=2)
    delivery = tmp_path / "delivery"
    receipts = [coordinator.resume_autonomous_paper_research(root, job["registration_id"])
                for job in value["jobs"]]
    monkeypatch.setattr(runner, "calculate", no_worker)
    with monkeypatch.context() as broken:
        broken.setattr(runner, "publish_bundle", lambda *_: (_ for _ in ()).throw(OSError("delivery unavailable")))
        failed = run(root, value, delivery)
    assert failed["state"] == "DELIVERY_FAILED" and failed["jobs_executed"] == 0
    assert failed["reports_recovered"] == 0 and not failed["worker_may_have_committed"]
    assert [row["state"] for row in failed["jobs"]] == ["COMMITTED", "COMMITTED"]
    assert [row["record_id"] for row in failed["jobs"]] == [receipt["record_id"] for receipt in receipts]
    recovered = run(root, value, delivery)
    assert recovered["state"] == "COMPLETED" and recovered["reports_recovered"] == 2
    assert recovered["jobs_executed"] == 0
    assert [row["record_id"] for row in recovered["jobs"]] == [receipt["record_id"] for receipt in receipts]
