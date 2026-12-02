from decimal import Decimal
from fractions import Fraction

import pytest

from gym.adapters.persistence.financial_store import FinancialStore, StaleAdmissionError
from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import (
    AccountingTransaction,
    LedgerAccount,
    transfer,
)
from gym.domain.accounting.order_attempt import (
    OrderEvent,
    OrderEventKind,
    SpotOrderTerms,
)
from gym.domain.execution.feasibility import evaluate_order_feasibility
from gym.domain.spot_risk import (
    SpotAdmissionRisk,
    SpotGrossRiskPolicy,
    SpotRiskDenied,
    SpotRiskInputsUnavailable,
    illustrative_spot_stresses,
)
from gym.services.trading.workflow_oms import WorkflowOMS
from tests.support import START
from tests.test_v51_contracts import request
from tests.test_workflow_oms import BTC, SCOPE, USDT


def policy(cap=Fraction(41, 50), marks=None):
    marks = {"BTC": 100} if marks is None else marks
    return SpotGrossRiskPolicy("USDT", marks, cap, illustrative_spot_stresses(marks, "USDT"))


def test_spot_risk_reports_reduction_and_refuses_missing_marks():
    balances = ((LedgerAccount(USDT, C.ASSET_AVAILABLE), 2000), (LedgerAccount(BTC, C.ASSET_AVAILABLE), 800))
    terms = SpotOrderTerms(BTC, USDT, "SELL")
    risk = SpotAdmissionRisk(policy(Fraction(1, 2)), 3990)
    assert SpotAdmissionRisk.from_body(risk.body()).body() == risk.body()
    report = risk.assess(balances, (), terms, 400, 0)
    assert report.allowed and report.reason == "MONOTONE_BREACH_REDUCTION"
    assert len(report.bounds) == 16 and report.bounds[0].previous == Fraction(3, 10)
    with pytest.raises(SpotRiskInputsUnavailable, match="missing USDT risk mark for BTC"):
        SpotAdmissionRisk(policy(marks={}), 3990).assess(balances, (), terms, 400, 0)


def test_unknown_buy_counts_in_stressed_admission_until_settled(tmp_path):
    store = FinancialStore(tmp_path / "financial.db")
    opening = store.commit_transaction(AccountingTransaction(
        SCOPE, "cash", "OPENING", transfer(USDT, 20_000, C.EQUITY_OPENING, C.ASSET_AVAILABLE),
    ), committed_at=START)
    oms = WorkflowOMS(store, SCOPE)
    envelope = evaluate_order_feasibility(request(desired_qty=Decimal(".8")))
    terms = SpotOrderTerms(BTC, USDT, "BUY")
    risk_policy = policy()

    def admit(order_id, expected_seq):
        return oms.admit(order_id, "frame", expected_seq, terms, envelope, {"USDT": USDT}, at=START,
                         risk_policy=risk_policy)

    assert oms.assess_risk(opening.seq, terms, envelope, risk_policy).allowed
    first = admit("first", opening.seq)
    assert admit("first", opening.seq) == first
    oms.observe("sent", OrderEvent("first", OrderEventKind.BEGIN_SEND), at=START)
    unknown = oms.observe("unknown", OrderEvent("first", OrderEventKind.DELIVERY_UNKNOWN), at=START)
    report = oms.assess_risk(unknown.seq, terms, envelope, risk_policy)
    assert not report.allowed
    assert next(row for row in report.bounds if row.scenario == "HARD").worst <= 0
    assert next(row for row in report.bounds if row.scenario == "STABLECOIN_DEPEG").worst > 0
    with pytest.raises(StaleAdmissionError):
        admit("second", first.seq)
    with pytest.raises(SpotRiskDenied, match="RISK_LIMIT_BREACH"):
        admit("second", unknown.seq)
    assert store.scope_sequence(SCOPE) == unknown.seq and store.attempt(SCOPE, "second") is None
    assert store.reservations(SCOPE, "first") == {USDT: envelope.reservations[0].total_quanta}
    oms.observe("terminal", OrderEvent("first", OrderEventKind.TERMINAL, 0), at=START)
    settled = oms.settle("settled", OrderEvent("first", OrderEventKind.SETTLED, 0, "a" * 64, "b" * 64),
                         store.reservations(SCOPE, "first"), at=START)
    second = admit("second", settled.seq)
    assert store.verify() == second
