"""Independent canonical reserve witnesses: no invented payment or hidden release."""

import copy
from fractions import Fraction

import pytest

from gym.services import persistent_paper as workflow
from gym.services.trading.workflow_oms import WorkflowOMS
from tests.support import START
from tests.test_decision_workflow import proposal, source_fixture
from tests.test_persistent_paper import decision, opening
from tests.test_persistent_paper_treasury import treasury


def _hold(report):
    return sum(int(row["quanta"]) for row in report["account"]["balances"]
               if (row["asset"], row["class"], row["sub_key"]) ==
               ("USDT", "RESERVATION_HOLD", "paper-treasury-reserve"))


def test_all_cash_reserved_still_permits_existing_inventory_reduction(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "now_utc", lambda: START)
    source_fixture(tmp_path / "evidence")
    declared = opening()
    declared.update(treasury={"minimum_buffer": "1000", "liabilities": []},
                    opening_positions=[{"symbol": "BTCUSDT", "quantity": "1.00000001", "cost_basis_quote": "75.000001"}])
    root = tmp_path / "account"
    initial = workflow.initialize_paper_account(root, declared)
    assert _hold(initial["report"]) == 1000000000
    value = decision()
    value["mandate"].update(max_gross_weight="1", max_order_quote="2000", max_total_notional="2000")
    value["proposals"] = [{**proposal(), "target_weight": "0"}]
    result = workflow.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")
    assert result["report"]["orders"][0]["side"] == "SELL"
    assert _hold(result["report"]) == 1000000000
    assert result["report"]["treasury_payments_executed"] is False
    assert Fraction(result["report"]["attribution"]["closing_nav"]) == Fraction(1098900999, 1000000)
    assert result["report"]["account"]["lots"][0]["cost_basis_quanta"] == 0


def test_treasury_remains_authoritative_across_private_fill_interruption(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "now_utc", lambda: START)
    source_fixture(tmp_path / "evidence")
    root = tmp_path / "account"
    initial = workflow.initialize_paper_account(root, {**opening(), "treasury": treasury()})
    value = decision()
    value["simulation"] = "UNKNOWN_DELIVERY_LATE_FILL"
    value["proposals"] = [proposal()]
    original = WorkflowOMS.fill
    interrupted = False

    def fail_after_fill(*args, **kwargs):
        nonlocal interrupted
        result = original(*args, **kwargs)
        if not interrupted:
            interrupted = True
            raise KeyboardInterrupt("independent reserved-account partial-fill fault")
        return result

    monkeypatch.setattr(WorkflowOMS, "fill", fail_after_fill)
    with pytest.raises(KeyboardInterrupt):
        workflow.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")
    assert workflow.read_paper_account(root, "case-1") == initial
    assert _hold(initial["report"]) == 300000000
    result = workflow.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")
    assert _hold(result["report"]) == 300000000
    assert result["report"]["unresolved_order_holds"] == []
    assert result["report"]["treasury_payments_executed"] is False
    assert workflow.persistent_paper_decision(root, copy.deepcopy(value), evidence_root=tmp_path / "evidence") == result


def test_abstention_preserves_exact_named_reserve_and_does_not_claim_payment(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "now_utc", lambda: START)
    source_fixture(tmp_path / "evidence", uses=("RESEARCH_READ", "STORE", "DISPLAY"))
    root = tmp_path / "account"
    initial = workflow.initialize_paper_account(root, {**opening(), "treasury": treasury()})
    value = decision()
    value["proposals"] = [proposal()]
    result = workflow.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")
    assert result["report"]["status"] == "ABSTAIN"
    assert result["report"]["account"] == initial["report"]["account"]
    assert result["report"]["financial_journal"] == initial["report"]["financial_journal"]
    assert _hold(result["report"]) == 300000000
    assert result["report"]["treasury_payments_executed"] is False
