from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from math import ceil

import pytest

from gym.domain.execution.feasibility import evaluate_order_feasibility
from tests.test_v51_contracts import request


@pytest.mark.parametrize("cash_quanta", [0, 50, 119, 175, 913, 9_500, 9_999, 10_000, 30_000])
def test_affordable_lots_match_independent_exact_enumeration(cash_quanta):
    proposed = request(available_balances={("wallex", "paper", "USDT"): cash_quanta})
    allowed = []
    for units in range(5, 1001, 5):
        gross = Fraction(units, 1000) * 100
        fee = ceil(gross * Fraction(16, 10_000) * 100) + 2
        if gross >= 1 and ceil(gross * 100) + fee <= cash_quanta:
            allowed.append((units, fee))
    actual = evaluate_order_feasibility(proposed)
    assert actual.feasible is bool(allowed)
    if allowed:
        qty, fee = max(allowed)
        assert (actual.qty_quanta, actual.reservations[0].worst_fee_quanta) == (qty, fee)
    capped = evaluate_order_feasibility(replace(proposed, max_order_quote=Decimal("0.99")))
    assert not capped.feasible
