import numpy as np
import pytest
from daily_control import account


def test_daily_rule_trades_only_when_target_changes_and_does_not_fill_missing_quote():
    price = np.array([100.0, 110.0, np.nan, 105.0, 101.0])
    target = np.array([1.0, 1.0, 0.0, 0.0, 0.0])
    closing = np.array([101.0, 111.0, 109.0, 106.0, 100.0])
    equity, gross, terminal, fills = account(price, target, closing, 0, 0)
    np.testing.assert_array_equal(equity, [101.0, 111.0, 109.0, 105.0, 105.0])
    np.testing.assert_array_equal(gross, [101.0, 111.0, 109.0, 0.0, 0.0])
    assert terminal == 105.0
    assert fills == 2


def test_static_fraction_keeps_unused_cash_and_pays_for_terminal_sale():
    quote = np.array([100.0, 100.0])
    _, _, terminal, fills = account(quote, np.full(2, 0.5), quote, 0.001, 0.0005)
    assert terminal == pytest.approx(50 + 50 * 0.999**2 * 0.9995 / 1.0005)
    assert fills == 2
