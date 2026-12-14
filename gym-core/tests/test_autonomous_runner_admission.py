"""Exact scheduled clocks and worker admission at the invocation budget boundary."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from gym.services import autonomous_runner as runner
from gym.services.autonomous_runner_plan import SCHEMA, validate_plan

AT = datetime(2026, 12, 14, tzinfo=UTC)


def plan(stamp="2026-12-14T00:00:00Z"):
    return {"schema": SCHEMA, "runner_id": "admission", "max_jobs": 1,
            "wall_seconds": 10, "worker_seconds": 5,
            "jobs": [{"job_id": "one", "registration_id": "a" * 64,
                      "request_sha256": "b" * 64, "source_sha256": "c" * 64,
                      "not_before": stamp}]}


@pytest.mark.parametrize("stamp", [
    "2026-12-14T00:00:00.0000001Z",
    "2026-12-14T00:00:00+00:60",
    "9999-12-31T23:59:59-00:01",
    "2026-12-14T00:00Z",
    "2026-12-14T00:00:00+00:00:01",
])
def test_runner_plan_rejects_unrepresentable_or_noncanonical_clocks(stamp):
    with pytest.raises(ValueError):
        validate_plan(plan(stamp), "demo")


def test_runner_plan_retains_exact_offset_spelling_and_waits_at_same_instant(monkeypatch):
    request = plan("2026-12-14T03:30:00.000000+03:30")
    assert validate_plan(request, "demo") == request
    monkeypatch.setattr(runner, "now_utc", lambda: AT)
    monkeypatch.setattr(runner, "time", SimpleNamespace(monotonic=lambda: 0))
    assert asyncio.run(runner._wait_until(request["jobs"][0], SimpleNamespace(error=None), 1))


def test_wait_gate_rejects_submicrosecond_schedule_even_if_called_directly(monkeypatch):
    monkeypatch.setattr(runner, "now_utc", lambda: AT)
    monkeypatch.setattr(runner, "time", SimpleNamespace(monotonic=lambda: 0))
    with pytest.raises(ValueError):
        asyncio.run(runner._wait_until(plan("2026-12-14T00:00:00.0000001Z")["jobs"][0],
                                       SimpleNamespace(error=None), 1))


@pytest.mark.parametrize("clock", [10.0, 10.1])
def test_elapsed_budget_after_wait_never_dispatches_a_worker(monkeypatch, clock):
    request = plan()
    result = runner._result(request, "demo")
    owner = SimpleNamespace(error=None)

    async def ready(*_args):
        return True

    async def forbidden(*_args):
        pytest.fail("expired budget must not dispatch a worker")

    monkeypatch.setattr(runner, "_wait_until", ready)
    monkeypatch.setattr(runner, "_worker", forbidden)
    monkeypatch.setattr(runner, "time", SimpleNamespace(monotonic=lambda: clock))
    asyncio.run(runner._execute(None, request, None, "demo", result, owner, 10.0))
    assert result["state"] == "PAUSED_TIME_BUDGET" and result["exit_code"] == 4
    assert result["jobs"][0]["state"] == "PENDING"
    assert result["jobs_executed"] == 0 and not result["worker_may_have_committed"]


def test_owner_error_after_wait_never_dispatches_a_worker(monkeypatch):
    request = plan()
    result = runner._result(request, "demo")
    owner = SimpleNamespace(error=None)

    async def ready(*_args):
        owner.error = OSError("heartbeat failed")
        return True

    async def forbidden(*_args):
        pytest.fail("failed owner must not dispatch a worker")

    monkeypatch.setattr(runner, "_wait_until", ready)
    monkeypatch.setattr(runner, "_worker", forbidden)
    monkeypatch.setattr(runner, "time", SimpleNamespace(monotonic=lambda: 1))
    with pytest.raises(OSError, match="heartbeat failed"):
        asyncio.run(runner._execute(None, request, None, "demo", result, owner, 10.0))
    assert result["jobs"][0]["state"] == "PENDING"
    assert result["jobs_executed"] == 0 and not result["worker_may_have_committed"]


@pytest.mark.parametrize("remaining, expected", [(0.0005, 0.0005), (2, 2), (8, 5)])
def test_positive_worker_budget_never_exceeds_actual_remaining_time(monkeypatch, remaining, expected):
    request = plan()
    result = runner._result(request, "demo")
    owner = SimpleNamespace(error=None)
    receipt = {"record_id": "record", "registration_id": "a" * 64,
               "request_id": "request", "report_sha256": "report"}
    timeouts = []

    async def ready(*_args):
        return True

    async def worker(_root, _job, _store, timeout, _owner):
        timeouts.append(timeout)
        return receipt

    def deliver(_root, _job, row, *_args):
        row.update(state="COMPLETED")

    monkeypatch.setattr(runner, "_wait_until", ready)
    monkeypatch.setattr(runner, "_worker", worker)
    monkeypatch.setattr(runner, "time", SimpleNamespace(monotonic=lambda: 10 - remaining))
    monkeypatch.setattr(runner, "saved_autonomous_paper_result", lambda *_args, **_kwargs: receipt)
    monkeypatch.setattr(runner, "_deliver", deliver)
    asyncio.run(runner._execute(None, request, None, "demo", result, owner, 10))
    assert timeouts == [pytest.approx(expected)]
    assert result["jobs_executed"] == 1 and result["state"] == "COMPLETED"
    assert result["jobs"][0]["state"] == "COMPLETED" and not result["worker_may_have_committed"]


def recovery_fixture():
    request = plan()
    request["jobs"].extend({**request["jobs"][0], "job_id": key, "registration_id": key * 64}
                           for key in ("b", "c"))
    states = {"one": {"result_id": "record-one", "current_engine_matches": True},
              "b": {"result_id": "record-b", "current_engine_matches": True},
              "c": {"result_id": None, "current_engine_matches": True}}
    result = runner._result(request, "demo")
    result["plan_id"] = "plan"
    return request, states, result


@pytest.mark.parametrize("fail_at", ["one", "b"])
def test_recovery_preserves_all_verified_commit_states_when_delivery_fails(monkeypatch, fail_at):
    request, states, result = recovery_fixture()
    receipts = {job["registration_id"]: {"record_id": states[job["job_id"]]["result_id"],
                "registration_id": job["registration_id"], "report_sha256": "report"}
                for job in request["jobs"][:2]}
    published = []

    def publish(_root, body):
        if body["job_id"] == fail_at:
            raise OSError("delivery unavailable")
        published.append(body["job_id"])
        return "file", "pin"

    monkeypatch.setattr(runner, "saved_autonomous_paper_result", lambda _root, key, **_: receipts[key])
    monkeypatch.setattr(runner, "publish_bundle", publish)
    with pytest.raises(OSError, match="delivery unavailable"):
        runner._recover_deliveries(None, request, states, None, "demo", result)
    assert result["phase"] == "DELIVERY"
    assert result["jobs_executed"] == 0 and not result["worker_may_have_committed"]
    assert result["reports_recovered"] == len(published) == int(fail_at == "b")
    assert [row["state"] for row in result["jobs"]] == [
        "COMPLETED" if fail_at == "b" else "COMMITTED", "COMMITTED", "PENDING"]
    assert [row.get("record_id") for row in result["jobs"]] == ["record-one", "record-b", None]


@pytest.mark.parametrize("saved", [None, {"record_id": "different", "registration_id": "a" * 64,
                                         "report_sha256": "report"},
                                   {"record_id": "record-one", "registration_id": "b" * 64,
                                    "report_sha256": "report"}])
def test_recovery_never_delivers_an_unpinned_result(monkeypatch, saved):
    request, states, result = recovery_fixture()
    monkeypatch.setattr(runner, "saved_autonomous_paper_result", lambda *_args, **_kwargs: saved)

    def forbidden(*_args):
        pytest.fail("a missing or different committed record cannot be delivered")

    monkeypatch.setattr(runner, "publish_bundle", forbidden)
    with pytest.raises(ValueError, match="committed autonomous result"):
        runner._recover_deliveries(None, request, states, None, "demo", result)
    assert result["reports_recovered"] == 0
    assert result["jobs"][0]["state"] == "COMMITTED"
    assert result["jobs"][0]["record_id"] == "record-one"


def test_worker_delivery_rechecks_verified_receipt_before_publication(monkeypatch):
    request = plan()
    result = runner._result(request, "demo")
    owner = SimpleNamespace(error=None)
    receipt = {"record_id": "record", "registration_id": "a" * 64,
               "request_id": "request", "report_sha256": "report"}
    saved_results = iter((receipt, {**receipt, "record_id": "different"}))

    async def ready(*_args):
        return True

    async def worker(*_args):
        return receipt

    def forbidden(*_args):
        pytest.fail("delivery must retain the verified worker receipt identity")

    monkeypatch.setattr(runner, "_wait_until", ready)
    monkeypatch.setattr(runner, "_worker", worker)
    monkeypatch.setattr(runner, "time", SimpleNamespace(monotonic=lambda: 1))
    monkeypatch.setattr(runner, "saved_autonomous_paper_result", lambda *_args, **_kwargs: next(saved_results))
    monkeypatch.setattr(runner, "publish_bundle", forbidden)
    with pytest.raises(ValueError, match="committed autonomous result"):
        asyncio.run(runner._execute(None, request, None, "demo", result, owner, 10))
    assert result["jobs_executed"] == 1 and not result["worker_may_have_committed"]
    assert result["jobs"][0]["state"] == "COMMITTED"
    assert result["jobs"][0]["record_id"] == "record"
