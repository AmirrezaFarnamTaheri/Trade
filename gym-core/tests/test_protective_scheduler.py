import json
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

from gym.adapters.persistence.financial_store import FinancialStore
from gym.cli import main
from gym.domain.accounting.capital import StrategyStop
from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import AccountingTransaction, transfer
from gym.domain.accounting.lot_projection import LotEvent, LotMutation
from gym.domain.accounting.order_attempt import OrderLifecycle, SpotOrderTerms
from gym.domain.execution.feasibility import OrderSide
from gym.domain.execution.workflows import BarrierSpec, epoch_ns
from gym.domain.model import iso
from gym.services.trading.capital_arbiter import CapitalLeaseService
from gym.services.trading.scheduler import BarrierExitIntent, PositionBarrierScheduler
from gym.services.trading.workflow_oms import WorkflowOMS

from .support import START
from .test_capital_arbiter import candidate
from .test_position_barrier import _book
from .test_strategy_stop import _lot, _revision, _store
from .test_v51_contracts import request
from .test_workflow_oms import BTC, SCOPE, USDT


def _open_barrier(store, lot_id, expires):
    policy = BarrierSpec(Decimal(98), Decimal(104), epoch_ns(expires))
    identity = replace(_lot(lot_id), barrier=policy)
    store.commit_transaction(AccountingTransaction(
        SCOPE, "new:" + lot_id, "OPENING", transfer(BTC, 1000, C.EQUITY_OPENING, C.ASSET_AVAILABLE),
        lot_events=(LotEvent(identity, LotMutation.OPEN, 1000, 1000, 10000),),
    ), committed_at=START)


def test_replay_dispatches_qualified_book_and_automatic_deadline_on_a_journal_copy(tmp_path, capsys):
    store = _store(tmp_path)
    _open_barrier(store, "book-lot", START + timedelta(minutes=5))
    _open_barrier(store, "clock-lot", START + timedelta(milliseconds=251))
    WorkflowOMS(store, SCOPE).stop_strategy(
        StrategyStop("alpha", "SUSPENDED", "protection", 4), _revision(store), at=START)
    initial = store.verify()
    tick = START + timedelta(milliseconds=300)
    known = START + timedelta(milliseconds=120)
    scenario = tmp_path / "scenario.json"
    scenario.write_text(json.dumps({
        "from": iso(START), "to": iso(START + timedelta(seconds=1)),
        "books": [{"instrument_id": "wallex:BTCUSDT", "known_at": iso(known),
                   "bid": "97", "ask": "98", "bid_qty": "1", "ask_qty": "1"}],
    }), encoding="utf-8")
    args = ["account-twin", str(store.path), "--environment", "paper", "--venue", "wallex",
            "--account", "paper", "--protective-replay", str(scenario)]
    assert main(args) == 0
    report = json.loads(capsys.readouterr().out)
    # Both lots match the book. The other case below verifies a deadline with no book.
    assert [row["trigger"]["reason"] for row in report["actions"]] == ["STOP", "STOP"]
    assert report["final_head"]["seq"] == initial.seq + 2
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out) == report
    assert store.verify() == initial
    assert not FinancialStore.scope_snapshot(store.path, SCOPE).barrier_triggers

    scenario.write_text(json.dumps({"from": iso(START), "to": iso(tick), "books": []}), encoding="utf-8")
    assert main(args) == 0
    report = json.loads(capsys.readouterr().out)
    result, = report["actions"]
    assert result["trigger"] == {"lot_id": "clock-lot", "reason": "EXPIRY", "triggered_at_ns": str(epoch_ns(tick)),
                                  "quote": None}
    assert report["deadline_tick_ms"] == 100
    assert report["funded_authority"] is False
    assert store.verify() == initial

    scenario.write_text(json.dumps({
        "from": iso(START), "to": iso(tick),
        "books": [{"instrument_id": "wallex:BTCUSDT", "known_at": iso(tick),
                   "bid": "97", "ask": "98", "bid_qty": "1", "ask_qty": "1"}],
    }), encoding="utf-8")
    assert main(args) == 0
    report = json.loads(capsys.readouterr().out)
    expiry, stop = (row["trigger"] for row in report["actions"])
    assert (expiry["lot_id"], expiry["reason"], expiry["quote"]) == ("clock-lot", "EXPIRY", None)
    assert (stop["lot_id"], stop["reason"]) == ("book-lot", "STOP")
    assert stop["triggered_at_ns"] == expiry["triggered_at_ns"] == str(epoch_ns(tick))
    assert store.verify() == initial


def test_scheduler_admits_from_observed_depth_after_recovery_and_deduplicates_work(tmp_path):
    store = _store(tmp_path)
    _open_barrier(store, "planned", START + timedelta(minutes=5))
    oms = WorkflowOMS(store, SCOPE)
    calls = []

    def plan(state, trigger, book, at):
        calls.append((state.lot.identity.lot_id, trigger.reason, book.bid, at))
        terms = SpotOrderTerms(BTC, USDT, "SELL")
        plan_request = request(side=OrderSide.SELL, desired_qty=Decimal("0.5"), limit_price=Decimal(95),
                               available_balances={("wallex", "paper", "BTC"): 1000})
        return BarrierExitIntent("triggered-sell", "frame", "exit", terms, plan_request, {"BTC": BTC})

    scheduler = PositionBarrierScheduler(oms, start_at=START, plan_exit=plan)
    assert scheduler.on_book("wallex:BTCUSDT", _book(START, 97, 98), at=START) == []
    oms.stop_strategy(StrategyStop("alpha", "SUSPENDED", "protection", 3), _revision(store), at=START)
    offer = candidate("exit", rank=3, quantity=1000)
    offer = replace(offer, request=replace(offer.request, asset="BTC", engine_id="protection"))
    CapitalLeaseService(store, SCOPE).grant(offer, BTC, "frame", _revision(store), at=START, strategy_id="alpha")
    assert scheduler.on_book("wallex:ETHUSDT", _book(START, 97, 98, symbol="ETHUSDT"), at=START) == []
    assert calls == []
    thin = replace(_book(START, 97, 98), bid_qty=None)
    triggered, deferred = scheduler.on_book("wallex:BTCUSDT", thin, at=START)
    assert triggered.status == "TRIGGERED" and deferred.rejection_code == "MISSING_TOP_SIZE"
    clock = START + timedelta(milliseconds=150)
    # A fresh instance must resume the saved stop even after the quote recovers.
    scheduler = PositionBarrierScheduler(oms, start_at=clock, plan_exit=plan)
    recovered = replace(_book(clock, 99, 100), bid_qty=Decimal("0.125"))
    admitted, = scheduler.on_book("wallex:BTCUSDT", recovered, at=clock)
    assert admitted.status == "EXIT_ADMITTED" and admitted.trigger == triggered.trigger
    order = store.attempt(SCOPE, "triggered-sell")
    assert order.requested_quanta == 125
    assert order.lifecycle == OrderLifecycle.INTENT_LOGGED
    assert store.reservations(SCOPE, order.order_id) == {BTC: 125}
    assert scheduler.on_book("wallex:BTCUSDT", recovered, at=clock) == []
    assert len(calls) == 2 and store.verify() == admitted.receipt
