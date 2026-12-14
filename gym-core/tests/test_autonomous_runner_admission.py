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
