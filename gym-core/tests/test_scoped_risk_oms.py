"""OMS integration witness; requires the full locked runtime dependencies."""

from decimal import Decimal

from gym.adapters.persistence.financial_store import FinancialStore
from gym.domain.accounting.order_attempt import SpotOrderTerms
from tests.test_scoped_risk import BTC, CASH, START, A, B, opening, risk


def test_workflow_oms_preserves_portfolio_gate_on_feasible_direct_order(tmp_path):
    from gym.domain.execution.feasibility import (
        FeasibilityBook,
        OrderFeasibilityRequest,
        OrderSide,
        PriceIntentMode,
        VenueInstrumentRules,
        evaluate_order_feasibility,
    )
    from gym.services.trading.workflow_oms import WorkflowOMS

    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    second = opening(store, B, 100)
    rules = VenueInstrumentRules(A.venue_id, "alpha:BTCUSDT", "BTC", "USDT", 0, 0, 1, Decimal(1),
        1, None, Decimal(1), None, None, None, "quote", None, None, Decimal(0), Decimal(0), True)
    book = FeasibilityBook(((Decimal(9), Decimal(3)),), ((Decimal(10), Decimal(3)),), 0)
    envelope = evaluate_order_feasibility(OrderFeasibilityRequest(rules, A.account_id, OrderSide.BUY,
        PriceIntentMode.MARKETABLE_LIMIT_BOUNDED, Decimal(10), Decimal(1), book, 10,
        {(A.venue_id, A.account_id, "USDT"): 100}))
    assert envelope.feasible
    oms = WorkflowOMS(store, A)
    admitted = oms.admit("buy", "frame", first.seq, SpotOrderTerms(BTC, CASH, "BUY"), envelope, {"USDT": CASH},
        at=START, risk_policy=risk().policy, portfolio_scope_revisions=((A, first.seq), (B, second.seq)))
    assert store.verify() == admitted and store.reservations(A, "buy") == {CASH: 10}
