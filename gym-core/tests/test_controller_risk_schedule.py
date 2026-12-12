"""Declared policy windows advance before new source work, never during recovery."""

import copy
from dataclasses import replace
from datetime import timedelta
from fractions import Fraction

import pytest

from gym.domain.model import iso
from gym.domain.paper_controller import validate_plan
from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
from gym.domain.spot_risk import SpotGrossRiskPolicy, illustrative_spot_stresses
from gym.services import paper_controller, paper_financial_actions, persistent_paper
from gym.services.paper_controller_inputs import publish_controller_input
from gym.services.persistent_paper_snapshots import account_scope
from tests.support import START
from tests.test_paper_controller import run, setup
from tests.test_paper_controller_contracts import envelope, plan


def policies():
    marks = {"BTC": Fraction(100)}
    risk = SpotGrossRiskPolicy("USDT", marks, Fraction(0), illustrative_spot_stresses(marks, "USDT"))
    first = PortfolioRiskMandate("scheduled-first", (account_scope("case-1"),), risk, START,
                                 START + timedelta(seconds=10), "declared-marks-1", "declared-rights-1")
    second = replace(first, mandate_id="scheduled-next", supersedes=first.mandate_id,
                     valid_from=START + timedelta(seconds=10), expires_at=START + timedelta(minutes=1),
                     marks_evidence_ref="declared-marks-2", rights_evidence_ref="declared-rights-2")
    return first, second


def managed(value):
    return {**value, "schema": "tradinggym-paper-controller/3", "risk_schedule": [row.body() for row in policies()]}


def test_schedule_contract_pins_scope_chain_and_windows():
    value = managed(plan())
    assert validate_plan(value, "demo") == value
    for change in (lambda x: x.update(risk_schedule=[]), lambda x: x["risk_schedule"][1].update(supersedes=None),
                   lambda x: x["risk_schedule"][0]["scopes"][0].__setitem__(2, "other"),
                   lambda x: x["risk_schedule"].reverse(), lambda x: x["risk_schedule"][1].update(mandate_id="scheduled-first"),
                   lambda x: x["risk_schedule"][1].update(valid_from=iso(START + timedelta(seconds=5)))):
        bad = copy.deepcopy(value)
        change(bad)
        with pytest.raises(ValueError):
            validate_plan(bad, "demo")


def setup_managed(tmp_path, monkeypatch):
    root, initial, value, clock, inline = setup(tmp_path, monkeypatch)
    for module in (paper_controller, paper_financial_actions):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    return root, initial, managed(value), clock, inline


def test_controller_enrolls_and_renews_exact_policy_before_fresh_cycles(tmp_path, monkeypatch):
    root, _, value, clock, _ = setup_managed(tmp_path, monkeypatch)
    first, second = policies()
    outcome = run(root, value, tmp_path)
    assert outcome["state"] == "PAUSED_CYCLE_BUDGET"
    assert outcome["risk_policy"]["mandate_id"] == first.mandate_id
    after = persistent_paper.read_paper_account(root, "case-1")
    assert after["revision"] == 3
    assert after["report"]["account"]["portfolio_risk_mandate"] == first.body()
    assert after["report"]["orders"][0]["registered_portfolio_risk"]["allowed"] is False
    clock[0] = second.valid_from
    source = envelope(2)
    source["produced_at"] = source["decision"]["as_of"] = iso(clock[0])
    source["decision"]["markets"][0].update(observed_at=iso(clock[0]), available_at=iso(clock[0]))
    publish_controller_input(tmp_path / "inbox", source)
    outcome = run(root, value, tmp_path)
    assert outcome["state"] == "COMPLETED"
    assert outcome["risk_policy"]["mandate_id"] == second.mandate_id
    final = persistent_paper.read_paper_account(root, "case-1")
    assert final["revision"] == 5
    assert final["report"]["account"]["portfolio_risk_mandate"] == second.body()
    clock[0] = second.expires_at
    recovered = run(root, value, tmp_path)
    assert recovered["state"] == "COMPLETED" and recovered["workers_started"] == 0
    assert persistent_paper.read_paper_account(root, "case-1") == final


def test_expired_schedule_does_not_consume_input_or_financial_revision(tmp_path, monkeypatch):
    root, initial, value, clock, _ = setup_managed(tmp_path, monkeypatch)
    clock[0] = policies()[-1].expires_at
    outcome = run(root, value, tmp_path)
    assert outcome["state"] == "PAUSED_RISK_POLICY_WINDOW"
    assert outcome["workers_started"] == outcome["new_cycles"] == 0
    assert persistent_paper.read_paper_account(root, "case-1") == initial


def test_no_skipping_missing_predecessor_or_replacing_external_policy(tmp_path, monkeypatch):
    root, initial, value, clock, _ = setup_managed(tmp_path, monkeypatch)
    clock[0] = policies()[1].valid_from
    outcome = run(root, value, tmp_path)
    assert outcome["state"] == "RUN_FAILED"
    assert "predecessor" in outcome["error"]
    assert persistent_paper.read_paper_account(root, "case-1") == initial
    from tests.test_persistent_financial_actions import instruction
    clock[0] = START
    external = replace(policies()[0], mandate_id="manual-policy")
    declaration = instruction(START, 1, "REGISTER_PORTFOLIO_RISK", external.body(), "manual", "case-1")
    declaration.update(owner_id=initial["owner_id"], mandate_id=initial["mandate_id"])
    enrolled = paper_financial_actions.apply_paper_financial_action(root, declaration)
    outcome = run(root, value, tmp_path)
    assert outcome["state"] == "RUN_FAILED" and "predecessor" in outcome["error"]
    assert persistent_paper.read_paper_account(root, "case-1") == enrolled


def test_stale_source_cannot_borrow_a_newly_enrolled_policy(tmp_path, monkeypatch):
    root, _, value, clock, _ = setup_managed(tmp_path, monkeypatch)
    value["max_cycles"] = 1
    clock[0] = START + timedelta(seconds=1)
    outcome = run(root, value, tmp_path)
    assert outcome["state"] == "COMPLETED"
    assert outcome["cycles"][0]["state"] == "REFUSED_NO_NATIVE_EFFECT"
    # Policy publication itself is a distinct, declared financial action, not a trade.
    current = persistent_paper.read_paper_account(root, "case-1")
    assert current["revision"] == 2
    assert current["report"]["operation"]["type"] == "REGISTER_PORTFOLIO_RISK"


def test_policy_commit_survives_failure_before_acquisition_without_duplicate_enrollment(tmp_path, monkeypatch):
    root, _, value, _, _ = setup_managed(tmp_path, monkeypatch)
    value["max_cycles"] = 1
    real = paper_controller.ensure_scheduled_risk

    def lose_ack(*args, **kwargs):
        real(*args, **kwargs)
        raise OSError("risk acknowledgement lost")

    with monkeypatch.context() as broken:
        broken.setattr(paper_controller, "ensure_scheduled_risk", lose_ack)
        failed = run(root, value, tmp_path)
        assert failed["state"] == "RUN_FAILED" and failed["new_cycles"] == 0
    applied = persistent_paper.read_paper_account(root, "case-1")
    assert applied["revision"] == 2
    result = run(root, value, tmp_path)
    assert result["state"] == "COMPLETED" and result["risk_policy"]["applied"] is False
    assert persistent_paper.read_paper_account(root, "case-1")["revision"] == 3
