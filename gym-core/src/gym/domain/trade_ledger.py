"""Receipt FIFO reconstruction shared by performance and portfolio diagnostics.

Historical cash-only Decimal and exact rational opening-inventory paths retain
their separate arithmetic and report contracts. This module posts no account effects.
"""
from __future__ import annotations

from collections import deque
from decimal import Decimal, localcontext
from fractions import Fraction

from .market_models import decimal, fields, instant
from .model import iso, parse_ts
from .research_arithmetic import research_decimal_context


def trade_ledger(orders: list[dict], base: str, *, quote: str | None = None, postings=None, opening_lot=None, exact=False) -> dict:
    """Match filled sells to earlier buys first-in-first-out.

    Prefer the booked gross quote amount to reconstructing it from a rounded execution price.
    Fees and rebates affect either base inventory or quote cash according to their currency.
    Positions represented only by order receipts use the receipt quantity and price.
    """
    if opening_lot is not None or exact:
        return opening_trade_ledger(orders, base, quote, booked_notionals(orders, quote, postings), opening_lot)
    with localcontext() as context:
        context.prec = 28  # preserve the simulator's historical cash-only posting precision
        return _ledger(orders, base, quote, booked_notionals(orders, quote, postings))


def booked_notionals(orders, quote, postings):
    """Resolve gross amounts, requiring a unique, correctly signed posting for each modern fill."""
    fills = [order for order in orders if order.get("status") == "FILLED"]
    if postings is None:
        return {}
    booked = {}
    for row in postings:
        kind = row.get("kind")
        if not quote or row.get("ccy") != quote or kind not in ("buy", "sell"):
            continue
        ref, amount = row["ref"], Decimal(row["amount"])
        if ref in booked or not amount.is_finite() or (amount >= 0 if kind == "buy" else amount <= 0):
            raise ValueError("invalid or duplicate gross quote posting")
        booked[ref] = kind, amount.copy_abs()
    if any(booked.get(order.get("ref"), (None,))[0] != order["side"].lower() for order in fills):
        raise ValueError("filled order is missing its gross quote posting")
    return {ref: amount for ref, (_, amount) in booked.items()}


def _base_fee(order, base, quote, fee):
    currency = order.get("fee_ccy")
    if currency is None:
        return order["side"] == "BUY"  # older modeled receipts used fee-in-received-asset
    if currency == base:
        return True
    if quote and currency != quote and fee:
        raise ValueError("trade fee currency is outside the instrument pair")
    return False


def result_trade_ledger(result: dict) -> dict:
    return trade_ledger(result.get("orders", []), result.get("base") or "", quote=result.get("quote"),
                        postings=result.get("postings"))


def _ledger(orders, base, quote, booked):
    lots: deque[list] = deque()  # [base quantity left, quote cost left, opened at]
    trades = []
    held, held_cost = Decimal(0), Decimal(0)
    for order in orders:
        if order.get("status") != "FILLED":
            continue
        qty, price, fee = Decimal(order["qty"]), Decimal(order["price"]), Decimal(order["fee"])
        fee_in_base = _base_fee(order, base, quote, fee)
        gross = booked.get(order.get("ref"), qty * price)
        at = parse_ts(order["fill_time"])
        if order["side"] == "BUY":
            # Match the cash book's separate gross-credit and fee-debit postings.
            balance = held + qty
            if fee_in_base:
                balance -= fee
            cost = gross if fee_in_base else gross + fee
            received = balance - held
            if received > 0:
                lots.append([received, cost, at])
                held, held_cost = balance, held_cost + cost
            elif lots:
                lots[-1][1] += cost
                held_cost += cost
            continue
        consumed = qty + fee if fee_in_base else qty
        if qty > held or consumed > held or consumed <= 0:
            raise ValueError(f"sell {order.get('ref')} exceeds the quantity bought earlier")
        proceeds, left, cost, opened = gross if fee_in_base else gross - fee, consumed, Decimal(0), None
        if consumed == held:
            cost = sum((lot[1] for lot in lots), Decimal(0))
            opened = lots[0][2] if lots else None
            lots.clear()
            left = Decimal(0)
        while left > 0 and lots:
            lot = lots[0]
            take = min(lot[0], left)
            # A whole lot moves its exact remaining cost; only a split lot is divided.
            share = lot[1] if take == lot[0] else lot[1] * take / lot[0]
            cost += share
            lot[0] -= take
            lot[1] -= share
            left -= take
            opened = opened or lot[2]
            if lot[0] == 0:
                lots.popleft()
        if left > 0:
            raise ValueError(f"sell {order.get('ref')} exceeds the quantity bought earlier")
        average = held_cost if consumed == held else held_cost * consumed / held
        held, held_cost = held - consumed, held_cost - average
        trades.append({"ref": order.get("ref"), "opened_at": iso(opened), "closed_at": iso(at),
                       "holding_seconds": (at - opened).total_seconds(), "quantity": str(qty),
                       "cost": str(cost), "proceeds": str(proceeds), "pnl": str(proceeds - cost),
                       "return": str((proceeds - cost) / cost) if cost else None,
                       "average_cost_pnl": str(proceeds - average),
                       **({"base_debit": str(consumed)} if fee_in_base else {})})
    open_qty = sum((lot[0] for lot in lots), Decimal(0))
    open_cost = sum((lot[1] for lot in lots), Decimal(0))
    return {"trades": trades, "open": {"quantity": str(open_qty), "cost": str(open_cost),
                                       "opened_at": iso(lots[0][2]) if lots else None}}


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
