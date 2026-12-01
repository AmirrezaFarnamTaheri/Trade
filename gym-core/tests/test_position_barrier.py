from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest

from gym.adapters.persistence.financial_store import FinancialStore
from gym.domain.accounting.capital import StrategyStop
from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import (
    AccountingInvariantError,
    AccountingTransaction,
    transfer,
)
from gym.domain.accounting.lot_projection import LotEvent, LotMutation
from gym.domain.accounting.order_attempt import (
    OrderEvent,
    OrderEventKind,
    SpotOrderTerms,
)
from gym.domain.execution.feasibility import OrderSide, evaluate_order_feasibility
from gym.domain.execution.workflows import BarrierQuote, BarrierTrigger, epoch_ns
from gym.domain.forecasts.proposals import BarrierSpec
from gym.domain.model import BookTop
from gym.services.trading.account_twin import AccountDigitalTwin
from gym.services.trading.capital_arbiter import CapitalLeaseService
from gym.services.trading.workflow_oms import SpotFill, WorkflowOMS

from .support import START
from .test_capital_arbiter import candidate
from .test_strategy_stop import _lot, _revision, _store
from .test_v51_contracts import request
from .test_workflow_oms import BTC, SCOPE, USDT


def _book(at, bid, ask, flags=(), symbol="BTCUSDT"):
    return BookTop(symbol, at, Decimal(bid), Decimal(ask), Decimal(1), Decimal(1), frozenset(flags))


def test_protective_barriers_latch_original_price_and_clock_rules_and_admit_bound_exit(tmp_path):
    store = _store(tmp_path)
    oms = WorkflowOMS(store, SCOPE)
    expiry = START + timedelta(minutes=5)
    barrier = BarrierSpec(Decimal(98), Decimal(104), epoch_ns(expiry))
    for name in ("stop-lot", "target-lot", "time-lot"):
        identity = replace(_lot(name), barrier=barrier)
        store.commit_transaction(AccountingTransaction(
            SCOPE, "open:" + name, "OPENING", transfer(BTC, 1000, C.EQUITY_OPENING, C.ASSET_AVAILABLE),
            lot_events=(LotEvent(identity, LotMutation.OPEN, 1000, 1000, 10000),),
        ), committed_at=START)
    at = START + timedelta(seconds=5)
    market = "wallex:BTCUSDT"
    crossing = _book(at, 97, 98)
    assert oms.evaluate_protective_barrier("stop-lot", at=at, instrument_id=market, book=crossing) is None
    oms.stop_strategy(StrategyStop("alpha", "SUSPENDED", "protection", 3), _revision(store), at=at)
    with pytest.raises(AccountingInvariantError, match="known scoped state"):
        oms.evaluate_protective_barrier("stop-lot", at=START, instrument_id=market, book=_book(START, 97, 98))
    for instrument, book in (
        ("elsewhere:BTCUSDT", crossing), (market, _book(at, 97, 98, symbol="ETHUSDT")),
        (market, _book(at + timedelta(seconds=1), 97, 98)),
        (market, _book(at - timedelta(seconds=121), 97, 98)), (market, _book(at, 97, 98, ("STALE",))),
        (market, _book(at, 103, 104)),
    ):
        assert oms.evaluate_protective_barrier("stop-lot", at=at, instrument_id=instrument, book=book) is None
    fabricated = BarrierTrigger("stop-lot", "TARGET", epoch_ns(at),
                                BarrierQuote(market, epoch_ns(at), Decimal(97), Decimal(98)))
    with pytest.raises(AccountingInvariantError, match="frozen prices or clock"):
        store.commit_barrier_trigger(SCOPE, fabricated, _revision(store), committed_at=at)
    stop = oms.evaluate_protective_barrier("stop-lot", at=at, instrument_id=market, book=crossing)
    assert stop.reason == "STOP" and stop.quote.bid == Decimal(97)
    lot_identity = replace(_lot("stop-lot"), barrier=barrier)
    with pytest.raises(AccountingInvariantError, match="assigned to a protective barrier"):
        store.commit_transaction(AccountingTransaction(
            SCOPE, "move-triggered-lot", "LOT_INTERNAL_TRANSFER", (),
            lot_events=(LotEvent(lot_identity, LotMutation.INTERNAL_XFER_OUT, -1000, 0, -10000),
                        LotEvent(_lot("unassigned-lot"), LotMutation.INTERNAL_XFER_IN, 1000, 1000, 10000)),
        ), committed_at=at)
    with pytest.raises(AccountingInvariantError, match="assigned to a protective barrier"):
        store.commit_transaction(AccountingTransaction(
            SCOPE, "move-armed-lot", "LOT_INTERNAL_TRANSFER", (),
            lot_events=(LotEvent(replace(_lot("time-lot"), barrier=barrier), LotMutation.INTERNAL_XFER_OUT, -1000, 0, -10000),
                        LotEvent(_lot("new-owner-lot"), LotMutation.INTERNAL_XFER_IN, 1000, 1000, 10000)),
        ), committed_at=at)
    assert oms.evaluate_protective_barrier("target-lot", at=at, instrument_id=market,
                                          book=_book(at, 104, 105)).reason == "TARGET"
    reopened = FinancialStore(store.path)
    oms = WorkflowOMS(reopened, SCOPE)
    assert oms.evaluate_protective_barrier("stop-lot", at=at, instrument_id=market, book=_book(at, 105, 106)) == stop
    assert oms.evaluate_protective_barrier("stop-lot", at=START) is None
    assert oms.evaluate_protective_barrier("time-lot", at=expiry - timedelta(microseconds=1)) is None

    offer = candidate("exit-capital", rank=3, quantity=1000)
    offer = replace(offer, request=replace(offer.request, asset="BTC", engine_id="protection"))
    CapitalLeaseService(reopened, SCOPE).grant(offer, BTC, "protection", _revision(reopened), at=at, strategy_id="alpha")
    envelope = evaluate_order_feasibility(request(
        side=OrderSide.SELL, desired_qty=Decimal("0.5"), limit_price=Decimal(99),
        available_balances={("wallex", "paper", "BTC"): 1000},
    ))
    terms = SpotOrderTerms(BTC, USDT, "SELL")
    with pytest.raises(ValueError, match="recorded barrier trigger"):
        oms.admit_barrier_exit("premature", "time-lot", "frame", terms, envelope, {"BTC": BTC},
                               at=at, capital_lease_id="exit-capital")
    with pytest.raises(AccountingInvariantError, match="bind an available barrier"):
        oms.admit("forged", "frame", _revision(reopened), terms, envelope, {"BTC": BTC},
                  at=at, capital_lease_id="exit-capital", protective_lot_id="stop-lot", barrier_trigger_sha256="a" * 64)
    oms.admit_barrier_exit("exit", "stop-lot", "frame", terms, envelope, {"BTC": BTC}, at=at,
                           capital_lease_id="exit-capital")
    for kind in (OrderEventKind.BEGIN_SEND, OrderEventKind.WORKING):
        oms.observe("exit:" + kind.value, OrderEvent("exit", kind), at=at)
    oms.fill("exit", SpotFill("protective-fill", 500, 4950, USDT, 8), at=at)
    lot = next(row for row in reopened.lots(SCOPE) if row.identity.lot_id == "stop-lot")
    assert lot.identity.barrier == barrier
    assert (lot.open_quanta, lot.cost_basis_quanta) == (500, 5000)
    time_trigger = oms.evaluate_protective_barrier("time-lot", at=expiry)
    assert time_trigger.reason == "EXPIRY" and time_trigger.quote is None
    report = AccountDigitalTwin(reopened.path, SCOPE).project()
    assert {row["reason"] for row in report["barrier_triggers"]} == {"STOP", "TARGET", "EXPIRY"}
    assert any(row["identity"].get("barrier") == barrier.body() for row in report["lots"])
    assert report["funded_authority"] is False


def test_overlapping_ticks_share_one_durable_first_trigger(tmp_path):
    store = _store(tmp_path)
    oms = WorkflowOMS(store, SCOPE)
    at = START + timedelta(seconds=5)
    barrier = BarrierSpec(Decimal(98), Decimal(104), epoch_ns(at + timedelta(minutes=5)))
    identity = replace(_lot("racing-lot"), barrier=barrier)
    store.commit_transaction(AccountingTransaction(
        SCOPE, "open-racing", "OPENING", transfer(BTC, 1000, C.EQUITY_OPENING, C.ASSET_AVAILABLE),
        lot_events=(LotEvent(identity, LotMutation.OPEN, 1000, 1000, 10000),),
    ), committed_at=START)
    oms.stop_strategy(StrategyStop("alpha", "SUSPENDED", "protection", 4), _revision(store), at=at)
    expected = _revision(store)

    def save(reason, bid, ask):
        quote = BarrierQuote("wallex:BTCUSDT", epoch_ns(at), Decimal(bid), Decimal(ask))
        return store.commit_barrier_trigger(SCOPE, BarrierTrigger(identity.lot_id, reason, epoch_ns(at), quote),
                                            expected, committed_at=at)

    with ThreadPoolExecutor(max_workers=2) as pool:
        stop = pool.submit(save, "STOP", 97, 98)
        target = pool.submit(save, "TARGET", 104, 105)
        assert stop.result() == target.result()
    state = FinancialStore.scope_snapshot(store.path, SCOPE)
    assert state.barrier_triggers == (stop.result(),)
    assert state.scope_seq == expected + 1
