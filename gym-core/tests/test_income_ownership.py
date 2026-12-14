"""Gross security custody does not prove a distribution entitlement."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from gym.adapters.persistence.investment_income import validate_income_state
from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import LedgerAccount
from gym.domain.accounting.investment_income import IncomeEvent, IncomePhase, IncomeTerms
from gym.domain.instruments.quanta import AssetScaleSpec

AT = datetime(2026, 12, 15, tzinfo=UTC)
SECURITY = AssetScaleSpec("SECURITY", 2)
CASH = AssetScaleSpec("USD", 2)
DEBT_CLASSES = (C.LIABILITY_PRINCIPAL, C.LIABILITY_INTEREST, C.LIABILITY_DEFICIT)


def event(phase=IncomePhase.ACCRUE, kind="BOND_COUPON"):
    terms = IncomeTerms("distribution", kind, SECURITY, CASH, 250, 1, 1, 0,
                        AT, AT, AT + timedelta(days=1), "terms", "rights")
    return IncomeEvent(phase, terms, "declared", AT if phase == IncomePhase.ACCRUE else terms.due_at)


def custody():
    return {LedgerAccount(SECURITY, C.ASSET_AVAILABLE): 150,
            LedgerAccount(SECURITY, C.RESERVATION_HOLD, "reserved"): 100}


@pytest.mark.parametrize("debt_class", DEBT_CLASSES)
@pytest.mark.parametrize("kind", ["EQUITY_DIVIDEND", "ETF_DISTRIBUTION", "BOND_COUPON",
                                  "DEFI_REWARD", "TOKENIZED_DISTRIBUTION"])
def test_same_security_liability_blocks_new_entitlement(debt_class, kind):
    state = custody()
    state[LedgerAccount(SECURITY, debt_class, "loan")] = -1
    with pytest.raises(ValueError, match="security liabilities"):
        validate_income_state(SimpleNamespace(income_event=event(kind=kind)), state.items())


def test_fully_borrowed_available_holding_is_not_owned():
    state = {LedgerAccount(SECURITY, C.ASSET_AVAILABLE): 250,
             LedgerAccount(SECURITY, C.LIABILITY_PRINCIPAL, "loan"): -250}
    with pytest.raises(ValueError, match="security liabilities"):
        validate_income_state(SimpleNamespace(income_event=event()), state.items())


def test_zero_debt_and_unrelated_liabilities_do_not_block_owned_units():
    state = custody()
    for debt_class in DEBT_CLASSES:
        state[LedgerAccount(SECURITY, debt_class, "closed")] = 0
        state[LedgerAccount(CASH, debt_class, "unrelated")] = -50
    validate_income_state(SimpleNamespace(income_event=event()), state.items())


@pytest.mark.parametrize("phase", [IncomePhase.PAY, IncomePhase.WRITE_OFF])
def test_later_security_debt_does_not_invalidate_existing_exact_claim(phase):
    closing = event(phase)
    state = {LedgerAccount(SECURITY, C.LIABILITY_PRINCIPAL, "later-loan"): -250,
             LedgerAccount(CASH, C.CLEARING_UNSETTLED, closing.clearing_key): closing.terms.net_quanta}
    validate_income_state(SimpleNamespace(income_event=closing), state.items())
    state[LedgerAccount(CASH, C.CLEARING_UNSETTLED, closing.clearing_key)] -= 1
    with pytest.raises(ValueError, match="exact outstanding claim"):
        validate_income_state(SimpleNamespace(income_event=closing), state.items())


def test_unsettled_units_cannot_be_substituted_for_owned_units():
    state = {LedgerAccount(SECURITY, C.ASSET_AVAILABLE): 150,
             LedgerAccount(SECURITY, C.CLEARING_UNSETTLED, "settlement"): 100}
    with pytest.raises(ValueError, match="record-date settled holdings"):
        validate_income_state(SimpleNamespace(income_event=event()), state.items())
