"""Convert pinned portfolio intents into local, non-submitting operator previews."""

from collections import deque
from datetime import timedelta
from decimal import Decimal, localcontext

from ...domain.assisted_ticket import TicketUnsafe, executable_preview, prepare_preview


def plan_to_ticket_previews(plan, live_quotes):
    with localcontext() as exact:
        exact.prec = 128
        return _plan_to_ticket_previews(plan, live_quotes)


def _plan_to_ticket_previews(plan, live_quotes):
    if len({intent.venue for intent in plan.intents}) > 1:
        raise TicketUnsafe("ticket previews require a single venue-scoped account")
    snap = plan.snapshot
    cash = snap.holdings.cash
    units = dict(snap.holdings.units)
    previews = []
    projected_sales = deque()
    for seq, intent in enumerate(plan.intents, 1):
        s = intent.symbol
        book = live_quotes.get(s)
        if book != snap.quotes[s] or book.reason(2000) or book.venue == "paper":
            raise TicketUnsafe(
                "fresh unchanged venue quote required for ticket preview"
            )
        c = snap.constraints
        cap = (
            c.max_order_quote
            if c.max_order_quote is not None
            else max(intent.notional_quote, abs(intent.cash_delta))
        )
        buy = intent.side == "BUY"
        cost = -intent.cash_delta if buy else Decimal(0)
        settled_spend = min(cash, cost)
        required = cost - settled_spend
        prerequisites = _allocate_projected_proceeds(projected_sales, required)
        preview = prepare_preview(
            symbol=s,
            side=intent.side,
            intent="ENTRY" if intent.side == "BUY" else "EXIT",
            quantity=format(intent.quantity, "f"),
            bid=format(book.bid, "f"),
            ask=format(book.ask, "f"),
            worst_price=format(intent.price, "f"),
            fee_rate=format(c.fee_rate, "f"),
            operator_quote_cap=format(cap, "f"),
            available_quote=format(cash, "f"),
            available_base=format(units.get(s, Decimal(0)), "f"),
            minimum_quote=format(
                max(c.min_trade_notional, c.rules[s].min_notional), "f"
            ),
            observed_at=snap.at.isoformat(),
            expires_at=(snap.at + timedelta(seconds=30)).isoformat(),
            snapshot_seq=seq,
            quote_age_ms=book.age_ms,
            fee_mode=c.fee_mode,
            prerequisite_preview_hashes=prerequisites,
            projected_sale_proceeds=format(required, "f") if required else None,
        )
        previews.append(preview if prerequisites else executable_preview(preview))
        cash -= settled_spend
        if not buy and intent.cash_delta > 0:
            projected_sales.append((previews[-1]["preview_sha256"], intent.cash_delta))
        units[s] = units.get(s, Decimal(0)) + intent.net_units_delta
    return tuple(previews)


def _allocate_projected_proceeds(sales, required):
    prerequisites = []
    while required and sales:
        key, proceeds = sales.popleft()
        used = min(required, proceeds)
        required -= used
        prerequisites.append(key)
        if proceeds > used:
            sales.appendleft((key, proceeds - used))
    if required:
        raise TicketUnsafe("planned buy exceeds settled cash and projected sale proceeds")
    return tuple(prerequisites)
