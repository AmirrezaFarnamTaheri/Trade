"""Pure directional rounding and cash-cap calculations for spot orders."""

from decimal import Decimal
from fractions import Fraction


def quote_spend_multiplier(fee_rate: Decimal, *, buy: bool, fee_mode: str) -> Decimal:
    return Decimal(1) + max(Decimal(0), fee_rate) if buy and fee_mode == "quote" else Decimal(1)


def floor_fraction(value: Fraction) -> int:
    return value.numerator // value.denominator


def ceil_fraction(value: Fraction) -> int:
    return -floor_fraction(-value)
