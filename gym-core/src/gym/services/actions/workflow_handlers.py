"""Replay, governance, L2-depth, stop-preview, and release-verification action handlers."""
from __future__ import annotations

import re
from datetime import timedelta
from pathlib import Path

from ...adapters.store import MarketDB
from ...domain.artifact_evaluation import evaluate_artifact
from ...domain.market_models import decimal, fields
from ...domain.model import iso, now_utc, parse_ts
from ...domain.periods import instant
from ...domain.portfolio import rebalance_preview
from ...domain.strategy import digest
from ..data_portal import DataPortal
from ..entry_locks import add_entry_lock
from ..experiment_registry import ExperimentRegistry
from ..liquidity import audit_depth
from ..replay_annotations import annotations
from ..replay_checkpoint import checkpoint_replay
from ..replay_debugger import execution_quality, replay_decisions
from ..research_grounding import (
    check_claims,
)
from ..research_ledger import ResearchLedger
from ..research_market import (
    coverage_timeline,
    market_breadth,
    return_correlations,
    screen_markets,
)
from ..return_bootstrap import return_bootstrap
from ..strategy_audit import audit_strategy
from .execution_handlers import _market_db


def _research_action_depth_audit(root, action, value, store, at):
    return audit_depth(value)


def _research_action_diagnostic(root, action, value, store, at):
    return evaluate_artifact(value)


def _research_action_robustness(root, action, value, store, at):
    from ..robustness import robustness
    return robustness(root / "runs", value, store=store)


def _research_action_return_bootstrap(root, action, value, store, at):
    return return_bootstrap(root / "runs", value, store=store)


def _research_action_replay(root, action, value, store, at):
    return (replay_decisions if action == "replay" else execution_quality)(root / "runs", value, store=store)


def _research_action_rebalance(root, action, value, store, at):
    return rebalance_preview(value)


def _research_action_entry_lock_add(root, action, value, store, at):
    from ..rules import RuleService
    if not (root / "market.db").is_file():
        raise ValueError("entry locks require an existing market store")
    db = MarketDB(root / "market.db", readonly=action == "entry-locks")
    try:
        if action == "entry-lock-add":
            return add_entry_lock(root, db, value, store=store)
        return {"rules": [r for r in RuleService(db).listing(now_utc(), [])["rules"] if r["body"]["params"].get("entry_lock")],
                "funded_authority": False}
    finally:
        db.c.close()


def _research_action_replay_checkpoint(root, action, value, store, at):
    db = _market_db(root)
    try:
        with ExperimentRegistry(root, store=store) as registry:
            return checkpoint_replay(registry, db, value, resume=action == "replay-resume")
    finally:
        db.c.close()


def _research_action_coverage(root, action, value, store, at):
    db = _market_db(root)
    try:
        if action == "strategy-audit":
            return audit_strategy(db, value, store=store)
        if action == "return-correlations":
            return return_correlations(db, value, store=store)
        if action == "market-breadth":
            return market_breadth(db, value, store=store)
        if action != "experiment-run":
            return (coverage_timeline if action == "coverage" else screen_markets)(db, value, store=store)
        with ExperimentRegistry(root, store=store) as registry:
            return registry.run(db, value)
    finally:
        db.c.close()


def _research_action_campaign_status(root, action, value, store, at):
    with ExperimentRegistry(root, store=store) as registry:
        if action == "campaign-status":
            return registry.progress(value)
        if action == "registry-page":
            return registry.page(value)
        if action in ("annotation-add", "annotation-list"):
            return annotations(registry, value, save=action == "annotation-add")
        if action == "experiment-list":
            return registry.listing()
        return registry.read(value)


def _research_action_job_recover(root, action, value, store, at):
    with ResearchLedger(root / "research.sqlite3") as ledger:
        if action == "job-interrupt":
            return ledger.interrupt(value, at=now_utc())
        if action == "job-recover":
            return ledger.recover(value, at=now_utc())
        fields(value, "job_id limit")
        if type(value["limit"]) is not int or not 1 <= value["limit"] <= 10:
            raise ValueError("catch-up limit must be 1..10")
        db = _market_db(root)
        try:
            return ledger.run_due(db, iso(now_utc()), store=store, limit=value["limit"], job_id=value["job_id"])
        finally:
            db.c.close()


def _research_action_claim_check(root, action, value, store, at):
    return check_claims(root / "runs", value, store=store)


def _research_action_review(root, action, value, store, at):
    from ..research_diagnostics import review_runs

    fields(value, "run_ids")
    return review_runs(root / "runs", value["run_ids"], as_of=parse_ts(at) if at else now_utc(), store=store)


def _research_action_protocol_actions(root, action, value, store, at):
    from ..actions.protocol_handlers import handle_protocol_action
    from ..research_diagnostics import convert_series, derived_series

    return handle_protocol_action(
        root,
        action,
        value,
        store,
        at,
        market_db_fn=_market_db,
        derived_fn=derived_series,
        convert_fn=convert_series,
    )


def _research_action_arm_policy(root, action, value, store, at):
    """Owner arm-policy configuration (ADR 0007). Writes a file the privileged arm path would bind by hash;
    it grants no authority: the executor stays disarmed and no arm request exists."""
    from ..arm_preflight import DEFAULT_POLICY, preflight, read_policy, save_policy
    if store != "live":
        raise ValueError("the arm policy belongs to the live workspace only")
    if action == "arm-policy-read":
        if value is not None:
            raise ValueError("arm-policy-read takes no value")
        return {"policy": read_policy(root), "default": DEFAULT_POLICY, "preflight": preflight(root, now_utc())}
    digest = save_policy(root, value)
    return {"saved": True, "policy_sha256": digest, "preflight": preflight(root, now_utc())}


def _research_action_credit(root, action, value, store, at):
    from ..credit import credit_action
    return credit_action(root, action, value, store=store)


def _research_action_stop_preview(root, action, value, store, at):
    from ...domain.execution_qualification import simulate_trailing_stop
    from ...domain.market_models import instant
    from ..paper_stop import MAX_ROWS, simulate_stop

    trailing = isinstance(value, dict) and value.get("type") == "TRAILING_STOP"
    terms = "trail_fraction activation_delay_ms" if trailing else "stop_price limit_price"
    fields(value, f"symbol from to side quantity type fee_rate {terms}")
    symbol = value["symbol"]
    if type(symbol) is not str or not re.fullmatch(r"[A-Z0-9]{2,24}", symbol):
        raise ValueError("invalid stop market")
    start, end = instant(value["from"]), instant(value["to"])
    if not start < end <= now_utc() or end - start > timedelta(days=1):
        raise ValueError("a stop replay requires an observed past window of at most one day")
    if trailing:
        delay_ms = value["activation_delay_ms"]
        if type(delay_ms) is not int or not 1 <= delay_ms <= 60000:
            raise ValueError("activation_delay_ms must be an integer in 1..60000")
    db = _market_db(root)
    try:
        db.c.execute("BEGIN")
        portal, window = DataPortal(db), ("wallex:" + symbol, iso(start), iso(end))
        if db.c.execute("SELECT count(*) FROM (SELECT 1 FROM book_top WHERE instrument_id=? "
                        "AND ts_avail>=? AND ts_avail<? LIMIT ?)", (*window, MAX_ROWS + 1)).fetchone()[0] > MAX_ROWS:
            raise ValueError("too many stop replay observations")
        last = portal.last_trade_before(symbol, start)
        if last is None:
            raise ValueError("no trade was recorded before the order time")
        reference = decimal(last.price, "last trade", positive=True)
        quantity = decimal(value["quantity"], "quantity", positive=True)
        fee = decimal(value["fee_rate"], "fee rate")
        tick = timedelta(microseconds=1)
        trades = portal.trades_by_availability(symbol, start - tick, end - tick)
        quotes = portal.tops(symbol, start, end)
        if trailing:
            if not 0 <= fee < 1:
                raise ValueError("fee rate must be in [0, 1)")
            result = simulate_trailing_stop(side=value["side"], quantity=quantity,
                                            trail_fraction=decimal(value["trail_fraction"], "trail fraction", positive=True),
                                            trades=trades, quotes=quotes, fee_rate=fee, reference_price=reference,
                                            activation_delay=timedelta(milliseconds=delay_ms))
            return {**result, "symbol": symbol, "store": store, "type": value["type"],
                    "reference_trade_price": str(reference), "evidence_tier": "MODELED_PAPER_REFERENCE",
                    "authenticated_settlement": False, "order_submitted": False, "funded_authority": False,
                    "scope": "Receipt-ordered trades and displayed bids. Venue status, rules and settlement are unverified."}
        limit = value["limit_price"]
        return simulate_stop(portal.instrument(symbol), reference, trades, quotes,
                             portal.spec_at(symbol, start), start, end, side=value["side"],
                             quantity=quantity,
                             stop_price=decimal(value["stop_price"], "stop price", positive=True), order_type=value["type"],
                             limit_price=None if limit is None else decimal(limit, "limit price", positive=True),
                             fee_rate=fee, store=store)
    finally:
        db.c.rollback()
        db.c.close()


def _research_action_raw_audit(root, action, value, store, at):
    from ...domain.market_models import instant
    from ..replay_input_audit import audit_replay_inputs

    fields(value, "symbol from to archives" if isinstance(value, dict) and "archives" in value else "symbol from to")
    if not isinstance(value["symbol"], str):
        raise ValueError("expected a market symbol")
    archives = value.get("archives", [])
    if not isinstance(archives, list) or any(not isinstance(path, str) or not path.strip() for path in archives):
        raise ValueError("archives must be a list of archive directory paths")
    db = _market_db(root)
    try:
        db.c.execute("BEGIN")
        roots = [root / "raw", *(Path(path) for path in archives)]
        return audit_replay_inputs(db, roots, value["symbol"], instant(value["from"]), instant(value["to"]))
    finally:
        db.c.close()


def _research_action_l2_inputs(root, action, value, store, at):
    from ...domain.market_models import instant
    from ..l2_replay_inputs import (
        audit_l2_inputs,
        check_registered_manifest,
        registered_archive_roots,
    )

    has_dataset = isinstance(value, dict) and "dataset_id" in value
    optional = tuple(key for key in ("dataset_id", "venue") if isinstance(value, dict) and key in value)
    fields(value, " ".join(("symbol from to fidelity", *optional)))
    db = _market_db(root)
    try:
        db.c.execute("BEGIN")
        roots = tuple(registered_archive_roots(db, root))
        report = audit_l2_inputs(db, roots, value["symbol"], instant(value["from"]), instant(value["to"]),
                                 value["fidelity"], venue=value.get("venue", "wallex"))
        return check_registered_manifest(db, value["dataset_id"], report) if has_dataset else report
    finally:
        db.c.close()


def _research_action_l2_depth(root, action, value, store, at):
    from ..l2_depth_replay import replay_l2_depth

    db = _market_db(root)
    try:
        db.c.execute("BEGIN")
        return replay_l2_depth(db, root, value, queue=action == "l2-queue-replay")
    finally:
        db.c.close()


def _research_action_safe_model(root, action, value, store, at):
    from ...domain.forecasts.safe_model_weights import SafeModel

    fields(value, "manifest_json as_of observations")
    return SafeModel.load(value["manifest_json"]).evaluate(value["as_of"], value["observations"])


def _research_action_spot_receipt(root, action, value, store, at):
    from itertools import islice

    from ...domain.market_models import instant, rate
    from ...domain.sim import CashBook, CostModel, SharedMarketReceipt
    from ..research_market import _symbol
    from ..rules import RuleService

    fields(value, "symbol decision_at receipt_at cash_quote inventory_base fee_rate max_participation orders")
    symbol, decision, receipt = _symbol(value["symbol"]), instant(value["decision_at"]), instant(value["receipt_at"])
    cost = CostModel(fee_rate=rate(value["fee_rate"]), max_participation=decimal(value["max_participation"], positive=True))
    if not decision + cost.latency <= receipt <= decision + cost.max_wait:
        raise ValueError("receipt must be in the modeled execution window")
    orders = value["orders"]
    if type(orders) is not list or not 1 <= len(orders) <= 64:
        raise ValueError("spot receipt replay requires 1..64 immediate orders in priority order")
    db = _market_db(root)
    try:
        db.c.execute("BEGIN")
        portal = DataPortal(db)
        inst = portal.instrument(symbol)
        if inst.kind != "SPOT":
            raise ValueError("spot receipt replay requires a spot market")
        tops = list(islice(portal.iter_tops(symbol, receipt, receipt + timedelta(microseconds=1)), 2))
        if len(tops) != 1:
            raise ValueError("expected one unambiguous stored book receipt at receipt_at")
        top, = tops
        balances = {inst.quote: decimal(value["cash_quote"]), inst.base: decimal(value["inventory_base"])}
        book = CashBook(dict(balances))
        batch = SharedMarketReceipt(book, inst, top, cost, portal.spec_at(symbol, receipt), RuleService(db).load(receipt)[1], {})
        fills = []
        for order in orders:
            fields(order, "ref side quantity decision_price")
            if not isinstance(order["ref"], str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", order["ref"]):
                raise ValueError("invalid spot receipt replay order reference")
            fill = batch.execute(order["side"], order["quantity"], decision,
                                 decimal(order["decision_price"], positive=True), order["ref"])
            if "costs" in fill:
                fill["costs"] = {name: str(amount) for name, amount in fill["costs"].items()}
            fills.append(fill)
        return {"schema": "spot-receipt-replay/1", "symbol": symbol, "receipt_at": iso(receipt),
                "receipt_digest": digest([symbol, iso(receipt), top.bid, top.ask, top.bid_qty, top.ask_qty, sorted(top.flags)]),
                "opening_balances": {asset: str(amount) for asset, amount in balances.items()},
                "closing_balances": {asset: str(amount) for asset, amount in book.balances.items()},
                "orders": fills, "postings": book.postings, "funded_authority": False}
    finally:
        db.c.close()


def _research_action_trend_replay(root, action, value, store, at):
    from ...domain.trend_replay import trend_replay

    return trend_replay(value, now_utc())


def _research_action_factor_ic(root, action, value, store, at):
    from ...domain.research_prototypes import factor_ic_lab

    fields(value, "observations seed")
    return factor_ic_lab(value["observations"], now_utc(), seed=value["seed"])


def _research_action_verify_release(root, action, value, store, at):
    from ..trial_governance import verify_release_attestation

    fields(value, "bundle signature_hex trusted_public_key_hex expected_digest")
    if not isinstance(value["bundle"], dict):
        raise ValueError("release bundle must be an object")
    for name, length in (("signature_hex", 128), ("trusted_public_key_hex", 64), ("expected_digest", 64)):
        if not isinstance(value[name], str) or len(value[name]) != length or not re.fullmatch("[0-9a-f]+", value[name]):
            raise ValueError(f"{name} must contain {length} lowercase hex digits")
    bundle, signature, key = value["bundle"], bytes.fromhex(value["signature_hex"]), bytes.fromhex(value["trusted_public_key_hex"])
    if action == "verify-prospective-release":
        from ..prospective_release import verify_prospective_release

        with ExperimentRegistry(root, store=store) as registry:
            return verify_prospective_release(registry, bundle, signature, key, expected_digest=value["expected_digest"])
    return verify_release_attestation(bundle, signature, key, expected_digest=value["expected_digest"])


def _research_action_prospective_release_draft(root, action, value, store, at):
    from ..prospective_release import draft_prospective_release

    with ExperimentRegistry(root, store=store) as registry:
        return draft_prospective_release(registry, value)


def _reference_decision_audit(root, action, value, store, at):
    from ..trading.promoted_portfolio import run_promoted_reference_portfolio

    optional = [name for name in ("opening_liquidity_bps", "opening_price_gap") if type(value) is dict and name in value]
    fields(value, " ".join(["as_of", "lookback_days", *optional]))
    opening_liquidity_bps = None
    if "opening_liquidity_bps" in optional:
        from ..trading.reference_scenarios import validate_opening_liquidity_bps

        opening_liquidity_bps = validate_opening_liquidity_bps(value["opening_liquidity_bps"])
    price_gap = None
    if "opening_price_gap" in optional:
        from ...domain.opening_price_gap import OpeningPriceGap

        gap = value["opening_price_gap"]
        fields(gap, "at drop_bps")
        if not isinstance(gap["at"], str):
            raise ValueError("opening price gap needs an ISO timestamp")
        price_gap = OpeningPriceGap(parse_ts(gap["at"]), gap["drop_bps"])
    if not isinstance(value["as_of"], str):
        raise ValueError("reference decision audit needs an ISO timestamp")
    cutoff = instant(parse_ts(value["as_of"]))
    days = value["lookback_days"]
    if cutoff > now_utc() or type(days) is not int or not 1 <= days <= 31:
        raise ValueError("reference decision audit needs a past cutoff and a 1..31 day window")
    report = run_promoted_reference_portfolio(
        root / "market.db", as_of=cutoff, lookback_days=days, venue_quanta_audit=True,
        opening_liquidity_bps=opening_liquidity_bps, opening_price_gap=price_gap,
    )
    return {"schema": "reference-decision-audit/1", "status": report["status"], "store": store,
            "as_of": iso(cutoff), "audit": report.get("venue_quanta_audit"),
            "scenario": report.get("liquidity_scenario"), "funded_authority": False}


def _portfolio_journal_action(root, action, value, store, at):
    from ..trading.shadow_portfolio_journal import record, score

    if value:
        raise ValueError("portfolio journal uses the actual clock and frozen local inputs")
    return (score if action.endswith("-score") else record)(root)
