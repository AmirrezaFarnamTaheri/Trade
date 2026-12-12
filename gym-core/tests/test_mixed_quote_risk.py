"""Mixed-quote spot risk retains one exact reporting unit and distinct custody."""

from datetime import timedelta
from decimal import Decimal
from fractions import Fraction

import pytest

from gym.adapters.persistence.financial_store import (
    FinancialStore,
    ProposalAdmissionCommand,
    StaleAdmissionError,
)
from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import AccountingTransaction, transfer
from gym.domain.accounting.order_attempt import (
    OrderEvent,
    OrderEventKind,
    SpotOrderTerms,
)
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
from gym.domain.spot_risk import (
    SpotAdmissionRisk,
    SpotGrossRiskPolicy,
    SpotRiskDenied,
    illustrative_spot_stresses,
)
from gym.services.trading.workflow_oms import WorkflowOMS
from tests.test_scoped_risk import BTC, CASH, START, A, B

USD = AssetScaleSpec("USD", 2)
TMN = AssetScaleSpec("TMN", 0)


def policy(cap=Fraction(1, 2)):
    marks, cash = {"BTC": Fraction(10)}, {"USD": Fraction(1), "TMN": Fraction(1, 100)}
    return SpotAdmissionRisk(SpotGrossRiskPolicy("USDT", marks, cap,
        illustrative_spot_stresses(marks, "USDT", cash), cash), 0)


def fund(store, scope, balances):
    postings = tuple(row for scale, amount in balances for row in transfer(scale, amount, C.EQUITY_OPENING, C.ASSET_AVAILABLE))
    return store.commit_transaction(AccountingTransaction(scope, "opening", "OPENING", postings), committed_at=START)


def buy(scope, revisions, name, quote, reserve, quantity=1, risk=None):
    terms = SpotOrderTerms(BTC, quote, "BUY", limit_price=Decimal("10") if quote != TMN else Decimal("1000"))
    order = OrderEvent(name, OrderEventKind.ADMIT, quantity, terms=terms)
    tx = AccountingTransaction(scope, "admit:" + name, "RESERVE_CREATE", transfer(
        quote, reserve, C.ASSET_AVAILABLE, C.RESERVATION_HOLD, destination_key=name),
        origin_frame_id="mixed-quote-frame", order_event=order)
    return ProposalAdmissionCommand(tx, dict(revisions)[scope], risk or policy(), portfolio_scope_revisions=revisions)


def test_mixed_quote_policy_roundtrip_and_legacy_serialization():
    value = policy()
    assert value.body()["schema"] == "gross-spot-risk/2"
    assert value.body()["cash_marks"] == {"USD": "1", "TMN": "1/100"}
    assert SpotAdmissionRisk.from_body(value.body()).body() == value.body()
    from tests.test_scoped_risk import risk
    assert risk().body()["schema"] == "gross-spot-risk/1"
    assert "cash_marks" not in risk().body()
    assert SpotAdmissionRisk.from_body(risk().body()).body() == risk().body()


def test_currency_and_account_cash_are_not_fungible(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = fund(store, A, ((USD, 100000), (TMN, 500)))
    second = fund(store, B, ((TMN, 100000), (CASH, 100)))
    terms = SpotOrderTerms(BTC, TMN, "BUY")
    observed = FinancialStore.assess_portfolio_spot_risk(store.path, {A: first.seq, B: second.seq}, A,
        policy(), terms, 1, 1000)
    assert not observed.risk.allowed
    assert any(row.custody and row.scenario == "HARD" and row.worst == 5 for row in observed.risk.bounds)
    assert store.verify() == second


def test_mixed_quote_atomic_mandate_and_replay(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = fund(store, A, ((USD, 10000), (CASH, 100)))
    second = fund(store, B, ((TMN, 10000),))
    mandate = PortfolioRiskMandate("mixed-quotes", (A, B), policy().policy, START,
        START + timedelta(minutes=5), "declared-fx-and-base-marks", "declared-rights")
    registered = store.register_portfolio_risk(mandate, ((A, first.seq), (B, second.seq)), committed_at=START)
    vector = ((A, registered.seq), (B, second.seq))
    first_buy = store.commit_transaction(buy(A, vector, "usd-buy", USD, 1000), committed_at=START)
    assert store.verify() == first_buy
    with pytest.raises(StaleAdmissionError):
        store.commit_transaction(buy(B, vector, "tmn-buy", TMN, 1000), committed_at=START)
    vector = ((A, first_buy.seq), (B, second.seq))
    second_buy = store.commit_transaction(buy(B, vector, "tmn-buy", TMN, 1000), committed_at=START)
    assert store.verify() == second_buy
    sent = WorkflowOMS(store, B).observe("send-tmn", OrderEvent("tmn-buy", OrderEventKind.BEGIN_SEND), at=START)
    assert store.verify() == sent


def test_pending_foreign_quote_buy_counts_against_aggregate_weight(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = fund(store, A, ((USD, 10000),))
    second = fund(store, B, ((TMN, 10000),))
    vector = ((A, first.seq), (B, second.seq))
    # Both accounts can independently afford five units at their own quote rate.
    # The first seven-unit order is explicitly unmandated to establish an existing working order.
    command = buy(B, vector, "working", TMN, 7000, 7)
    unmandated = ProposalAdmissionCommand(command.transaction, second.seq)
    working = store.commit_transaction(unmandated, committed_at=START)
    terms = SpotOrderTerms(BTC, USD, "BUY")
    observed = FinancialStore.assess_portfolio_spot_risk(store.path, {A: first.seq, B: working.seq}, A,
        policy(), terms, 4, 4000)
    assert not observed.risk.allowed
    assert any(not row.custody and row.scenario == "HARD" and row.worst == Fraction(1, 20)
               for row in observed.risk.bounds)
    with pytest.raises(SpotRiskDenied):
        store.commit_transaction(buy(A, ((A, first.seq), (B, working.seq)), "usd-buy", USD, 4000, 4), committed_at=START)
    assert store.verify() == working


def test_mixed_quote_policy_refuses_unpriced_third_currency_reservation(tmp_path):
    from dataclasses import replace

    from gym.domain.spot_risk import SpotRiskInputsUnavailable

    store = FinancialStore(tmp_path / "ledger.sqlite")
    opened = fund(store, A, ((USD, 10000), (TMN, 10000)))
    command = buy(A, ((A, opened.seq),), "fee-in-tmn", USD, 1000)
    transaction = replace(command.transaction, postings=command.transaction.postings + transfer(
        TMN, 1000, C.ASSET_AVAILABLE, C.RESERVATION_HOLD, destination_key="fee-in-tmn"))
    with pytest.raises(SpotRiskInputsUnavailable, match="third.currency"):
        store.commit_transaction(replace(command, transaction=transaction), committed_at=START)
    assert store.verify() == opened
    unmandated = store.commit_transaction(ProposalAdmissionCommand(transaction, opened.seq), committed_at=START)
    with pytest.raises(SpotRiskInputsUnavailable, match="third.currency"):
        store.assess_spot_risk(A, unmandated.seq, policy(), SpotOrderTerms(BTC, USD, "BUY"), 1, 1000)
    assert store.verify() == unmandated


def test_mixed_quote_risk_report_accepts_native_policy_without_rewriting(tmp_path):
    from gym.services.trading.account_twin import portfolio_risk_report

    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = fund(store, A, ((USD, 100000), (TMN, 500)))
    last = fund(store, B, ((TMN, 100000),))
    request = {
        "schema": "portfolio-spot-risk/1",
        "scope_revisions": [{"venue_id": A.venue_id, "account_id": A.account_id, "scope_seq": first.seq},
                            {"venue_id": B.venue_id, "account_id": B.account_id, "scope_seq": last.seq}],
        "risk": policy().body(),
        "terms": {"base": {"asset": "BTC", "atomic_exponent": 0},
                  "quote": {"asset": "TMN", "atomic_exponent": 0}, "side": "BUY",
                  "limit_price": None, "proceeds_on_settlement": False},
        "quantity_quanta": 1, "quote_reserve_quanta": 1000,
    }
    report = portfolio_risk_report(store.path, A, request)
    assert not report["allowed"] and not report["funded_authority"]
    assert any(row["custody"] and row["scenario"] == "HARD" and row["worst"] == "5" for row in report["bounds"])
    assert store.verify() == last
    with pytest.raises(ValueError):
        portfolio_risk_report(store.path, A, {**request, "risk": {**request["risk"], "cash_marks": {"TMN": "1/0"}}})
