"""Convert pinned portfolio intents into local, non-submitting operator previews."""

from datetime import timedelta
from decimal import Decimal

from ...domain.assisted_ticket import TicketUnsafe, prepare_preview


def plan_to_ticket_previews(plan, live_quotes):
    snap = plan.snapshot
    cash = snap.holdings.cash
    units = dict(snap.holdings.units)
    previews = []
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
        )
        previews.append(preview)
        cash += intent.cash_delta
        units[s] = units.get(s, Decimal(0)) + intent.net_units_delta
    return tuple(previews)
