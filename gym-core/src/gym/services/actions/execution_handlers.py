"""Execution, pricing, market calibration, and walk-forward action handlers."""
from __future__ import annotations

import re
from datetime import timedelta

from ...adapters.store import MarketDB
from ...domain.market_models import decimal, fields
from ...domain.model import iso, now_utc, parse_ts
from ..data_portal import DataPortal
from ..experiment_registry import ExperimentRegistry
from ..operator_actions import operator_action
from ..research_protocol import ResearchProtocol


def _market_db(root):
    """Open the existing research market store read-only without creating a new root."""
    path = root / "market.db"
    if not path.is_file():
        raise ValueError("research requires an existing market store")
    return MarketDB(path, readonly=True)


def _research_action_premium_research(root, action, value, store, at):
    from ..premium_lead_lag import analyze_lead_lag, analyze_quotes
    from ..research_market import _read_quotes, _symbol, _window
    if action == "premium-research":
        fields(value, "base from to resolution max_age_seconds max_skew_seconds fee_rate")
        base = value["base"]
        if type(base) is not str or not re.fullmatch(r"[A-Z0-9]{2,16}", base) or base == "USDT":
            raise ValueError("invalid premium base")
        symbols = (base + "TMN", base + "USDT", "USDTTMN")
    else:
        if type(value) is not dict:
            raise ValueError("lead-lag requires a request object")
        fields({key: item for key, item in value.items() if key != "max_delay_bars"},
               "primary leader from to resolution max_age_seconds max_skew_seconds min_overlap")
        symbols = (_symbol(value["primary"]), _symbol(value["leader"]))
        quote_assets = [next((q for q in ("USDT", "TMN") if len(symbol) > len(q) and symbol.endswith(q)), None)
                        for symbol in symbols]
        if symbols[0] == symbols[1] or quote_assets[0] is None or quote_assets[0] != quote_assets[1]:
            raise ValueError("lead-lag needs distinct same-quote markets")
    start, end, _ = _window(value)
    db = _market_db(root)
    try:
        with _read_quotes(db, symbols, start, end) as books:
            if action == "premium-research":
                return analyze_quotes(base, books, start, end, resolution=value["resolution"],
                                      max_age_seconds=value["max_age_seconds"],
                                      max_skew_seconds=value["max_skew_seconds"],
                                      fee_rate=value["fee_rate"], store=store)
            return analyze_lead_lag(books[symbols[0]], books[symbols[1]], start, end,
                                    resolution=value["resolution"], max_age_seconds=value["max_age_seconds"],
                                    max_skew_seconds=value["max_skew_seconds"],
                                    min_overlap=value["min_overlap"], store=store,
                                    max_delay_bars=value.get("max_delay_bars", 1))
    finally:
        db.c.close()


def _research_action_twap_preview(root, action, value, store, at):
    from ...domain.market_models import instant
    from ..paper_twap import simulate_twap
    if type(value) is not dict:
        raise ValueError("TWAP preview requires an object")
    adaptive = action == "adaptive-twap-preview"
    extra = " volume_lookback_seconds max_spread_bps urgency" if adaptive else ""
    fields({k: v for k, v in value.items() if k != "cost_models"},
           "symbol from to side quantity slices participation fee_rate available_quote available_base max_delay_seconds" + extra)
    if action == "execution-choice-preview" and (
        type(value["slices"]) is not int or not 2 <= value["slices"] <= 100
    ):
        raise ValueError("execution-choice requires 2..100 TWAP slices")
    cost_model = None
    if "cost_models" in value:
        from ...domain.sim import CostModel

        definitions = value["cost_models"]
        if type(definitions) is not dict or definitions.keys() - {"impact_models", "hourly_costs", "postfill_costs"}:
            raise ValueError("invalid TWAP cost-model profiles")
        cost_model = CostModel(fee_rate=decimal(value["fee_rate"], "fee rate"),
                               **definitions)
    symbol = value["symbol"]
    if type(symbol) is not str or not re.fullmatch(r"[A-Z0-9]{2,24}", symbol):
        raise ValueError("invalid TWAP market")
    start, end = instant(value["from"]), instant(value["to"])
    if not start < end <= now_utc():
        raise ValueError("TWAP requires an observed past window")
    db = _market_db(root)
    try:
        db.c.execute("BEGIN")
        portal = DataPortal(db)
        count = db.c.execute("SELECT count(*) FROM book_top WHERE instrument_id=? AND ts_avail>=? AND ts_avail<?",
                             ("wallex:" + symbol, iso(start), iso(end))).fetchone()[0]
        if count > 100000:
            raise ValueError("too many TWAP observations")
        instrument = portal.instrument(symbol)
        spec = portal.spec_at(symbol, start)
        quotes = portal.tops(symbol, start, end)
        if adaptive:
            from ..adaptive_twap import adaptive_twap

            lookback = value["volume_lookback_seconds"]
            if type(lookback) is not int or not 60 <= lookback <= 3600:
                raise ValueError("invalid volume observation lookback")
            earliest = start - timedelta(seconds=lookback)
            count = db.c.execute(
                "SELECT count(*) FROM (SELECT 1 FROM book_top WHERE instrument_id=? "
                "AND ts_avail>=? AND ts_avail<? LIMIT 100001)",
                ("wallex:" + symbol, iso(earliest), iso(end))).fetchone()[0]
            if count > 100000:
                raise ValueError("too many adaptive TWAP quotes")
            trade_count = db.c.execute(
                "SELECT count(*) FROM (SELECT 1 FROM trades WHERE instrument_id=? "
                "AND ts_event>=? AND ts_event<? LIMIT 100001)",
                ("wallex:" + symbol, iso(earliest), iso(end))).fetchone()[0]
            if trade_count > 100000:
                raise ValueError("too many adaptive TWAP prints")
            prior_quotes = portal.tops(symbol, earliest, end)
            trades = sorted((t for t in portal.trades_by_event(symbol, earliest, end)
                             if earliest <= t.ts_avail < end), key=lambda t: t.ts_avail)
            return adaptive_twap(instrument, prior_quotes, trades, spec, start, end,
                side=value["side"], quantity=decimal(value["quantity"], "quantity", positive=True),
                slices=value["slices"], participation=decimal(value["participation"], "participation", positive=True),
                fee_rate=value["fee_rate"],
                available_quote=decimal(value["available_quote"], "available_quote"),
                available_base=decimal(value["available_base"], "available_base"),
                max_delay_seconds=value["max_delay_seconds"], store=store, cost=cost_model,
                volume_lookback_seconds=lookback,
                max_spread_bps=decimal(value["max_spread_bps"], "max_spread_bps"),
                urgency=value["urgency"])
        # Both candidates use one read snapshot and the same explicit budget,
        # spread/fee model, participation and post-slot observed top quotes.
        shared = {"side": value["side"],
                  "quantity": decimal(value["quantity"], "quantity", positive=True),
                  "participation": decimal(value["participation"], "participation", positive=True),
                  "fee_rate": value["fee_rate"],
                  "available_quote": decimal(value["available_quote"], "available_quote"),
                  "available_base": decimal(value["available_base"], "available_base"),
                  "max_delay_seconds": value["max_delay_seconds"],
                  "store": store, "cost": cost_model}
        sliced = simulate_twap(instrument, quotes, spec, start, end,
                               slices=value["slices"], **shared)
        if action == "twap-preview":
            return sliced
        from ..execution_choice import compare_execution_previews

        immediate = simulate_twap(instrument, quotes, spec, start, end,
                                  slices=1, **shared)
        return compare_execution_previews(immediate, sliced)
    finally:
        db.c.rollback()
        db.c.close()


def _research_action_fairprice_observe(root, action, value, store, at):
    from ..fair_price import fairprice_action

    return fairprice_action(root, action, value, received_at=now_utc())


def _research_action_feed_divergence_screen(root, action, value, store, at):
    from ..feed_divergence import evaluate_divergence, persist_paper_feed_lock

    lock = action == "feed-divergence-lock"
    fields(value, "symbol wallex reference as_of training_samples alert_sigma"
           + (" duration_seconds" if lock else ""))
    from .. import research_actions as _ra
    when, now = parse_ts(value["as_of"]), _ra.now_utc()
    if when > now or (lock and now - when > timedelta(minutes=5)):
        raise ValueError("feed reference check requires a recent past observation")
    result = evaluate_divergence(
        value["wallex"], value["reference"], symbol=value["symbol"],
        as_of=when, training_samples=value["training_samples"],
        alert_sigma=value["alert_sigma"])
    if not lock:
        return result
    if not result["block_entry"]:
        return {**result, "status": "PAPER_LOCK_NOT_TRIGGERED"}
    if not (root / "market.db").is_file():
        raise ValueError("paper feed lock requires existing market rules")
    db = MarketDB(root / "market.db")
    try:
        receipt = persist_paper_feed_lock(
            db, result, now=now, duration_seconds=value["duration_seconds"])
        return {**result, **receipt}
    finally:
        db.c.close()


def _research_action_shadow_drift_screen(root, action, value, store, at):
    from ...adapters.run_store import load_verified_run
    from ..shadow_drift import shadow_drift

    fields(value, "historical_run_id shadow_run_id")
    historical = load_verified_run(root / "runs", value["historical_run_id"], store=store)
    shadow = load_verified_run(root / "runs", value["shadow_run_id"], store=store)
    return shadow_drift(historical, shadow, observed_at=now_utc())


def _research_action_postfill_check(root, action, value, store, at):
    from ...adapters.run_store import load_verified_run
    from ..postfill import post_fill_checks

    fields(value, "run_id")
    native = load_verified_run(root / "runs", value["run_id"], store=store)
    if native["inputs"].get("kind") in ("portfolio", "live-session"):
        raise ValueError("postfill-check requires one immutable historical paper market")
    end = parse_ts(native["inputs"]["to"])
    cutoff = min(now_utc(), end + timedelta(minutes=32))
    start = parse_ts(native["inputs"]["from"])
    symbol = native["inputs"]["symbol"]
    if not start < cutoff:
        raise ValueError("postfill-check requires an elapsed historical evaluation")
    db = _market_db(root)
    try:
        db.c.execute("BEGIN")
        count = db.c.execute(
            "SELECT count(*) FROM (SELECT 1 FROM book_top WHERE instrument_id=? "
            "AND ts_avail>=? AND ts_avail<? LIMIT 100001)",
            ("wallex:" + symbol, iso(start), iso(cutoff))).fetchone()[0]
        if count > 100000:
            raise ValueError("postfill-check quote budget exceeded")
        portal = DataPortal(db)
        tops = portal.tops(symbol, start, cutoff)
        result = post_fill_checks(native["result"]["orders"], tops, symbol=symbol,
                                  strategy=native["inputs"]["strategy"],
                                  order_type=native["inputs"]["cost"].get("order_type", "market"),
                                  cutoff=cutoff)
        result["source_run_id"] = native["run_id"]
        result["source_outputs_digest"] = native["outputs_digest"]
        return result
    finally:
        db.c.rollback()
        db.c.close()


def _research_action_prospective_register(root, action, value, store, at):
    from ..prospective_comparisons import (
        assess_comparison_multiplicity,
        evaluate_comparison,
        register_comparison,
    )
    with ExperimentRegistry(root, store=store) as registry:
        if action == "prospective-register":
            return register_comparison(registry, value, now=now_utc())
        if action == "prospective-status":
            return registry.read(value)
        if action == "prospective-assess-multiplicity":
            return assess_comparison_multiplicity(registry, value)
        db = _market_db(root)
        try:
            return evaluate_comparison(registry, value, db, now=now_utc())
        finally:
            db.c.close()


def _research_action_operator_actions(root, action, value, store, at):
    return operator_action(root, action, value, store=store)


def _research_action_fractional_sizing(root, action, value, store, at):
    from ...adapters.run_store import save_run
    from ..fractional_sizing import fractional_sizing
    with ResearchProtocol(root, store=store) as protocol:
        report = fractional_sizing(protocol, value)
    # Research receipts are immutable. A later portfolio can only
    # reference the same verified prior evaluation, not pasted numbers.
    save_run({"run_id": report["report_id"], "report": report},
             root / "runs" / "fractional_sizing")
    return report


def _research_action_experiment_scorecard(root, action, value, store, at):
    from ..experiment_scorecard import experiment_scorecard
    with ExperimentRegistry(root, store=store) as registry:
        return experiment_scorecard(registry, value)


def _research_action_market_products(root, action, value, store, at):
    from ..capabilities import market_products
    db = _market_db(root)
    try:
        return market_products(root, db, value, store=store)
    finally:
        db.c.close()


def _research_action_universe_manifest(root, action, value, store, at):
    from ..historical_universe import universe_manifest
    from ..market_watchlists import load_watchlist

    venue = "wallex"
    if isinstance(value, dict) and "venue" in value:
        value = dict(value)
        venue = value.pop("venue")
    watchlist = None
    if isinstance(value, dict) and "watchlist_id" in value:
        fields(value, "as_of lookback_seconds watchlist_id")
        watchlist = load_watchlist(root, value["watchlist_id"])
        value = {"as_of": value["as_of"], "lookback_seconds": value["lookback_seconds"]}
    db = _market_db(root)
    try:
        db.c.execute("BEGIN")
        return universe_manifest(db, value, store=store, watchlist=watchlist, venue=venue)
    finally:
        db.c.close()


def _research_action_watchlists(root, action, value, store, at):
    from ..market_watchlists import load_watchlist, save_watchlist

    if action == "watchlist-save":
        record = save_watchlist(root, value)
    else:
        fields(value, "watchlist_id")
        record = load_watchlist(root, value["watchlist_id"])
    return {"watchlist": record, "funded_authority": False}


def _research_action_execution_model_calibrate(root, action, value, store, at):
    from ..execution_market_models import market_execution_model_report

    db = _market_db(root)
    try:
        return market_execution_model_report(root, db, value, store=store)
    finally:
        db.c.close()


def _research_action_execution_calibration(root, action, value, store, at):
    from ..execution_calibration import calibration_report
    db = _market_db(root)
    try:
        return calibration_report(db, value, store=store)
    finally:
        db.c.close()


def _research_action_walk_forward(root, action, value, store, at):
    from ..walk_forward import walk_forward
    db = _market_db(root)
    try:
        with ExperimentRegistry(root, store=store) as registry:
            return walk_forward(registry, db, value)
    finally:
        db.c.close()
