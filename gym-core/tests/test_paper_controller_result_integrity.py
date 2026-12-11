"""Correct content hashes cannot substitute for canonical operation lineage."""

import copy
from datetime import timedelta

import pytest

from gym.domain.market_models import instant
from gym.domain.model import iso
from gym.domain.strategy import digest
from gym.services import paper_controller_cycle as cycles
from gym.services import paper_controller_records as records
from gym.services.experiment_registry import ExperimentRegistry
from tests.test_paper_controller import run, setup


def unresolved_publication(tmp_path, monkeypatch):
    root, initial, value, clock, _ = setup(tmp_path, monkeypatch)
    value["max_cycles"] = 1
    captured = {"clock": clock}

    def unavailable(_registry, _plan, cycle, report):
        captured.update(cycle=cycle, report=copy.deepcopy(report))
        raise OSError("controller receipt publication unavailable")

    with monkeypatch.context() as failure:
        failure.setattr(cycles, "_finish", unavailable)
        assert run(root, value, tmp_path)["state"] == "RUN_FAILED"
    return root, initial, value, captured


@pytest.mark.parametrize("corruption", ["controller_id", "account_id", "native_request_id", "native_revision",
    "native_status", "missing_native_identity", "borrowed_native_state", "consumed_signal_ids", "signal_trace"])
def test_correctly_hashed_controller_results_must_bind_the_actual_native_operation(tmp_path, monkeypatch, corruption):
    root, initial, value, captured = unresolved_publication(tmp_path, monkeypatch)
    report, cycle = captured["report"], captured["cycle"]
    body = {"family": records.FAMILY, "record_type": "RESULT", "controller_id": value["controller_id"],
            "account_id": value["account_id"]}
    if corruption in ("controller_id", "account_id"):
        body[corruption] = "foreign-identity"
    elif corruption == "missing_native_identity":
        del report["native_state_id"]
    elif corruption == "borrowed_native_state":
        report.update(native_state_id=initial["state_id"], native_report_sha256=initial["report_sha256"],
                      native_request_id=initial["request_id"], native_revision=initial["revision"], native_status="INITIALIZED")
    elif corruption == "consumed_signal_ids":
        report[corruption] = ["not-a-canonical-fill"]
    elif corruption == "signal_trace":
        report[corruption] = [{"signal_id": "unrelated"}]
    else:
        report[corruption] = 77 if corruption == "native_revision" else "unrelated-native-operation"
    with ExperimentRegistry(root, store="demo") as registry:
        registry.append("RESEARCH_NOTES", cycle["id"], {**body, "report": report, "report_sha256": digest(report)})
    with pytest.raises(ValueError):
        records.read_paper_controller(root, value["controller_id"])
    with pytest.raises(ValueError):
        cycles.saved_controller_cycle(root, cycle["id"])
    with pytest.raises(ValueError):
        cycles.execute_controller_cycle(root, cycle["id"])


def test_borrowing_a_legitimate_manual_decision_cannot_satisfy_controller_completion(tmp_path, monkeypatch):
    from gym.services import persistent_paper
    from tests.test_persistent_paper import decision

    root, _, value, captured = unresolved_publication(tmp_path, monkeypatch)
    current = persistent_paper.read_paper_account(root, "case-1")
    at = instant(current["report"]["account"]["journal_through"]) + timedelta(seconds=1)
    captured["clock"][0] = at
    manual = decision()
    manual.update(request_id="legitimate-manual-operation", expected_account_revision=2,
                  as_of=iso(at), expires_at=iso(at + timedelta(minutes=5)))
    manual["markets"][0].update(observed_at=iso(at), available_at=iso(at))
    native = persistent_paper.persistent_paper_decision(root, manual, evidence_root=tmp_path / "evidence")
    report = captured["report"]
    report.update(native_state_id=native["state_id"], native_report_sha256=native["report_sha256"],
        native_request_id=native["request_id"], native_revision=native["revision"], native_status=native["report"]["status"])
    with ExperimentRegistry(root, store="demo") as registry:
        registry.append("RESEARCH_NOTES", captured["cycle"]["id"], {"family": records.FAMILY,
            "record_type": "RESULT", "controller_id": value["controller_id"], "account_id": value["account_id"],
            "report": report, "report_sha256": digest(report)})
    with pytest.raises(ValueError, match="prepared native operation"):
        records.read_paper_controller(root, value["controller_id"])


@pytest.mark.parametrize("state", ["REFUSED_NO_NATIVE_EFFECT", "BLOCKED_ROLLING_BUDGET"])
def test_noncompleted_receipt_cannot_hide_a_registered_canonical_effect(tmp_path, monkeypatch, state):
    root, _, value, captured = unresolved_publication(tmp_path, monkeypatch)
    report = {"state": state, "reason": "incorrect terminal receipt"}
    with ExperimentRegistry(root, store="demo") as registry:
        registry.append("RESEARCH_NOTES", captured["cycle"]["id"], {"family": records.FAMILY,
            "record_type": "RESULT", "controller_id": value["controller_id"], "account_id": value["account_id"],
            "report": report, "report_sha256": digest(report)})
    with pytest.raises(ValueError, match="hide a registered native operation"):
        records.read_paper_controller(root, value["controller_id"])
