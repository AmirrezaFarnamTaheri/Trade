import asyncio
import json
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

from gym.adapters.market_vintages import record_instrument_reality
from gym.adapters.persistence.financial_store import FinancialStore
from gym.adapters.public_venue_metadata import (
    FEE_SCHEDULE,
    MARKET_RULES,
    public_venue_metadata_as_of,
)
from gym.adapters.store import MarketDB, SegmentWriter, read_segment
from gym.cli import main
from gym.commands import maintenance
from gym.domain.accounting.capital import StrategyStop
from gym.domain.accounting.order_attempt import OrderEvent, OrderEventKind
from gym.domain.instruments.reality import InstrumentRealityBundle
from gym.domain.model import BookTop
from gym.services import collector as collector_service
from gym.services.collector import RULES_PATH, STRUCTURED_FEE_PATH, Collector
from gym.services.trading.capital_arbiter import CapitalLeaseService
from gym.services.trading.market_workflows import MarketWorkflowRunner
from gym.services.trading.workflow_oms import WorkflowOMS

from .support import START
from .test_capital_arbiter import candidate
from .test_protective_scheduler import _open_barrier
from .test_settlement_buy import INSTRUMENT, MARKET_AT, _queued, _settle
from .test_strategy_stop import _revision, _store
from .test_v51_contracts import request
from .test_workflow_oms import BTC, SCOPE, USDT


def _reality(known_at, *, status="ACTIVE", terms=True):
    return InstrumentRealityBundle(INSTRUMENT, "paper-tier", status, "epoch-1", BTC, USDT,
                                   START, None, known_at, "captured:terms", request().rules if terms else None)


def _market(tmp_path):
    db = MarketDB(tmp_path / "market.db")
    return db, Collector(db, SegmentWriter(tmp_path / "raw", db), ["BTCUSDT"])


def _publish(collector, at, *, bid, ask, quantity):
    collector.on_depth("BTCUSDT", "bid", [(Decimal(bid), Decimal(quantity))], at, "support:bid")
    collector.on_depth("BTCUSDT", "ask", [(Decimal(ask), Decimal(quantity))], at, "support:ask")
    asyncio.run(collector.publish_tick(at))


def test_market_companion_waits_for_committed_book_and_causal_terms(tmp_path, capsys, monkeypatch):
    oms, _, _ = _queued(tmp_path)
    _settle(oms)
    db, collector = _market(tmp_path)
    source = collector.db_path
    runner = MarketWorkflowRunner(oms, source, "paper-tier", start_at=MARKET_AT)
    try:
        seed = _reality(START, terms=False)
        record_instrument_reality(db.c, seed)
        future = MARKET_AT + timedelta(milliseconds=300)
        record_instrument_reality(db.c, _reality(future))
        db.add_book_top(BookTop("BTCUSDT", MARKET_AT, Decimal(99), Decimal("99.5"),
                               Decimal(2), Decimal(2), frozenset()), "out-of-band")
        empty = runner.poll(MARKET_AT)
        assert empty["status"] == "WAITING_FOR_COMMITTED_MARKET" and not empty["buys"]
        _publish(collector, MARKET_AT, bid="99", ask="99.5", quantity=".20")
        waiting = runner.poll(MARKET_AT)
        assert not waiting["buys"] and waiting["deferred"][0]["reason"] == "EXECUTION_TERMS_UNAVAILABLE"
        db.add_book_top(BookTop("BTCUSDT", future, Decimal(99), Decimal("99.5"),
                               Decimal(2), Decimal(2), frozenset()), "beyond-watermark")

        # Each command invocation starts a new watcher. The original collector's watermark fences the later row.
        monkeypatch.setattr(maintenance, "now_utc", lambda: future)
        args = ["account-workflows", str(oms.store.path), str(source), "--environment", "paper",
                "--venue", "wallex", "--account", "paper", "--account-tier", "paper-tier"]
        assert main(args) == 0
        report = json.loads(capsys.readouterr().out)
        assert report["buys"][0]["status"] == "ADMITTED" and report["funded_authority"] is False
        assert oms.store.attempt(SCOPE, "child").requested_quanta == 200
        head = oms.store.verify()
        assert main(args) == 0
        assert not json.loads(capsys.readouterr().out)["buys"]
        assert oms.store.verify() == head
    finally:
        collector.seg.close()
        db.c.close()


def test_workflow_requires_causal_public_lot_and_named_fee_captures(tmp_path, capsys, monkeypatch):
    oms, _, _ = _queued(tmp_path)
    _settle(oms)
    db, collector = _market(tmp_path)
    runner = MarketWorkflowRunner(oms, collector.db_path, "paper-tier", start_at=MARKET_AT)
    level = "سطح ۱"
    market = {"baseAsset": "BTC", "quoteAsset": "USDT", "baseAssetPrecision": 4, "quotePrecision": 2,
              "stepSize": 3, "tickSize": 2, "minQty": "0.005", "minNotional": 1, "maxQty": None}
    fee = {"name": level, "maker_fee": "0.001", "taker_fee": "0.002"}
    payloads = {RULES_PATH: {"result": {"symbols": {"BTCUSDT": market}}},
                STRUCTURED_FEE_PATH: {"result": {"USDT": {"levels": [fee]}}}}

    async def rest_text(session, path):
        return json.dumps(payloads[path])

    def capture(method, offset):
        received = MARKET_AT + timedelta(milliseconds=offset)
        known = received + timedelta(milliseconds=10)
        clocks = iter((received, known))
        monkeypatch.setattr(collector_service, "now_utc", lambda: next(clocks))
        assert asyncio.run(method(None))
        return received, known

    monkeypatch.setattr(collector, "rest_text", rest_text)
    try:
        monkeypatch.setattr(maintenance, "now_utc", lambda: START)
        assert main(["market-paper-terms", str(collector.db_path), "BTCUSDT", "--account-tier", "paper-tier",
                     "--base", "BTC:3", "--quote", "USDT:2", "--denomination-epoch", "epoch-1",
                     "--market-status", "ACTIVE", "--fee-level", level, "--fee-mode", "quote"]) == 0
        assert json.loads(capsys.readouterr().out)["funded_authority"] is False
        _publish(collector, MARKET_AT, bid="99", ask="99.5", quantity=".20")
        _, rules_at = capture(collector.trade_rules, 100)
        assert runner.poll(rules_at)["deferred"][0]["reason"] == "PUBLIC_FEE_SCHEDULE_UNAVAILABLE"
        fee_received, fee_at = capture(collector.structured_fees, 200)
        assert runner.poll(fee_received)["deferred"][0]["reason"] == "PUBLIC_FEE_SCHEDULE_UNAVAILABLE"
        assert runner.poll(fee_at)["deferred"][0]["reason"] == "PUBLIC_RULES_CONTRACT_MISMATCH"

        del fee["name"]
        _, missing_at = capture(collector.structured_fees, 300)
        market["baseAssetPrecision"] = 3
        _, rules_at = capture(collector.trade_rules, 400)
        assert runner.poll(rules_at)["deferred"][0]["reason"] == "PUBLIC_FEE_LEVEL_UNAVAILABLE"
        assert public_venue_metadata_as_of(db.c, "wallex", FEE_SCHEDULE, known_at=missing_at).body["groups"] == {}
        fee["name"] = level
        _, admitted_at = capture(collector.structured_fees, 500)
        rules = public_venue_metadata_as_of(db.c, "wallex", MARKET_RULES, known_at=admitted_at)
        fees = public_venue_metadata_as_of(db.c, "wallex", FEE_SCHEDULE, known_at=admitted_at)
        report = runner.poll(admitted_at)
        assert report["buys"][0]["status"] == "ADMITTED"
        assert oms.store.attempt(SCOPE, "child").requested_quanta == 200
        assert report["sources"] == [{
            "instrument_id": INSTRUMENT, "basis": "PUBLIC_SCHEDULE_FOR_DECLARED_PAPER_TIER",
            "rules_observation_sha256": rules.observation_sha256, "fee_observation_sha256": fees.observation_sha256,
        }]
        collector.seg.close()
        for observation, source in ((rules, RULES_PATH), (fees, STRUCTURED_FEE_PATH)):
            path, seq = observation.raw_ref.split("#")
            archived = next(row for row in read_segment(tmp_path / "raw" / path) if row["seq"] == int(seq))
            assert archived["sha256"] == observation.raw_sha256
            assert archived["src"] == "rest:" + source
    finally:
        collector.seg.close()
        db.c.close()


def test_protection_records_clock_and_price_then_admits_only_with_open_market_and_existing_lease(tmp_path):
    store = _store(tmp_path)
    _open_barrier(store, "stop", START + timedelta(seconds=40))
    _open_barrier(store, "expiry", START + timedelta(milliseconds=200))
    oms = WorkflowOMS(store, SCOPE)
    oms.stop_strategy(StrategyStop("alpha", "SUSPENDED", "risk", 3), _revision(store), at=START)
    offer = candidate("existing", rank=3, quantity=1_000)
    offer = replace(offer, request=replace(offer.request, asset="BTC", engine_id="risk"))
    CapitalLeaseService(store, SCOPE).grant(offer, BTC, "lease-frame", _revision(store), at=START, strategy_id="alpha")
    db, collector = _market(tmp_path)
    runner = MarketWorkflowRunner(oms, collector.db_path, "paper-tier", start_at=START, exit_leases={"stop": "existing"})
    try:
        expiry_at = START + timedelta(milliseconds=200)
        idle = runner.poll(expiry_at)
        assert idle["status"] == "WAITING_FOR_COMMITTED_MARKET"
        assert idle["barriers"][0]["trigger"]["reason"] == "EXPIRY"
        _publish(collector, MARKET_AT, bid="97", ask="98", quantity=".125")
        record_instrument_reality(db.c, _reality(START, status="HALTED"))
        opened_at = MARKET_AT + timedelta(milliseconds=100)
        record_instrument_reality(db.c, _reality(opened_at))
        halted = runner.poll(MARKET_AT)
        assert [row["status"] for row in halted["barriers"]] == ["TRIGGERED"]
        assert halted["deferred"][0]["reason"] == "MARKET_STATUS_HALTED"
        assert not store.has_unsettled_protective_exit(SCOPE, "stop")
        now_open = runner.poll(opened_at)
        assert [row["status"] for row in now_open["barriers"]] == ["EXIT_ADMITTED"]
        orders = FinancialStore.scope_snapshot(store.path, SCOPE).orders
        order, = orders
        assert order.protective_lot_id == "stop" and order.requested_quanta == 125
        assert not runner.poll(opened_at)["barriers"]
        assert store.order_funding_lease(SCOPE, order.order_id) == "existing"
        oms.observe("exit-send", OrderEvent(order.order_id, OrderEventKind.BEGIN_SEND), at=opened_at)
        oms.observe("exit-terminal", OrderEvent(order.order_id, OrderEventKind.TERMINAL, 0), at=opened_at)
        oms.settle("exit-settled", OrderEvent(order.order_id, OrderEventKind.SETTLED, 0, "a" * 64, "b" * 64),
                   {BTC: 125}, at=opened_at)
        retried = runner.poll(opened_at)
        assert [row["status"] for row in retried["barriers"]] == ["EXIT_ADMITTED"]
        attempts = FinancialStore.scope_snapshot(store.path, SCOPE).orders
        assert {row.order_id.rsplit(":", 1)[-1] for row in attempts} == {"1", "2"}
    finally:
        collector.seg.close()
        db.c.close()
