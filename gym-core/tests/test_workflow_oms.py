import sqlite3
from contextlib import closing
from datetime import timedelta
from decimal import Decimal

import pytest

from gym.adapters.persistence.financial_store import (
    AdmissionsFrozenError,
    FinancialStore,
)
from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import (
    AccountingInvariantError,
    AccountingTransaction,
    FinancialEnvironment,
    LedgerAccount,
    LedgerScope,
    transfer,
)
from gym.domain.accounting.order_attempt import (
    CancelLifecycle,
    OrderEvent,
    OrderEventKind,
    OrderLifecycle,
    OrderSettlement,
    ParentSettlement,
    SpotOrderTerms,
)
from gym.domain.accounting.reconciliation import reconciliation_key
from gym.domain.execution.feasibility import OrderSide, evaluate_order_feasibility
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.services.trading.workflow_oms import SpotFill, WorkflowOMS
from tests.support import START
from tests.test_v51_contracts import request

SCOPE = LedgerScope(FinancialEnvironment.PAPER, "wallex", "paper")
USDT, BTC = AssetScaleSpec("USDT", 2), AssetScaleSpec("BTC", 3)
AVAILABLE = LedgerAccount(USDT, C.ASSET_AVAILABLE)
HELD = LedgerAccount(USDT, C.RESERVATION_HOLD, "order-1")


def admitted(path):
    store = FinancialStore(path)
    cash = AccountingTransaction(SCOPE, "cash", "OPENING",
                                 transfer(USDT, 10000, C.EQUITY_OPENING, C.ASSET_AVAILABLE))
    opening = store.commit_transaction(cash, committed_at=START)
    planner = evaluate_order_feasibility(request())
    oms = WorkflowOMS(store, SCOPE)
    oms.admit("order-1", "frame-1", opening.seq, SpotOrderTerms(BTC, USDT, "BUY"), planner,
              {"USDT": USDT}, at=START)
    return oms


def step(oms, kind, qty=None):
    return oms.observe(kind.value, OrderEvent("order-1", kind, qty), at=START)


def test_cancel_unknown_retains_holds_and_late_fill_reconciles_after_restart(tmp_path):
    path = tmp_path / "financial.db"
    oms = admitted(path)
    assert oms.store.balance(SCOPE, HELD) == 9968
    for kind in (OrderEventKind.BEGIN_SEND, OrderEventKind.DELIVERY_UNKNOWN, OrderEventKind.BEGIN_CANCEL,
                 OrderEventKind.CANCEL_UNKNOWN, OrderEventKind.CANCEL_ACK):
        step(oms, kind)
    assert oms.store.attempt(SCOPE, "order-1").cancellation == CancelLifecycle.ACKNOWLEDGED
    assert oms.store.balance(SCOPE, HELD) == 9968
    with pytest.raises(AccountingInvariantError, match="tracked order holds"):
        oms.store.commit_transaction(AccountingTransaction(
            SCOPE, "wrong-release", "RESERVE_RELEASE",
            transfer(USDT, 1, C.RESERVATION_HOLD, C.ASSET_AVAILABLE, source_key="order-1"),
        ), committed_at=START)
    first = SpotFill("fill-1", 400, 4000, USDT, 5)
    receipt = oms.fill("order-1", first, at=START)
    step(oms, OrderEventKind.TERMINAL, 500)
    oms = WorkflowOMS(FinancialStore(path), SCOPE)
    assert oms.fill("order-1", first, at=START) == receipt
    assert oms.store.attempt(SCOPE, "order-1").lifecycle == OrderLifecycle.TERMINAL_REPORTED
    oms.fill("order-1", SpotFill("delayed-fill", 100, 1000, USDT, 2), at=START)
    assert oms.store.balance(SCOPE, HELD) == 4961
    event = OrderEvent("order-1", OrderEventKind.SETTLED, 500, "a" * 64, "b" * 64)
    closed = oms.settle("dual-receipt", event, {USDT: 4961}, at=START)
    assert oms.settle("dual-receipt", event, {USDT: 4961}, at=START) == closed
    assert oms.store.balance(SCOPE, HELD) == 0
    assert oms.store.balance(SCOPE, AVAILABLE) == 4993
    attempt = oms.store.attempt(SCOPE, "order-1")
    assert attempt.settlement == OrderSettlement.SETTLED and attempt.filled_quanta == 500
    assert oms.store.verify() == closed


def test_invalid_economic_fact_retains_observed_evidence_and_keeps_holds(tmp_path):
    path = tmp_path / "financial.db"
    oms = admitted(path)
    step(oms, OrderEventKind.BEGIN_SEND)
    step(oms, OrderEventKind.TERMINAL, 100)
    event = OrderEvent("order-1", OrderEventKind.SETTLED, 100, "a" * 64, "b" * 64)
    seq = oms.store.scope_sequence(SCOPE)
    with pytest.raises(AccountingInvariantError, match="verified terminal settlement"):
        oms.settle("premature", event, {USDT: 9968}, at=START)
    assert oms.store.balance(SCOPE, HELD) == 9968
    assert oms.store.verify().seq == seq
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT obs_event_id FROM reconciliation_breaks").fetchall() == [("premature",)]
        assert conn.execute("SELECT count(*) FROM observed_venue_events WHERE obs_event_id='premature'").fetchone() == (1,)


def test_fill_cannot_consume_open_hold_at_a_price_above_the_limit(tmp_path):
    path = tmp_path / "financial.db"
    oms = admitted(path)
    step(oms, OrderEventKind.BEGIN_SEND)
    with pytest.raises(AccountingInvariantError, match="crossed the admitted limit"):
        oms.fill("order-1", SpotFill("over-limit", 400, 4001, USDT), at=START)
    assert oms.store.attempt(SCOPE, "order-1").filled_quanta == 0
    assert oms.store.balance(SCOPE, HELD) == 9968
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT obs_event_id FROM reconciliation_breaks").fetchall() == [("fill:over-limit",)]


def test_contingent_buy_requires_the_exact_settled_sale_in_the_journal(tmp_path):
    store = FinancialStore(tmp_path / "financial.db")
    opening_postings = (*transfer(USDT, 1_000, C.EQUITY_OPENING, C.ASSET_AVAILABLE),
                        *transfer(BTC, 1_000, C.EQUITY_OPENING, C.ASSET_AVAILABLE))
    opening = store.commit_transaction(AccountingTransaction(SCOPE, "opening", "OPENING", opening_postings),
                                       committed_at=START)
    oms = WorkflowOMS(store, SCOPE)
    sell = evaluate_order_feasibility(request(side=OrderSide.SELL, limit_price=Decimal(99), desired_qty=Decimal(1),
                                              available_balances={("wallex", "paper", "BTC"): 1_000}))
    oms.admit("parent", "frame", opening.seq, SpotOrderTerms(BTC, USDT, "SELL"), sell, {"BTC": BTC}, at=START)
    oms.observe("parent:send", OrderEvent("parent", OrderEventKind.BEGIN_SEND), at=START)
    oms.fill("parent", SpotFill("known-partial", 300, 2970, USDT, 5), at=START)
    store = FinancialStore(store.path)
    oms = WorkflowOMS(store, SCOPE)
    oms.fill("parent", SpotFill("late-partial", 200, 1980, USDT, 3), at=START)
    oms.observe("parent:terminal", OrderEvent("parent", OrderEventKind.TERMINAL, 500), at=START)
    proceeds = LedgerAccount(USDT, C.CLEARING_UNSETTLED, "sale-proceeds:parent")
    assert store.balance(SCOPE, proceeds) == 4942
    assert store.balance(SCOPE, AVAILABLE) == 1000
    buy = evaluate_order_feasibility(request(desired_qty=Decimal(".5")))

    def admit_child(proof, at):
        return oms.admit("child", "frame", store.scope_sequence(SCOPE), SpotOrderTerms(BTC, USDT, "BUY"),
                         buy, {"USDT": USDT}, at=at, parent_settlements=(proof,) if proof else ())

    phantom = ParentSettlement("parent", "7" * 64)
    with pytest.raises(AccountingInvariantError, match="unavailable"):
        admit_child(phantom, START)
    with pytest.raises(AccountingInvariantError, match="ASSET_AVAILABLE"):
        admit_child(None, START)
    with pytest.raises(AccountingInvariantError, match="admitted fill or settlement"):
        store.commit_transaction(AccountingTransaction(SCOPE, "unverified-release", "RELEASE", transfer(
            USDT, 4942, C.CLEARING_UNSETTLED, C.ASSET_AVAILABLE, source_key=proceeds.sub_key)), committed_at=START)
    after = START + timedelta(seconds=1)
    event = OrderEvent("parent", OrderEventKind.SETTLED, 500, "a" * 64, "b" * 64)
    settled = oms.settle("sale:settled", event, {BTC: 500}, at=after)
    assert oms.settle("sale:settled", event, {BTC: 500}, at=after) == settled
    assert store.balance(SCOPE, proceeds) == 0
    assert store.balance(SCOPE, AVAILABLE) == 5942
    proof = store.settled_parent(SCOPE, "parent")
    assert proof.transaction_sha256 == settled.tx_sha256
    with pytest.raises(AccountingInvariantError, match="unavailable"):
        admit_child(proof, START)
    with pytest.raises(AccountingInvariantError, match="matching positive-fill settlement"):
        admit_child(phantom, after)
    admitted = admit_child(proof, after)
    assert admitted.seq == settled.seq + 1
    assert store.verify() == admitted


def test_unexplained_external_delta_locks_exact_quanta_and_blocks_unsent_buys(tmp_path):
    path = tmp_path / "financial.db"
    oms = admitted(path)
    receipt = oms.store.record_external_account_change(
        SCOPE, "unexpected", b"observed cash changed by 100 quanta", USDT, 100, 100, received_at=START,
    )
    assert oms.store.record_external_account_change(
        SCOPE, "unexpected", b"observed cash changed by 100 quanta", USDT, 100, 100, received_at=START,
    ) == receipt
    hold_id = reconciliation_key("unexpected")
    assert oms.store.reservations(SCOPE, hold_id) == {USDT: 100}
    assert oms.store.balance(SCOPE, AVAILABLE) == 32
    assert oms.store.balance(SCOPE, HELD) == 9968
    with pytest.raises(AdmissionsFrozenError, match="cannot transmit"):
        step(oms, OrderEventKind.BEGIN_SEND)
    with pytest.raises(AccountingInvariantError, match="authorized posting template"):
        oms.store.commit_transaction(AccountingTransaction(
            SCOPE, "unexpected-unlock", "RELEASE",
            transfer(USDT, 100, C.RESERVATION_HOLD, C.ASSET_AVAILABLE, source_key=hold_id),
        ), committed_at=START)
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT obs_event_id,reason_code FROM reconciliation_breaks").fetchall() == [
            ("unexpected", "EXTERNAL_ACCOUNT_CHANGE"),
        ]
    assert FinancialStore.scope_snapshot(path, SCOPE).reconciliation_breaks == 1
    assert oms.store.verify() == receipt


def test_unexplained_negative_delta_that_exceeds_available_preserves_raw_evidence(tmp_path):
    path = tmp_path / "financial.db"
    oms = admitted(path)
    opening = oms.store.verify()
    with pytest.raises(AccountingInvariantError, match="invalid resulting ASSET_AVAILABLE"):
        oms.store.record_external_account_change(SCOPE, "missing-cash", b"large missing balance", USDT, -100, 0,
                                                 received_at=START)
    assert oms.store.verify() == opening
    assert oms.store.balance(SCOPE, HELD) == 9968
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT payload FROM observed_venue_events").fetchall() == [(b"large missing balance",)]
        assert conn.execute("SELECT reason_code FROM reconciliation_breaks").fetchall() == [
            ("OBSERVED_FACT_INVARIANT_FAILED",),
        ]
