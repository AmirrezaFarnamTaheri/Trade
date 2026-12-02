from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction

import pytest

from gym.adapters.persistence.financial_store import FinancialStore, StaleAdmissionError
from gym.adapters.store import MarketDB
from gym.domain.accounting.double_entry_ledger import (
    AccountClass,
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
    SpotOrderTerms,
)
from gym.domain.spot_risk import (
    SpotGrossRiskPolicy,
    SpotRiskDenied,
    illustrative_spot_stresses,
)
from gym.services.trading.arbitrage_workflow import MultiLegArbWorkflow
from gym.services.trading.capital_arbiter import CapitalLeaseService
from gym.services.trading.market_workflows import MarketWorkflowRunner
from gym.services.trading.workflow_oms import SpotFill, WorkflowOMS

from .support import START
from .test_arbitrage_route_planner import _inputs, _node, _reverse

PAPER = FinancialEnvironment.PAPER


def _other_venue(edge):
    _, _, symbol = edge.leg.instrument_id.partition(":")
    instrument = "nobitex:" + symbol
    return replace(
        edge,
        leg=replace(edge.leg, venue_id="nobitex", instrument_id=instrument),
        rules=replace(edge.rules, venue_id="nobitex", instrument_id=instrument),
    )


@pytest.fixture
def prepared_route(tmp_path):
    store = FinancialStore(tmp_path / "finance.db")
    opportunity, edges, recovery, balances = _inputs()
    edges = (*edges, *map(_other_venue, edges))
    recovery = tuple(map(_reverse, edges))
    opportunity = replace(
        opportunity,
        legs=tuple(row.leg for row in edges),
        max_unhedged_notional_quote=Decimal(48),
        recovery_reservation=(
            *opportunity.recovery_reservation,
            *(
                replace(row, venue_id="nobitex")
                for row in opportunity.recovery_reservation
            ),
        ),
    )
    scopes = {
        venue: LedgerScope(PAPER, venue, edges[0].leg.account_id)
        for venue in ("wallex", "nobitex")
    }
    for scope in scopes.values():
        postings = tuple(
            post
            for node, qty in balances.items()
            for post in transfer(
                node.scale,
                qty,
                AccountClass.EQUITY_OPENING,
                AccountClass.ASSET_AVAILABLE,
            )
        )
        store.commit_transaction(
            AccountingTransaction(scope, "opening", "OPENING", postings),
            committed_at=START,
        )
    workflow = MultiLegArbWorkflow(store, PAPER)

    def prepare():
        return workflow.prepare(
            opportunity,
            edges,
            reporter=_node("USDT"),
            marks={"BTC": Decimal(10), "TMN": Decimal(".5")},
            at=START,
            max_book_age_ms=100,
            recovery_edges=recovery,
        )

    return workflow, prepare, scopes, balances


def _free_capital(store, scopes, reference):
    return {
        venue: {
            node.scale.asset: store.balance(
                scope, LedgerAccount(node.scale, AccountClass.ASSET_AVAILABLE)
            )
            for node in reference
        }
        for venue, scope in scopes.items()
    }


def test_cross_account_route_rolls_back_stale_scope_and_late_risk_denial(
    prepared_route,
):
    workflow, prepare, scopes, balances = prepared_route
    store = workflow.store
    preview = prepare()
    assert preview.plan.admissible and len(preview.scopes) == 2
    scope = scopes["wallex"]
    usdt = _node("USDT").scale
    store.commit_transaction(
        AccountingTransaction(
            scope,
            "deposit",
            "OPENING",
            transfer(
                usdt, 1, AccountClass.EQUITY_OPENING, AccountClass.ASSET_AVAILABLE
            ),
        ),
        committed_at=START,
    )
    before = store.verify(), _free_capital(store, scopes, balances)
    with pytest.raises(StaleAdmissionError):
        workflow.admit("stale", preview, at=START, lease_ttl_seconds=2)
    assert (store.verify(), _free_capital(store, scopes, balances)) == before

    preview = prepare()
    marks = {"BTC": 10, "TMN": Fraction(1, 2)}
    policy = SpotGrossRiskPolicy(
        "USDT", marks, 0, illustrative_spot_stresses(marks, "USDT")
    )
    with pytest.raises(SpotRiskDenied):
        workflow.admit(
            "risk",
            preview,
            at=START,
            lease_ttl_seconds=2,
            risk_policies={scopes["nobitex"]: policy},
        )
    assert (store.verify(), _free_capital(store, scopes, balances)) == before


def test_funded_route_reopens_with_reverse_reserve_and_idempotent_receipts(
    prepared_route,
):
    workflow, prepare, scopes, balances = prepared_route
    store = workflow.store
    preview = prepare()
    first = store.verify()
    with pytest.raises(StaleAdmissionError, match="observations expired"):
        workflow.admit(
            "late", preview, at=START + timedelta(milliseconds=101), lease_ttl_seconds=2
        )
    assert store.verify() == first

    receipts = workflow.admit("route-fixture", preview, at=START, lease_ttl_seconds=2)
    assert len(receipts) == 10
    reopened = FinancialStore(store.path)
    assert reopened.verify() == receipts[-1]
    assert all(
        not any(amounts.values())
        for amounts in _free_capital(reopened, scopes, balances).values()
    )
    for i, leg in enumerate(preview.plan.legs):
        scope = scopes[leg.source.venue_id]
        order_id = f"arb:route-fixture:{i}"
        terms = reopened.attempt(scope, order_id).terms.arbitrage
        assert terms.leg_index == i and terms.max_unhedged_seconds == 1
        assert terms.recovery_qty_quanta == preview.plan.recovery[i].envelope.qty_quanta
        assert reopened.order_funding_lease(scope, order_id) != terms.recovery_lease_id
        sequence, lease, held = reopened.capital_lease_snapshot(
            scope, terms.recovery_lease_id
        )
        assert lease.grant.pool_id == "arb-recovery"
        assert {k.asset: value for k, value in held.items()} == {
            "BTC": 2,
            "TMN": 50,
            "USDT": 24,
        }
    replay = MultiLegArbWorkflow(reopened, PAPER)
    assert (
        replay.admit(
            "route-fixture",
            preview,
            at=START + timedelta(milliseconds=102),
            lease_ttl_seconds=2,
        )
        == receipts
    )

    scope = scopes["wallex"]
    oms = WorkflowOMS(reopened, scope)
    reverse = preview.plan.recovery[0]
    terms = SpotOrderTerms(
        reverse.source.scale, reverse.target.scale, reverse.envelope.side
    )
    meta = reopened.attempt(scope, "arb:route-fixture:0").terms.arbitrage
    with pytest.raises(ValueError, match="confirmed unwind"):
        oms.admit(
            "unrelated",
            preview.plan.frame_id,
            reopened.scope_sequence(scope),
            terms,
            reverse.envelope,
            {"BTC": reverse.source.scale},
            at=START,
            capital_lease_id=meta.recovery_lease_id,
        )
    with pytest.raises(ValueError, match="still bound"):
        CapitalLeaseService(reopened, scope).revoke(meta.recovery_lease_id, at=START)
    assert reopened.verify() == receipts[-1]


def test_atomic_route_launch_checks_clock_and_keeps_retry_idempotent(prepared_route):
    workflow, prepare, scopes, _ = prepared_route
    preview = prepare()
    receipts = workflow.admit("launch", preview, at=START, lease_ttl_seconds=2)
    store = workflow.store
    oms = WorkflowOMS(store, scopes["wallex"])
    with pytest.raises(ValueError, match="coordinated route launch"):
        oms.observe(
            "wrong launch",
            OrderEvent("arb:launch:0", OrderEventKind.BEGIN_SEND),
            at=START,
        )
    with pytest.raises(StaleAdmissionError, match="quote validity"):
        workflow.launch("launch", at=START + timedelta(milliseconds=101))
    assert store.verify() == receipts[-1]
    result = workflow.launch("launch", at=START + timedelta(milliseconds=10))
    assert len(result) == 6 and store.verify() == result[-1]
    for index, leg in enumerate(preview.plan.legs):
        order_id = f"arb:launch:{index}"
        assert (
            store.attempt(scopes[leg.source.venue_id], order_id).lifecycle
            == OrderLifecycle.SUBMITTING
        )
    reopened = MultiLegArbWorkflow(FinancialStore(store.path), PAPER)
    assert reopened.launch("launch", at=START + timedelta(seconds=3)) == result


def test_unsent_route_can_release_capital_when_recovery_horizon_is_too_short(
    prepared_route,
):
    workflow, prepare, scopes, balances = prepared_route
    preview = prepare()
    store = workflow.store
    head = workflow.admit("short", preview, at=START, lease_ttl_seconds=1)[-1]
    with pytest.raises(ValueError, match="recovery lease must cover"):
        workflow.launch("short", at=START + timedelta(milliseconds=1))
    assert store.verify() == head
    leases = set()
    for index, leg in enumerate(preview.plan.legs):
        scope = scopes[leg.source.venue_id]
        order_id = f"arb:short:{index}"
        attempt = store.attempt(scope, order_id)
        assert attempt.lifecycle == OrderLifecycle.INTENT_LOGGED
        leases.add((scope, attempt.terms.arbitrage.recovery_lease_id))
        leases.add((scope, store.order_funding_lease(scope, order_id)))
        WorkflowOMS(store, scope).void_unsent(
            order_id, store.reservations(scope, order_id), at=START
        )
    for scope, lease_id in leases:
        lease_service = CapitalLeaseService(store, scope)
        lease_service.revoke(lease_id, at=START)
        residual = store.capital_lease_snapshot(scope, lease_id)[2]
        lease_service.release(
            lease_id, {scale.asset: qty for scale, qty in residual.items()}, at=START
        )
    assert _free_capital(store, scopes, balances) == {
        venue: {node.scale.asset: amount for node, amount in balances.items()}
        for venue in scopes
    }
    store.verify()


def _live_fixture(prepared_route, attempt_id):
    workflow, prepare, scopes, _ = prepared_route
    preview = prepare()
    workflow.admit(attempt_id, preview, at=START, lease_ttl_seconds=3)
    workflow.launch(attempt_id, at=START)
    orders = []
    for index, leg in enumerate(preview.plan.legs):
        oms = WorkflowOMS(workflow.store, scopes[leg.source.venue_id])
        order_id = f"arb:{attempt_id}:{index}"
        oms.observe(
            "working:" + order_id,
            OrderEvent(order_id, OrderEventKind.WORKING),
            at=_time(5),
        )
        orders.append((oms, order_id))
    return workflow, orders


def _time(millis):
    return START + timedelta(milliseconds=millis)


def _fill(orders, index, units, quote, millis, *, fee_asset="USDT", fee=0):
    oms, order_id = orders[index]
    return oms.fill(
        order_id,
        SpotFill("fill:" + order_id, units, quote, _node(fee_asset).scale, fee),
        at=_time(millis),
    )


def test_confirmed_partial_fills_open_and_close_the_deadline(prepared_route):
    workflow, orders = _live_fixture(prepared_route, "matched")
    _fill(orders, 0, 2, 20, 10)
    state = workflow.monitor("matched", at=_time(20))
    assert state.exposure.notional_quote == 20
    assert state.exposure.opened_at == _time(10)
    assert state.exposure.deadline == _time(1010)
    _fill(orders, 1, 2, 48, 30)
    assert workflow.monitor("matched", at=_time(30)).exposure.notional_quote == 24
    _fill(orders, 2, 24, 48, 40)
    done = workflow.monitor("matched", at=_time(1200))
    assert done.exposure.notional_quote == 0 and done.exposure.deadline is None
    assert done.breach_receipt is None
    for oms, order_id in orders:
        assert (
            oms.store.attempt(oms.scope, order_id).cancellation == CancelLifecycle.NONE
        )


def test_unhedged_deadline_cancels_both_scopes_and_survives_restart(
    prepared_route, tmp_path
):
    workflow, orders = _live_fixture(prepared_route, "deadline")
    _fill(orders, 0, 1, 10, 10)
    assert workflow.monitor("deadline", at=_time(1009)).breach_receipt is None
    restarted = MultiLegArbWorkflow(FinancialStore(workflow.store.path), PAPER)
    with closing(MarketDB(tmp_path / "market.db").c):
        pass
    anchor_scope = orders[0][0].scope
    companion = MarketWorkflowRunner(
        WorkflowOMS(restarted.store, anchor_scope),
        tmp_path / "market.db",
        "paper-tier",
        start_at=_time(1009),
    )
    report = companion.poll(_time(1010))
    assert report["status"] == "WAITING_FOR_COMMITTED_MARKET"
    (entry,) = report["arbitrage"]
    assert (
        entry["breach"] == "UNHEDGED_TIME_LIMIT"
        and len(entry["pending_order_ids"]) == 6
    )
    breached = restarted.monitor("deadline", at=_time(1010))
    assert breached.exposure.breach.reason == "UNHEDGED_TIME_LIMIT"
    assert breached.exposure.breach.notional_quote == 10
    assert not breached.cancellations and len(breached.pending_order_ids) == 6
    follow = restarted.monitor("deadline", at=_time(1011))
    assert follow.breach_receipt == breached.breach_receipt and not follow.cancellations
    for oms, order_id in orders:
        assert (
            oms.store.attempt(oms.scope, order_id).cancellation
            == CancelLifecycle.SUBMITTING
        )
    oms, order_id = orders[0]
    oms.observe(
        "cancel-ack", OrderEvent(order_id, OrderEventKind.CANCEL_ACK), at=_time(1012)
    )
    oms.observe(
        "terminal", OrderEvent(order_id, OrderEventKind.TERMINAL, 1), at=_time(1013)
    )
    assert order_id in restarted.monitor("deadline", at=_time(1014)).pending_order_ids
    oms.settle(
        "settle",
        OrderEvent(order_id, OrderEventKind.SETTLED, 1, "a" * 64, "b" * 64),
        oms.store.reservations(oms.scope, order_id),
        at=_time(1015),
    )
    assert (
        order_id not in restarted.monitor("deadline", at=_time(1015)).pending_order_ids
    )
    restarted.store.verify()


def test_notional_breach_is_latched_with_fill_receipt_and_cancels_other_legs(
    prepared_route,
):
    workflow, orders = _live_fixture(prepared_route, "notional")
    fill = _fill(orders, 1, 2, 120, 10)
    state = workflow.monitor("notional", at=_time(10))
    assert state.exposure.notional_quote == 60
    assert state.exposure.breach.reason == "UNHEDGED_NOTIONAL_LIMIT"
    assert state.breach_receipt.seq == fill.seq + 1 and not state.cancellations
    for index, (oms, order_id) in enumerate(orders):
        attempt = oms.store.attempt(oms.scope, order_id)
        assert attempt.cancellation == (
            CancelLifecycle.NONE if index == 1 else CancelLifecycle.SUBMITTING
        )
    workflow.store.verify()


def _settle_order(oms, order_id, filled, ms):
    oms.observe(
        f"terminal:{order_id}",
        OrderEvent(order_id, OrderEventKind.TERMINAL, filled),
        at=_time(ms),
    )
    _confirm_settlement(oms, order_id, filled, ms)


def _confirm_settlement(oms, order_id, filled, ms):
    oms.settle(
        f"settled:{order_id}",
        OrderEvent(order_id, OrderEventKind.SETTLED, filled, "a" * 64, "b" * 64),
        oms.store.reservations(oms.scope, order_id),
        at=_time(ms),
    )


def _market_reversals(when):
    _, _, recovery, _ = _inputs()
    return {i: replace(edge, observed_at=when) for i, edge in enumerate(recovery)}


def test_reverse_recovery_is_funded_from_confirmed_excess_in_both_source_markets(
    prepared_route,
):
    workflow, orders = _live_fixture(prepared_route, "reverse")
    _fill(orders, 0, 2, 20, 10)
    _fill(orders, 1, 2, 48, 20)
    early = workflow.unwind(
        "reverse", _market_reversals(_time(25)), at=_time(25), max_book_age_ms=100
    )
    assert early.status == "WAITING_PRIMARY_SETTLEMENT" and not early.receipts
    for index, (oms, order_id) in enumerate(orders):
        _settle_order(oms, order_id, 2 if index in (0, 1) else 0, 30)
    reopened = MultiLegArbWorkflow(FinancialStore(workflow.store.path), PAPER)
    prior = reopened.unwind(
        "reverse", _market_reversals(_time(30)), at=_time(150), max_book_age_ms=100
    )
    assert (0, "STALE_RECOVERY_BOOK") in prior.deferred and not prior.receipts

    result = reopened.unwind(
        "reverse", _market_reversals(_time(150)), at=_time(150), max_book_age_ms=100
    )
    assert result.status == "UNWIND_LAUNCHED"
    assert result.orders == ("arb-unwind:reverse:0:1", "arb-unwind:reverse:1:1")
    assert len(result.receipts) == 4
    local = WorkflowOMS(reopened.store, orders[0][0].scope)
    for order_id in result.orders:
        attempt = local.store.attempt(local.scope, order_id)
        assert (
            attempt.lifecycle == OrderLifecycle.SUBMITTING
            and attempt.requested_quanta == 2
        )
        assert (
            local.store.order_funding_lease(local.scope, order_id)
            == attempt.terms.arbitrage.recovery_lease_id
        )
    repeated = reopened.unwind(
        "reverse", _market_reversals(_time(151)), at=_time(151), max_book_age_ms=100
    )
    assert (
        not repeated.receipts and (0, "WAITING_UNWIND_SETTLEMENT") in repeated.deferred
    )

    for order_id, quantity, quote in (
        (result.orders[0], 2, 18),
        (result.orders[1], 2, 48),
    ):
        local.fill(
            order_id,
            SpotFill("reverse:" + order_id, quantity, quote, _node("USDT").scale),
            at=_time(160),
        )
        _settle_order(local, order_id, quantity, 161)
    assert reopened.monitor("reverse", at=_time(162)).exposure.notional_quote == 0
    assert (
        reopened.unwind("reverse", {}, at=_time(162), max_book_age_ms=100).status
        == "HEDGED"
    )
    recovery_id = local.store.attempt(
        local.scope, result.orders[0]
    ).terms.arbitrage.recovery_lease_id
    service = CapitalLeaseService(reopened.store, local.scope)
    service.revoke(recovery_id, at=_time(163))
    _, grant, left = reopened.store.capital_lease_snapshot(local.scope, recovery_id)
    service.release(
        recovery_id,
        {row.scale.asset: left.get(row.scale, 0) for row in grant.grant.allocations},
        at=_time(163),
    )
    reopened.store.verify()


def test_unwind_waits_for_confirmed_settlement_and_bounds_retry_count(prepared_route):
    workflow, orders = _live_fixture(prepared_route, "recovery-retry")
    _fill(orders, 0, 1, 10, 10)
    for index, (oms, order_id) in enumerate(orders):
        _settle_order(oms, order_id, 1 if index == 0 else 0, 20)
    local = orders[0][0]
    for ordinal in (1, 2):
        ms = 100 * ordinal
        progress = workflow.unwind(
            "recovery-retry",
            _market_reversals(_time(ms)),
            at=_time(ms),
            max_book_age_ms=100,
        )
        (unwind_id,) = progress.orders
        assert unwind_id == f"arb-unwind:recovery-retry:0:{ordinal}"
        attempt = local.store.attempt(local.scope, unwind_id)
        assert attempt.requested_quanta == 1
        local.observe(
            f"rejected:{ordinal}",
            OrderEvent(unwind_id, OrderEventKind.REJECTED),
            at=_time(ms + 1),
        )
        waiting = workflow.unwind(
            "recovery-retry",
            _market_reversals(_time(ms + 2)),
            at=_time(ms + 2),
            max_book_age_ms=100,
        )
        assert (
            not waiting.receipts
            and (0, "WAITING_UNWIND_SETTLEMENT") in waiting.deferred
        )
        _confirm_settlement(local, unwind_id, 0, ms + 3)
    exhausted = workflow.unwind(
        "recovery-retry",
        _market_reversals(_time(300)),
        at=_time(300),
        max_book_age_ms=100,
    )
    assert exhausted.status == "UNWIND_ESCALATED"
    assert exhausted.escalated_scopes == (
        (PAPER.value, local.scope.venue_id, local.scope.account_id),
    )
    assert not exhausted.receipts and exhausted.deferred == (
        (0, "UNWIND_RETRIES_EXHAUSTED"),
    )
    assert (
        workflow.monitor("recovery-retry", at=_time(300)).exposure.notional_quote == 10
    )
    again = workflow.unwind("recovery-retry", {}, at=_time(301), max_book_age_ms=100)
    assert again.escalated_scopes == exhausted.escalated_scopes
    snapshot = workflow.store.scope_snapshot(workflow.store.path, local.scope)
    assert snapshot.reconciliation_breaks == 1
    other = orders[3][0].scope
    assert (
        workflow.store.scope_snapshot(workflow.store.path, other).reconciliation_breaks
        == 0
    )
    workflow.store.verify()


def test_reverse_sell_uses_net_base_after_fee_and_definite_nonsend_can_retry(
    prepared_route,
):
    workflow, orders = _live_fixture(prepared_route, "fee-aware")
    _fill(orders, 0, 2, 20, 10, fee_asset="BTC", fee=1)
    for index, (oms, order_id) in enumerate(orders):
        _settle_order(oms, order_id, 2 if index == 0 else 0, 20)
    local = orders[0][0]
    first = workflow.unwind(
        "fee-aware", _market_reversals(_time(30)), at=_time(30), max_book_age_ms=100
    )
    (order_id,) = first.orders
    assert local.store.attempt(local.scope, order_id).requested_quanta == 1
    local.observe(
        "recovery-unsent", OrderEvent(order_id, OrderEventKind.NOT_SENT), at=_time(31)
    )
    assert local.store.attempt(local.scope, order_id).lifecycle == OrderLifecycle.CLOSED
    second = workflow.unwind(
        "fee-aware", _market_reversals(_time(32)), at=_time(32), max_book_age_ms=100
    )
    assert second.orders == ("arb-unwind:fee-aware:0:2",)
    workflow.store.verify()
