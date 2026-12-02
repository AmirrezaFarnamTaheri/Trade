"""Verify standard account-workflows CLI wires maker_replanner and arbitrage_unwinder callbacks."""

import asyncio
import json
from contextlib import closing
from datetime import timedelta
from decimal import Decimal

import pytest

from gym.adapters.market_vintages import record_instrument_reality
from gym.adapters.persistence.financial_store import (
    FinancialStore,
    ProposalAdmissionCommand,
)
from gym.adapters.store import MarketDB, SegmentWriter
from gym.cli import main
from gym.commands import maintenance
from gym.domain.accounting.capital import LeaseAllocation, RankedCapitalRequest
from gym.domain.accounting.double_entry_ledger import (
    AccountingTransaction,
    FinancialEnvironment,
    LedgerScope,
)
from gym.domain.accounting.order_attempt import OrderEvent, OrderEventKind
from gym.domain.accounting.templates import opening_balance_postings
from gym.domain.execution.feasibility import (
    FeasibilityBook,
    OrderSide,
    VenueInstrumentRules,
)
from gym.domain.execution.maker_quote_planner import MakerEpisode, MakerQueueSensitivity
from gym.domain.forecasts.proposals import (
    CapitalBudgetRequest,
    MakerQuoteProposal,
    QuoteLevelSpec,
    SignalProvenance,
)
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.instruments.reality import InstrumentRealityBundle
from gym.domain.model import BookTop, iso, now_utc
from gym.services.collector import Collector
from gym.services.trading.capital_arbiter import CapitalLeaseService
from gym.services.trading.maker_queue_archive import (
    MakerScenarioArchive,
    _decision_digest,
    _top,
)
from gym.services.trading.workflow_oms import WorkflowOMS

from .support import START
from .test_arbitrage_route_planner import _inputs
from .test_arbitrage_workflow import (
    _fill,
    _live_fixture,
    _settle_order,
    _time,
)
from .test_arbitrage_workflow import (
    prepared_route as _prepared_route_fixture,  # noqa: F401
)
from .test_maker_queue_archive import _publish


@pytest.mark.parametrize("book_case", ("normal", "missing_size", "deeper_bid"))
def test_account_workflows_cli_wires_arbitrage_unwinder(_prepared_route_fixture, tmp_path, capsys, monkeypatch, book_case):  # noqa: F811
    workflow, orders = _live_fixture(_prepared_route_fixture, "cli-arb")
    # Fill & settle leg 0 on wallex; settle other legs at 0 so deadline breach triggers unwind with 0 pending legs
    _fill(orders, 0, 2, 20, 10)
    for idx, (oms, order_id) in enumerate(orders):
        _settle_order(oms, order_id, 2 if idx == 0 else 0, 30)

    breach_at = _time(1010)
    _, _, recovery, _ = _inputs()
    rec0 = recovery[0]
    rules = rec0.rules
    symbol = rules.instrument_id.split(":", 1)[1]
    btc = AssetScaleSpec(rules.base_asset, rules.base_exponent)
    usdt = AssetScaleSpec(rules.quote_asset, rules.quote_exponent)

    db_path = tmp_path / "live" / "market.db"
    db = MarketDB(db_path)
    collector = Collector(db, SegmentWriter(tmp_path / "live" / "raw", db), [symbol], depth_levels=2)
    try:
        record_instrument_reality(
            db.c,
            InstrumentRealityBundle(
                rules.instrument_id, "paper-tier", "ACTIVE", "epoch-1", btc, usdt, START, None, START, "captured:terms", rules
            ),
        )
        bids, asks = rec0.book.bids, rec0.book.asks
        if book_case == "deeper_bid":
            bids = ((Decimal(10), Decimal(1)), (Decimal(9), Decimal(1)))
            asks = ((Decimal(11), Decimal(5)),)
        collector.on_depth(symbol, "bid", list(bids), breach_at, "support:bid")
        collector.on_depth(symbol, "ask", list(asks), breach_at, "support:ask")
        asyncio.run(collector.publish_tick(breach_at))
        if book_case == "missing_size":
            db.add_book_top(BookTop(symbol, breach_at, bids[0][0], asks[0][0], None, asks[0][1], frozenset()), None)

        scope = orders[0][0].scope
        monkeypatch.setattr(maintenance, "now_utc", lambda: breach_at)
        code = main([
            "account-workflows", str(workflow.store.path), str(db_path),
            "--environment", "paper", "--venue", scope.venue_id, "--account", scope.account_id, "--account-tier", "paper-tier",
        ])
        assert code == 0
        report = json.loads(capsys.readouterr().out)
        assert report["funded_authority"] is False
        (arb_row,) = report["arbitrage"]
        assert arb_row["attempt_id"] == "cli-arb"
        if book_case == "missing_size":
            assert arb_row["unwind"]["status"] == "UNWIND_PENDING"
            assert [0, "RECOVERY_BOOK_UNAVAILABLE"] in arb_row["unwind"]["deferred"]
            assert not arb_row["unwind"]["orders"]
            return
        assert arb_row["unwind"]["status"] == "UNWIND_LAUNCHED"
        assert arb_row["unwind"]["orders"] == ["arb-unwind:cli-arb:0:1"]
        assert workflow.store.attempt(scope, "arb-unwind:cli-arb:0:1").requested_quanta == 2
    finally:
        collector.seg.close()
        db.c.close()


def test_account_workflows_cli_wires_maker_replanner(tmp_path, capsys, monkeypatch):
    root = tmp_path / "live"
    venue, symbol = "wallex", "BTCUSDT"
    btc = AssetScaleSpec("BTC", 4)
    usdt = AssetScaleSpec("USDT", 2)
    scope = LedgerScope(FinancialEnvironment.PAPER, venue, "acct-1")
    store = FinancialStore(tmp_path / "financial.sqlite3")
    t_pin_start = now_utc().replace(microsecond=0) - timedelta(seconds=5)
    t0 = t_pin_start + timedelta(seconds=10)
    postings = opening_balance_postings(usdt, 100_000) + opening_balance_postings(btc, 10_000)
    seq = store.commit_transaction(
        ProposalAdmissionCommand(
            AccountingTransaction(scope, "open", "OPEN", postings, origin_frame_id="a" * 64),
            0,
        ),
        committed_at=t0,
    ).seq
    lease_svc = CapitalLeaseService(store, scope)
    seq = lease_svc.grant(
        RankedCapitalRequest("lease-m1", 5, CapitalBudgetRequest("maker-quoting", "TACTICAL", venue, "acct-1", "USDT", 50_000, 3600, Decimal("1"), 3600), Decimal("500")),
        usdt, "a" * 64, seq, at=t0, additional_allocations=(LeaseAllocation(btc, 10_000),), strategy_id="maker-as-glft",
    ).seq
    oms = WorkflowOMS(store, scope)

    db = MarketDB(root / "market.db")
    collector = Collector(db, SegmentWriter(root / "raw", db), [symbol])
    rules = VenueInstrumentRules(
        venue_id=venue,
        instrument_id=f"{venue}:{symbol}",
        base_asset="BTC",
        quote_asset="USDT",
        base_exponent=4,
        quote_exponent=2,
        qty_step_quanta=1,
        price_tick=Decimal("0.01"),
        min_qty_quanta=1,
        max_qty_quanta=None,
        min_notional_quote=Decimal("1"),
        max_notional_quote=None,
        price_band_low=None,
        price_band_high=None,
        fee_mode="quote",
        third_fee_asset=None,
        third_fee_exponent=None,
        maker_fee_rate=Decimal("0"),
        taker_fee_rate=Decimal("0.001"),
        supports_post_only=True,
    )

    def at(ms):
        return t_pin_start + timedelta(milliseconds=ms)

    def depth(bids, asks):
        return json.dumps({"result": {name: [{"price": str(p), "quantity": "5"} for p in px] for name, px in (("bid", bids), ("ask", asks))}})

    def print_at(ms, price, buyer_is_resting):
        return json.dumps({"push": {"channel": f"public:{symbol}@trade", "pub": {"data": {
            "timestamp": iso(at(ms)), "price": str(price), "quantity": "10", "isBuyOrder": buyer_is_resting,
        }}}})

    try:
        record_instrument_reality(
            db.c, InstrumentRealityBundle(f"{venue}:{symbol}", "paper-tier", "ACTIVE", "epoch-1", btc, usdt, t_pin_start, None, t_pin_start, "captured:terms", rules)
        )
        with closing(SegmentWriter(root / "raw", db)) as seg:
            seg.write_batch((
                ("rest:/v1/depth?symbol=BTCUSDT", depth((99, 98), (101, 102)), t_pin_start),
                ("ws", print_at(140, "99.79", True), at(150)),
                ("ws", print_at(170, "99.71", True), at(180)),
                ("ws", print_at(190, "100.21", False), at(200)),
                ("rest:/v1/depth?symbol=BTCUSDT", depth((100, 99), (102, 103)), at(650)),
                ("ws", "{}", at(1000)),
            ))
        collector.seg.close()
        db.c.close()
        assert main(["--data", str(tmp_path), "pin-l2-dataset", "pinmaker", symbol, iso(t_pin_start), iso(at(1000))]) == 0
        capsys.readouterr()

        db = MarketDB(root / "market.db")
        collector = Collector(db, SegmentWriter(root / "raw", db), [symbol])
        prov = SignalProvenance("maker-quoting", "maker-as-glft", "1", *(("a" * 64,) * 4))
        prop = MakerQuoteProposal(prov, venue, "acct-1", f"{venue}:{symbol}", (QuoteLevelSpec(OrderSide.BUY, Decimal("90.00"), 1000),), True, 250, Decimal("5"), "STP_CANCEL_OLDEST", 0, Decimal("5"))
        fbook = FeasibilityBook(((Decimal("90"), Decimal("5")),), ((Decimal("92"), Decimal("5")),), 0)
        ep = MakerEpisode(1, (1000,), (Decimal("91"),))
        sens = tuple(MakerQueueSensitivity(n, (ep,)) for n in ("OPTIMISTIC", "CENTRAL", "CONSERVATIVE"))
        arch = MakerScenarioArchive(sens, (("test", "a" * 64),), t0, _decision_digest(prop, rules, _top(dict(fbook.bids), dict(fbook.asks))))
        prev = oms.plan_maker_ladder(prop, "lease-m1", rules, fbook, at=t0, max_book_age_ms=5000, archive=arch, target_inventory_quanta=0, inventory_penalty=Decimal("0.5"), operating_cost_quote=Decimal("0.01"))
        oms.admit_maker_ladder("oldlad", prev, at=t0)
        oid = "maker:oldlad:0"
        oms.observe("s1", OrderEvent(oid, OrderEventKind.BEGIN_SEND), at=t0 + timedelta(milliseconds=1))
        oms.observe("s2", OrderEvent(oid, OrderEventKind.WORKING), at=t0 + timedelta(milliseconds=2))

        # Poll 1: drift past min_quote_lifetime triggers BEGIN_CANCEL -> AWAITING_SETTLEMENT
        drift_at = t0 + timedelta(milliseconds=300)
        _publish(collector, drift_at, bid="100.00", ask="102.00", quantity="5")
        monkeypatch.setattr(maintenance, "now_utc", lambda: drift_at)
        assert main([
            "account-workflows", str(store.path), str(root / "market.db"),
            "--environment", "paper", "--venue", venue, "--account", "acct-1", "--account-tier", "paper-tier",
        ]) == 0
        assert json.loads(capsys.readouterr().out)["makers"][0]["status"] == "AWAITING_SETTLEMENT"

        oms.observe("s3", OrderEvent(oid, OrderEventKind.CANCEL_ACK), at=t0 + timedelta(milliseconds=305))
        oms.observe("s4", OrderEvent(oid, OrderEventKind.TERMINAL, 0), at=t0 + timedelta(milliseconds=306))
        oms.settle("s5", OrderEvent(oid, OrderEventKind.SETTLED, 0, "a" * 64, "b" * 64), store.reservations(scope, oid), at=t0 + timedelta(milliseconds=307))

        # Poll 2: settled predecessor invokes committed_maker_replanner -> REPLACED
        poll_at = t0 + timedelta(milliseconds=320)
        _publish(collector, poll_at, bid="100.00", ask="102.00", quantity="5")
        monkeypatch.setattr(maintenance, "now_utc", lambda: poll_at)
        code = main([
            "account-workflows", str(store.path), str(root / "market.db"),
            "--environment", "paper", "--venue", venue, "--account", "acct-1", "--account-tier", "paper-tier",
        ])
        assert code == 0
        out = json.loads(capsys.readouterr().out)
        assert out["funded_authority"] is False
        (maker_row,) = out["makers"]
        assert maker_row["ladder_id"] == "oldlad"
        assert maker_row["status"] == "REPLACED"
        assert maker_row["successor"].startswith("refresh-")
    finally:
        collector.seg.close()
        db.c.close()
