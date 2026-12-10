"""Validation, causal rule timelines, cost bands, and market summary helpers for portfolio replay."""
from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from dataclasses import asdict
from datetime import timedelta
from decimal import Decimal, localcontext

from ...domain.bars import qualified
from ...domain.execution_costs import modeled_execution_cost
from ...domain.model import iso, parse_ts
from ...domain.opening_inventory import opening_lot
from ...domain.performance import trade_ledger
from ...domain.portfolio_policy import PortfolioPolicy
from ...domain.sim import CashBook
from ...domain.strategy import digest
from ..rules import RuleService

MAX_OBSERVATIONS = 200_000
MAX_MULTICURRENCY_BOOK_OBSERVATIONS = 12_000_000
MAX_MARKETS = 500


def _checked_observation_limit(limit: int) -> int:
    if type(limit) is not int or limit <= 0:
        raise ValueError("observation limit must be a positive integer")
    return limit


def validate_mixed_exposure_policy(policy):
    """Allow the two controls with a defined meaning within each quote sleeve."""
    if type(policy) is not dict or policy.keys() - {"max_weight", "cash_buffer"}:
        raise ValueError("mixed-currency policy supports max_weight and cash_buffer only")
    PortfolioPolicy(policy, ())

class _ReconcilingCashBook(CashBook):
    """Record arithmetic rounding without changing strategy inventory or sizing."""

    def post(self, t, ccy, amount, kind, ref):
        previous = self.get(ccy)
        super().post(t, ccy, amount, kind, ref)
        with localcontext() as ctx:
            ctx.prec = 400
            adjustment = self.get(ccy) - previous - amount
        if adjustment:
            self.postings.append({**self.postings[-1], "amount": str(adjustment), "kind": "rounding"})


def fx_rebalance_limits(value, *, explicit_pair=False):
    from ...domain.market_models import decimal, fields

    target_key, cap_key = ("target_base_cash_share", "max_order_base") if explicit_pair else (
        "target_usdt_cash_share", "max_order_usdt")
    optional = [key for key in ("otc_quotes", "otc_routes", "mixed_routes", "residual_attempts")
                if not explicit_pair and isinstance(value, dict) and key in value]
    fields(value, " ".join((target_key, "band", cap_key, *optional)))
    if "residual_attempts" in value and ("mixed_routes" not in value or type(value["residual_attempts"]) is not int
                                         or not 1 <= value["residual_attempts"] <= 8):
        raise ValueError("residual_attempts requires mixed_routes and an integer from 1 to 8")
    target = decimal(value[target_key])
    band = decimal(value["band"], positive=True)
    cap = decimal(value[cap_key], positive=True)
    if target > 1 or band > 1:
        raise ValueError("FX target and band must be fractions")
    return target, band, cap


def _check_request(portal, symbols, t0, t1, cost, rules_mode, universe_selection, *, multicurrency=False,
                   observation_limit: int = MAX_OBSERVATIONS):
    """Refuse malformed or over-budget portfolio requests before any replay state exists."""
    observation_limit = _checked_observation_limit(observation_limit)
    db = portal.db
    if not isinstance(symbols, list) or not 2 <= len(set(symbols)) == len(symbols) <= MAX_MARKETS:
        raise ValueError(f"a portfolio needs 2..{MAX_MARKETS} distinct markets")
    cost.assert_causal(t0)
    if rules_mode not in ("point-in-time", "today"):
        raise ValueError("rules_mode must be 'point-in-time' or 'today'")
    if universe_selection is not None:
        from ..historical_universe import (
            select_universe,
            whole_spot_selection,
            whole_window_spot_selection,
        )

        schema = universe_selection.get("schema")
        if schema == "whole-spot-universe/1":
            actual = whole_spot_selection(db, t0, store=universe_selection["store"], venue=portal.venue)
        elif schema in ("whole-spot-universe/2", "watchlist-spot-universe/1"):
            actual = whole_window_spot_selection(db, t0, t1, store=universe_selection["store"],
                                                 watchlist=universe_selection.get("watchlist"), venue=portal.venue)
        elif portal.venue == "wallex":
            actual = select_universe(db, t0, quote_currency=universe_selection["quote_currency"],
                                     top_n=universe_selection["requested_top_n"],
                                     lookback_hours=universe_selection["lookback_hours"])
        else:
            raise ValueError("unsupported historical universe selection for this venue")
        if actual != universe_selection or actual.get("status", "AVAILABLE") != "AVAILABLE" or actual["symbols"] != symbols:
            raise ValueError("historical universe selection evidence changed")
    placeholders = ",".join("?" for _ in symbols)
    tables = [("book_top", "ts_avail")]
    if cost.order_type == "limit":
        tables.append(("trades", "ts_event"))
    for table, clock in tables:
        budget = (MAX_MULTICURRENCY_BOOK_OBSERVATIONS
                  if multicurrency and table == "book_top" and cost.order_type == "market" and not cost.walk_depth
                  else observation_limit)
        count = db.c.execute(f"SELECT count(*) FROM (SELECT 1 FROM {table} WHERE instrument_id IN ({placeholders}) "
                             f"AND {clock}>=? AND {clock}<? LIMIT ?)",
                             (*(portal.instrument_key(s) for s in symbols), iso(t0), iso(t1), budget + 1)).fetchone()[0]
        if count > budget:
            raise ValueError("portfolio observation budget exceeded; narrow the window")


def _rule_timeline(db, rules_mode):
    """Rules known at each historical decision time, plus the evidence of which versions were used."""
    svc = RuleService(db)
    today = svc.load()[1]
    rule_evidence, rule_cache, rule_times = {}, {}, []
    for (stamp,) in db.c.execute("SELECT ts FROM regime_events ORDER BY seq"):
        at = parse_ts(stamp)
        # Match the ledger's prefix fold even if a later event was backdated.
        rule_times.append(max(at, rule_times[-1]) if rule_times else at)

    def rules_for(at):
        """Load the market rules known at the supplied historical decision time."""
        version = "today" if rules_mode == "today" else bisect_right(rule_times, at)
        if version not in rule_cache:
            rules = today if rules_mode == "today" else svc.load(at)[1]
            rule_cache[version] = rules
            rule_evidence[str(version)] = {"known_from": None if version == "today" or not version else iso(rule_times[version - 1]),
                                           "fingerprint": digest([asdict(rule) for rule in rules])}
        return rule_cache[version]

    def next_revision(at):
        version = bisect_right(rule_times, at)
        return rule_times[version] if version < len(rule_times) else None

    return rules_for, rule_evidence, (lambda at: None) if rules_mode == "today" else next_revision


def _fx_tops(portal, t0, t1, label, *, observation_limit: int = MAX_OBSERVATIONS):
    """USDTTMN quotes from a day before the window, within the observation budget."""
    start = t0 - timedelta(days=1)
    _check_fx_budget(portal, "USDTTMN", start, t1, label, observation_limit=observation_limit)
    return portal.tops("USDTTMN", start, t1)


def _check_fx_budget(portal, symbol, start, end, label, *, observation_limit: int = MAX_OBSERVATIONS):
    limit = _checked_observation_limit(observation_limit)
    count = portal.db.c.execute("SELECT count(*) FROM (SELECT 1 FROM book_top WHERE instrument_id=? "
                         "AND ts_avail>=? AND ts_avail<? LIMIT ?)",
                         (portal.instrument_key(symbol), iso(start), iso(end), limit + 1)).fetchone()[0]
    if count > limit:
        raise ValueError(f"{label} observation budget exceeded; narrow the window")


def _cost_band(controller, cost, symbol, latest, delta, equity_now, band, policy_events):
    """Widen the rebalance band to the modeled round-trip cost; None when no fresh quote can price it."""
    if (latest is None or not qualified(latest)
            or latest.ts_avail > controller.previous_at
            or controller.previous_at - latest.ts_avail > timedelta(seconds=120)):
        policy_events.append({"at": iso(controller.previous_at), "kind": "REBALANCE_BAND",
                              "symbol": symbol, "status": "COST_UNAVAILABLE",
                              "requested": False})
        return None
    maker = cost.order_type == "limit"
    size = abs(delta) / (latest.bid if delta < 0 else latest.ask)
    measured = modeled_execution_cost(cost, symbol, controller.previous_at, size,
                                      latest.bid, latest.ask, maker=maker)
    fee_rate = Decimal(0) if cost.zero_fee else measured["fee_rate"] if measured is not None else (
        cost.maker_fee if maker else cost.fee_rate)
    uplift = measured["uplift_bps"] / 10000 if measured is not None else Decimal(0)
    modeled = 2 * fee_rate + (latest.ask - latest.bid) / latest.bid + uplift
    band = max(band, modeled)
    drift = abs(delta) / equity_now
    policy_events.append({
        "at": iso(controller.previous_at), "kind": "REBALANCE_BAND", "symbol": symbol,
        "status": "READY", "source_quote_time": iso(latest.ts_avail),
        "tracking_error_fraction": str(drift),
        "modeled_cost_fraction": str(modeled), "band_fraction": str(band),
        "estimated_turnover_quote": str(abs(delta)),
        "estimated_roundtrip_cost_quote": str(abs(delta) * modeled),
        "requested": drift > band, "cost_basis": "two fees, observed spread, optional dated uplift",
        "model": "causal-cost-aware-band/1"})
    return band


def _portfolio_version(controller, cost, policy, universe_selection):
    """Identity version: the newest input that changes how a portfolio replays (later versions win)."""
    version = 5
    if universe_selection is not None:
        version = 6
    if policy is not None and "portfolio_volatility_target" in controller.description:
        # New explicit portfolio risk input changes how targets are scaled.
        version = 7
    if controller.usdt_fx_risk:
        version = 9 if controller.portfolio_volatility_target is not None else 8
    if controller.expected_shortfall_limit is not None:
        version = 10
    if controller.cost_aware_rebalance:
        version = 11
    if cost.calibration is not None and "fractional_sizing_report_id" in cost.calibration:
        version = 12
    if controller.description["method"] == "hierarchical-risk-parity":
        version = 13
    return version


def _market_summaries(sessions, instruments, tops, book, marks, mark_times, t1, *, booked_accounting, quote_counts=None,
                      trade_routes=None, opening_inventory=None):
    """Per-market fills, trades, holdings and mark freshness at the end of the window."""
    markets = {}
    postings = defaultdict(list)
    if booked_accounting:
        for posting in book.postings:
            postings[posting["ref"].partition("#")[0]].append(posting)
    for s, session in sessions.items():
        orders = session.orders
        ledger = trade_ledger(orders, instruments[s].base, quote=instruments[s].quote,
                              postings=postings[s] if booked_accounting else None,
                              opening_lot=opening_lot((opening_inventory or {}).get(instruments[s].base)),
                              exact=bool(opening_inventory))
        quantity = book.get(instruments[s].base)
        if trade_routes is not None and trade_routes.get(instruments[s].base) != s:
            quantity = Decimal(0)
        age = t1 - mark_times[s] if s in mark_times else None
        freshness = "UNAVAILABLE" if age is None else "STALE" if age > timedelta(seconds=120) else "CURRENT"
        count, usable = quote_counts[s] if quote_counts is not None else (len(tops[s]), sum(map(qualified, tops[s])))
        markets[s] = {"fills": sum(o["status"] == "FILLED" for o in orders), "orders": orders,
                      "observations": count, "qualified": usable,
                      "running_at": iso(session.running_at), "session_state": session.state,
                      "closed_trades": len(ledger["trades"]), "realized_pnl": str(sum((Decimal(t["pnl"]) for t in ledger["trades"]), Decimal(0))),
                      "holding": str(quantity), "last_bid": str(marks.get(s)) if s in marks else None,
                      "mark_time": iso(mark_times.get(s)), "mark_age_seconds": age.total_seconds() if age is not None else None,
                      "mark_status": freshness, **session.inventory_at(quantity, session.last_quote if freshness == "CURRENT" else None, t1)}
    return markets
