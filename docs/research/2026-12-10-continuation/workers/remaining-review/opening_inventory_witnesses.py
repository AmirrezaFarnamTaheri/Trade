"""Independent accepted-input and exact opening-basis witnesses."""

from datetime import timedelta
from decimal import localcontext
from fractions import Fraction

import pytest

from tests.support import START, quote
from tests.test_autonomous_paper import native_fixture
from tests.test_opening_inventory import holdings, run_portfolio


def _database(root):
    database = native_fixture(root)
    database.add_book_top(quote(START - timedelta(seconds=1), "99", "101"), None)
    return database


def test_accepted_precision_preserves_untraded_declared_basis(tmp_path):
    database = _database(tmp_path)
    opening = holdings()
    opening["BTC"].update(quantity="1.123456789012345678", entry_price="123456789.123456789012345678")
    expected_basis = Fraction(opening["BTC"]["quantity"]) * Fraction(opening["BTC"]["entry_price"])
    with localcontext() as context:
        context.prec = 160
        result = run_portfolio(database, opening, params={"fast": 100, "slow": 200})
    database.c.close()
    assert result["result"]["postings"] == []
    attribution = result["performance"]["economic_attribution"]
    assert Fraction(attribution["opening_inventory_cost"]) == expected_basis
    assert Fraction(attribution["open_inventory_cost"]) == expected_basis
    assert Fraction(attribution["pnl_residual"]) == 0
    assert attribution["reconciled"]


@pytest.mark.parametrize("invalid", [False, [], 0, ""])
def test_explicit_malformed_empty_opening_inventory_is_not_omission(tmp_path, invalid):
    database = _database(tmp_path)
    try:
        with pytest.raises(ValueError):
            run_portfolio(database, invalid)
    finally:
        database.c.close()


def test_opening_inventory_needs_recorded_instrument_terms(tmp_path):
    database = _database(tmp_path)
    database.c.execute("DELETE FROM instrument_specs")
    try:
        with pytest.raises(ValueError):
            run_portfolio(database, holdings())
    finally:
        database.c.close()
