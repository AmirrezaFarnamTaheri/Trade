"""Declared treasury cash stays in canonical holds throughout paper continuation."""

import copy
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction

import pytest

from gym.domain.persistent_paper import (
    TREASURY_HOLD,
    treasury_reserve,
    validate_opening,
)
from gym.services import persistent_paper as workflow
from tests.support import START
from tests.test_decision_workflow import proposal, source_fixture
from tests.test_persistent_paper import decision, opening


def treasury():
    return {"minimum_buffer": "100", "liabilities": [{"liability_id": "due-1", "amount": "200",
            "due_at": (START + timedelta(minutes=15)).isoformat(), "priority": 0, "evidence_ref": "declared:due-1"}]}


def reserve_in(report):
    return sum(int(row["quanta"]) for row in report["account"]["balances"]
               if (row["asset"], row["class"], row["sub_key"]) == ("USDT", "RESERVATION_HOLD", TREASURY_HOLD))


def test_exact_treasury_contract_cannot_overdraw_opening_cash_or_drop_liabilities():
    value = {**opening(), "treasury": treasury()}
    validate_opening(value)
    assert treasury_reserve(value) == 300000000
    for mutate in (lambda x: x.update(opening_cash="299.999999"),
                   lambda x: x["treasury"]["liabilities"].append(copy.deepcopy(x["treasury"]["liabilities"][0])),
                   lambda x: x["treasury"].update(minimum_buffer="0.0000001"),
                   lambda x: x["treasury"]["liabilities"][0].update(priority=True),
                   lambda x: x["treasury"]["liabilities"][0].update(due_at="unknown")):
        changed = copy.deepcopy(value)
        mutate(changed)
        with pytest.raises(ValueError):
            validate_opening(changed)


@pytest.mark.parametrize("simulation", ["FULL_FILL_AT_SUPPLIED_BOOK", "UNKNOWN_DELIVERY_LATE_FILL"])
def test_treasury_hold_survives_buy_sell_retry_and_is_included_in_nav(tmp_path, monkeypatch, simulation):
    monkeypatch.setattr(workflow, "now_utc", lambda: START)
    monkeypatch.setattr("gym.services.experiment_registry.now_utc", lambda: workflow.now_utc())
    source_fixture(tmp_path / "evidence")
    root = tmp_path / "account"
    initial = workflow.initialize_paper_account(root, {**opening(), "treasury": treasury()})
    assert reserve_in(initial["report"]) == 300000000
    request = decision()
    request["simulation"] = simulation
    request["proposals"] = [{**proposal(), "target_weight": "1"}]
    request["mandate"].update(max_gross_weight="1", max_order_quote="1000", max_total_notional="1000")
    bought = workflow.persistent_paper_decision(root, request, evidence_root=tmp_path / "evidence")
    assert reserve_in(bought["report"]) == 300000000
    assert Fraction(bought["report"]["attribution"]["opening_nav"]) == 1000
    spend = sum(item["fill"]["quote_quanta"] + item["fill"]["fee_quanta"] for item in bought["report"]["orders"][0]["fills"])
    assert 500000000 < spend <= 700000000
    assert bought["report"]["treasury_payments_executed"] is False
    assert workflow.persistent_paper_decision(root, request, evidence_root=tmp_path / "evidence") == bought
    later = START + timedelta(seconds=10)
    monkeypatch.setattr(workflow, "now_utc", lambda: later)
    sell = copy.deepcopy(request)
    sell.update(request_id="sell-with-reserve", expected_account_revision=2, as_of=later.isoformat())
    sell["markets"][0].update(observed_at=later.isoformat(), available_at=later.isoformat())
    sell["proposals"][0]["target_weight"] = "0"
    sold = workflow.persistent_paper_decision(root, sell, evidence_root=tmp_path / "evidence")
    assert reserve_in(sold["report"]) == 300000000
    available = next(int(row["quanta"]) for row in sold["report"]["account"]["balances"]
                     if (row["asset"], row["class"]) == ("USDT", "ASSET_AVAILABLE"))
    assert Decimal(sold["report"]["attribution"]["closing_nav"]) == Decimal(available + 300000000).scaleb(-6)
    assert sold["report"]["treasury_reserve_quanta"] == 300000000
    assert workflow.read_paper_account(root, "case-1") == sold
    changed = {**opening(), "treasury": {"minimum_buffer": "0", "liabilities": []}}
    with pytest.raises(ValueError, match="different declared inputs"):
        workflow.initialize_paper_account(root, changed)
