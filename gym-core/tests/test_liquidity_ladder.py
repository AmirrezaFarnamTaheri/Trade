"""Independent dated-cash witnesses; market marks never satisfy a liability."""

import copy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from gym.domain.accounting.double_entry_ledger import FinancialEnvironment, LedgerScope
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.services.treasury.liquidity_contracts import (
    DatedLiability,
    DatedReceivable,
    DatedTransfer,
    LiquidityAccount,
)
from gym.services.treasury.liquidity_io import (
    LIQUIDITY_SCHEMA,
    accounts_from_journal,
    evaluate_liquidity_body,
)
from gym.services.treasury.liquidity_ladder import evaluate_liquidity_ladder
from gym.services.treasury.treasury_service import VenueOperationalStatus as Access
from tests.test_workflow_oms import SCOPE, admitted

NOW = datetime(2026, 12, 9, tzinfo=UTC)
USD = AssetScaleSpec("USD", 0)
EUR = AssetScaleSpec("EUR", 0)


def at(hours):
    return NOW + timedelta(hours=hours)


def account(node="bank", cash=0, **changes):
    return replace(LiquidityAccount(node, LedgerScope(FinancialEnvironment.PAPER, node, "synthetic"),
                                    "synthetic-owner", USD, cash, "synthetic:snapshot"), **changes)


def debt(amount, due=1, node="bank", identity="bill", **changes):
    return replace(DatedLiability(identity, node, "synthetic-owner", USD, amount, at(due), "synthetic:liability"), **changes)


def receipt(amount, earliest=0, latest=2, node="bank", identity="claim"):
    return DatedReceivable(identity, node, amount, at(earliest), None if latest is None else at(latest), "synthetic:claim")


def transfer(amount=120, fee=10, **changes):
    return replace(DatedTransfer("move", "source", "bank", "synthetic-owner", USD, amount, fee,
                                 at(0), at(1), at(4), "synthetic:rights-and-time"), **changes)


def assess(accounts, liabilities=(), receipts=(), transfers=()):
    return evaluate_liquidity_ladder(as_of=NOW, accounts=accounts, liabilities=liabilities,
                                     receivables=receipts, transfers=transfers, evidence_kind="SYNTHETIC")


def test_positive_marked_wealth_does_not_make_reserved_collateral_spendable():
    report = assess((account(cash=25700, reserved_quanta=42200, gross_debt_quanta=46000),), (debt(46000),))
    for scenario in (report.baseline, report.earliest_settlement, report.latest_settlement):
        obligation, = scenario.liabilities
        assert obligation.paid_on_time_quanta == 25700
        assert obligation.missed_at_due_quanta == obligation.remaining_quanta == 20300
        assert scenario.balances[0].reserved_quanta == 42200
        assert not scenario.feasible_on_declared_deadlines
    assert not report.funded_authority
    with pytest.raises(ValueError, match="authority"):
        replace(report, funded_authority=True)


def test_late_receipt_pays_debt_without_rewriting_the_missed_deadline():
    report = assess((account(cash=25700, receivable_quanta=30300),), (debt(46000),), (receipt(30300),))
    assert report.baseline.liabilities[0].remaining_quanta == 20300
    assert report.earliest_settlement.feasible_on_declared_deadlines
    late = report.latest_settlement.liabilities[0]
    assert (late.paid_on_time_quanta, late.paid_late_quanta, late.missed_at_due_quanta, late.remaining_quanta) == (
        25700, 20300, 20300, 0,
    )
    assert not report.latest_settlement.feasible_on_declared_deadlines
    assert report.latest_settlement.balances[0].available_quanta == 10000
    assert report.latest_settlement.balances[0].receivable_quanta == 0


def test_unknown_settlement_upper_bound_remains_unavailable_in_latest_case():
    report = assess((account(receivable_quanta=100),), (debt(100),), (receipt(100, latest=None),))
    assert report.earliest_settlement.feasible_on_declared_deadlines
    assert report.latest_settlement.liabilities[0].remaining_quanta == 100
    assert report.latest_settlement.balances[0].receivable_quanta == 100
    assert "UNKNOWN_LATEST_SETTLEMENT_EXCLUDED_FROM_LATEST_CASE" in report.warnings


def test_location_and_fees_require_an_explicit_feasible_transfer():
    report = assess((account("source", 500), account()), (debt(100, due=2),), transfers=(transfer(),))
    assert report.baseline.liabilities[0].remaining_quanta == 100
    planned = report.latest_settlement
    assert planned.feasible_on_declared_deadlines
    balances = {row.node_id: row for row in planned.balances}
    assert balances["source"].available_quanta == 370
    assert balances["bank"].available_quanta == 20
    assert planned.transfers[0].fee_quanta == 10
    assert sum(row.available_quanta for row in planned.balances) + 100 + 10 == 500


@pytest.mark.parametrize("change,reason", [
    ({"minimum_buffer_quanta": 400}, "INSUFFICIENT_ACCESSIBLE_CASH"),
    ({"status": Access.WITHDRAWAL_HALTED}, "SOURCE_ACCESS_UNAVAILABLE"),
    ({"status": Access.FROZEN}, "SOURCE_ACCESS_UNAVAILABLE"),
    ({"access_expires_at": NOW}, "SOURCE_ACCESS_UNAVAILABLE"),
])
def test_protected_buffer_and_access_prevent_planned_transfer(change, reason):
    report = assess((account("source", 500, **change), account()), (debt(100, due=2),), transfers=(transfer(),))
    assert report.latest_settlement.transfers[0].status == reason
    assert report.latest_settlement.transfers[0].fee_quanta == 0
    assert report.latest_settlement.liabilities[0].remaining_quanta == 100


def test_expired_rights_and_destination_access_are_not_inferred():
    report = assess((account("source", 500), account()), (debt(100, due=2),),
                    transfers=(transfer(rights_expires_at=NOW),))
    assert report.latest_settlement.transfers[0].status == "RIGHTS_EXPIRED"
    frozen = assess((account("source", 500), account(status=Access.FROZEN)), (debt(100, due=2),),
                    transfers=(transfer(),))
    assert frozen.latest_settlement.transfers[0].status == "DESTINATION_ACCESS_UNAVAILABLE"


def test_past_due_liability_is_always_late_at_snapshot():
    report = assess((account(cash=100),), (debt(100, due=-1),))
    row = report.baseline.liabilities[0]
    assert row.paid_on_time_quanta == 0 and row.paid_late_quanta == 100
    assert row.missed_at_due_quanta == 100 and row.remaining_quanta == 0
    assert not report.baseline.feasible_on_declared_deadlines


def test_local_cash_can_pay_during_withdrawal_halt_but_expired_access_cannot():
    assert assess((account(cash=100, status=Access.WITHDRAWAL_HALTED),), (debt(100),)).baseline.feasible_on_declared_deadlines
    row = assess((account(cash=100, access_expires_at=at(1)),), (debt(100),)).baseline.liabilities[0]
    assert row.remaining_quanta == 100


def test_foreign_owners_and_denominations_reject_instead_of_cross_netting():
    with pytest.raises(ValueError, match="owner and denomination"):
        assess((account(cash=100),), (debt(100, owner_id="other-owner"),))
    with pytest.raises(ValueError, match="owner and denomination"):
        assess((account(cash=100),), (debt(100, scale=EUR),))
    with pytest.raises(ValueError, match="cross owners"):
        assess((account("source", 500), account(owner_id="other-owner")), transfers=(transfer(),))
    with pytest.raises(ValueError, match="cross owners"):
        assess((account("source", 500), account(scale=EUR)), transfers=(transfer(),))


def test_unscheduled_debt_is_visible_even_with_large_cash_balance():
    report = assess((account(cash=1000, gross_debt_quanta=150),), (debt(100),))
    assert report.baseline.balances[0].unscheduled_gross_debt_quanta == 50
    assert not report.baseline.feasible_on_declared_deadlines
    assert "UNSCHEDULED_GROSS_DEBT_REQUIRES_DUE_DATE_EVIDENCE" in report.warnings


def test_declared_priority_and_deadlines_control_which_debt_is_paid():
    report = assess((account(cash=100),), (debt(100, identity="a", priority=2), debt(100, identity="b", priority=1)))
    assert [(row.liability_id, row.paid_on_time_quanta) for row in report.baseline.liabilities] == [("a", 0), ("b", 100)]


@pytest.mark.parametrize("bad", [-1, True, 1.5, Decimal("NaN"), Decimal("Infinity"), "100"])
def test_invalid_quanta_are_rejected_before_projection(bad):
    with pytest.raises(ValueError, match="integer"):
        account(cash=bad)
    with pytest.raises(ValueError, match="integer"):
        debt(bad)
    with pytest.raises(ValueError, match="integer"):
        receipt(bad)
    with pytest.raises(ValueError, match="integer"):
        transfer(fee=bad)


def test_duplicate_unsupported_and_overallocated_input_is_not_silently_normalized():
    with pytest.raises(ValueError, match="duplicate"):
        assess((account(), account()))
    with pytest.raises(ValueError, match="account evidence"):
        assess(())
    with pytest.raises(ValueError, match="unsettled receivable"):
        assess((account(reserved_quanta=100),), receipts=(receipt(100),))
    with pytest.raises(ValueError, match="unsettled receivable"):
        assess((account(receivable_quanta=100),), receipts=(receipt(70), receipt(70, identity="other")))
    with pytest.raises(ValueError, match="window after"):
        assess((account(receivable_quanta=100),), receipts=(receipt(100, earliest=-1),))
    with pytest.raises(ValueError, match="mixed|mix environments"):
        assess((account(), account("other", scope=LedgerScope(FinancialEnvironment.SHADOW, "other", "a"))))
    with pytest.raises(ValueError, match="timezone"):
        replace(debt(100), due_at=NOW.replace(tzinfo=None))
    with pytest.raises(ValueError, match="unavailable at"):
        assess((account(observed_at=at(1)),))


@given(cash=st.integers(0, 100000), claim=st.integers(1, 100000), bill=st.integers(1, 100000))
def test_exact_conservation_and_deadline_oracle_for_late_receipts(cash, claim, bill):
    report = assess((account(cash=cash, receivable_quanta=claim),), (debt(bill),), (receipt(claim),))
    latest = report.latest_settlement
    row, = latest.liabilities
    assert row.paid_on_time_quanta == min(cash, bill)
    assert row.missed_at_due_quanta == max(0, bill - cash)
    assert row.remaining_quanta == max(0, bill - cash - claim)
    assert latest.balances[0].available_quanta + row.paid_on_time_quanta + row.paid_late_quanta == cash + claim


def body():
    return {"schema": LIQUIDITY_SCHEMA, "as_of": NOW.isoformat(), "evidence_kind": "SYNTHETIC",
            "accounts": [{"node_id": "bank", "scope": {"environment": "paper", "venue_id": "bank", "account_id": "a"},
                          "owner_id": "owner", "scale": {"asset": "USD", "atomic_exponent": 0},
                          "available_quanta": 25, "receivable_quanta": 30, "evidence_ref": "synthetic:snapshot"}],
            "liabilities": [{"liability_id": "due", "node_id": "bank", "owner_id": "owner",
                             "scale": {"asset": "USD", "atomic_exponent": 0}, "amount_quanta": 46,
                             "due_at": at(1).isoformat(), "evidence_ref": "synthetic:debt"}],
            "receivables": [{"receipt_id": "receipt", "node_id": "bank", "amount_quanta": 30,
                             "earliest_at": NOW.isoformat(), "latest_at": at(2).isoformat(), "evidence_ref": "synthetic:claim"}]}


def test_json_api_is_deterministic_source_bound_and_cannot_assert_authority():
    inputs = body()
    untouched = copy.deepcopy(inputs)
    report = evaluate_liquidity_body(inputs)
    assert inputs == untouched
    assert evaluate_liquidity_body(inputs) == report
    assert report["latest_settlement"]["liabilities"][0]["missed_at_due_quanta"] == 21
    assert report["latest_settlement"]["liabilities"][0]["remaining_quanta"] == 0
    assert not report["funded_authority"] and report["evidence_kind"] == "SYNTHETIC"
    with pytest.raises(ValueError, match="schema"):
        evaluate_liquidity_body({**inputs, "send_order": True})
    with pytest.raises(ValueError, match="authority"):
        evaluate_liquidity_body({**inputs, "evidence_kind": "VERIFIED"})
    inputs["liabilities"][0]["amount_quanta"] = 47
    assert evaluate_liquidity_body(inputs)["input_sha256"] != report["input_sha256"]


def test_readonly_journal_adapter_cannot_relabel_order_reserves_as_receivable(tmp_path):
    path = tmp_path / "financial.db"
    oms = admitted(path)
    before = oms.store.verify()
    rows = accounts_from_journal(path, SCOPE, "caller-supplied-owner")
    usd = next(row for row in rows if row.scale.asset == "USDT")
    assert (usd.available_quanta, usd.receivable_quanta, usd.reserved_quanta) == (32, 0, 9968)
    assert before.tx_sha256 in usd.evidence_ref
    assert oms.store.verify() == before
