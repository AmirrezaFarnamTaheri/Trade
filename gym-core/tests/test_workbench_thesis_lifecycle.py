"""CLI lifecycle receipts bind explicit evidence without creating missing sources."""
import json
from hashlib import sha256

import pytest

from gym.cli import main
from gym.services.thesis_lifecycle import MONITOR_SCHEMA, SCHEMA
from tests.test_thesis_lifecycle import Harness, policy, version
from tests.test_workbench_cli import write


def call(root, request, capsys, *extra):
    path = write(root.parent / "request.json", request)
    assert main(["workbench", "thesis-lifecycle", str(root), path, *extra]) == 0
    return json.loads(capsys.readouterr().out)


def register(root, capsys):
    rules = call(root, {"schema": SCHEMA, "action": "register_policy", "request_id": "cli-policy",
                        "policy": policy()}, capsys)
    declared = call(root, {"schema": SCHEMA, "action": "register_version", "request_id": "cli-version",
                           "policy_id": rules["event"]["id"], "version": version()}, capsys)
    assert declared["event"]["admitted"] and not declared["funded_authority"]
    return rules["event"]["id"], declared["event"]["id"]


def test_lifecycle_cli_uses_explicit_native_evidence_and_retries_original_receipt(tmp_path, monkeypatch, capsys):
    h = Harness(tmp_path, monkeypatch)
    policy_id, version_id = register(h.root, capsys)
    source = h.evidence / "research_protocol.sqlite3"
    original = sha256(source.read_bytes()).hexdigest()
    request = {"schema": SCHEMA, "action": "evaluate", "request_id": "cli-evaluate", "version_id": version_id}
    first = call(h.root, request, capsys, "--evidence-root", str(h.evidence))
    assert first["event"]["report"]["status"] == "HYPOTHETICAL_REVIEW"
    assert first["event"]["source_observation_ids"] == sorted(h.source_ids)
    repeated = call(h.root, request, capsys, "--evidence-root", str(h.evidence))
    assert repeated["idempotent"] and repeated["event"] == first["event"]
    queue = call(h.root, {"schema": SCHEMA, "action": "queue", "policy_id": policy_id,
                          "through": None, "as_of": None}, capsys)
    assert len(queue["queue_items"]) == 1 and not queue["eligible_for_research_reference"]
    assert not first["funded_authority"] and not first["order_submitted"]
    assert sha256(source.read_bytes()).hexdigest() == original


def test_lifecycle_cli_missing_evidence_records_abstention_without_initializing_source(tmp_path, monkeypatch, capsys):
    root = Harness(tmp_path, monkeypatch).root
    _, version_id = register(root, capsys)
    missing = tmp_path / "absent-evidence"
    result = call(root, {"schema": SCHEMA, "action": "evaluate", "request_id": "cli-missing",
                         "version_id": version_id}, capsys, "--evidence-root", str(missing))
    assert result["event"]["report"]["status"] == "ABSTAIN"
    assert not result["event"]["reference_gate"]["eligible_for_research_reference"]
    assert not missing.exists()


@pytest.mark.parametrize("extra,json_path", [([], False), (["--evidence-root", "never-opened"], False), ([], True)])
def test_lifecycle_cli_queue_cannot_create_missing_registry_or_take_json_path(tmp_path, capsys, extra, json_path):
    root = tmp_path / "absent-registry"
    body = {"schema": SCHEMA, "action": "queue", "policy_id": "0" * 64, "through": None, "as_of": None}
    if json_path:
        body["evidence_root"] = str(tmp_path / "never-opened")
    request = write(tmp_path / "queue.json", body)
    assert main(["workbench", "thesis-lifecycle", str(root), request, *extra]) == 2
    assert capsys.readouterr().err
    assert not root.exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["queue.json"]


def test_monitor_cli_records_one_due_native_evaluation_and_reuses_history(tmp_path, monkeypatch, capsys):
    h = Harness(tmp_path, monkeypatch)
    policy_id, version_id = register(h.root, capsys)
    request = write(tmp_path / "monitor.json", {"schema": MONITOR_SCHEMA,
                                              "policy_id": policy_id, "max_evaluations": 1})
    args = ["workbench", "thesis-monitor", str(h.root), request, "--evidence-root", str(h.evidence)]
    assert main(args) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["processed_count"] == 1 and first["evaluations"][0]["version_id"] == version_id
    assert not first["funded_authority"]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["processed_count"] == 0


def test_watch_cli_delivers_committed_evaluations_and_retries_report_identity(tmp_path, monkeypatch, capsys):
    from gym.services.thesis_monitor_watch import SCHEMA as WATCH_SCHEMA

    h = Harness(tmp_path, monkeypatch)
    policy_id, _ = register(h.root, capsys)
    delivery = tmp_path / "delivered"
    request = write(tmp_path / "watch.json", {"schema": WATCH_SCHEMA, "policy_id": policy_id,
                                              "max_evaluations": 1, "interval_seconds": 1, "max_cycles": 1})
    args = ["workbench", "thesis-monitor-watch", str(h.root), request,
            "--evidence-root", str(h.evidence), "--delivery-root", str(delivery)]
    assert main(args) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["committed_evaluation_count"] == first["reports_written"] == 1
    reports = {path.name: path.read_bytes() for path in delivery.glob("*.json")}
    assert len(reports) == 1 and not first["funded_authority"]
    assert main(args) == 0
    second = json.loads(capsys.readouterr().out)
    assert second["committed_evaluation_count"] == second["reports_written"] == 0
    assert {path.name: path.read_bytes() for path in delivery.glob("*.json")} == reports


def test_watch_cli_returns_delivery_failure_without_losing_committed_tick(tmp_path, monkeypatch, capsys):
    from gym.services import thesis_monitor_watch as watch

    h = Harness(tmp_path, monkeypatch)
    policy_id, _ = register(h.root, capsys)
    delivery = tmp_path / "delivered"
    request = write(tmp_path / "watch.json", {"schema": watch.SCHEMA, "policy_id": policy_id,
                                              "max_evaluations": 1, "interval_seconds": 1, "max_cycles": 1})
    args = ["workbench", "thesis-monitor-watch", str(h.root), request,
            "--evidence-root", str(h.evidence), "--delivery-root", str(delivery)]
    original = watch._publish

    def full_disk(*_):
        raise OSError("injected full delivery disk")

    monkeypatch.setattr(watch, "_publish", full_disk)
    assert main(args) == 3
    failed = json.loads(capsys.readouterr().out)
    assert failed["state"] == "DELIVERY_FAILED" and failed["last_tick"]["processed_count"] == 1
    monkeypatch.setattr(watch, "_publish", original)
    assert main(args) == 0
    recovered = json.loads(capsys.readouterr().out)
    assert recovered["startup_reports_recovered"] == 1 and recovered["last_tick"]["processed_count"] == 0
