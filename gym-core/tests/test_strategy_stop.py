from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal

import pytest

from gym.adapters.persistence.financial_store import FinancialStore, StaleAdmissionError
from gym.domain.accounting.capital import (
    STRATEGY_STOP,
    CapitalAdmissionDenied,
    LeaseState,
    StrategyStop,
)
from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import (
    AccountingInvariantError,
    AccountingTransaction,
    transfer,
)
from gym.domain.accounting.lot_projection import LotEvent, LotIdentity, LotMutation
from gym.domain.accounting.order_attempt import (
    CancelLifecycle,
    OrderEvent,
    OrderEventKind,
    OrderLifecycle,
    SpotOrderTerms,
)
from gym.domain.execution.feasibility import OrderSide, evaluate_order_feasibility
from gym.services.trading.account_twin import AccountDigitalTwin
from gym.services.trading.capital_arbiter import CapitalLeaseService
from gym.services.trading.workflow_oms import SpotFill, WorkflowOMS

from .support import START
from .test_capital_arbiter import candidate
from .test_v51_contracts import request
from .test_workflow_oms import BTC, SCOPE, USDT


def _lot(name):
    return LotIdentity(name, "alpha", "engine", "same-thesis", "BTC", "BTCUSDT", "USDT")


def _store(tmp_path):
    store = FinancialStore(tmp_path / "financial.db")
    store.commit_transaction(AccountingTransaction(
        SCOPE, "initial", "OPENING",
        (*transfer(USDT, 80_000, C.EQUITY_OPENING, C.ASSET_AVAILABLE),
         *transfer(BTC, 4_000, C.EQUITY_OPENING, C.ASSET_AVAILABLE)),
        lot_events=(LotEvent(_lot("existing-lot"), LotMutation.OPEN, 2000, 2000, 19200),),
    ), committed_at=START)
    return store


def _revision(store):
    return store.scope_sequence(SCOPE)


def _admit(oms, order_id, lease):
    return oms.admit(order_id, "entry-frame", _revision(oms.store), SpotOrderTerms(BTC, USDT, "BUY"),
                     evaluate_order_feasibility(request()), {"USDT": USDT}, at=START, capital_lease_id=lease)


def _observe(oms, order_id, kind, qty=None):
    oms.observe(f"{order_id}:{kind.value}", OrderEvent(order_id, kind, qty), at=START)


def test_strategy_stop_cancels_entries_keeps_uncertain_holds_and_protects_late_lots(tmp_path):
    store = _store(tmp_path)
    leases, oms = CapitalLeaseService(store, SCOPE), WorkflowOMS(store, SCOPE)
    leases.grant(candidate("alpha-entry", quantity=30_000), USDT, "frame", _revision(store), at=START, strategy_id="alpha")
    leases.grant(candidate("beta-entry", quantity=10_000), USDT, "frame", _revision(store), at=START, strategy_id="beta")
    leases.grant(candidate("alpha-protective", rank=3, quantity=10_000), USDT, "frame", _revision(store),
                 at=START, strategy_id="alpha")
    for order_id in ("working", "submitting", "unsent"):
        _admit(oms, order_id, "alpha-entry")
    _admit(oms, "unrelated", "beta-entry")
    for order_id in ("working", "submitting", "unrelated"):
        _observe(oms, order_id, OrderEventKind.BEGIN_SEND)
    for order_id in ("working", "unrelated"):
        _observe(oms, order_id, OrderEventKind.WORKING)
    prior = _revision(store)
    working_hold = store.reservations(SCOPE, "working")
    submitting_hold = store.reservations(SCOPE, "submitting")
    stop = StrategyStop("alpha", "SUSPENDED", "risk-management", 3)
    with pytest.raises(StaleAdmissionError):
        oms.stop_strategy(stop, prior - 1, at=START)
    with pytest.raises(ValueError, match="atomic administrative"):
        store.commit_transaction(AccountingTransaction(SCOPE, stop.key, STRATEGY_STOP, (), strategy_stop=stop),
                                 committed_at=START)
    stopped = oms.stop_strategy(stop, prior, at=START)
    post_stop = store.verify()
    assert stopped.seq == prior + 1 and post_stop.seq == prior + 4
    assert oms.stop_strategy(stop, prior, at=START) == stopped
    assert store.verify() == post_stop
    assert store.capital_lease(SCOPE, "alpha-entry").state == LeaseState.REVOKING_DRAIN_ONLY
    assert store.capital_lease(SCOPE, "beta-entry").state == LeaseState.ACTIVE
    assert store.capital_lease(SCOPE, "alpha-protective").state == LeaseState.ACTIVE
    assert store.attempt(SCOPE, "working").cancellation == CancelLifecycle.SUBMITTING
    assert store.attempt(SCOPE, "unrelated").cancellation == CancelLifecycle.NONE
    assert store.attempt(SCOPE, "submitting").lifecycle == OrderLifecycle.SUBMITTING
    assert store.attempt(SCOPE, "unsent").lifecycle == OrderLifecycle.CLOSED
    assert store.reservations(SCOPE, "unsent") == {}
    assert store.reservations(SCOPE, "working") == working_hold
    assert store.reservations(SCOPE, "submitting") == submitting_hold
    with pytest.raises(CapitalAdmissionDenied, match="entry capital is blocked"):
        leases.grant(candidate("retry-entry"), USDT, "frame", _revision(store), at=START, strategy_id="alpha")
    with pytest.raises(AccountingInvariantError, match="unsettled"):
        leases.release("alpha-entry", store.reservations(SCOPE, "capital:alpha-entry")[USDT], at=START)
    initial, = oms.protective_lots()
    assert initial[0].identity.lot_id == "existing-lot" and initial[1] == stop

    # Restart and independently observe the effect of the outstanding submission and cancellation.
    store = FinancialStore(store.path)
    oms = WorkflowOMS(store, SCOPE)
    _observe(oms, "submitting", OrderEventKind.DELIVERY_UNKNOWN)
    state = store.attempt(SCOPE, "submitting")
    assert state.lifecycle == OrderLifecycle.UNKNOWN and state.cancellation == CancelLifecycle.SUBMITTING
    _observe(oms, "working", OrderEventKind.CANCEL_NOT_SENT)
    assert store.attempt(SCOPE, "working").cancel_attempts == 2
    _observe(oms, "working", OrderEventKind.CANCEL_UNKNOWN)
    oms.fill("working", SpotFill("settling-fill", 500, 5000, USDT, 7), at=START,
             lot_events=(LotEvent(_lot("late-lot"), LotMutation.OPEN, 500, 500, 5007),))
    _observe(oms, "working", OrderEventKind.CANCEL_ACK)
    _observe(oms, "working", OrderEventKind.TERMINAL, 500)
    order_residual = store.reservations(SCOPE, "working")
    oms.settle("dual-receipt", OrderEvent("working", OrderEventKind.SETTLED, 500, "a" * 64, "b" * 64),
               order_residual, at=START)
    projection = AccountDigitalTwin(store.path, SCOPE).project()
    assert projection["funded_authority"] is False
    assert projection["strategy_stops"] == [dict(strategy_id="alpha", state="SUSPENDED",
                                                  protective_engine_id="risk-management", protective_rank=3)]
    assert {row["lot_id"]: (row["engine_id"], row["rank"], row["cost_basis_quanta"])
            for row in projection["protective_lots"]} == {
                "existing-lot": ("risk-management", 3, "19200"), "late-lot": ("risk-management", 3, "5007"),
            }
    assert store.reservations(SCOPE, "submitting") == submitting_hold
    expired = StrategyStop("alpha", "EXPIRED", "risk-management", 3)
    expiry = oms.stop_strategy(expired, _revision(store), at=START)
    assert store.verify() == expiry
    assert all(policy == expired for _, policy in oms.protective_lots())


def test_scope_revision_serializes_strategy_stop_with_entry_grant(tmp_path):
    store = _store(tmp_path)
    oms, leases = WorkflowOMS(store, SCOPE), CapitalLeaseService(store, SCOPE)
    revision = _revision(store)
    stop = StrategyStop("engine", "SUSPENDED", "risk-management", 4)

    def try_stop():
        try:
            return oms.stop_strategy(stop, revision, at=START)
        except StaleAdmissionError:
            return None

    def try_grant():
        try:
            return leases.grant(candidate("entry"), USDT, "entry-frame", revision, at=START)
        except (StaleAdmissionError, CapitalAdmissionDenied):
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        closing, granting = pool.submit(try_stop), pool.submit(try_grant)
        stopped, granted = closing.result(), granting.result()
    assert (stopped is None) != (granted is None)
    if stopped is None:
        oms.stop_strategy(stop, _revision(store), at=START)
        assert store.capital_lease(SCOPE, "entry").state == LeaseState.REVOKING_DRAIN_ONLY
    assert store.scope_snapshot(store.path, SCOPE).strategy_stops == (stop,)


def test_assigned_engine_can_close_specific_lot_with_replayable_basis(tmp_path):
    store = _store(tmp_path)
    oms, leases = WorkflowOMS(store, SCOPE), CapitalLeaseService(store, SCOPE)
    oms.stop_strategy(StrategyStop("alpha", "EXPIRED", "risk-management", 3), _revision(store), at=START)
    for lease_id, engine, quantity in (("right", "risk-management", 3000), ("wrong", "other-engine", 1000)):
        offer = candidate(lease_id, rank=3, quantity=quantity)
        offer = replace(offer, request=replace(offer.request, asset="BTC", engine_id=engine))
        leases.grant(offer, BTC, "protective-frame", _revision(store), at=START, strategy_id="alpha")

    def protective_sell(order_id, lease, amount):
        seed = request()
        envelope = evaluate_order_feasibility(replace(
            seed, side=OrderSide.SELL, limit_price=Decimal("99"), desired_qty=Decimal(amount),
            book=replace(seed.book, bids=((Decimal(99), Decimal(4)),)),
            available_balances={("wallex", "paper", "BTC"): 3000},
        ))
        assert envelope.feasible
        return oms.admit(order_id, "protective-frame", _revision(store), SpotOrderTerms(BTC, USDT, "SELL"),
                         envelope, {"BTC": BTC}, at=START, capital_lease_id=lease, protective_lot_id="existing-lot")

    with pytest.raises(AccountingInvariantError, match="assigned engine"):
        protective_sell("wrong-engine", "wrong", "0.5")
    with pytest.raises(AccountingInvariantError, match="exceeds its open lot"):
        protective_sell("too-big", "right", "2.01")
    protective_sell("protective", "right", "1")
    with pytest.raises(AccountingInvariantError, match="already has an unsettled exit"):
        protective_sell("double-booked", "right", "0.5")
    with pytest.raises(AccountingInvariantError, match="already has an unsettled exit"):
        store.commit_transaction(AccountingTransaction(
            SCOPE, "cross-out", "LOT_INTERNAL_TRANSFER", (),
            lot_events=(LotEvent(_lot("existing-lot"), LotMutation.INTERNAL_XFER_OUT, -1000, 1000, -9600),
                        LotEvent(_lot("transferred"), LotMutation.INTERNAL_XFER_IN, 1000, 1000, 9600)),
        ), committed_at=START)
    _observe(oms, "protective", OrderEventKind.BEGIN_SEND)
    _observe(oms, "protective", OrderEventKind.WORKING)
    fill = SpotFill("protective-fill-1", 500, 4950, USDT, 8)
    first = oms.fill("protective", fill, at=START)
    assert oms.fill("protective", fill, at=START) == first
    lot, = store.lots(SCOPE)
    assert (lot.open_quanta, lot.cost_basis_quanta, lot.realized_pnl_quanta) == (1500, 14400, 142)
    oms.fill("protective", SpotFill("protective-fill-2", 500, 4950, USDT, 10), at=START)
    _observe(oms, "protective", OrderEventKind.TERMINAL, 1000)
    with pytest.raises(AccountingInvariantError, match="already has an unsettled exit"):
        protective_sell("still-unsettled", "right", "0.5")
    oms.settle("protected-settlement",
               OrderEvent("protective", OrderEventKind.SETTLED, 1000, "a" * 64, "b" * 64), {}, at=START)
    protective_sell("second-exit", "right", "1")
    _observe(oms, "second-exit", OrderEventKind.BEGIN_SEND)
    _observe(oms, "second-exit", OrderEventKind.WORKING)
    full = oms.fill("second-exit", SpotFill("close-lot", 1000, 9900, USDT, 19), at=START)
    assert store.verify() == full
    lot, = store.lots(SCOPE)
    assert (lot.open_quanta, lot.cost_basis_quanta, lot.realized_pnl_quanta) == (0, 0, 563)
    assert oms.protective_lots() == ()
