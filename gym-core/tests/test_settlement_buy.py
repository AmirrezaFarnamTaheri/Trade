import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import timedelta
from decimal import Decimal
from threading import Barrier

import pytest

from gym.adapters.persistence.financial_store import FinancialStore
from gym.cli import main
from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import (
    AccountingInvariantError,
    AccountingTransaction,
    transfer,
)
from gym.domain.accounting.order_attempt import (
    OrderEvent,
    OrderEventKind,
    SpotOrderTerms,
)
from gym.domain.accounting.settlement_buy import ContingentBuyPlan
from gym.domain.execution.feasibility import OrderSide, evaluate_order_feasibility
from gym.domain.execution.workflows import epoch_ns
from gym.domain.model import BookTop, iso
from gym.services.trading.settlement_buy import SettlementBuyWorkflow
from gym.services.trading.workflow_oms import SpotFill, WorkflowOMS
from tests.support import START
from tests.test_v51_contracts import request
from tests.test_workflow_oms import AVAILABLE, BTC, SCOPE, USDT

INSTRUMENT = "wallex:BTCUSDT"
SETTLED = START + timedelta(seconds=2)
MARKET_AT = START + timedelta(seconds=3)


def _book(at, *, ask="99.50", quantity="2"):
    return BookTop("BTCUSDT", at, Decimal("99"), Decimal(ask), Decimal(2), Decimal(quantity), frozenset())


def _queued(tmp_path, register=None):
    store = FinancialStore(tmp_path / "financial.db")
    start = store.commit_transaction(AccountingTransaction(SCOPE, "opening", "OPENING", (
        *transfer(USDT, 1000, C.EQUITY_OPENING, C.ASSET_AVAILABLE),
        *transfer(BTC, 1000, C.EQUITY_OPENING, C.ASSET_AVAILABLE),
    )), committed_at=START)
    oms = WorkflowOMS(store, SCOPE)
    plan = ContingentBuyPlan("child", "decision", INSTRUMENT, BTC, USDT, 1000, Decimal(100), 1000,
                             epoch_ns(START + timedelta(seconds=9)), 1000, ("sale",))
    queued = (SettlementBuyWorkflow(oms).queue(plan, start.seq, at=START) if register is None
              else register(store, plan))
    assert store.balance(SCOPE, AVAILABLE) == 1000
    assert store.reservations(SCOPE, plan.order_id) == {}
    sell = evaluate_order_feasibility(request(side=OrderSide.SELL, limit_price=Decimal(99), desired_qty=Decimal(1),
                                              available_balances={("wallex", "paper", "BTC"): 1000}))
    oms.admit("sale", "decision", queued.seq, SpotOrderTerms(BTC, USDT, "SELL"), sell, {"BTC": BTC}, at=START)
    oms.observe("send", OrderEvent("sale", OrderEventKind.BEGIN_SEND), at=START)
    oms.fill("sale", SpotFill("partial", 500, 4950, USDT, 8), at=START)
    oms.observe("terminal", OrderEvent("sale", OrderEventKind.TERMINAL, 500), at=START)
    return oms, plan, queued


def _settle(oms):
    return oms.settle("settled", OrderEvent("sale", OrderEventKind.SETTLED, 500, "a" * 64, "b" * 64),
                      {BTC: 500}, at=SETTLED)


def test_book_dispatch_restarts_and_resizes_from_named_net_sales(tmp_path):
    oms, plan, queued = _queued(tmp_path)
    store = FinancialStore(oms.store.path)
    runner = SettlementBuyWorkflow(WorkflowOMS(store, SCOPE))
    assert runner.queue(plan, 0, at=START) == queued
    waiting, = runner.on_book(INSTRUMENT, _book(START), request(), at=START)
    assert waiting.status == "WAITING_FOR_SALE_SETTLEMENT"
    with pytest.raises(AccountingInvariantError, match="bypasses its queued plan"):
        oms.admit("child", "decision", store.scope_sequence(SCOPE), SpotOrderTerms(BTC, USDT, "BUY"),
                  evaluate_order_feasibility(request()), {"USDT": USDT}, at=START)
    parent = _settle(oms)
    store.commit_transaction(AccountingTransaction(SCOPE, "late-deposit", "DEPOSIT", transfer(
        USDT, 10_000, C.EQUITY_EXTERNAL_FLOW, C.ASSET_AVAILABLE)), committed_at=SETTLED)
    stale, = runner.on_book(INSTRUMENT, _book(START), request(), at=MARKET_AT)
    assert stale.status == "BOOK_BEFORE_SETTLEMENT"
    too_expensive, = runner.on_book(INSTRUMENT, _book(MARKET_AT, ask="101"), request(), at=MARKET_AT)
    assert too_expensive.status == "UNCROSSABLE_WITHIN_LIMIT_BOUND"
    action, = runner.on_book(INSTRUMENT, _book(MARKET_AT), request(), at=MARKET_AT)
    assert action.status == "ADMITTED"
    state = store.contingent_buy_state(SCOPE, "child")
    assert state.sales[0].proof.transaction_sha256 == parent.tx_sha256
    assert state.sales[0].net_quote_quanta == 4942
    order = store.attempt(SCOPE, "child")
    assert 580 <= order.requested_quanta < 600
    assert store.reservations(SCOPE, "child")[USDT] <= 5942
    assert store.balance(SCOPE, AVAILABLE) >= 10_000
    retry = runner.evaluate("child", INSTRUMENT, _book(MARKET_AT), request(), at=MARKET_AT)
    assert retry.receipt == action.receipt and retry.status == "ALREADY_ADMITTED"
    assert not runner.on_book(INSTRUMENT, _book(MARKET_AT), request(), at=MARKET_AT)
    assert store.verify() == action.receipt


def test_racing_books_share_the_first_contingent_admission(tmp_path, monkeypatch):
    oms, _, _ = _queued(tmp_path)
    _settle(oms)
    gateway = Barrier(2)
    snapshot = oms.store.contingent_buy_state

    def simultaneous(scope, order_id):
        state = snapshot(scope, order_id)
        gateway.wait(timeout=5)
        return state

    monkeypatch.setattr(oms.store, "contingent_buy_state", simultaneous)
    runner = SettlementBuyWorkflow(oms)

    def evaluate(ask):
        return runner.evaluate("child", INSTRUMENT, _book(MARKET_AT, ask=ask), request(), at=MARKET_AT)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(evaluate, ("99.50", "99.75"))
    assert first.receipt == second.receipt == oms.store.verify()
    assert FinancialStore.scope_snapshot(oms.store.path, SCOPE).reconciliation_breaks == 0


def test_cli_journals_the_plan_and_processes_a_causal_market_event(tmp_path, capsys):
    journal = tmp_path / "financial.db"
    cli = ["account-settlement-buy", str(journal), "--environment", "paper", "--venue", "wallex", "--account", "paper"]

    def register(store, plan):
        path = tmp_path / "plan.json"
        path.write_text(json.dumps({"at": iso(START), "plan": plan.body()}), encoding="utf-8")
        assert main([*cli, "--queue", str(path)]) == 0
        report = json.loads(capsys.readouterr().out)
        assert report["status"] == "QUEUED" and report["plan_sha256"] == plan.sha256
        return store.verify()

    oms, _, _ = _queued(tmp_path, register=register)
    _settle(oms)
    event = {"at": iso(MARKET_AT), "known_at": iso(MARKET_AT), "instrument_id": INSTRUMENT,
             "bid": "99", "ask": "99.50", "bid_qty": "1", "ask_qty": "0.20", "rules_known_at": iso(START),
             "rules": asdict(request().rules), "third_fee_quote_per_unit": None}
    path = tmp_path / "book.json"
    future = {**event, "rules_known_at": iso(MARKET_AT + timedelta(seconds=1))}
    path.write_text(json.dumps(future, default=str), encoding="utf-8")
    args = [*cli, "--book", str(path)]
    assert main(args) == 2
    assert "already be known" in capsys.readouterr().err
    path.write_text(json.dumps(event, default=str), encoding="utf-8")
    assert main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["funded_authority"] is False
    assert report["actions"][0]["status"] == "ADMITTED"
    assert oms.store.attempt(SCOPE, "child").requested_quanta == 200
    head = oms.store.verify()
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["actions"] == []
    assert oms.store.verify() == head
