"""Independent bridge provenance, historical recovery and allocation-signal boundary."""

import copy
from datetime import timedelta

import pytest

from gym.domain.model import parse_ts
from gym.services import autonomous_paper_bridge as bridge
from gym.services import persistent_paper as accounts
from gym.services.trading.workflow_oms import WorkflowOMS
from tests.support import START
from tests.test_autonomous_paper_bridge import bridge_fixture


def test_bridge_verifies_actual_frozen_source_bytes_before_account_registration(tmp_path, monkeypatch):
    _, native, initial, run = bridge_fixture(tmp_path, monkeypatch)
    frozen = tmp_path / "autonomous" / native["report"]["source"]["artifact"]
    frozen.write_bytes(b"independent source corruption witness")
    with pytest.raises(ValueError, match="missing or changed"):
        run()
    assert accounts.read_paper_account(tmp_path / "account", "case-1") == initial


def test_ready_policy_allocation_is_explicitly_distinct_from_strategy_order_signals(tmp_path, monkeypatch):
    value, native, _, run = bridge_fixture(tmp_path, monkeypatch)
    output = native["report"]["accounts"][0]
    target = next(row for row in output["targets"] if row["status"] == "READY")
    first_intent = min(parse_ts(row["decision_at"]) for row in output["generated_intents"])
    assert parse_ts(target["at"]) < first_intent
    assert not [row for row in output["generated_intents"] if row["decision_at"] == target["at"]]
    value["source"]["target_at"] = target["at"]
    result = run()
    assert result["report"]["orders"]
    assert result["report"]["proposal_basis"] == "AUTONOMOUS_POLICY_ALLOCATION_NOT_COPIED_ORDER_SIGNALS"
    selected = result["report"]["automation_source"]
    assert selected["selected_target"] == target
    assert selected["native_fills_imported"] is selected["native_balances_imported"] is False
    misleading = copy.deepcopy(value)
    misleading["mapping"]["target_semantics"] = "STRATEGY_GATED_ORDER_SIGNAL"
    with pytest.raises(ValueError, match="explicit source-venue"):
        bridge.autonomous_paper_account_bridge(tmp_path / "account", misleading,
            autonomous_root=tmp_path / "autonomous", evidence_root=tmp_path / "evidence")


def test_registered_bridge_recovers_frozen_evidence_after_private_partial_fill(tmp_path, monkeypatch):
    value, _, initial, run = bridge_fixture(tmp_path, monkeypatch)
    value["simulation"] = "UNKNOWN_DELIVERY_LATE_FILL"
    original = WorkflowOMS.fill
    interrupted = False

    def interrupt(*args, **kwargs):
        nonlocal interrupted
        outcome = original(*args, **kwargs)
        if not interrupted:
            interrupted = True
            raise KeyboardInterrupt("independent bridge partial-fill interruption")
        return outcome

    monkeypatch.setattr(WorkflowOMS, "fill", interrupt)
    with pytest.raises(KeyboardInterrupt):
        run()
    assert accounts.read_paper_account(tmp_path / "account", "case-1") == initial
    (tmp_path / "source" / "market.db").unlink()
    (tmp_path / "evidence" / "research_protocol.sqlite3").unlink()
    monkeypatch.setattr(bridge, "now_utc", lambda: START + timedelta(hours=2))
    recovered = run()
    assert recovered["revision"] == 2
    assert recovered["report"]["freshness_scope"] == "AT_REGISTRATION_ONLY_RETRIES_ARE_HISTORICAL"
    assert recovered["report"]["treasury_reserve_quanta"] == 300000000
    assert recovered["report"]["unresolved_order_holds"] == []
    assert run() == recovered
    assert accounts.read_paper_account(tmp_path / "account", "case-1") == recovered
