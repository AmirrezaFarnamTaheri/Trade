"""Read-only comparison against numeric fields in a typed executor review ticket."""

from decimal import Decimal


def check_ticket_contract(intent, constraints, ticket):
    """Independent protected metadata stays the responsibility of the Rust review boundary."""
    base = intent.symbol.removesuffix(constraints.quote_asset)
    if intent.symbol not in constraints.allowlist or (
        base,
        constraints.quote_asset,
        intent.side == "BUY",
    ) != (ticket["base"], ticket["quote"], ticket["buy"]):
        raise ValueError("ticket instrument or side mismatch")
    for field, quantity, precision in (
        ("quantity_quanta", intent.quantity, "base_decimals"),
        ("worst_price_quanta", intent.price, "price_decimals"),
    ):
        power = ticket[precision]
        exact = ticket[field]
        if (
            type(power) is not int
            or not 0 <= power <= 18
            or type(exact) is not int
            or not 0 < exact < 2**64
        ):
            raise ValueError("invalid executor precision or integer")
        if quantity != Decimal(exact).scaleb(-power):
            raise ValueError("executor decimal quantity or price differs")
    places = ticket["quote_decimals"]
    if type(places) is not int or not 0 <= places <= 18:
        raise ValueError("invalid quote precision")
    debit, credit = ticket["max_quote_debit"], ticket["min_quote_credit"]
    if any(type(v) is not int or not 0 <= v < 2**64 for v in (debit, credit)):
        raise ValueError("invalid executor quote bounds")
    cap = constraints.max_order_quote
    spend = Decimal(debit).scaleb(-places)
    proceeds = Decimal(credit).scaleb(-places)
    if intent.side == "BUY" and (
        credit or spend < -intent.cash_delta or (cap is not None and spend > cap)
    ):
        raise ValueError("invalid buy debit envelope")
    if intent.side == "SELL" and (debit or not 0 < proceeds <= intent.cash_delta):
        raise ValueError("invalid sale credit envelope")
    return {
        "executor_state": "DISARMED",
        "funded_authority": False,
        "order_submitted": False,
    }
