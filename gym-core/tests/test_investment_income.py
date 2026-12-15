"""Investment income is a record-date native claim, not immediate cash."""

from dataclasses import replace
from datetime import timedelta

import pytest

from gym.adapters.persistence.financial_store import FinancialStore
from gym.domain.accounting.double_entry_ledger import (
    AccountClass as C,
)
from gym.domain.accounting.double_entry_ledger import (
    AccountingTransaction,
    LedgerAccount,
    investment_income_transaction,
    transfer,
)
from gym.domain.accounting.investment_income import (
    IncomeEvent,
    IncomePhase,
    IncomeTerms,
)
from gym.domain.instruments.quanta import AssetScaleSpec
from tests.test_cash_fx_settlement import ACCOUNT, AT, USD

SECURITY = AssetScaleSpec("SECURITY", 2)


def entitlement(kind="EQUITY_DIVIDEND"):
    return IncomeTerms("distribution-1", kind, SECURITY, USD, 250, 1, 5, 1_000,
                       AT, AT - timedelta(minutes=1), AT + timedelta(days=1), "declared-terms", "declared-rights")


def opened(tmp_path, units=250):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    store.commit_transaction(AccountingTransaction(ACCOUNT, "open", "OPENING", transfer(
        SECURITY, units, C.EQUITY_OPENING, C.ASSET_AVAILABLE)), committed_at=AT - timedelta(minutes=2))
    return store


def record(store, terms, phase, at):
    event = IncomeEvent(phase, terms, "declared-" + phase.name.lower(), at)
    return store.commit_transaction(investment_income_transaction(ACCOUNT, event), committed_at=at)


@pytest.mark.parametrize("kind", ["EQUITY_DIVIDEND", "ETF_DISTRIBUTION", "BOND_COUPON", "DEFI_REWARD", "TOKENIZED_DISTRIBUTION"])
@pytest.mark.parametrize("terminal", [IncomePhase.PAY, IncomePhase.WRITE_OFF])
def test_income_record_date_and_exact_terminal_custody(tmp_path, kind, terminal):
    store, terms = opened(tmp_path), entitlement(kind)
    accrued = record(store, terms, IncomePhase.ACCRUE, AT)
    claim = LedgerAccount(USD, C.CLEARING_UNSETTLED, "investment-income:distribution-1")
    assert store.balance(ACCOUNT, claim) == 499_000
    assert store.balance(ACCOUNT, LedgerAccount(USD, C.ASSET_AVAILABLE)) == 0
    assert store.balance(ACCOUNT, LedgerAccount(USD, C.INCOME_YIELD)) == -500_000
    assert store.balance(ACCOUNT, LedgerAccount(USD, C.EXPENSE_FEE)) == 1_000
    assert record(store, terms, IncomePhase.ACCRUE, AT) == accrued
    assert store.verify() == accrued
    final = record(store, terms, terminal, terms.due_at)
    assert store.balance(ACCOUNT, claim) == 0
    target = C.ASSET_AVAILABLE if terminal == IncomePhase.PAY else C.EXPENSE_WRITEOFF
    assert store.balance(ACCOUNT, LedgerAccount(USD, target)) == 499_000
    assert store.verify() == final
    assert record(store, terms, terminal, terms.due_at) == final
    with pytest.raises(ValueError):
        record(store, terms, IncomePhase.WRITE_OFF if terminal == IncomePhase.PAY else IncomePhase.PAY, terms.due_at)


def test_income_refuses_wrong_record_date_and_entitlement(tmp_path):
    store, terms = opened(tmp_path), entitlement()
    for modified, at in [(replace(terms, units_quanta=251), AT), (terms, AT + timedelta(seconds=1))]:
        with pytest.raises(ValueError):
            record(store, modified, IncomePhase.ACCRUE, at)
    with pytest.raises(ValueError):
        record(store, terms, IncomePhase.PAY, terms.due_at)
    accrued = record(store, terms, IncomePhase.ACCRUE, AT)
    with pytest.raises(ValueError):
        record(store, terms, IncomePhase.PAY, AT)
    with pytest.raises(ValueError):
        record(store, replace(terms, fee_quanta=2_000), IncomePhase.PAY, terms.due_at)
    assert store.verify() == accrued


def test_income_reserved_namespace_and_canonical_payload():
    terms = entitlement()
    event = IncomeEvent(IncomePhase.ACCRUE, terms, "declared-accrual", AT)
    assert IncomeEvent.from_body(event.body()) == event
    with pytest.raises(ValueError):
        AccountingTransaction(ACCOUNT, "untyped", "FAKE", transfer(USD, 1, C.INCOME_YIELD,
                              C.CLEARING_UNSETTLED, destination_key=event.clearing_key))
    with pytest.raises(ValueError):
        replace(investment_income_transaction(ACCOUNT, event), postings=())


def test_income_economic_entitlement_cannot_be_renamed_and_reaccrued(tmp_path):
    store, terms = opened(tmp_path), entitlement()
    first = record(store, terms, IncomePhase.ACCRUE, AT)
    with pytest.raises(ValueError, match="entitlement.*consumed"):
        record(store, replace(terms, distribution_id="renamed"), IncomePhase.ACCRUE, AT)
    assert store.verify() == first


def test_native_income_rejects_borrowed_units_without_consuming_entitlement(tmp_path):
    store = opened(tmp_path)
    terms = entitlement()
    drawn = store.commit_transaction(AccountingTransaction(
        ACCOUNT, "borrow", "MARGIN_BORROW_DRAW", transfer(
            SECURITY, 250, C.LIABILITY_PRINCIPAL, C.ASSET_AVAILABLE, source_key="loan")),
        committed_at=AT - timedelta(seconds=2))
    claim = LedgerAccount(USD, C.CLEARING_UNSETTLED, "investment-income:distribution-1")
    assert store.balance(ACCOUNT, LedgerAccount(SECURITY, C.ASSET_AVAILABLE)) == 500
    with pytest.raises(ValueError, match="security liabilities"):
        record(store, replace(terms, units_quanta=500), IncomePhase.ACCRUE, AT)
    assert store.verify() == drawn
    assert store.balance(ACCOUNT, claim) == 0

    store.commit_transaction(AccountingTransaction(
        ACCOUNT, "repay", "MARGIN_REPAY", transfer(
            SECURITY, 250, C.ASSET_AVAILABLE, C.LIABILITY_PRINCIPAL, destination_key="loan")),
        committed_at=AT - timedelta(seconds=1))
    accrued = record(store, terms, IncomePhase.ACCRUE, AT)
    assert store.balance(ACCOUNT, claim) == terms.net_quanta
    assert store.verify() == accrued


@pytest.mark.parametrize("terminal", [IncomePhase.PAY, IncomePhase.WRITE_OFF])
def test_native_income_closure_survives_later_borrowing(tmp_path, terminal):
    store, terms = opened(tmp_path), entitlement()
    record(store, terms, IncomePhase.ACCRUE, AT)
    store.commit_transaction(AccountingTransaction(
        ACCOUNT, "later-borrow", "MARGIN_BORROW_DRAW", transfer(
            SECURITY, 250, C.LIABILITY_PRINCIPAL, C.ASSET_AVAILABLE, source_key="loan")),
        committed_at=AT + timedelta(seconds=1))
    closed = record(store, terms, terminal, terms.due_at)
    claim = LedgerAccount(USD, C.CLEARING_UNSETTLED, "investment-income:distribution-1")
    target = C.ASSET_AVAILABLE if terminal == IncomePhase.PAY else C.EXPENSE_WRITEOFF
    assert store.balance(ACCOUNT, claim) == 0
    assert store.balance(ACCOUNT, LedgerAccount(USD, target)) == terms.net_quanta
    assert store.balance(ACCOUNT, LedgerAccount(SECURITY, C.LIABILITY_PRINCIPAL, "loan")) == -250
    assert store.verify() == closed


def test_native_rejects_new_legacy_income_without_consuming_identity(tmp_path):
    store = opened(tmp_path)
    terms = entitlement()
    current = IncomeEvent(IncomePhase.ACCRUE, terms, "declared-accrual", AT)
    legacy = IncomeEvent.from_body(current.body() | {"schema": "investment-income/1"})
    before = store.verify()
    with pytest.raises(ValueError, match="version 2"):
        store.commit_transaction(investment_income_transaction(ACCOUNT, legacy), committed_at=AT)
    assert store.verify() == before
    accrued = store.commit_transaction(investment_income_transaction(ACCOUNT, current), committed_at=AT)
    assert store.verify() == accrued


@pytest.mark.parametrize("terminal", [IncomePhase.PAY, IncomePhase.WRITE_OFF])
def test_native_legacy_income_replays_and_exact_retry_preserves_receipt(tmp_path, monkeypatch, terminal):
    from gym.adapters.persistence import store_replay

    store = opened(tmp_path)
    store.commit_transaction(AccountingTransaction(
        ACCOUNT, "borrow", "MARGIN_BORROW_DRAW", transfer(
            SECURITY, 250, C.LIABILITY_PRINCIPAL, C.ASSET_AVAILABLE, source_key="loan")),
        committed_at=AT - timedelta(seconds=1))
    terms = replace(entitlement(), units_quanta=500)
    current = IncomeEvent(IncomePhase.ACCRUE, terms, "declared-accrual", AT)
    legacy = IncomeEvent.from_body(current.body() | {"schema": "investment-income/1"})
    transaction = investment_income_transaction(ACCOUNT, legacy)
    validate = store_replay.validate_income_state
    # Construct an immutable v1 record using the historical admission semantics.
    with monkeypatch.context() as old:
        old.setattr(store_replay, "validate_income_state", lambda tx, balances: validate(tx, balances, historical=True))
        accrued = store.commit_transaction(transaction, committed_at=AT)
    assert store.verify() == accrued
    assert store.commit_transaction(transaction, committed_at=AT) == accrued
    assert store.balance(ACCOUNT, LedgerAccount(USD, C.CLEARING_UNSETTLED, legacy.clearing_key)) == terms.net_quanta
    closed = record(store, terms, terminal, terms.due_at)
    assert store.verify() == closed
    assert store.commit_transaction(transaction, committed_at=AT) == accrued
