import json
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from fractions import Fraction

import pytest

from gym.adapters.market_vintages import record_instrument_reality
from gym.adapters.persistence.financial_store import (
    FinancialStore,
    IdempotencyConflictError,
    StaleAdmissionError,
)
from gym.adapters.store import MarketDB, SegmentWriter
from gym.cli import main
from gym.domain.accounting.capital import LeaseAllocation, RankedCapitalRequest
from gym.domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingInvariantError,
    AccountingTransaction,
    FinancialEnvironment,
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
from gym.domain.execution.depth_replay import ReplayLatencies
from gym.domain.execution.feasibility import (
    FeasibilityBook,
    OrderSide,
    VenueInstrumentRules,
)
from gym.domain.forecasts.proposals import (
    CapitalBudgetRequest,
    MakerQuoteProposal,
    QuoteLevelSpec,
    SignalProvenance,
)
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.instruments.reality import InstrumentRealityBundle
from gym.domain.model import iso
from gym.domain.spot_risk import (
    SpotGrossRiskPolicy,
    SpotRiskDenied,
    illustrative_spot_stresses,
)
from gym.services.l2_replay_inputs import FidelityUnavailable
from gym.services.trading.capital_arbiter import CapitalLeaseService
from gym.services.trading.maker_queue_archive import (
    MakerReplayWindow,
    load_maker_queue_episodes,
)
from gym.services.trading.market_workflows import MarketWorkflowRunner
from gym.services.trading.workflow_oms import SpotFill, WorkflowOMS

from .support import START
from .test_market_workflows import _market, _publish


def test_pinned_queue_archive_builds_joint_exact_price_episodes(tmp_path, capsys):
    root = tmp_path / "live"
    venue, symbol = "wallex", "BTCUSDT"
    db = MarketDB(root / "market.db")

    def at(ms):
        return START + timedelta(milliseconds=ms)

    def depth(bids, asks):
        return json.dumps(
            {
                "result": {
                    name: [{"price": str(price), "quantity": "1"} for price in prices]
                    for name, prices in (("bid", bids), ("ask", asks))
                }
            }
        )

    def print_at(ms, price, buyer_is_resting):
        return json.dumps(
            {
                "push": {
                    "channel": "public:BTCUSDT@trade",
                    "pub": {
                        "data": {
                            "timestamp": iso(at(ms)),
                            "price": str(price),
                            "quantity": "2",
                            "isBuyOrder": buyer_is_resting,
                        }
                    },
                }
            }
        )

    origin = "rest:/v1/depth?symbol=BTCUSDT"
    with closing(SegmentWriter(root / "raw", db)) as writer:
        writer.write_batch(
            (
                (origin, depth((199, 198), (201, 202)), START),
                ("ws", print_at(140, 199, True), at(150)),
                ("ws", print_at(170, 198, True), at(180)),
                ("ws", print_at(190, 201, False), at(200)),
                (origin, depth((200, 199), (201, 202)), at(390)),
                (origin, depth((195, 194), (197, 198)), at(500)),
                ("ws", "{}", at(1000)),
            )
        )
    assert (
        main(
            [
                "--data",
                str(tmp_path),
                "pin-l2-dataset",
                "maker-archive",
                symbol,
                iso(START),
                iso(at(1000)),
            ]
        )
        == 0
    )
    capsys.readouterr()
    levels = tuple(
        QuoteLevelSpec(side, Decimal(price), 1)
        for side, price in (
            (OrderSide.BUY, 99),
            (OrderSide.BUY, 98),
            (OrderSide.SELL, 101),
        )
    )
    provenance = SignalProvenance("family1", "maker-btc", "v1", *(("a" * 64,) * 4))
    proposal = MakerQuoteProposal(
        provenance,
        venue,
        "maker-account",
        f"{venue}:{symbol}",
        levels,
        True,
        250,
        Decimal(25),
        "STP_CANCEL_OLDEST",
        5,
        Decimal(10),
    )
    rules = VenueInstrumentRules(
        venue,
        proposal.instrument_id,
        "BTC",
        "USDT",
        0,
        0,
        1,
        Decimal(1),
        1,
        None,
        Decimal(1),
        None,
        None,
        None,
        "quote",
        None,
        None,
        Decimal(0),
        Decimal(".01"),
        True,
    )
    book = FeasibilityBook(
        ((Decimal(99), Decimal(5)),), ((Decimal(101), Decimal(5)),), 0
    )
    window = MakerReplayWindow("maker-archive", at(100), at(450))
    latency = ReplayLatencies(5_000, 10_000, 10_000, 10_000, 20_000, 30_000)

    known_at = max(at(1000), datetime.now(UTC))
    with closing(db.c):
        with pytest.raises(FidelityUnavailable, match="AFTER_KNOWLEDGE_CUTOFF"):
            load_maker_queue_episodes(
                db,
                root,
                proposal,
                rules,
                book,
                [window],
                latency,
                known_at=at(500),
                max_book_age=timedelta(seconds=1),
            )
        archive = load_maker_queue_episodes(
            db,
            root,
            proposal,
            rules,
            book,
            [window],
            latency,
            known_at=known_at,
            max_book_age=timedelta(seconds=1),
        )

    (central,) = next(
        curve.episodes
        for curve in archive.sensitivities
        if curve.assumption == "CENTRAL"
    )
    assert central.same_price_only
    assert central.fill_capacity_quanta == (1, 1, 1)
    assert central.markout_price == (Decimal("100.5"),) * 3
    assert (
        archive.sources[0][0] == window.dataset_id and len(archive.sources[0][1]) == 64
    )
    oms = _fund_maker(tmp_path, proposal, known_at)

    def preview(scenario=archive, *, manager=oms, planned_at=known_at):
        return manager.plan_maker_ladder(
            proposal,
            "maker-lease",
            rules,
            book,
            at=planned_at,
            max_book_age_ms=100,
            archive=scenario,
            target_inventory_quanta=5,
            inventory_penalty=Decimal(0),
            operating_cost_quote=Decimal(0),
        )

    with pytest.raises(ValueError, match="knowledge cutoff"):
        preview(replace(archive, known_at=known_at + timedelta(microseconds=1)))
    decision = preview()
    assert decision.scenario_sources == archive.sources
    assert len(decision.workflow.orders) == 3
    assert dict(decision.workflow.sensitivity)["CENTRAL"] == Decimal("4.5")

    base, quote = AssetScaleSpec("BTC", 0), AssetScaleSpec("USDT", 0)
    order = decision.workflow.orders[0]
    oms.admit(
        "maker-bid",
        decision.workflow.frame_id,
        decision.scope_sequence,
        SpotOrderTerms(base, quote, order.side),
        order,
        {"USDT": quote},
        at=known_at,
        capital_lease_id=decision.workflow.lease_id,
    )
    after = preview()
    assert after.scope_sequence == decision.scope_sequence + 1
    assert [row.tick_valid_price for row in after.workflow.orders] == [
        Decimal(98),
        Decimal(101),
    ]
    with pytest.raises(StaleAdmissionError):
        oms.admit(
            "stale-bid",
            decision.workflow.frame_id,
            decision.scope_sequence,
            SpotOrderTerms(base, quote, order.side),
            order,
            {"USDT": quote},
            at=known_at,
            capital_lease_id=decision.workflow.lease_id,
        )

    atomic_root = tmp_path / "atomic"
    atomic_root.mkdir()
    atomic = _fund_maker(atomic_root, proposal, known_at)
    fresh = preview(manager=atomic)
    _assert_atomic_ladder(atomic, fresh, known_at)

    conflict_root = tmp_path / "conflict"
    conflict_root.mkdir()
    conflict = _fund_maker(conflict_root, proposal, known_at)
    before = preview(manager=conflict)
    conflict.admit(
        "maker:late:1",
        before.workflow.frame_id,
        before.scope_sequence,
        SpotOrderTerms(base, quote, order.side),
        order,
        {"USDT": quote},
        at=known_at,
        capital_lease_id=before.workflow.lease_id,
    )
    remaining = preview(manager=conflict)
    assert len(remaining.workflow.orders) == 2
    with pytest.raises(IdempotencyConflictError):
        conflict.admit_maker_ladder("late", remaining, at=known_at)
    assert conflict.store.scope_sequence(conflict.scope) == remaining.scope_sequence
    assert conflict.store.attempt(conflict.scope, "maker:late:0") is None

    replacement_root = tmp_path / "replacement"
    replacement_root.mkdir()
    replacement = _fund_maker(replacement_root, proposal, known_at)
    _assert_cancel_replace(replacement, preview, known_at)

    refresh_root = tmp_path / "refresh"
    refresh_root.mkdir()
    refresh = _fund_maker(refresh_root, proposal, known_at)
    _assert_market_refresh(refresh_root, refresh, preview, proposal, rules, known_at)


def _assert_market_refresh(root, oms, preview, proposal, rules, start):
    def at(ms):
        return start + timedelta(milliseconds=ms)

    decision = preview(manager=oms)
    oms.admit_maker_ladder("market", decision, at=start)
    order_id = "maker:market:0"
    oms.observe(
        "market-send", OrderEvent(order_id, OrderEventKind.BEGIN_SEND), at=at(10)
    )
    oms.observe(
        "market-working", OrderEvent(order_id, OrderEventKind.WORKING), at=at(20)
    )
    db, collector = _market(root)
    with closing(db.c), closing(collector.seg):
        record_instrument_reality(
            db.c,
            InstrumentRealityBundle(
                proposal.instrument_id,
                "paper-tier",
                "ACTIVE",
                "epoch-1",
                decision.base,
                decision.quote,
                start,
                None,
                start,
                "captured:terms",
                rules,
            ),
        )

        def replanner(ladder, instrument, book, terms, when):
            assert (
                ladder == "market"
                and instrument == proposal.instrument_id
                and terms == rules
            )
            assert book.bid == Decimal(99) and book.ask == Decimal(101)
            return preview(manager=oms, planned_at=when)

        def runner(when):
            return MarketWorkflowRunner(
                oms,
                collector.db_path,
                "paper-tier",
                start_at=when,
                maker_replanner=replanner,
            )

        _publish(collector, at(30), bid="99", ask="101", quantity="5")
        initial = runner(at(30))
        assert not initial.poll(at(30))["makers"]
        _publish(collector, at(40), bid="100", ask="102", quantity="5")
        assert not initial.poll(at(39))["makers"]
        report = initial.poll(at(40))["makers"]
        assert report[0]["status"] == "AWAITING_SETTLEMENT"
        assert (
            oms.store.attempt(oms.scope, order_id).cancellation == CancelLifecycle.NONE
        )
        assert (
            oms.store.attempt(oms.scope, "maker:market:1").lifecycle
            == OrderLifecycle.CLOSED
        )
        _publish(collector, at(270), bid="99", ask="101", quantity="5")
        restarted = runner(at(270))
        assert restarted.poll(at(270))["makers"][0]["status"] == "AWAITING_SETTLEMENT"
        assert (
            oms.store.attempt(oms.scope, order_id).cancellation
            == CancelLifecycle.SUBMITTING
        )
        oms.observe(
            "market-cancel-ack",
            OrderEvent(order_id, OrderEventKind.CANCEL_ACK),
            at=at(271),
        )
        oms.observe(
            "market-terminal",
            OrderEvent(order_id, OrderEventKind.TERMINAL, 0),
            at=at(272),
        )
        oms.settle(
            "market-settle",
            OrderEvent(order_id, OrderEventKind.SETTLED, 0, "a" * 64, "b" * 64),
            oms.store.reservations(oms.scope, order_id),
            at=at(273),
        )
        (replaced,) = restarted.poll(at(274))["makers"]
        assert replaced["status"] == "REPLACED"
        successor = replaced["successor"]
        assert (
            oms.store.attempt(
                oms.scope, f"maker:{successor}:0"
            ).terms.maker.replaces_ladder_id
            == "market"
        )
        assert not restarted.poll(at(275))["makers"]
        assert not oms.admit_maker_ladder(
            "late-refresh",
            preview(manager=oms, planned_at=at(275)),
            at=at(275),
            replaces="market",
            skip_if_replaced=True,
        )
        assert oms.store.verify().seq == replaced["sequences"][-1]


def _assert_cancel_replace(oms, preview, at):
    scope, store = oms.scope, oms.store

    def when(ms):
        return at + timedelta(milliseconds=ms)

    def plan(ms):
        return preview(manager=oms, planned_at=when(ms))

    def observe(order_id, kind, ms, quantity=None):
        return oms.observe(
            f"{order_id}:{kind.value}:{ms}",
            OrderEvent(order_id, kind, quantity),
            at=when(ms),
        )

    def settle(order_id, ms, quantity):
        oms.settle(
            f"{order_id}:settlement",
            OrderEvent(order_id, OrderEventKind.SETTLED, quantity, "a" * 64, "b" * 64),
            store.reservations(scope, order_id),
            at=when(ms),
        )

    oms.admit_maker_ladder("old", plan(0), at=at)
    first, second, unsent = ("maker:old:0", "maker:old:1", "maker:old:2")
    with pytest.raises(StaleAdmissionError, match="recorded order history"):
        oms.cancel_maker_ladder("old", at=when(-1))
    for order_id in (first, second):
        observe(order_id, OrderEventKind.BEGIN_SEND, 10)
        observe(order_id, OrderEventKind.WORKING, 20)
        observe(order_id, OrderEventKind.WORKING, 200)
    early = oms.cancel_maker_ladder("old", at=when(269))
    assert len(early.receipts) == 1 and early.pending_order_ids == (first, second)
    assert store.attempt(scope, unsent).lifecycle == OrderLifecycle.CLOSED
    assert store.attempt(scope, first).cancellation == CancelLifecycle.NONE
    due = oms.cancel_maker_ladder("old", at=when(270))
    assert len(due.receipts) == 2 and not due.ready_to_replace
    assert not oms.cancel_maker_ladder("old", at=when(271)).receipts
    observe(second, OrderEventKind.CANCEL_NOT_SENT, 272)
    assert len(oms.cancel_maker_ladder("old", at=when(273)).receipts) == 1
    observe(second, OrderEventKind.CANCEL_UNKNOWN, 274)
    assert not oms.cancel_maker_ladder("old", at=when(275)).receipts
    assert store.attempt(scope, second).cancellation == CancelLifecycle.UNKNOWN

    observe(first, OrderEventKind.CANCEL_ACK, 280)
    observe(first, OrderEventKind.TERMINAL, 281, 1)
    oms.fill(
        first,
        SpotFill("late-maker-fill", 1, 99, AssetScaleSpec("USDT", 0)),
        at=when(282),
    )
    settle(first, 283, 1)
    assert oms.cancel_maker_ladder("old", at=when(284)).pending_order_ids == (second,)
    before = plan(284)
    assert before.workflow.orders
    with pytest.raises(AccountingInvariantError, match="final settlement"):
        oms.admit_maker_ladder("new", before, at=when(284), replaces="old")
    assert store.scope_sequence(scope) == before.scope_sequence

    observe(second, OrderEventKind.CANCEL_ACK, 290)
    observe(second, OrderEventKind.TERMINAL, 291, 0)
    settle(second, 292, 0)
    assert oms.cancel_maker_ladder("old", at=when(293)).ready_to_replace
    after = plan(293)
    receipts = oms.admit_maker_ladder("new", after, at=when(293), replaces="old")
    assert len(receipts) == 2
    reopened = FinancialStore(store.path)
    assert (
        reopened.attempt(scope, "maker:new:0").terms.maker.replaces_ladder_id == "old"
    )
    assert reopened.verify() == receipts[-1]
    assert (
        oms.admit_maker_ladder("new", after, at=when(294), replaces="old") == receipts
    )
    with pytest.raises(AccountingInvariantError, match="already has a successor"):
        oms.admit_maker_ladder("fork", plan(294), at=when(294), replaces="old")
    assert store.verify() == receipts[-1]


def _assert_atomic_ladder(oms, preview, at):
    scope, store = oms.scope, oms.store
    initial = store.capital_lease_snapshot(scope, preview.workflow.lease_id)
    marks = {"BTC": 100}
    policy = SpotGrossRiskPolicy(
        "USDT", marks, Fraction(9, 10), illustrative_spot_stresses(marks, "USDT")
    )
    bid = preview.workflow.orders[0]
    terms = SpotOrderTerms(preview.base, preview.quote, bid.side)
    assert oms.assess_risk(preview.scope_sequence, terms, bid, policy).allowed
    with pytest.raises(SpotRiskDenied):
        oms.admit_maker_ladder("joint", preview, at=at, risk_policy=policy)
    assert store.capital_lease_snapshot(scope, preview.workflow.lease_id) == initial
    assert store.attempt(scope, "maker:joint:0") is None
    with pytest.raises(ValueError, match="minimum quote lifetime"):
        oms.admit_maker_ladder(
            "joint", preview, at=at + timedelta(seconds=59, milliseconds=900)
        )
    assert store.capital_lease_snapshot(scope, preview.workflow.lease_id) == initial

    receipts = oms.admit_maker_ladder("joint", preview, at=at)
    assert [row.seq for row in receipts] == list(range(initial[0] + 1, initial[0] + 4))
    reopened = FinancialStore(store.path)
    assert reopened.verify() == receipts[-1]
    observed = [reopened.attempt(scope, f"maker:joint:{index}") for index in range(3)]
    assert [row.terms.limit_price for row in observed] == [99, 98, 101]
    assert all(row.terms.maker.ladder_id == "joint" for row in observed)
    assert observed[0].terms.maker.min_quote_lifetime_ms == 250
    assert observed[0].terms.maker.stp_mode == "STP_CANCEL_OLDEST"
    assert reopened.capital_lease_snapshot(scope, preview.workflow.lease_id)[2] == {
        preview.base: 4
    }
    restarted = WorkflowOMS(reopened, scope)
    assert (
        restarted.admit_maker_ladder("joint", preview, at=at + timedelta(seconds=61))
        == receipts
    )
    with pytest.raises(StaleAdmissionError):
        restarted.admit_maker_ladder("stale", preview, at=at)
    assert restarted.store.verify() == receipts[-1]


def _fund_maker(tmp_path, proposal, at):
    scope = LedgerScope(
        FinancialEnvironment.PAPER, proposal.venue_id, proposal.account_id
    )
    store = FinancialStore(tmp_path / "financial.db")
    base, quote = AssetScaleSpec("BTC", 0), AssetScaleSpec("USDT", 0)
    opening = store.commit_transaction(
        AccountingTransaction(
            scope,
            "fund-maker",
            "OPENING",
            (
                *transfer(
                    base, 5, AccountClass.EQUITY_OPENING, AccountClass.ASSET_AVAILABLE
                ),
                *transfer(
                    quote,
                    197,
                    AccountClass.EQUITY_OPENING,
                    AccountClass.ASSET_AVAILABLE,
                ),
            ),
        ),
        committed_at=at,
    )
    request = CapitalBudgetRequest(
        proposal.provenance.engine_id,
        "maker",
        scope.venue_id,
        scope.account_id,
        "USDT",
        197,
        30,
        Decimal(1),
        60,
    )
    CapitalLeaseService(store, scope).grant(
        RankedCapitalRequest("maker-lease", 5, request, Decimal(1)),
        quote,
        proposal.provenance.frame_id,
        opening.seq,
        at=at,
        strategy_id=proposal.provenance.strategy_id,
        additional_allocations=(LeaseAllocation(base, 5),),
    )
    return WorkflowOMS(store, scope)
