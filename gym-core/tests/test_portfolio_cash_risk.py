"""Cash transitions must preserve aggregate stressed risk and local custody."""

from fractions import Fraction

import pytest

from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import (
    FinancialEnvironment,
    LedgerAccount,
    LedgerScope,
)
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.spot_risk import SpotGrossRiskPolicy, illustrative_spot_stresses

USDT = AssetScaleSpec("USDT", 6)
USD = AssetScaleSpec("USD", 2)
BTC = AssetScaleSpec("BTC", 8)
ONE = LedgerScope(FinancialEnvironment.PAPER, "paper", "one")
TWO = LedgerScope(FinancialEnvironment.PAPER, "paper", "two")


def cash(scale, amount, *, unsettled=False):
    return LedgerAccount(scale, C.CLEARING_UNSETTLED if unsettled else C.ASSET_AVAILABLE,
                         "cash-fx:sample" if unsettled else ""), amount


def policy(cap):
    marks, cash_marks = {"BTC": Fraction(100)}, {"USD": Fraction(1)}
    return SpotGrossRiskPolicy("USDT", marks, cap, illustrative_spot_stresses(marks, "USDT", cash_marks), cash_marks)


def test_cash_transition_counts_unsettled_credit_and_fees():
    risk = policy(Fraction(3, 5))
    scopes = {ONE: ((cash(USDT, 100_000_000), cash(BTC, 100_000_000)), ()),
              TWO: ((cash(USDT, 100_000_000),), ())}
    after = (cash(USDT, 50_000_000), cash(BTC, 100_000_000), cash(USD, 4900, unsettled=True))
    result = risk.assess_cash_transition(scopes, ONE, after, ())
    assert result.allowed
    gross = next(row for row in result.bounds if row.scenario == "HARD" and row.name == "portfolio_gross_spot_weight")
    assert gross.previous == Fraction(100, 300) - Fraction(3, 5)
    assert gross.completed == Fraction(100, 299) - Fraction(3, 5)


def test_cash_transition_rejects_stressed_cap_after_fx_loss():
    risk = policy(Fraction(9, 20))
    scopes = {ONE: ((cash(USDT, 100_000_000), cash(BTC, 100_000_000)), ()),
              TWO: ((cash(USDT, 100_000_000),), ())}
    after = (cash(BTC, 100_000_000), cash(USD, 1, unsettled=True))
    result = risk.assess_cash_transition(scopes, ONE, after, ())
    assert not result.allowed and result.reason == "RISK_LIMIT_BREACH"
    assert any(row.worst > 0 and row.previous <= 0 for row in result.bounds)


def test_cash_transition_cannot_borrow_peer_cash_or_change_risky_holdings():
    risk = policy(Fraction(1))
    scopes = {ONE: ((cash(USDT, 100_000_000), cash(BTC, 100_000_000)), ()),
              TWO: ((cash(USDT, 100_000_000),), ())}
    after = (cash(USDT, -1), cash(BTC, 100_000_000), cash(USD, 10000, unsettled=True))
    result = risk.assess_cash_transition(scopes, ONE, after, ())
    assert not result.allowed and any(row.custody and row.worst > 0 for row in result.bounds)
    with pytest.raises(ValueError, match="cash transition cannot change holdings"):
        risk.assess_cash_transition(scopes, ONE, (cash(USDT, 100_000_000), cash(BTC, 1)), ())


def test_cash_transition_rejects_missing_marks_and_incompatible_scales():
    risk = policy(Fraction(1))
    scopes = {ONE: ((cash(USDT, 100_000_000),), ()), TWO: ((cash(USDT, 100_000_000),), ())}
    with pytest.raises(ValueError, match="missing USDT risk mark"):
        risk.assess_cash_transition(scopes, ONE, (cash(AssetScaleSpec("IRR", 0), 1000),), ())
    with pytest.raises(ValueError, match="asset scales disagree"):
        risk.assess_cash_transition(scopes, ONE, (cash(AssetScaleSpec("USDT", 2), 1000),), ())


def test_atomic_cash_batch_counts_internal_principal_only_once():
    risk = policy(Fraction(9, 20))
    scopes = {ONE: ((cash(USDT, 100_000_000), cash(BTC, 100_000_000)), ()),
              TWO: ((cash(USDT, 100_000_000),), ())}
    source = (cash(USDT, 1_000_000), cash(BTC, 100_000_000))
    destination = (cash(USDT, 199_000_000),)
    assert not risk.assess_cash_transition(scopes, ONE, source, ()).allowed
    result = risk.assess_cash_batch(scopes, {ONE: (source, ()), TWO: (destination, ())})
    assert result.allowed
    assert all(row.previous == row.completed for row in result.bounds if not row.custody)
    expensive = (cash(USDT, 100_000_000),)
    assert not risk.assess_cash_batch(scopes, {ONE: (source, ()), TWO: (expensive, ())}).allowed
