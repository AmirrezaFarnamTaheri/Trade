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
