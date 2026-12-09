"""Recover committed monitoring results without repeating financial or review effects."""

import json
from datetime import timedelta
from pathlib import Path

import pytest

from gym.services import thesis_monitor_watch as service
from gym.services.process_owner import ProcessOwner, process_status
from tests.test_thesis_lifecycle import Harness


@pytest.fixture
def h(tmp_path, monkeypatch):
    return Harness(tmp_path, monkeypatch).setup()


def request(h, **changes):
    return {"schema": service.SCHEMA, "policy_id": h.policy["id"], "max_evaluations": 1,
            "interval_seconds": 60, "max_cycles": 1, **changes}


def run(h, **changes):
    return service.run_thesis_monitor(h.root, request(h, **changes), evidence_root=h.evidence,
        delivery_root=h.root.parent / "reports", wait=lambda seconds: setattr(h, "now", h.now + timedelta(seconds=seconds)))


def reports(h):
    return sorted((h.root.parent / "reports").glob("*.json"))


def test_native_serial_cycles_deliver_immutable_reports_and_release_owner(h):
    result = run(h, max_cycles=3)
    assert result["state"] == "COMPLETED" and result["exit_code"] == 0
    assert result["cycles_completed"] == result["committed_evaluation_count"] == result["reports_written"] == 3
    assert len(reports(h)) == 3
    ids = set()
    for path in reports(h):
        report = json.loads(path.read_text())
        assert report["schema"] == service.REPORT_SCHEMA
        assert report["event_id"] == report["event"]["id"]
        assert report["event"]["record_type"] == "EVALUATION"
        assert not report["funded_authority"] and not report["reviewer_authenticated"]
        assert not report["eligible_for_research_reference"]
        assert not report["event"]["report"]["order_submitted"]
        ids.add(report["event_id"])
    assert len(ids) == 3
    assert result["process_liveness"] == "STOPPED" and not result["installed_service"]
    assert process_status(h.root, store="demo")["owners"][0]["state"] == "STOPPED"


def test_startup_recovers_prior_commits_and_exact_retry_never_rewrites_reports(h):
    prior = h.evaluate()
    result = run(h)
    assert result["startup_reports_recovered"] == result["reports_written"] == 1
    assert result["committed_evaluation_count"] == 0
    path = reports(h)[0]
    original, modified = path.read_bytes(), path.stat().st_mtime_ns
    assert json.loads(original)["event_id"] == prior["id"]
    repeated = run(h)
    assert repeated["reports_written"] == repeated["startup_reports_recovered"] == 0
    assert repeated["report_verifications"] == 2
    assert path.read_bytes() == original and path.stat().st_mtime_ns == modified


def test_delivery_failure_keeps_committed_tick_and_next_run_recovers_without_reevaluation(h, monkeypatch):
    publish = service._publish

    def failed_delivery(*_):
        raise OSError("synthetic delivery device failure")

    monkeypatch.setattr(service, "_publish", failed_delivery)
    failed = run(h)
    assert failed["state"] == "DELIVERY_FAILED" and failed["exit_code"] == 3
    assert failed["last_tick"]["processed_count"] == failed["committed_evaluation_count"] == 1
    committed = failed["last_tick"]["evaluations"][0]["evaluation_id"]
    assert h.queue()["versions"][0]["latest_evaluation_id"] == committed
    assert reports(h) == []
    monkeypatch.setattr(service, "_publish", publish)
    recovered = run(h)
    assert recovered["startup_reports_recovered"] == 1 and recovered["committed_evaluation_count"] == 0
    assert json.loads(reports(h)[0].read_text())["event_id"] == committed


def test_cleanup_failure_after_report_publication_preserves_both_commits(h, monkeypatch):
    unlink = Path.unlink

    def failed_cleanup(path, *args, **kwargs):
        if path.name.startswith(".thesis-report-"):
            raise OSError("synthetic staging cleanup failure")
        return unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", failed_cleanup)
    failed = run(h)
    assert failed["state"] == "DELIVERY_FAILED" and failed["last_tick"]["processed_count"] == 1
    assert len(reports(h)) == 1
    original = reports(h)[0].read_bytes()
    monkeypatch.setattr(Path, "unlink", unlink)
    recovered = run(h)
    assert recovered["state"] == "COMPLETED" and recovered["reports_written"] == 0
    assert recovered["committed_evaluation_count"] == 0 and reports(h)[0].read_bytes() == original


def test_interrupt_after_tick_commit_retains_unknown_return_and_recovers_exact_event(h, monkeypatch):
    tick = service.lifecycle.thesis_monitor_tick

    def lost_tick_return(*args, **kwargs):
        tick(*args, **kwargs)
        raise KeyboardInterrupt("synthetic interruption after native commit")

    monkeypatch.setattr(service.lifecycle, "thesis_monitor_tick", lost_tick_return)
    stopped = run(h)
    assert stopped["state"] == "STOPPED" and stopped["exit_code"] == 130
    assert stopped["interrupted_tick_may_have_committed"] and stopped["last_tick"] is None
    committed = h.queue()["versions"][0]["latest_evaluation_id"]
    assert committed and reports(h) == []
    monkeypatch.setattr(service.lifecycle, "thesis_monitor_tick", tick)
    recovered = run(h)
    assert recovered["startup_reports_recovered"] == 1 and recovered["committed_evaluation_count"] == 0
    assert json.loads(reports(h)[0].read_text())["event_id"] == committed


def test_interrupt_during_delivery_preserves_last_native_result(h, monkeypatch):
    def interrupted(*_):
        raise KeyboardInterrupt("synthetic delivery interruption")

    monkeypatch.setattr(service, "_publish", interrupted)
    stopped = run(h)
    assert stopped["state"] == "STOPPED" and stopped["last_tick"]["processed_count"] == 1
    assert not stopped["interrupted_tick_may_have_committed"]
    assert stopped["delivery_event_id"] == stopped["last_tick"]["evaluations"][0]["evaluation_id"]


def test_explicit_continuous_mode_stops_cleanly_on_wait_interruption(h):
    waited = 0

    def wait(seconds):
        nonlocal waited
        waited += seconds
        if waited == 120:
            raise KeyboardInterrupt("synthetic operator stop")
        h.now += timedelta(seconds=seconds)

    stopped = service.run_thesis_monitor(h.root, request(h, max_cycles=None), evidence_root=h.evidence,
                                         delivery_root=h.root.parent / "reports", wait=wait)
    assert stopped["state"] == "STOPPED" and stopped["cycles_completed"] == 2
    assert stopped["reports_written"] == 2 and stopped["phase"] == "WAITING"
    assert stopped["process_liveness"] == "STOPPED"


def test_known_heartbeat_failure_stops_before_another_native_tick(h, monkeypatch):
    owners = []

    class ObservedOwner(ProcessOwner):
        def __enter__(self):
            owners.append(self)
            return super().__enter__()

    def lost_heartbeat(seconds):
        assert seconds <= 5
        owners[0].error = OSError("synthetic heartbeat device failure")

    monkeypatch.setattr(service, "ProcessOwner", ObservedOwner)
    failed = service.run_thesis_monitor(h.root, request(h, max_cycles=None), evidence_root=h.evidence,
                                        delivery_root=h.root.parent / "reports", wait=lost_heartbeat)
    assert failed["state"] == "TICK_FAILED" and failed["cycles_completed"] == 1
    assert "heartbeat device failure" in failed["error"]
    assert len(reports(h)) == 1 and process_status(h.root, store="demo")["owners"][0]["state"] == "STOPPED"


def test_heartbeat_failure_during_preflight_cannot_start_a_native_tick(h, monkeypatch):
    owners, reads = [], 0
    history = service._history

    class ObservedOwner(ProcessOwner):
        def __enter__(self):
            owners.append(self)
            return super().__enter__()

    def failed_during_read(*args):
        nonlocal reads
        result = history(*args)
        reads += 1
        if reads == 3:
            owners[0].error = OSError("synthetic heartbeat failure during preflight")
        return result

    monkeypatch.setattr(service, "ProcessOwner", ObservedOwner)
    monkeypatch.setattr(service, "_history", failed_during_read)
    failed = run(h)
    assert failed["state"] == "TICK_FAILED" and failed["cycles_completed"] == 0
    assert "heartbeat failure during preflight" in failed["error"]
    assert reports(h) == [] and h.queue()["versions"][0]["latest_evaluation_id"] is None


def test_heartbeat_failure_during_committed_tick_is_not_reported_as_delivery_failure(h, monkeypatch):
    owners = []
    tick = service.lifecycle.thesis_monitor_tick

    class ObservedOwner(ProcessOwner):
        def __enter__(self):
            owners.append(self)
            return super().__enter__()

    def failed_during_tick(*args, **kwargs):
        result = tick(*args, **kwargs)
        owners[0].error = OSError("synthetic heartbeat failure during committed tick")
        return result

    monkeypatch.setattr(service, "ProcessOwner", ObservedOwner)
    monkeypatch.setattr(service.lifecycle, "thesis_monitor_tick", failed_during_tick)
    failed = run(h)
    assert failed["state"] == "TICK_FAILED" and failed["exit_code"] == 2
    assert failed["phase"] == "HEARTBEAT"
    assert failed["last_tick"]["processed_count"] == failed["reports_written"] == 1
    assert len(reports(h)) == 1 and not failed["interrupted_tick_may_have_committed"]


def test_capacity_exhaustion_with_due_work_stops_instead_of_waiting(h, monkeypatch):
    monkeypatch.setattr(service.lifecycle, "MAX_RECORDS", 2)
    result = run(h, max_cycles=3)
    assert result["state"] == "CAPACITY_EXHAUSTED" and result["exit_code"] == 4
    assert result["cycles_completed"] == 1 and result["committed_evaluation_count"] == 0
    assert result["last_tick"]["deferred_count"] == 1
    assert h.queue()["versions"][0]["latest_evaluation_id"] is None


def test_damaged_delivery_is_not_overwritten_or_allowed_to_hide_new_ticks(h):
    assert run(h)["state"] == "COMPLETED"
    path = reports(h)[0]
    path.write_bytes(b"corrupt existing delivery\xff")
    before = h.queue()
    failed = run(h)
    assert failed["state"] == "DELIVERY_FAILED" and failed["cycles_completed"] == 0
    assert "different or damaged" in failed["error"]
    assert path.read_bytes() == b"corrupt existing delivery\xff" and h.queue() == before


def test_oversized_existing_report_is_refused_before_reading(h, monkeypatch):
    run(h)
    path = reports(h)[0]
    path.write_bytes(b"x" * (service.MAX_REPORT_BYTES + 1))
    failed = run(h)
    assert failed["state"] == "DELIVERY_FAILED" and failed["cycles_completed"] == 0
    assert "bounded regular report" in failed["error"]


def symlink(target, link, *, directory=False):
    try:
        link.symlink_to(target, target_is_directory=directory)
    except OSError:
        pytest.skip("this host does not permit unprivileged symlinks")


def test_symlinked_report_cannot_write_or_read_its_target(h):
    run(h)
    path = reports(h)[0]
    path.unlink()
    victim = h.root.parent / "unrelated.txt"
    victim.write_bytes(b"do not modify")
    symlink(victim, path)
    before = h.queue()
    failed = run(h)
    assert failed["state"] == "DELIVERY_FAILED" and failed["cycles_completed"] == 0
    assert victim.read_bytes() == b"do not modify" and h.queue() == before


@pytest.mark.parametrize("kind", ["delivery", "owner", "evidence"])
def test_directory_symlinks_are_refused_before_watch_writes(h, kind):
    outside = h.root.parent / "outside"
    outside.mkdir()
    paths = {"delivery": h.root.parent / "reports", "owner": h.root / "processes", "evidence": h.root.parent / "linked-evidence"}
    symlink(outside, paths[kind], directory=True)
    evidence = paths[kind] if kind == "evidence" else h.evidence
    with pytest.raises(ValueError, match="links or junctions"):
        service.run_thesis_monitor(h.root, request(h), delivery_root=h.root.parent / "reports", evidence_root=evidence)
    assert list(outside.iterdir()) == [] and h.queue()["versions"][0]["latest_evaluation_id"] is None


def test_missing_journal_and_delivery_parent_fault_cannot_initialize_history(h):
    absent = h.root.parent / "missing"
    with pytest.raises(ValueError):
        service.run_thesis_monitor(absent, request(h), delivery_root=absent / "reports")
    assert not absent.exists()
    blocked = h.root.parent / "reports"
    blocked.write_text("existing unrelated file")
    failed = run(h)
    assert failed["state"] == "DELIVERY_FAILED" and failed["cycles_completed"] == 0
    assert blocked.read_text() == "existing unrelated file"
    assert h.queue()["versions"][0]["latest_evaluation_id"] is None


def test_history_read_budget_refuses_large_snapshot_without_mutation(h, monkeypatch):
    monkeypatch.setattr(service, "MAX_HISTORY_BYTES", 1)
    before = h.queue()
    with pytest.raises(ValueError, match="bounded delivery read scope"):
        run(h)
    assert h.queue() == before and not (h.root.parent / "reports").exists()
    assert not (h.root / "processes").exists()


def test_second_owner_cannot_evaluate_or_create_delivery_files(h):
    with ProcessOwner(h.root, "thesis-monitor-" + h.policy["id"], store="demo"):
        failed = run(h)
        assert failed["state"] == "TICK_FAILED" and failed["exit_code"] == 2
        assert failed["cycles_completed"] == 0 and not failed["ownership_acquired"]
        assert not (h.root.parent / "reports").exists()
    assert h.queue()["versions"][0]["latest_evaluation_id"] is None


@pytest.mark.parametrize("change", [
    {"max_cycles": True}, {"max_cycles": 0}, {"max_cycles": 10001}, {"max_cycles": 1.5},
    {"interval_seconds": True}, {"interval_seconds": 0}, {"interval_seconds": 3601},
    {"max_evaluations": 0}, {"max_evaluations": 33}, {"as_of": "2026-01-01T00:00:00Z"},
])
def test_invalid_watch_contract_does_not_create_outputs(h, change):
    with pytest.raises(ValueError):
        run(h, **change)
    assert not (h.root.parent / "reports").exists() and not (h.root / "processes").exists()
