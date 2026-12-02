"""G10 & G11 independent matching-clock skew calibration and trade-bearing replay sensitivity."""

import json
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest

from gym.adapters.persistence.financial_store import FinancialStore
from gym.adapters.store import MarketDB, SegmentWriter
from gym.cli import main
from gym.domain.execution.depth_replay import ReplayLatencies
from gym.domain.execution.feasibility import (
    FeasibilityBook,
    OrderSide,
    VenueInstrumentRules,
)
from gym.domain.forecasts.proposals import (
    MakerQuoteProposal,
    QuoteLevelSpec,
    SignalProvenance,
)
from gym.domain.model import iso, now_utc
from gym.services.l2_replay_inputs import FidelityUnavailable
from gym.services.trading.arbitrage_workflow import MultiLegArbWorkflow
from gym.services.trading.maker_queue_archive import (
    MakerReplayWindow,
    load_maker_queue_episodes,
)

from .test_arbitrage_workflow import (
    PAPER,
    _fill,
    _live_fixture,
    _market_reversals,
    _settle_order,
    _time,
)
from .test_arbitrage_workflow import (
    prepared_route as _arb_route_fixture,  # noqa: F401
)


def test_g10_maker_trade_bearing_clock_skew_and_queue_monotonicity(tmp_path, capsys):
    root = tmp_path / "live"
    venue, symbol = "wallex", "BTCUSDT"
    t_start = now_utc().replace(microsecond=0) - timedelta(seconds=5)
    t_ready = now_utc() + timedelta(seconds=5)

    def at(ms):
        return t_start + timedelta(milliseconds=ms)

    def depth(bids, asks):
        return json.dumps({"result": {name: [{"price": str(p), "quantity": "2"} for p in px] for name, px in (("bid", bids), ("ask", asks))}})

    def print_at(ms, price, qty, buyer_is_resting):
        return json.dumps({"push": {"channel": f"public:{symbol}@trade", "pub": {"data": {
            "timestamp": iso(at(ms)), "price": str(price), "quantity": str(qty), "isBuyOrder": buyer_is_resting,
        }}}})

    db = MarketDB(root / "market.db")
    with closing(SegmentWriter(root / "raw", db)) as seg:
        seg.write_batch((
            ("rest:/v1/depth?symbol=BTCUSDT", depth((99, 98), (101, 102)), t_start),
            ("ws", print_at(340, "99.00", "4", True), at(350)),
            ("ws", print_at(380, "101.00", "4", False), at(390)),
            ("ws", print_at(440, "99.00", "3", True), at(450)),
            ("rest:/v1/depth?symbol=BTCUSDT", depth((100, 99), (102, 103)), at(650)),
            ("ws", "{}", at(1000)),
        ))
    db.c.close()

    assert main(["--data", str(tmp_path), "pin-l2-dataset", "calib-maker", symbol, iso(t_start), iso(at(1000))]) == 0
    capsys.readouterr()

    rules = VenueInstrumentRules(
        venue, f"{venue}:{symbol}", "BTC", "USDT", 4, 2, 1, Decimal("0.01"), 1, None,
        Decimal("1"), None, None, None, "quote", None, None, Decimal("0"), Decimal("0.001"), True,
    )
    prov = SignalProvenance("maker-quoting", "maker-calib", "1", *(("a" * 64,) * 4))
    prop = MakerQuoteProposal(
        prov, venue, "acct-1", f"{venue}:{symbol}",
        (QuoteLevelSpec(OrderSide.BUY, Decimal("99.00"), 1000), QuoteLevelSpec(OrderSide.SELL, Decimal("101.00"), 1000)),
        True, 250, Decimal("5"), "STP_CANCEL_OLDEST", 0, Decimal("5"),
    )
    fbook = FeasibilityBook(((Decimal("99"), Decimal("2")),), ((Decimal("101"), Decimal("2")),), 0)
    win = MakerReplayWindow("calib-maker", at(250), at(900))

    db = MarketDB(root / "market.db", readonly=True)
    with closing(db.c):
        # Future knowledge cutoff must still fail closed
        with pytest.raises(FidelityUnavailable):
            load_maker_queue_episodes(
                db, root, prop, rules, fbook, (win,), ReplayLatencies(0, 0, 0, 0, 0, 0),
                known_at=at(500), max_book_age=timedelta(seconds=5),
            )

        # Sweep independent matching/feed clock skews and verify queue monotonicity
        for feed_us, report_us in ((0, 0), (25_000, 30_000), (100_000, 150_000)):
            archive = load_maker_queue_episodes(
                db, root, prop, rules, fbook, (win,), ReplayLatencies(feed_us, 0, 0, 0, 0, report_us),
                known_at=t_ready, max_book_age=timedelta(seconds=5),
            )
            by_assumption = {s.assumption: sum(s.episodes[0].fill_capacity_quanta) for s in archive.sensitivities}
            assert 0 <= by_assumption["CONSERVATIVE"] <= by_assumption["CENTRAL"] <= by_assumption["OPTIMISTIC"]
            assert by_assumption["OPTIMISTIC"] > 0


def test_g11_arbitrage_matching_clock_skew_and_unwind_boundaries(_arb_route_fixture):  # noqa: F811
    workflow, orders = _live_fixture(_arb_route_fixture, "clock-arb")
    _fill(orders, 0, 2, 20, 10)
    _fill(orders, 1, 2, 48, 20)
    for idx, (oms, order_id) in enumerate(orders):
        _settle_order(oms, order_id, 2 if idx in (0, 1) else 0, 30)

    reopened = MultiLegArbWorkflow(FinancialStore(workflow.store.path), PAPER)

    # Matching clock skew puts observed book outside max_book_age_ms (50ms < 120ms delta) -> stale rejection
    stale = reopened.unwind("clock-arb", _market_reversals(_time(30)), at=_time(150), max_book_age_ms=50)
    assert stale.status == "UNWIND_PENDING"
    assert (0, "STALE_RECOVERY_BOOK") in stale.deferred and not stale.receipts

    # Fresh matching clock triggers atomic dual-venue UNWIND_LAUNCHED
    fresh = reopened.unwind("clock-arb", _market_reversals(_time(150)), at=_time(150), max_book_age_ms=100)
    assert fresh.status == "UNWIND_LAUNCHED"
    assert len(fresh.orders) == 2

    # Tight non-executable price cap on exhausted retries escalates with explicit reconciliation break
    tight_edges = {
        idx: replace(edge, leg=replace(edge.leg, limit_price=Decimal("1")))
        for idx, edge in _market_reversals(_time(160)).items()
    }
    blocked = reopened.unwind("clock-arb", tight_edges, at=_time(160), max_book_age_ms=100)
    assert not blocked.receipts and (0, "WAITING_UNWIND_SETTLEMENT") in blocked.deferred
