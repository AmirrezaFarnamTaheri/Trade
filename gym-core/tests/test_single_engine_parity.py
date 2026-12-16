import json
import sqlite3
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path

import pytest

from gym.domain.assisted_ticket import OfflineTicketQueue, TicketUnsafe
from gym.domain.paper_ledger import SelfFinancingLedger
from gym.domain.rebalance_planner import (
    AccountHoldings,
    DecisionSnapshot,
    ExecutionConstraints,
    LotRule,
    MarketQuoteSnapshot,
)
from gym.services.offline_review_journal import OfflineReviewJournal, ReviewUnsafe
from gym.services.trading.executor_contract import check_ticket_contract
from gym.services.trading.portfolio_engine import plan_rebalance, settle_paper_plan
from gym.services.trading.ticket_bridge import plan_to_ticket_previews


def test_preview_sale_proceeds_require_settlement_before_queue(tmp_path):
    symbols = ("BTCUSDT", "ETHUSDT")
    book = MarketQuoteSnapshot(D(100), D(99), D(100), D(10), D(10), 0)
    limits = ExecutionConstraints(
        frozenset(symbols), "USDT", D(".0016"),
        rules=dict.fromkeys(symbols, LotRule(4, D(".0001"), D(5))),
        min_trade_notional=D(5), max_gross_weight=D(1), reuse_sale_proceeds=True,
    )
    snapshot = DecisionSnapshot(
        datetime.now(UTC), AccountHoldings(D(1), {"BTCUSDT": D(1)}),
        dict.fromkeys(symbols, book), {"ETHUSDT": D(1)}, limits,
    )
    sell, buy = plan_to_ticket_previews(plan_rebalance(snapshot), snapshot.quotes)
    assert sell["availability"] == "EXECUTABLE_NOW"
    assert buy["availability"] == "CONTINGENT_ON_SETTLEMENT"
    assert buy["prerequisite_preview_hashes"] == [sell["preview_sha256"]]
    assert D(buy["available_quote"]) == D(1)

    queue = OfflineTicketQueue()
    assert queue.add(sell) == sell["preview_sha256"]
    with pytest.raises(TicketUnsafe, match="sale settlement"):
        queue.add(buy)
    with OfflineReviewJournal(tmp_path / "reviews.db") as journal:
        assert journal.record(sell) == sell["preview_sha256"]
        with pytest.raises(ReviewUnsafe, match="sale settlement"):
            journal.record(buy)


@pytest.mark.parametrize("mode", ["quote", "received"])
def test_single_engine_parity(mode):
    quote = MarketQuoteSnapshot(D(100), D(99), D(100), D(3), D(3), 10)
    account = AccountHoldings(D(1000), {})
    limits = ExecutionConstraints(
        frozenset({"BTCUSDT"}),
        "USDT",
        D(".0016"),
        mode,
        {"BTCUSDT": LotRule(4, D(".0001"), D(5))},
        D(10),
    )
    snap = DecisionSnapshot(
        datetime.now(UTC),
        account,
        {"BTCUSDT": quote},
        {"BTCUSDT": D(".5"), "ETHUSDT": D(".1")},
        limits,
    )
    plan = plan_rebalance(snap)
    from gym.domain.promoted_strategies import SlowCorePolicy
    from gym.services.trading.portfolio_engine import HistoricalPortfolioLedger
    from gym.services.trading.shadow_portfolio_journal import live_decision_snapshot

    ledger = HistoricalPortfolioLedger(D(1000))
    receipt = {"fresh":True,"ts_avail":snap.at.isoformat(),"ts_event":snap.at.isoformat(),
               "bid":"99","ask":"100","bid_qty":"3","ask_qty":"3"}
    shadow_snapshot = live_decision_snapshot(ledger,{"BTCUSDT":D(5)},{"BTCUSDT":D(100)},
                        {"BTCUSDT":{"wallex":receipt}},snap.at,SlowCorePolicy(),limits.rules)
    aligned = replace(shadow_snapshot,constraints=limits,target_weights=snap.target_weights)
    shadow_plan = plan_rebalance(aligned)
    assert shadow_plan.intents == plan.intents and shadow_plan.trace == plan.trace
    assert ledger.execute_snapshot(snap)[0].gross_qty == plan.intents[0].quantity
    assert plan == plan_rebalance(snap)
    (intent,) = plan.intents
    (ticket,) = plan_to_ticket_previews(plan, snap.quotes)
    ledger = SelfFinancingLedger(D(1000))
    fills = settle_paper_plan(ledger, plan)
    assert ticket["symbol"] == intent.symbol == fills[0].symbol
    assert ticket["side"] == intent.side == fills[0].side
    assert D(ticket["quantity"]) == intent.quantity == fills[0].gross_qty
    assert (
        D(ticket.get("fee_amount", ticket["worst_fee_quote"]))
        == intent.fee_amount
        == fills[0].fee_amount
    )
    assert ledger.cash - D(1000) == intent.cash_delta
    assert plan.skipped[0].reason.value == "POLICY_SYMBOL_EXCLUDED"
    with pytest.raises(ValueError):
        settle_paper_plan(ledger, plan)
    with pytest.raises(ValueError):
        replace(snap, leverage=D(2))
    with pytest.raises(ValueError):
        replace(snap, short_allowed=True)


def test_shared_rust_ticket_fixture():
    root = Path(__file__).resolve().parents[2]
    ticket = json.loads(
        (Path(__file__).resolve().parent / "fixtures/portfolio_ticket.json").read_text()
    )
    quote = MarketQuoteSnapshot(D(100), D(99), D(100), D(1), D(1), 0)
    policy = json.loads((root / "contracts/arm-policy/cost-probe.json").read_text())
    c = ExecutionConstraints(
        frozenset(policy["symbols"]),
        policy["quote_asset"],
        D(".0016"),
        rules={"BTCUSDT": LotRule(4, D(".0001"), D(5))},
        max_order_quote=D(policy["max_order_quote"]),
    )
    snap = DecisionSnapshot(
        datetime.now(UTC),
        AccountHoldings(D(1000), {}),
        {"BTCUSDT": quote},
        {"BTCUSDT": D(".5")},
        c,
    )
    (intent,) = plan_rebalance(snap).intents
    assert not check_ticket_contract(intent, c, ticket)["funded_authority"]
    with pytest.raises(ValueError):
        check_ticket_contract(intent, c, {**ticket, "quantity_quanta": 501})

@pytest.mark.parametrize("kwargs", [
    {"fee_mode": "unknown"}, {"fee_rate": D(1)}, {"max_age_ms": -1},
    {"max_gross_weight": D("1.01")}, {"quote_asset": "USD/T"},
])
def test_invalid_execution_constraints(kwargs):
    with pytest.raises(ValueError):
        replace(ExecutionConstraints(frozenset(), "USDT", D(0)), **kwargs)


def test_invalid_account_and_market_inputs():
    with pytest.raises(ValueError):
        AccountHoldings(D("NaN"), {})
    with pytest.raises(ValueError):
        MarketQuoteSnapshot(D(0))
    with pytest.raises(ValueError):
        LotRule(19, D(0), D(0))
    limits = ExecutionConstraints(frozenset(), "USDT", D(0))
    with pytest.raises(ValueError, match="timezone"):
        DecisionSnapshot(datetime.now(UTC).replace(tzinfo=None), AccountHoldings(D(1), {}), {}, {}, limits)


def test_execution_rejections_retain_the_reason():
    from gym.domain.rebalance_planner import SkippedIntentReason as Reason

    live = MarketQuoteSnapshot(D(2), D(1), D(2), D(10), D(10), 0)
    assert replace(live, bid=D(3)).reason(2000) == Reason.NO_EXECUTABLE_QUOTE
    assert replace(live, age_ms=2001).reason(2000) == Reason.STALE_QUOTE
    symbols = {"ETHBTC", "AUSDT", "BUSDT", "CUSDT"}
    limits = ExecutionConstraints(frozenset(symbols), "USDT", D(0),
                                  rules={"CUSDT": LotRule(2, D(0), D(1))},
                                  daily_notional_remaining=D(0))
    snapshot = DecisionSnapshot(datetime.now(UTC), AccountHoldings(D(100), {}),
                                {"BUSDT": live, "CUSDT": live},
                                dict.fromkeys(symbols, D(".2")), limits)
    reasons = {s.symbol: s.reason for s in plan_rebalance(snapshot).skipped}
    assert reasons == {"ETHBTC": Reason.QUOTE_ASSET_MISMATCH, "AUSDT": Reason.MISSING_MARK,
                       "BUSDT": Reason.MISSING_LOT_RULE, "CUSDT": Reason.DAILY_LIMIT}


def test_limited_notional_is_proportional():
    symbols = ("AAAUSDT", "ZZZUSDT")
    quote = MarketQuoteSnapshot(D(10), D("9.99"), D(10), D(100), D(100), 0)
    constraints = ExecutionConstraints(
        frozenset(symbols), "USDT", D(0),
        rules=dict.fromkeys(symbols, LotRule(3, D(0), D(5))),
        daily_notional_remaining=D(25),
    )
    snapshot = DecisionSnapshot(
        datetime.now(UTC), AccountHoldings(D(1000), {}), dict.fromkeys(symbols, quote),
        dict.fromkeys(reversed(symbols), D(".25")), constraints,
    )
    assert [item.notional_quote for item in plan_rebalance(snapshot).intents] == [D("12.5")] * 2


def test_owner_count_limit_survives_historical_slots():
    from gym.services.trading.portfolio_engine import HistoricalPortfolioLedger

    ledger = HistoricalPortfolioLedger(D(1000), fee_rate=D(0))
    at = datetime(2026, 11, 28, tzinfo=UTC)
    ledger.pilot_constraints = (
        {"symbols": ["BTCUSDT"], "quote_asset": "USDT", "max_order_quote": "10",
         "max_orders_per_day": 1},
        {"BTCUSDT": [(at, None, LotRule(3, D(0), D(5)))]},
    )
    prices = {"BTCUSDT": D(10)}
    weights = {"BTCUSDT": D(".5")}
    assert len(ledger.rebalance_to_targets(at, weights, prices)) == 1
    assert ledger.rebalance_to_targets(at.replace(hour=6), weights, prices) == []
    assert len(ledger.rebalance_to_targets(at.replace(day=29), weights, prices)) == 1


def test_preview_does_not_use_projected_cash():
    quote = MarketQuoteSnapshot(D(10), D("9.99"), D(10), D(100), D(100), 0)
    symbols = ("BTCUSDT", "ETHUSDT")
    constraints = ExecutionConstraints(
        frozenset(symbols), "USDT", D(0), reuse_sale_proceeds=False,
        rules=dict.fromkeys(symbols, LotRule(3, D(0), D(5))),
    )
    snapshot = DecisionSnapshot(
        datetime.now(UTC), AccountHoldings(D(0), {"BTCUSDT": D(10)}),
        dict.fromkeys(symbols, quote), {"ETHUSDT": D(".9")}, constraints,
    )
    assert [item.side for item in plan_rebalance(snapshot).intents] == ["SELL"]
    funded = replace(snapshot, holdings=AccountHoldings(D("99.9"), {}))
    assert [item.side for item in plan_rebalance(funded).intents] == ["BUY"]


def test_paper_reservations_survive_restart_and_duplicate_fill(tmp_path):
    from gym.services.trading.paper_ticket_ledger import PaperTicketLedger

    symbol = "BTCUSDT"
    balances = AccountHoldings(D(100), {})
    quote = MarketQuoteSnapshot(D(10), D("9.99"), D(10), D(100), D(100), 0)
    limits = ExecutionConstraints(
        frozenset({symbol}), "USDT", D(".01"), fee_mode="quote",
        rules={symbol: LotRule(2, D(0), D(5))},
    )
    snap = DecisionSnapshot(datetime.now(UTC), balances, {symbol: quote}, {symbol: D(".5")}, limits)
    plan = plan_rebalance(snap)
    path = tmp_path / "paper.sqlite3"
    store = PaperTicketLedger(path, balances)
    store.reserve("decision", plan)
    intent, = plan.intents
    assert store.available().cash == balances.cash + intent.cash_delta
    store = PaperTicketLedger(path, balances)
    before = store.acknowledge("fill", "decision:0", D(2))
    assert store.acknowledge("fill", "decision:0", D(2)) == before
    assert store.available().units[symbol] == D(2)
    with pytest.raises(ValueError, match="different data"):
        store.acknowledge("fill", "decision:0", D(3))
    with pytest.raises(ValueError, match="exceeds"):
        store.acknowledge("out-of-order", "decision:0", D(100))
    store.acknowledge("cancel", "decision:0", D(0), cancel=True)
    assert store.available() == AccountHoldings(D("79.8"), {symbol: D(2)})


def test_paper_ticket_delta_checkpoint_reads_legacy_and_historical_receipts(tmp_path):
    from gym.services.trading.paper_ticket_ledger import PaperTicketLedger

    path = tmp_path / "paper.sqlite3"
    opening = AccountHoldings(D(100), {})
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE paper_ticket_events "
                   "(seq INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL, request TEXT NOT NULL, state TEXT NOT NULL)")
        initial = json.dumps({"cash": "100", "units": {}, "open": {}}, sort_keys=True)
        db.execute("INSERT INTO paper_ticket_events VALUES (1,'initial',?,?)", (initial, initial))
        legacy = json.dumps({"cash": "90", "units": {"BTCUSDT": "1"}, "open": {}}, sort_keys=True)
        db.execute("INSERT INTO paper_ticket_events VALUES (2,'legacy','{}',?)", (legacy,))
    store = PaperTicketLedger(path, opening)
    snapshot = DecisionSnapshot(
        datetime.now(UTC), store.available(), {}, {},
        ExecutionConstraints(frozenset(), "USDT", D(0)),
    )
    plan = plan_rebalance(snapshot)
    for index in range(100):
        store.reserve(str(index), plan)
    reopened = PaperTicketLedger(path, opening)
    assert reopened.available() == AccountHoldings(D(90), {"BTCUSDT": D(1)})
    assert reopened.reserve("0", plan) == json.loads(legacy)
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT seq FROM paper_ticket_checkpoints ORDER BY seq").fetchall() == [(2,), (101,)]
        assert db.execute("SELECT DISTINCT state FROM paper_ticket_events WHERE seq>=3").fetchall() == [
            ('{"delta_version": 1}',),
        ]
        db.execute("UPDATE paper_ticket_checkpoints SET state='{}' WHERE seq=101")
    with pytest.raises(ValueError, match="checkpoint digest mismatch"):
        reopened.available()


def test_reference_allocation_starts_from_closed_bars_in_both_adapters(monkeypatch):
    from datetime import timedelta

    from gym.domain.promoted_strategies import SlowCorePolicy
    from gym.domain.timeframe_panel import build_bar_points_from_rows
    from gym.services.trading import promoted_portfolio, shadow_portfolio_journal
    from gym.services.trading.portfolio_engine import HistoricalPortfolioLedger

    cutoff = datetime(2026, 11, 28, tzinfo=UTC)
    symbol = "BTCUSDT"
    bars = build_bar_points_from_rows(symbol, "1d", [
        ((cutoff - timedelta(days=160-i)).isoformat(), p, p * 1.002, p * .998, p, 100)
        for i in range(160)
        for p in (round(50 + i * .4 + (i % 4) * .2, 2),)
    ])
    panel = {symbol: bars}
    mark = D(str(bars[-1].close))
    policy = SlowCorePolicy()
    from gym.domain.portfolio_policy import build_frozen_slow_targets

    slow_targets, _, _ = build_frozen_slow_targets(panel)
    # Add the next open to the replay adapter only. Its open is executable
    # at cutoff while its eventual close remains outside the forecast.
    opening = replace(
        bars[-1], ts_start=cutoff, ts_avail=cutoff + timedelta(days=1),
        open=float(mark), close=float(mark),
    )
    replay_panel = {symbol: bars + [opening]}
    historical_targets = []
    historical_fills = []
    original = HistoricalPortfolioLedger.rebalance_to_targets

    def capture(self, when, weights, prices, **kwargs):
        historical_targets.append(weights)
        fills = original(self, when, weights, prices, **kwargs)
        historical_fills.extend(fills)
        return fills

    monkeypatch.setattr(HistoricalPortfolioLedger, "rebalance_to_targets", capture)
    monkeypatch.setattr(shadow_portfolio_journal, "load_keyed_candles",
                        lambda _con, s, _resolution, **kwargs: panel.get(s, []))
    lot = LotRule(4, D("0.0001"), D(5))
    owner = {"symbols": [symbol], "quote_asset": "USDT", "max_order_quote": "20",
             "max_orders_per_day": 10}
    result = promoted_portfolio.run_reference_portfolio_arm(
        replay_panel, slow_targets, [cutoff], policy, D(1000),
        pilot_constraints=(owner, {symbol: [(cutoff, None, lot)]}),
    )
    account = HistoricalPortfolioLedger(D(1000), fee_rate=D(".0016"), fee_in_received_asset=True)
    marks = {}
    shadow_weights, goal = shadow_portfolio_journal.new_decision(None, cutoff, marks, account, policy)
    assert len(historical_targets) == 1
    assert shadow_weights == historical_targets[0]
    assert goal[symbol] > 0
    assert result["fills"] == 1
    assert result["deflated_sharpe_ratio"] is None
    assert result["multiplicity_status"] == "EXPLORATORY_UNQUALIFIED"

    receipt = dict(fresh=True, ts_event=cutoff.isoformat(), ts_avail=cutoff.isoformat(),
                   bid=str(mark - D(".01")), ask=str(mark), bid_qty="100", ask_qty="100")
    snapshot = shadow_portfolio_journal.live_decision_snapshot(
        account, goal, marks, {symbol: {"wallex": receipt}}, cutoff, policy, {symbol: lot}, owner,
    )
    plan = plan_rebalance(snapshot)
    intent, = plan.intents
    historical_fill, = historical_fills
    assert (intent.symbol, intent.side, intent.quantity, intent.fee_amount) == (
        historical_fill.symbol, historical_fill.side, historical_fill.gross_qty, historical_fill.fee_amount,
    )
    preview, = plan_to_ticket_previews(plan, snapshot.quotes)
    assert D(preview["quantity"]) == intent.quantity
    ticket = {
        "base": "BTC", "quote": "USDT", "buy": True, "base_decimals": 4,
        "price_decimals": 2, "quote_decimals": 6,
        "quantity_quanta": int(intent.quantity.scaleb(4)),
        "worst_price_quanta": int(intent.price.scaleb(2)),
        "max_quote_debit": int((-intent.cash_delta).scaleb(6)), "min_quote_credit": 0,
    }
    assert check_ticket_contract(intent, snapshot.constraints, ticket)["executor_state"] == "DISARMED"


def test_shadow_caps_decimal_metal_target_against_slot_depth():
    from gym.services.trading.shadow_portfolio_journal import cap_slot_metals

    symbol = "XAUTUSDT"
    ledger = SelfFinancingLedger(D(100))
    book = MarketQuoteSnapshot(D(10), D("9.99"), D(10), D(100), D(100), 0)
    limits = ExecutionConstraints(frozenset({symbol}), "USDT", D(".0016"),
                                  rules={symbol: LotRule(3, D(0), D(5))})
    result = cap_slot_metals({symbol: D(".40")}, ledger, {symbol: book}, limits, D(100))
    assert 0.19 < result[symbol] < 0.20


def test_canonical_trading_modules_do_not_import_research():
    import ast

    root = Path(__file__).resolve().parents[1] / "src/gym"
    services = root / "services"
    checked = [*sorted((services / "trading").glob("*.py")),
               *sorted((services / "forward").glob("*.py"))]
    for path in checked:
        tree = ast.parse(path.read_text(encoding="utf8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                imports = [node.module or "", *(alias.name for alias in node.names)]
            elif isinstance(node, ast.Import):
                imports = [alias.name for alias in node.names]
            else:
                continue
            assert all(not {"experiments", "research_archive", "docs"} & set(name.split("."))
                       for name in imports), path.name


def test_preflight_rejects_lot_rounding_deadlock_on_fresh_quote(tmp_path):
    import sqlite3

    from gym.domain.model import iso
    from gym.services.arm_preflight import ticket_feasibility

    now = datetime(2026, 11, 28, tzinfo=UTC)
    (tmp_path / "arm-policy.json").write_text(json.dumps({
        "venue": "wallex", "symbols": ["BTCUSDT", "XAUTUSDT"], "max_order_quote": "8",
    }))
    with sqlite3.connect(tmp_path / "market.db") as db:
        db.execute("CREATE TABLE instrument_specs(instrument_id, valid_from, valid_to, spec)")
        db.execute("CREATE TABLE book_top(instrument_id,ts_avail,ts_event,bid,ask,bid_qty,ask_qty,flags)")
        for symbol, ask in (("BTCUSDT", 95000), ("XAUTUSDT", 2000)):
            instrument = "wallex:" + symbol
            db.execute("INSERT INTO instrument_specs VALUES (?, ?, NULL, ?)", (
                instrument, iso(now), '{"stepSize":4,"minQty":"0.0001","minNotional":"5"}',
            ))
            db.execute("INSERT INTO book_top VALUES (?, ?, ?, ?, ?, '1', '1', 0)", (
                instrument, iso(now), iso(now), str(ask - 1), str(ask),
            ))
    result = ticket_feasibility(tmp_path, now=now)
    assert not result["ok"]
    assert result["detail"] == "BTCUSDT lot-rounded ticket falls below venue or strategy minimum"


def test_observed_partial_fill_releases_price_improvement(tmp_path):
    from gym.services.trading.paper_ticket_ledger import PaperTicketLedger

    symbol = "BTCUSDT"
    balances = AccountHoldings(D(100), {})
    quote = MarketQuoteSnapshot(D(10), D("9.99"), D(10), D(100), D(100), 0)
    limits = ExecutionConstraints(frozenset({symbol}), "USDT", D(".01"), fee_mode="quote",
                                  rules={symbol: LotRule(2, D(0), D(5))})
    snap = DecisionSnapshot(datetime.now(UTC), balances, {symbol: quote}, {symbol: D(".5")}, limits)
    store = PaperTicketLedger(tmp_path / "paper.sqlite3", balances)
    store.reserve("decision", plan_rebalance(snap))
    before = store.available()
    receipt = store.acknowledge("fill", "decision:0", 2, actual_price="9.90", actual_fee=".198")
    assert store.available().cash == before.cash + D(".202")
    assert store.acknowledge("fill", "decision:0", 2, actual_price="9.90", actual_fee=".198") == receipt
    with pytest.raises(ValueError, match="buy price limit"):
        store.acknowledge("excess", "decision:0", 1, actual_price="10.01", actual_fee=".1")


def test_venue_adviser_applies_venue_inventory_and_fee_mode():
    from gym.services.trading.venue_adviser import rank_venue_alternatives

    symbol = "BTCUSDT"
    at = datetime(2026, 11, 28, tzinfo=UTC)
    limits = ExecutionConstraints(frozenset({symbol}), "USDT", D(".02"), fee_mode="received",
                                  rules={symbol: LotRule(4, D(0), D(5))})
    cheap = MarketQuoteSnapshot(D(10), D("9.80"), D("9.90"), D(100), D(100), 0, "nobitex")
    other = MarketQuoteSnapshot(D(10), D("9.95"), D("10"), D(100), D(100), 0, "wallex")
    target = {symbol: D(".5")}
    unfunded = DecisionSnapshot(at, AccountHoldings(D(0), {}), {symbol: cheap}, target, limits)
    funded = DecisionSnapshot(at, AccountHoldings(D(100), {}), {symbol: other}, target,
                              replace(limits, fee_rate=D(".001")))
    ranked = rank_venue_alternatives(symbol, "BUY", {"nobitex": unfunded, "wallex": funded})
    assert ranked[0]["venue"] == "wallex" and ranked[1]["intent"] is None
    with_cash = replace(unfunded, holdings=AccountHoldings(D(100), {}))
    ranked = rank_venue_alternatives(symbol, "BUY", {"nobitex": with_cash, "wallex": funded})
    assert ranked[0]["venue"] == "wallex"
    assert ranked[1]["intent"].venue == "nobitex"


def test_reference_feed_preserves_response_and_receipt_clocks():
    from datetime import timedelta

    from gym.adapters.global_feed import normalize_bybit_tickers

    at = datetime(2026, 11, 28, tzinfo=UTC)
    data = {
        "retCode": 0, "time": int(at.timestamp() * 1000),
        "result": {"category": "linear", "list": [{
            "symbol": "BTCUSDT", "bid1Price": "100", "ask1Price": "101",
            "markPrice": "101", "indexPrice": "100", "openInterest": "250",
            "fundingRate": "-.0002",
        }]},
    }
    row, = normalize_bybit_tickers(data, "linear", at + timedelta(seconds=1))
    assert D(row["basis"]) == D(".01")
    assert D(row["funding"]) == D("-.0002")
    assert row["response_time"] < row["ts_avail"]
    with pytest.raises(ValueError, match="ahead"):
        normalize_bybit_tickers(data, "linear", at - timedelta(seconds=1))
