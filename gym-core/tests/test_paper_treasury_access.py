"""Explicit action access facts restrict subsequent trading without observational mutation."""

from datetime import timedelta

import pytest

from gym.domain.paper_treasury_transition import plan_treasury_transition
from gym.domain.strategy import digest
from gym.services import paper_treasury_actions as actions
from gym.services import persistent_paper
from gym.services.experiment_registry import ExperimentRegistry
from tests.support import START
from tests.test_decision_workflow import source_fixture
from tests.test_paper_treasury_actions import operation, records, setup
from tests.test_paper_treasury_actions_contract import acknowledge, initiation
from tests.test_persistent_paper import decision
from tests.test_persistent_paper_treasury import treasury


@pytest.mark.parametrize("status", ["FROZEN", "UNCONFIRMED_DEPOSIT"])
def test_action_access_refuses_trade_before_registration_until_explicit_refresh(tmp_path, monkeypatch, status):
    root, clock, _ = setup(tmp_path, monkeypatch)
    source_fixture(tmp_path / "evidence")
    value = operation(clock, 1, {"type": "SET_RESERVE", "treasury": treasury(), "reason_ref": "access-observation"})
    value["facts"]["status"] = status
    restricted = actions.apply_paper_treasury_action(root, value)
    assert restricted["treasury"]["access"]["facts"]["status"] == status
    trade = decision()
    trade.update(expected_account_revision=2, as_of=clock[0].isoformat())
    trade["proposals"] = []
    with pytest.raises(ValueError, match="access unavailable"):
        persistent_paper.persistent_paper_decision(root, trade, evidence_root=tmp_path / "evidence")
    assert len(records(root)) == 3
    refreshed = actions.apply_paper_treasury_action(root, operation(clock, 2,
        {"type": "SET_RESERVE", "treasury": treasury(), "reason_ref": "fresh-active-access"}))
    trade.update(expected_account_revision=3, as_of=clock[0].isoformat())
    allowed = persistent_paper.persistent_paper_decision(root, trade, evidence_root=tmp_path / "evidence")
    assert allowed["report"]["status"] == "NO_ACTION"
    assert allowed["treasury"] == refreshed["treasury"]


def test_access_validity_is_bounded_by_facts_age_and_not_reopened_by_old_retry(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    source_fixture(tmp_path / "evidence")
    value = operation(clock, 1, {"type": "SET_RESERVE", "treasury": treasury(), "reason_ref": "bounded-access"})
    value["max_fact_age_seconds"] = 1
    saved = actions.apply_paper_treasury_action(root, value)
    clock[0] += timedelta(seconds=1)
    trade = decision()
    trade.update(expected_account_revision=2, as_of=clock[0].isoformat())
    trade["proposals"] = []
    with pytest.raises(ValueError, match="access declaration expired"):
        persistent_paper.persistent_paper_decision(root, trade, evidence_root=tmp_path / "evidence")
    assert actions.apply_paper_treasury_action(root, value) == saved
    assert len(records(root)) == 3


def test_withdrawal_halt_still_allows_trading_but_refuses_new_outbound_instruction(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    source_fixture(tmp_path / "evidence")
    value = operation(clock, 1, {"type": "SET_RESERVE", "treasury": treasury(), "reason_ref": "withdrawal-halt"})
    value["facts"]["status"] = "WITHDRAWAL_HALTED"
    actions.apply_paper_treasury_action(root, value)
    trade = decision()
    trade.update(expected_account_revision=2, as_of=clock[0].isoformat())
    trade["proposals"] = []
    result = persistent_paper.persistent_paper_decision(root, trade, evidence_root=tmp_path / "evidence")
    assert result["report"]["status"] == "NO_ACTION"
    move = operation(clock, 2, initiation("TRANSFER_INITIATE"), revision=3)
    move["facts"]["status"] = "WITHDRAWAL_HALTED"
    with pytest.raises(ValueError, match="active unexpired"):
        actions.apply_paper_treasury_action(root, move)


def test_pre_access_action_registration_remains_readable_and_does_not_invent_access(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    value = operation(clock, 1, initiation())
    with ExperimentRegistry(root, store="demo") as registry:
        previous = persistent_paper._history(registry, "case-1")[-1]
        planned, _ = plan_treasury_transition(previous, value, initiated_at=clock[0].isoformat())
        registry.conn.execute("BEGIN IMMEDIATE")
        registration = registry.append("EXPERIMENT", previous["id"], {
            "family": persistent_paper.FAMILY, "record_type": "TREASURY_ACTION", "account_id": "case-1",
            "request_id": value["request_id"], "request": value,
            "request_sha256": digest({"request": value, "store": "demo"}), "consumed_at": clock[0].isoformat(),
            "previous_state_id": previous["id"], "previous_revision": 1,
            "planned_treasury_sha256": digest(planned), "source_identity": actions._engine_identity(), "funded_authority": False})
        record = actions._publish(registry, registration)
        registry.conn.commit()
    assert "access" not in record["treasury_state"]
    saved = actions.apply_paper_treasury_action(root, value)
    assert "access" not in saved["treasury"]
    clock[0] = START - timedelta(days=1)
    assert actions.apply_paper_treasury_action(root, value) == saved
    assert persistent_paper.read_paper_account(root, "case-1") == saved


def test_stale_acknowledgement_access_can_drain_principal_without_reopening_trading(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    first = operation(clock, 1, initiation())
    actions.apply_paper_treasury_action(root, first)
    freeze = operation(clock, 2, {"type": "SET_RESERVE", "treasury": treasury(), "reason_ref": "freeze"})
    freeze["facts"]["status"] = "FROZEN"
    frozen = actions.apply_paper_treasury_action(root, freeze)
    value = operation(clock, 3, acknowledge())
    value["facts"] = first["facts"]
    settled = actions.apply_paper_treasury_action(root, value)
    assert not settled["pending_treasury_movements"]
    assert settled["treasury"]["access"] == frozen["treasury"]["access"]
    trade = decision()
    trade.update(expected_account_revision=4, as_of=clock[0].isoformat())
    with pytest.raises(ValueError, match="access unavailable"):
        persistent_paper.persistent_paper_decision(root, trade, evidence_root=tmp_path / "absent")


def test_equal_vintage_conflicts_are_refused_and_identical_facts_do_not_extend_validity(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    first = operation(clock, 1, {"type": "SET_RESERVE", "treasury": treasury(), "reason_ref": "short-validity"})
    first["max_fact_age_seconds"] = 1
    initial = actions.apply_paper_treasury_action(root, first)
    next_request = operation(clock, 2, {"type": "SET_RESERVE", "treasury": treasury(), "reason_ref": "different-request"})
    next_request["facts"] = {**first["facts"], "status": "FROZEN"}
    with pytest.raises(ValueError, match="same-vintage"):
        actions.apply_paper_treasury_action(root, next_request)
    next_request["facts"] = first["facts"]
    reaffirmed = actions.apply_paper_treasury_action(root, next_request)
    assert reaffirmed["treasury"]["access"]["valid_until"] == initial["treasury"]["access"]["valid_until"]
    trade = decision()
    trade.update(expected_account_revision=3, as_of=clock[0].isoformat())
    with pytest.raises(ValueError, match="access declaration expired"):
        persistent_paper.persistent_paper_decision(root, trade, evidence_root=tmp_path / "absent")
