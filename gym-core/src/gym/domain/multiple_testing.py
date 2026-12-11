"""Small exact tests for judging many tries at once."""
from decimal import Decimal
from math import comb, isfinite
from numbers import Integral, Real


def sign_test_p(wins: int, n: int) -> float:
    """One-sided P(at least `wins` successes in `n` fair coin flips); ties belong outside `n`."""
    if (isinstance(wins, bool) or isinstance(n, bool) or not isinstance(wins, Integral)
            or not isinstance(n, Integral) or not 0 <= wins <= n):
        raise ValueError("sign test requires integer counts with 0 <= wins <= n")
    wins, n = int(wins), int(n)
    if n == 0:
        return 1.0
    return sum(comb(n, k) for k in range(wins, n + 1)) / 2 ** n


def _valid_probability(value):
    if isinstance(value, bool) or not isinstance(value, (Real, Decimal)):
        return False
    try:
        return isfinite(value) and 0 <= value <= 1
    except (ArithmeticError, ValueError):
        return False


def bh_q(pvalues: dict) -> dict:
    """Benjamini-Hochberg q-value for each named p-value (step-up, monotone)."""
    if any(not _valid_probability(value) for value in pvalues.values()):
        raise ValueError("each p-value must be a finite number in [0, 1]")
    ranked = sorted(pvalues.items(), key=lambda item: item[1])
    m, running, q = len(ranked), 1.0, {}
    for rank in range(m, 0, -1):
        name, value = ranked[rank - 1]
        running = min(running, value * m / rank)
        q[name] = running
    return q
