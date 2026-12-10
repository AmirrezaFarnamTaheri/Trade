"""Independent runner fault-boundary witnesses, executed against pin 479e3c0."""

import asyncio
import sqlite3

from gym.services import autonomous_paper as coordinator
from gym.services import autonomous_runner as runner
from gym.services.process_owner import ProcessOwner, process_status
from tests.test_autonomous_runner_plan import prepared_plan


def _run(root, value, delivery):
    return asyncio.run(runner.run_autonomous_runner(root, value, delivery_root=delivery))


def _no_worker(*_args, **_kwargs):
    raise AssertionError("the committed request must not execute a second time")


def _result_count(root):
    with sqlite3.connect(root / "experiments.sqlite3") as connection:
        return connection.execute(
            "SELECT count(*) FROM events WHERE json_extract(body,'$.record_type')='RESULT'"
        ).fetchone()[0]


def test_wrong_compact_receipt_cannot_claim_completion_and_recovers_exact_commit(tmp_path, monkeypatch):
    root, value = prepared_plan(tmp_path)
    delivery = tmp_path / "delivery"

    async def wrong_receipt(root, _action, request, **_kwargs):
        result = coordinator.resume_autonomous_paper_research(root, request["registration_id"])
        return {key: ("0" * 64 if key == "report_sha256" else result[key])
                for key in ("record_id", "registration_id", "request_id", "report_sha256")}

    monkeypatch.setattr(runner, "calculate", wrong_receipt)
    first = _run(root, value, delivery)
    assert first["state"] == "RUN_FAILED"
    assert first["phase"] == "RESULT_VERIFICATION"
    assert first["jobs"][0]["state"] == "OUTCOME_UNCERTAIN"
    assert first["worker_may_have_committed"]
    assert not list(delivery.glob("*.json"))
    saved = coordinator.saved_autonomous_paper_result(root, value["jobs"][0]["registration_id"])
    assert saved is not None and _result_count(root) == 1
    monkeypatch.setattr(runner, "calculate", _no_worker)
    second = _run(root, value, delivery)
    assert second["state"] == "COMPLETED" and second["jobs_executed"] == 0
    assert second["reports_recovered"] == 1
    assert second["jobs"][0]["record_id"] == saved["record_id"]
    assert _result_count(root) == 1


def test_final_invocation_receipt_failure_retains_delivered_result_and_retries(tmp_path, monkeypatch):
    root, value = prepared_plan(tmp_path)
    delivery = tmp_path / "delivery"
    coordinator.resume_autonomous_paper_research(root, value["jobs"][0]["registration_id"])
    monkeypatch.setattr(runner, "calculate", _no_worker)
    record = runner.record_invocation

    def fail_finish(root, plan, kind, body, store, **kwargs):
        if kind == "INVOCATION_FINISHED":
            raise OSError("independent final-receipt fault")
        return record(root, plan, kind, body, store, **kwargs)

    with monkeypatch.context() as broken:
        broken.setattr(runner, "record_invocation", fail_finish)
        first = _run(root, value, delivery)
    assert first["state"] == "RECEIPT_RECORDING_FAILED" and first["exit_code"] == 3
    assert first["jobs"][0]["state"] == "COMPLETED"
    path, = delivery.glob("*.json")
    original = path.read_bytes()
    second = _run(root, value, delivery)
    assert second["state"] == "COMPLETED" and second["jobs_executed"] == 0
    assert second["reports_recovered"] == 1
    assert path.read_bytes() == original and _result_count(root) == 1


def test_owner_heartbeat_fault_awaits_worker_cancellation_and_releases_lock(tmp_path, monkeypatch):
    root, value = prepared_plan(tmp_path)
    owners = []

    class ObservedOwner(ProcessOwner):
        def __enter__(self):
            owned = super().__enter__()
            owners.append(owned)
            return owned

    async def scenario():
        stopped = asyncio.Event()

        async def worker(*_args, **_kwargs):
            owners[0].error = OSError("independent owner heartbeat fault")
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        monkeypatch.setattr(runner, "ProcessOwner", ObservedOwner)
        monkeypatch.setattr(runner, "calculate", worker)
        result = await runner.run_autonomous_runner(root, value, delivery_root=tmp_path / "delivery")
        assert stopped.is_set()
        assert result["state"] == "RUN_FAILED" and result["worker_may_have_committed"]
        assert result["jobs"][0]["state"] == "OUTCOME_UNCERTAIN"
        assert result["process_liveness"] == "STOPPED"
        assert _result_count(root) == 0
        assert process_status(root, store="demo")["owners"][0]["state"] == "STOPPED"

    asyncio.run(scenario())
