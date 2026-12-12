"""Read native lifecycle and exact holds without inventing a second order ledger."""

from dataclasses import asdict

from ..domain.accounting.double_entry_ledger import AccountClass


def order_projection(snapshot):
    orders = []
    for order in snapshot.orders:
        holds = {account.scale.asset: quantity for account, quantity in snapshot.balances
                 if account.account_class == AccountClass.RESERVATION_HOLD and account.sub_key == order.order_id and quantity}
        orders.append({"order_id": order.order_id, "instrument_id": "paper:" + order.terms.base.asset + order.terms.quote.asset,
            "side": order.terms.side, "base": asdict(order.terms.base), "quote": asdict(order.terms.quote),
            "limit_price": str(order.terms.limit_price), "lifecycle": order.lifecycle.value,
            "cancellation": order.cancellation.value, "settlement": order.settlement.value, "effect": order.effect.value,
            "requested_quanta": order.requested_quanta, "filled_quanta": order.filled_quanta,
            "terminal_reported_quanta": order.terminal_reported_quanta, "send_attempts": order.send_attempts,
            "cancel_attempts": order.cancel_attempts, "residual_holds": holds})
    return {"schema": "tradinggym-paper-order-projection/1", "orders": orders,
            "pending_order_ids": [row["order_id"] for row in orders if row["lifecycle"] != "CLOSED"],
            "reconciliation_breaks": [asdict(row) for row in snapshot.pending_reconciliations]}
