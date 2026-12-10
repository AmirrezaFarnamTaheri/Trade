"""Seed existing spot inventory without inventing fills or spendable cash."""

from datetime import timedelta
from decimal import Decimal
from fractions import Fraction

from ...domain.bars import qualified
from ...domain.decision_workflow import amount, integer
from ...domain.market_models import instant
from ...domain.model import QualityLimits, iso
from ...domain.opening_inventory import validate_opening_inventory
from ...domain.rules import is_closed


def opening_marks(portal, instruments, holdings, start, rules):
    """Use the latest fresh strictly prior receipt; never skip a bad latest quote."""
    validate_opening_inventory(holdings, start)
    by_base = {instrument.base: symbol for symbol, instrument in instruments.items()}
    if len(by_base) != len(instruments) or holdings.keys() - by_base.keys():
        raise ValueError("opening inventory must map uniquely to selected spot base assets")
    marked = {}
    for asset, row in sorted(holdings.items()):
        symbol = by_base[asset]
        top = portal.latest_published_top(symbol, through=start - timedelta(microseconds=1),
            not_before=start - timedelta(seconds=QualityLimits().stale_s))
        if (top is None or not qualified(top) or "CLOSED" in top.flags
                or is_closed(rules, instruments[symbol], start)):
            raise ValueError("opening inventory requires a fresh strictly prior qualified mark")
        marked[asset] = {**row, "symbol": symbol, "bid": str(top.bid), "ask": str(top.ask),
                         "mark_at": iso(top.ts_avail), "valuation_basis": "STRICTLY_PRIOR_RECORDED_BID"}
    return marked


def seed_opening_inventory(replay, holdings):
    validate_opening_inventory(holdings, replay.t0)
    if not holdings:
        return
    if (replay.multicurrency or not replay.booked_accounting or replay.cost.order_type != "market"
            or replay.cost.carry_remainder or replay.dynamic_routes):
        raise ValueError("opening inventory requires single-currency booked spot market replay")
    if any(session.strategy.params.get("exit_venue_stop") for session in replay.sessions.values()):
        raise ValueError("opening inventory cannot infer an existing venue stop")
    marked = opening_marks(replay.portal, replay.instruments, holdings, replay.t0, replay.rules_for(replay.t0))
    for asset, row in marked.items():
        symbol, quantity = row["symbol"], Decimal(row["quantity"])
        _known_opening_terms(replay.portal, symbol, replay.t0)
        session = replay.sessions[symbol]
        replay.book.balances[asset] = quantity
        replay.marks[symbol], replay.mark_times[symbol] = Decimal(row["bid"]), instant(row["mark_at"])
        replay.mark_order[symbol] = len(replay.mark_order)
        replay.held.add(symbol)
        replay.held_order.append(symbol)
        session.position_entry = Decimal(row["entry_price"])
        session.position_opened = instant(row["acquired_at"])
        session.position_id, session.position_closed = "opening:" + row["evidence_ref"], False
        if session.strategy.params.get("exit_stop_bps"):
            session.position_stop = session.position_entry * (1 - Decimal(session.strategy.params["exit_stop_bps"]) / 10000)
    replay.opening_inventory = marked
    replay.starting_equity = replay.equity()
    replay.controller.observe(replay.t0, replay.starting_equity)
    replay.opening_policy_state = {"breaches": opening_policy_breaches(replay),
        "policy": "INHERITED_INVENTORY_CAN_REDUCE_BUT_CANNOT_ADD_RISK_WHILE_OUTSIDE_POLICY"}


def _known_opening_terms(portal, symbol, start):
    spec = portal.spec_at(symbol, start)
    if None in (spec.qty_decimals, spec.min_qty, spec.min_notional):
        raise ValueError("opening inventory requires known point-in-time lot and minimum terms")
    integer(spec.qty_decimals, "opening quantity precision", 0, 18)
    amount(format(spec.min_qty, "f"), "opening minimum quantity")
    amount(format(spec.min_notional, "f"), "opening minimum notional")


def opening_policy_breaches(replay):
    if not replay.opening_inventory:
        return []
    equity, rates = Fraction(replay.equity()), replay.controller.rates
    breaches = []
    if Fraction(replay.book.get(replay.quote)) < equity * Fraction(rates["cash_buffer"]):
        breaches.append("CASH_BUFFER")
    for symbol in replay.held_order:
        held = Fraction(replay.book.get(replay.instruments[symbol].base)) * Fraction(replay.marks[symbol])
        if held > equity * Fraction(rates["max_weight"]):
            breaches.append("MAX_WEIGHT:" + symbol)
    return breaches
