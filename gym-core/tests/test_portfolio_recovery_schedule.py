"""Read-only portfolio recovery clocks and obligation identity binding."""

from datetime import UTC, datetime, timedelta

import pytest

from gym.domain.accounting.cash_fx import CashFXPhase, CashFXTerms
from gym.domain.accounting.investment_income import (
    IncomeEvent,
    IncomePhase,
    IncomeTerms,
)
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.model import iso
from gym.domain.strategy import digest
from gym.services import paper_portfolio_enrollment as enrollment

AT = datetime(2026, 12, 10, tzinfo=UTC)


def recovery_origins():
    cash, destination, security = AssetScaleSpec("USDT", 6), AssetScaleSpec("USD", 2), AssetScaleSpec("BTC", 8)
    fx = CashFXTerms("exchange", cash, destination, 1_000_000, 0, 1, 1, 0, 1_000_000,
                     AT, AT, AT + timedelta(minutes=1), AT, AT + timedelta(hours=1),
                     AT + timedelta(minutes=1), "quote", "rights")
    income = IncomeEvent(IncomePhase.ACCRUE, IncomeTerms("coupon", "BOND_COUPON", security, cash,
        100_000_000, 2, 1, 0, AT, AT, AT + timedelta(days=1), "terms", "rights"), "accrual", AT)
    history = [{"id": "fx-state", "request_id": "fx-request", "report": {
        "financial_action_schema": "tradinggym-paper-financial-action/1",
        "operation": {"type": CashFXPhase.EXECUTE.value, "terms": fx.body()}}},
        {"id": "income-state", "request_id": "income-request", "report": {
        "financial_action_schema": "tradinggym-paper-financial-action/1",
        "operation": {"type": IncomePhase.ACCRUE.value, "terms": income.body()}}},
        {"id": "later-state", "report": {"operation": {"type": "OTHER"}}}]
    return history, [{"sub_key": "cash-fx:exchange"}], [income.clearing_key]


def test_financial_recovery_reviews_bind_original_terms_and_inclusive_due_clock():
    history, fx, claims = recovery_origins()
    reviews = enrollment._financial_recovery_reviews(history, fx, claims, AT)
    assert [row["operation_id"] for row in reviews] == ["cash-fx:exchange", "investment-income:coupon"]
    first, second = reviews
    assert first["origin_state_id"] == "fx-state" and second["origin_state_id"] == "income-state"
    assert first["origin_request_id"] == "fx-request" and second["origin_request_id"] == "income-request"
    assert first["due_at"] == iso(AT + timedelta(hours=1))
    assert second["due_at"] == iso(AT + timedelta(days=1))
    assert all(row["status"] == "WAIT_UNTIL_DUE" for row in reviews)
    due = enrollment._financial_recovery_reviews(history, fx, claims, AT + timedelta(hours=1))
    assert due[0]["status"] == "REVIEW_DUE" and due[1]["status"] == "WAIT_UNTIL_DUE"
    later = AT + timedelta(days=2)
    assert all(row["next_review_at"] == iso(later) for row in
               enrollment._financial_recovery_reviews(history, fx, claims, later))


def test_financial_recovery_refuses_missing_origins_and_ignores_closed_claims():
    history, fx, claims = recovery_origins()
    with pytest.raises(ValueError, match="verified financial origin"):
        enrollment._financial_recovery_reviews(history[1:], fx, claims, AT)
    assert enrollment._financial_recovery_reviews(history, [], [], AT) == []
    assert len(enrollment._financial_recovery_reviews(history, [], claims, AT)) == 1


def recovery_member(reviews, *, pending=(), orders=(), treasury=(), breaks=()):
    return {"account_id": "one", "journal_ref": "journal", "state_id": "state",
            "financial_recovery_reviews": reviews, "pending_operation_ids": list(pending),
            "pending_order_ids": list(orders), "pending_treasury_movements": list(treasury),
            "reconciliation_breaks": list(breaks)}


@pytest.mark.parametrize("status, immediate", [("PENDING", False), ("SUSPENSE", True), ("DEFAULTED", True)])
def test_recovery_schedule_deduplicates_group_clearing_and_selects_earliest_review(status, immediate):
    clearing = {"clearing_id": "cycle", "status": status,
                "origin": {"settlement_due_at": iso(AT + timedelta(minutes=5))}}
    member = recovery_member([], pending=[digest(clearing)])
    schedule = enrollment._recovery_schedule([member, {**member, "account_id": "two"}], clearing, AT)
    assert len(schedule["reviews"]) == 1
    assert schedule["reviews"][0]["operation_id"] == digest(clearing)
    assert schedule["next_review_at"] == iso(AT if immediate else AT + timedelta(minutes=5))
    assert schedule["reviews"][0]["status"] == ("REVIEW_DUE" if immediate else "WAIT_UNTIL_DUE")
    assert schedule["execution_authorized"] is False


def test_recovery_schedule_exposes_unclassified_work_without_delaying_it():
    history, fx, claims = recovery_origins()
    reviews = enrollment._financial_recovery_reviews(history, fx, claims, AT)
    member = recovery_member(reviews, pending=[claims[0], "interrupted-registration"], orders=["order"])
    schedule = enrollment._recovery_schedule([member], None, AT)
    assert schedule["next_review_at"] == iso(AT)
    assert schedule["reviews"][0]["kind"] == "MEMBER_RECOVERY_REVIEW"
    assert schedule["reviews"][0]["unclassified_operation_ids"] == ["interrupted-registration"]
    assert schedule["reviews"][0]["pending_order_ids"] == ["order"]
    assert len(schedule["reviews"]) == 3
    assert enrollment._recovery_schedule([recovery_member([])], {"status": "SETTLED"}, AT) == {
        "next_review_at": None, "reviews": [], "execution_authorized": False}
