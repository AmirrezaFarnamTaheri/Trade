"""Fixed Decimal policy for bounded offline research calculations.

Precision alone does not isolate a calculation: localcontext() otherwise also
inherits caller rounding, exponent limits and traps. These named precisions
preserve the existing model contracts without changing global Decimal state.
"""
from decimal import (
    ROUND_HALF_EVEN,
    Context,
    DivisionByZero,
    InvalidOperation,
    Overflow,
    localcontext,
)


def research_decimal_context(precision):
    if type(precision) is not int or precision not in (80, 160, 256):
        raise ValueError("unsupported bounded research precision")
    return localcontext(Context(prec=precision, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999,
                                capitals=1, clamp=0, flags=[], traps=[InvalidOperation, DivisionByZero, Overflow]))
