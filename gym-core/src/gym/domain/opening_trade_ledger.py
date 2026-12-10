"""Exact rational FIFO basis allocation for a declared existing spot lot."""

from collections import deque
from decimal import Decimal
from fractions import Fraction

from .market_models import decimal, fields, instant
from .model import iso, parse_ts
from .research_arithmetic import research_decimal_context


def _text(value):
    with research_decimal_context(160):
        return format(Decimal(value.numerator) / Decimal(value.denominator), "f")


def _consume(lots, quantity):
    remaining, cost, opened = quantity, Fraction(0), lots[0][2]
    while remaining:
        lot = lots[0]
        take = min(remaining, lot[0])
        share = lot[1] * take / lot[0]
        cost += share
        lot[0], lot[1], remaining = lot[0] - take, lot[1] - share, remaining - take
        if not lot[0]:
            lots.popleft()
    return cost, opened


def _sell(lots, held, held_cost, order, qty, fee, fee_in_base, gross, at):
    consumed = qty + fee if fee_in_base else qty
    if not 0 < consumed <= held:
        raise ValueError(f"sell {order.get('ref')} exceeds opening and purchased inventory")
    proceeds = gross if fee_in_base else gross - fee
    cost, opened = _consume(lots, consumed)
    average = held_cost * consumed / held
    pnl, average_pnl = proceeds - cost, proceeds - average
    trade = {"ref": order.get("ref"), "opened_at": iso(opened), "closed_at": iso(at),
        "holding_seconds": (at - opened).total_seconds(), "quantity": _text(qty), "cost": _text(cost),
        "proceeds": _text(proceeds), "pnl": _text(pnl), "return": _text(pnl / cost) if cost else None,
        "average_cost_pnl": _text(average_pnl), "exact_cost": str(cost), "exact_pnl": str(pnl),
        "exact_average_cost_pnl": str(average_pnl), **({"base_debit": _text(consumed)} if fee_in_base else {})}
    return held - consumed, held_cost - average, trade


def opening_trade_ledger(orders, base, quote, booked, opening_lot):
    from .performance import _base_fee

    lots, held, held_cost = _initial_lots(opening_lot)
    trades = []
    for order in orders:
        if order.get("status") != "FILLED":
            continue
        qty, price, fee = (Fraction(order[key]) for key in ("qty", "price", "fee"))
        fee_in_base = _base_fee(order, base, quote, fee)
        gross = Fraction(booked[order["ref"]]) if order.get("ref") in booked else qty * price
        at = parse_ts(order["fill_time"])
        if lots and at < lots[0][2]:
            raise ValueError("a fill cannot precede its declared opening lot")
        if order["side"] == "BUY":
            received, cost = (qty - fee if fee_in_base else qty), (gross if fee_in_base else gross + fee)
            if received <= 0:
                raise ValueError("a purchased lot requires positive received inventory")
            lots.append([received, cost, at])
            held, held_cost = held + received, held_cost + cost
        else:
            held, held_cost, trade = _sell(lots, held, held_cost, order, qty, fee, fee_in_base, gross, at)
            trades.append(trade)
    cost = sum((lot[1] for lot in lots), Fraction(0))
    return {"trades": trades, "basis_accounting": "EXACT_RATIONAL_FIFO_V1",
        "open": {"quantity": _text(held), "cost": _text(cost), "exact_cost": str(cost),
                 "opened_at": iso(lots[0][2]) if lots else None}}


def _initial_lots(opening_lot):
    if opening_lot is None:
        return deque(), Fraction(0), Fraction(0)
    fields(opening_lot, "quantity cost opened_at")
    held = Fraction(decimal(opening_lot["quantity"], "opening lot quantity", positive=True))
    held_cost = Fraction(decimal(opening_lot["cost"], "opening lot cost", positive=True))
    return deque([[held, held_cost, instant(opening_lot["opened_at"])]]), held, held_cost
