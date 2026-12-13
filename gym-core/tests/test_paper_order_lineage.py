"""A coherently hash-bound request must match an actual new native fill."""

import copy

import pytest

from gym.domain.strategy import digest
from gym.services import paper_order_actions, persistent_paper
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.paper_order_records import action_identity
from tests.test_paper_order_actions import admission, setup, submit


def test_forged_fill_cannot_charge_old_native_economics_under_a_new_request(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    filled, _ = submit(tmp_path, clock, opened, {"type": "FILL", "order_id": opened["pending_order_ids"][0],
        "quantity_quanta": 100000000})
    with ExperimentRegistry(root, store="demo") as registry:
        previous = registry.read(filled["state_id"])
        original = registry.read(previous["parent"])
        forged = {key: copy.deepcopy(value) for key, value in original.items()
                  if key not in ("id", "kind", "parent", "store", "recorded_at", "events")}
        request = forged["request"]
        request.update(request_id="forged-new-fill", expected_account_revision=previous["revision"])
        request["operation"]["quantity_quanta"] = 200000000
        request["evidence"]["observation_id"] = "forged-new-fill"
        forged["pinned_sources"]["evidence"] = copy.deepcopy(request["evidence"])
        forged.update(request_id=request["request_id"], previous_state_id=previous["id"],
            previous_revision=previous["revision"], previous_financial_head=previous["financial_journal_snapshot"]["head"],
            request_sha256=action_identity(request, None, "demo"), inputs_sha256=digest(forged["pinned_sources"]))
        report = copy.deepcopy(previous["report"])
        report.update(operation=request["operation"], request_sha256=forged["request_sha256"], inputs_sha256=forged["inputs_sha256"])
        registry.conn.execute("BEGIN IMMEDIATE")
        registered = registry.append("EXPERIMENT", previous["id"], forged)
        persistent_paper._append_state(registry, registered["id"], previous["opening_declaration"], previous,
            report, previous["financial_journal_snapshot"], request["request_id"], decision_as_of=request["as_of"])
        registry.conn.commit()
    with pytest.raises(ValueError):
        persistent_paper.read_paper_account(root, "case-1")


def test_later_duplicate_admission_quarantines_current_but_preserves_historical_fill(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    filled, request = submit(tmp_path, clock, opened, {"type": "FILL", "order_id": opened["pending_order_ids"][0],
        "quantity_quanta": 100000000})
    with ExperimentRegistry(root, store="demo") as registry:
        state = registry.read(opened["state_id"])
        origin = registry.read(state["parent"])
        forged = {key: copy.deepcopy(value) for key, value in origin.items()
                  if key not in ("id", "kind", "parent", "store", "recorded_at", "events")}
        forged["request_id"] = "later-inconsistent-origin"
        registry.append("EXPERIMENT", filled["state_id"], forged)
    with pytest.raises(ValueError):
        persistent_paper.read_paper_account(root, "case-1")
    assert paper_order_actions.apply_paper_order_action(root, request) == filled
