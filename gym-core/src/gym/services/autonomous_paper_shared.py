"""Chronological multi-account paper replay with one shared receipt budget."""

import heapq
from decimal import Decimal
from functools import partial

from ..domain.autonomous_paper import cost_model
from ..domain.bars import qualified
from ..domain.market_models import instant
from ..domain.research_arithmetic import research_decimal_context
from ..domain.shared_execution_capacity import SharedExecutionCapacity
from .autonomous_paper_replay import _conservation, native_result, report_result
from .autonomous_paper_sources import frozen_market, market_preflight
from .autonomous_paper_treasury import reserve_treasury
from .data_portal import DataPortal
from .portfolio_replay.replay_engine import _Replay
from .portfolio_replay.replay_helpers import _check_request


def _capture(intents, intent):
    if len(intents) >= 4096:
        raise ValueError("generated strategy intent count exceeds 4096 per account")
    intents.append(intent)


def _engine(database, registration, account, treasury, store, capacity, intents):
    request = registration["request"]
    portal = DataPortal(database, venue=account["venue"])
    start, end = instant(request["from"]), instant(request["to"])
    symbols, cost = sorted(account["symbols"]), cost_model(account["cost"])
    _check_request(portal, symbols, start, end, cost, "point-in-time", None)
    engine = _Replay(portal, symbols, start, end, resolution=request["resolution"],
        cash=Decimal(treasury["investable_cash"]), cost=cost, strategy_id=request["strategy"]["id"],
        params=request["strategy"]["params"], rules_mode="point-in-time", store=store, policy=account["policy"],
        checkpoint=None, universe_selection=None, booked_accounting=True, cash_by_currency=None,
        dynamic_routes=False, funding_legs=None, fx_rebalance=None, margin_plans=None, rank_gate=None,
        valuation_symbol=None, intent_sink=partial(_capture, intents), opening_holdings=account["opening_holdings"])
    scope = account["venue"], account["account_id"], account["quote_asset"]
    engine.shared_execution = {"account_scope": list(scope), "group_request_sha256": registration["request_sha256"],
                               "group_source_sha256": registration["source_sha256"],
                               **request["capacity"]}
    for session in engine.sessions.values():
        session.market_order_executor = partial(capacity.execute, scope)
    return engine


def _stream(database, engines, start, end):
    markets = sorted({(engine.portal.venue, symbol) for engine in engines for symbol in engine.symbols})

    def observations(venue, symbol):
        portal = DataPortal(database, venue=venue)
        for index, top in enumerate(portal.iter_tops(symbol, start, end)):
            yield top.ts_avail, index, venue, symbol, top

    return heapq.merge(*(observations(venue, symbol) for venue, symbol in markets))


def _advance_shared(database, engines, start, end, capacity):
    for at, _, venue, symbol, top in _stream(database, engines, start, end):
        # All decisions at this cutoff close before any account sees the new receipt.
        for engine in engines:
            engine.close_through(at)
        instrument = next(engine.instruments[symbol] for engine in engines
                          if engine.portal.venue == venue and symbol in engine.sessions)
        capacity.observe(instrument, top)
        for engine in engines:
            if engine.portal.venue == venue and symbol in engine.sessions:
                counts = engine.quote_counts[symbol]
                counts[0] += 1
                counts[1] += qualified(top)
                engine._feed(symbol, top)
    for engine in engines:
        engine.close_through(end)
        engine.risk(end)
        for session in engine.sessions.values():
            session.finish(end)


def _no_trade(account, treasury, reason):
    return {"status": "NO_TRADE", "reason": reason, "run_id": None,
            "generated_intents": [], "targets": [], "conservation": _conservation(account, treasury, None)}


def run_shared_autonomous_replay(root, registration, store):
    request, plans = registration["request"], []
    capacity = SharedExecutionCapacity(request["capacity"]["max_participation"])
    with frozen_market(root, registration["source"]) as database, research_decimal_context(160):
        preflight = market_preflight(database, request)
        for account, inputs in zip(request["accounts"], preflight, strict=True):
            treasury = reserve_treasury(request, account, registration["request_sha256"])
            reason = treasury["reason"] or inputs["reason"]
            plan = {"account": account, "treasury": treasury, "source_preflight": inputs, "intents": []}
            plan["engine"] = None if reason else _engine(database, registration, account, treasury, store, capacity, plan["intents"])
            plan["result"] = _no_trade(account, treasury, reason) if reason else None
            plans.append(plan)
        priority = sorted(plans, key=lambda row: (row["account"]["venue"], row["account"]["account_id"], row["account"]["quote_asset"]))
        engines = [row["engine"] for row in priority if row["engine"] is not None]
        _advance_shared(database, engines, instant(request["from"]), instant(request["to"]), capacity)
        results = [_finished(root, row) for row in plans]
    report = report_result(registration, results)
    report.update(cross_account_capacity="SHARED_BEST_LEVEL_RECEIPT_BUDGET_V1",
        shared_capacity={**request["capacity"], "account_priority": [row["treasury"]["scope"] for row in priority],
            "consumption_basis": "GROSS_FILLED_BASE_QUANTITY_BEFORE_RECEIVED_ASSET_FEES",
            "unproven_receipt_model": "NEW_AVAILABILITY_SNAPSHOT_RENEWS_MODELED_CAPACITY",
            "proven_receipt_aliases": "PROVIDER_SEQUENCE_OR_PROVEN_EVENT_IDENTITY_DOES_NOT_REPLENISH",
            "observed_live_replenishment_verified": False, "events": capacity.events},
        opening_inventory_scope="DECLARED_EXISTING_LOTS_MARKED_AT_STRICTLY_PRIOR_RECORDED_BIDS")
    return report


def _finished(root, plan):
    account, treasury, inputs = plan["account"], plan["treasury"], plan["source_preflight"]
    engine, result = plan["engine"], plan["result"]
    if engine is not None:
        if not engine.marks:
            result = _no_trade(account, treasury, "NO_QUALIFIED_MARKET_OBSERVATIONS")
        else:
            result = native_result(root, account, treasury, engine._output(), plan["intents"])
    if (result["reason"] == "STRATEGY_NO_TRADE"
            and not any(row["fresh_prior_quotes_at_bar_close"] for row in inputs["markets"])):
        result["reason"] = "NO_FRESH_PRIOR_QUOTE_AT_BAR_CLOSE"
    return {"scope": treasury["scope"], "treasury": treasury, "source_preflight": inputs, **result}
