"""Dated cash decisions must use actual instants across repeated local hours."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from gym.domain.accounting.double_entry_ledger import FinancialEnvironment, LedgerScope
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.services.treasury.liquidity_contracts import (
    DatedLiability,
    DatedReceivable,
    DatedTransfer,
    LiquidityAccount,
)
from gym.services.treasury.liquidity_ladder import evaluate_liquidity_ladder

ZONE = ZoneInfo("Europe/Amsterdam")
FIRST = datetime(2026, 10, 25, 2, 30, tzinfo=ZONE, fold=0)
SECOND = datetime(2026, 10, 25, 2, 30, tzinfo=ZONE, fold=1)
BEFORE = FIRST.astimezone(UTC) - timedelta(hours=1)
USD = AssetScaleSpec("USD", 0)


def account(node="bank", cash=0, **changes):
    return LiquidityAccount(node, LedgerScope(FinancialEnvironment.PAPER, node, "synthetic"),
                            "owner", USD, cash, "synthetic:snapshot", **changes)


def debt(due=FIRST):
    return DatedLiability("bill", "bank", "owner", USD, 100, due, "synthetic:debt")


def transfer(send, arrive, expires):
    return DatedTransfer("move", "source", "bank", "owner", USD, 100, 0, send, arrive,
                         expires, "synthetic:transfer")


def test_receipt_in_second_fold_cannot_pay_first_fold_deadline_on_time():
    report = evaluate_liquidity_ladder(as_of=BEFORE, accounts=(account(receivable_quanta=100),),
                                       liabilities=(debt(),),
                                       receivables=(DatedReceivable("receipt", "bank", 100, SECOND, SECOND,
                                                                    "synthetic:receipt"),))
    row, = report.earliest_settlement.liabilities
    assert (row.paid_on_time_quanta, row.paid_late_quanta, row.missed_at_due_quanta) == (0, 100, 100)
    assert not report.earliest_settlement.feasible_on_declared_deadlines


def test_future_account_observation_is_rejected_across_fold():
    with pytest.raises(ValueError, match="unavailable at"):
        evaluate_liquidity_ladder(as_of=FIRST, accounts=(account(observed_at=SECOND),), liabilities=())


def test_past_due_first_fold_liability_remains_late_at_second_fold():
    report = evaluate_liquidity_ladder(as_of=SECOND, accounts=(account(cash=100),), liabilities=(debt(),))
    row, = report.baseline.liabilities
    assert (row.paid_on_time_quanta, row.paid_late_quanta, row.missed_at_due_quanta) == (0, 100, 100)
    assert "PAST_DUE_OBLIGATIONS_AT_SNAPSHOT" in report.warnings


def test_reversed_receipt_window_is_rejected_across_fold():
    with pytest.raises(ValueError, match="window is reversed"):
        DatedReceivable("receipt", "bank", 100, SECOND, FIRST, "synthetic:receipt")


def test_transfer_can_arrive_in_second_fold_after_first_fold_departure():
    move = transfer(FIRST, SECOND, SECOND)
    report = evaluate_liquidity_ladder(as_of=BEFORE, accounts=(account("source", 100), account()),
                                       liabilities=(debt(SECOND),), transfers=(move,))
    assert report.latest_settlement.transfers[0].status == "SETTLED_IN_SCENARIO"
    assert report.latest_settlement.feasible_on_declared_deadlines


def test_access_in_second_fold_is_available_for_first_fold_deadline():
    report = evaluate_liquidity_ladder(as_of=BEFORE, accounts=(account(cash=100, access_expires_at=SECOND),),
                                       liabilities=(debt(),))
    assert report.baseline.feasible_on_declared_deadlines


def test_equivalent_offsets_share_one_event_bucket():
    report = evaluate_liquidity_ladder(as_of=BEFORE, accounts=(account(receivable_quanta=100),),
                                       liabilities=(debt(),),
                                       receivables=(DatedReceivable("receipt", "bank", 100, FIRST.astimezone(UTC),
                                                                    FIRST.astimezone(UTC), "synthetic:receipt"),))
    assert report.earliest_settlement.feasible_on_declared_deadlines
