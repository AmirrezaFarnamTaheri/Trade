"""Malformed inference inputs must not manufacture statistical evidence."""

from decimal import Decimal
from fractions import Fraction

import pytest

from gym.domain.multiple_testing import bh_q, sign_test_p


@pytest.mark.parametrize(("wins", "n"), [(1, 0), (3, 2), (-1, 2), (0, -1), (True, 2), (0, False), (1.0, 2)])
def test_impossible_counts_are_not_statistical_evidence(wins, n):
    with pytest.raises(ValueError, match="integer counts"):
        sign_test_p(wins, n)


@pytest.mark.parametrize("value", [-0.01, 1.01, float("nan"), float("inf"), Decimal("NaN"), True, "0.01", None])
def test_invalid_pvalue_is_rejected_before_adjustment(value):
    with pytest.raises(ValueError, match="p-value"):
        bh_q({"valid": 0.05, "invalid": value})


def test_valid_binomial_probabilities_preserved():
    assert sign_test_p(0, 0) == 1.0
    assert sign_test_p(3, 4) == 5 / 16
    assert sign_test_p(4, 4) == 1 / 16


def test_valid_adjusted_pvalues_preserved():
    assert bh_q({}) == {}
    assert bh_q({"a": Fraction(1, 100), "b": Fraction(4, 100), "c": Fraction(3, 100)}) == {
        "a": Fraction(3, 100), "b": Fraction(4, 100), "c": Fraction(4, 100),
    }
