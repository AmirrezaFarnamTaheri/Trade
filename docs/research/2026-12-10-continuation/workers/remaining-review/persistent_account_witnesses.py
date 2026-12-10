"""Independent persistent PAPER chronology and exact sale witnesses."""

import copy
from datetime import timedelta
from fractions import Fraction

import pytest

from gym.services import persistent_paper as workflow
from tests.support import START
from tests.test_decision_workflow import proposal, source_fixture
from tests.test_persistent_paper import decision, opening


def _at(value, at):
    value["as_of"] = at.isoformat()
    for market in value["markets"]:
        market.update(observed_at=at.isoformat(), available_at=at.isoformat())
    return value


@pytest.mark.parametrize("mode", ["NO_ACTION", "ABSTAIN"])
def test_no_effect_revision_still_advances_account_decision_cutoff(tmp_path, monkeypatch, mode):
    source_fixture(tmp_path / "evidence", uses=("RESEARCH_READ", "DERIVE") if mode == "ABSTAIN"
                   else ("RESEARCH_READ", "DERIVE", "STORE", "DISPLAY"))
    root = tmp_path / "account"
    monkeypatch.setattr(workflow, "now_utc", lambda: START)
    workflow.initialize_paper_account(root, opening())
    previous_time = START + timedelta(seconds=30)
    first = _at(decision(), previous_time)
    if mode == "ABSTAIN":
        first["proposals"] = [proposal()]
    monkeypatch.setattr(workflow, "now_utc", lambda: previous_time)
    retained = workflow.persistent_paper_decision(root, first, evidence_root=tmp_path / "evidence")
    assert retained["report"]["status"] == mode
    assert retained["revision"] == 2
    second = _at(decision(), START + timedelta(seconds=5))
    second.update(request_id="rewind-after-no-effect", expected_account_revision=2)
    second["proposals"] = [proposal()]
    monkeypatch.setattr(workflow, "now_utc", lambda: START + timedelta(seconds=35))
    with pytest.raises(ValueError, match="clock|decision|precedes|cutoff"):
        workflow.persistent_paper_decision(root, second, evidence_root=tmp_path / "evidence")
    assert workflow.read_paper_account(root, "case-1") == retained
    assert workflow.persistent_paper_decision(root, first, evidence_root=tmp_path / "evidence") == retained


def _ceil(value):
    return -(-value.numerator // value.denominator)


def test_two_reductions_preserve_all_odd_basis_and_match_independent_sell_rounding(tmp_path, monkeypatch):
    source_fixture(tmp_path / "evidence")
    root = tmp_path / "account"
    monkeypatch.setattr(workflow, "now_utc", lambda: START)
    declared = opening()
    declared.update(opening_cash="0", opening_positions=[{
        "symbol": "BTCUSDT", "quantity": "1.00000003", "cost_basis_quote": "75.000007"}])
    workflow.initialize_paper_account(root, declared)
    value = decision()
    value["simulation"] = "UNKNOWN_DELIVERY_LATE_FILL"
    value["markets"][0].update(bid="99.123457", ask="100.234567", fee_rate="0.012345")
    value["proposals"] = [{**proposal(), "target_weight": "0.4"}]
    first = workflow.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")
    later = START + timedelta(seconds=10)
    second_request = _at(copy.deepcopy(value), later)
    second_request.update(request_id="final-reduction", expected_account_revision=2)
    second_request["proposals"][0]["target_weight"] = "0"
    monkeypatch.setattr(workflow, "now_utc", lambda: later)
    final = workflow.persistent_paper_decision(root, second_request, evidence_root=tmp_path / "evidence")
    total_quantity = total_proceeds = total_fees = 0
    for receipt in (first, final):
        order, = receipt["report"]["orders"]
        assert order["side"] == "SELL"
        prior = 0
        for row in order["fills"]:
            fill = row["fill"]
            quantity = fill["base_quanta"]
            per_quantum = Fraction("99.123457") * Fraction(10**6, 10**8)
            before = prior * per_quantum
            after = (prior + quantity) * per_quantum
            expected_principal = after.numerator // after.denominator - before.numerator // before.denominator
            expected_fee = _ceil(quantity * per_quantum * Fraction("0.012345"))
            assert fill["quote_quanta"] == expected_principal
            assert fill["fee_quanta"] == expected_fee
            total_quantity += quantity
            total_proceeds += expected_principal
            total_fees += expected_fee
            prior += quantity
        assert receipt["report"]["execution_trace"][-1]["order_holds"] == {}
    assert total_quantity == 100000003
    lot, = final["report"]["account"]["lots"]
    assert lot["open_quanta"] == lot["cost_basis_quanta"] == 0
    assert lot["realized_pnl_quanta"] == total_proceeds - total_fees - 75000007
    available = {row["asset"]: int(row["quanta"]) for row in final["report"]["account"]["balances"]
                 if row["class"] == "ASSET_AVAILABLE"}
    assert available.get("BTC", 0) == 0
    assert available["USDT"] == total_proceeds - total_fees
