"""Saved controller/review receipts remain historical, scoped and read-only in the desk."""

from datetime import timedelta

import pytest

from gym.domain.model import iso
from gym.services import paper_workspace as desk
from gym.services import paper_workspace_activity as activity
from gym.services import persistent_paper as accounts
from gym.services import portfolio_evidence_review as reviews
from tests.test_paper_controller import run as run_controller
from tests.test_paper_controller import setup as controller_setup
from tests.test_paper_workspace import events, request
from tests.test_persistent_paper import decision
from tests.test_portfolio_evidence_review import setup as review_setup


def test_workspace_binds_controller_completion_to_native_history_without_claiming_liveness(tmp_path, monkeypatch):
    root, _, plan, _, _ = controller_setup(tmp_path, monkeypatch)
    plan["max_cycles"] = 1
    completed = run_controller(root, plan, tmp_path)
    native = accounts.read_paper_account(root, "case-1")
    before = events(root)
    recorded = desk.paper_workspace(root, request())["accounts"][0]["controller_activity"]
    controller, = recorded["controllers"]
    assert controller["latest_cycle"]["native_state_id"] == native["state_id"]
    assert controller["latest_cycle"]["state"] == completed["state"] == "COMPLETED"
    assert controller["next_sequence"] == 2
    assert controller["process_liveness"] == "NOT_INFERRED_FROM_RECEIPTS"
    assert not recorded["older_controllers_omitted"]
    assert events(root) == before

    original = activity.controllers.result_summary

    def wrong_native(*args):
        return {**original(*args), "native_state_id": "0" * 64}

    monkeypatch.setattr(activity.controllers, "result_summary", wrong_native)
    with pytest.raises(ValueError, match="canonical account history"):
        desk.paper_workspace(root, request())
    assert events(root) == before


def test_workspace_retains_old_review_exposure_and_routing_after_account_advances(tmp_path, monkeypatch):
    root, evidence, _, value, clock, _, _ = review_setup(tmp_path, monkeypatch)
    reviewed = reviews.assess_portfolio_evidence(root, value, evidence_root=evidence)
    clock["at"] += timedelta(seconds=20)
    continuation = decision()
    continuation["as_of"] = iso(clock["at"])
    continuation["markets"][0].update(observed_at=iso(clock["at"]), available_at=iso(clock["at"]))
    accounts.persistent_paper_decision(root, continuation, evidence_root=evidence)
    before = events(root)
    monkeypatch.setattr(reviews, "capture_review_sources", lambda *_args: pytest.fail("reassessed saved evidence"))
    recorded = desk.paper_workspace(root, request())["accounts"][0]["latest_portfolio_review"]
    assert recorded["record_id"] == reviewed["record_id"]
    assert recorded["account_revision"] == 1 and not recorded["matches_current_revision"]
    assert recorded["items"][0]["gross_exposure_share"] == "1/11"
    assert recorded["routing"] == reviewed["report"]["routing"]
    assert recorded["as_of"] == value["as_of"]
    assert not recorded["review_performed"] and not recorded["source_rechecked_at_workspace_read"]
    assert events(root) == before
