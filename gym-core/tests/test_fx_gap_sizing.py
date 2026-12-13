"""Finite FX quantities may fill cash gaps but cannot overshoot either side."""

from dataclasses import replace

import pytest

from gym.domain.instruments.quanta import AssetScaleSpec
from tests.test_cash_fx_settlement import terms


def test_exact_gap_sizing_limits_source_debit_and_destination_credit():
    quote = terms()
    sized = quote.size_within_cash_gaps(510_000, 59_900, available_source_quanta=510_000, at=quote.send_at)
    assert sized.source_quanta == 499_996
    assert sized.source_debit_quanta == 509_996 and sized.destination_credit_quanta == 59_900
    smaller = quote.size_within_cash_gaps(509_995, 59_900, available_source_quanta=510_000, at=quote.send_at)
    assert smaller.source_debit_quanta <= 509_995 and smaller.destination_credit_quanta == 59_899
    assert quote.source_quanta == 1_000_001


def test_gap_sizing_refuses_a_quantum_that_overshoots_the_destination_gap():
    quote = replace(terms(), source_scale=AssetScaleSpec("TMN", 0), destination_scale=AssetScaleSpec("USD", 2),
                    rate_numerator=1, rate_denominator=1, source_fee_quanta=1, destination_fee_quanta=0)
    assert quote.size_within_cash_gaps(100, 99, available_source_quanta=100, at=quote.send_at) is None
    sized = quote.size_within_cash_gaps(100, 199, available_source_quanta=100, at=quote.send_at)
    assert sized.source_quanta == 1 and sized.destination_credit_quanta == 100


@pytest.mark.parametrize("debit,credit,available", [(0, 100, 100), (100, 0, 100), (10_000, 100, 100_000)])
def test_gap_sizing_returns_no_trade_without_positive_net_proceeds(debit, credit, available):
    quote = terms()
    assert quote.size_within_cash_gaps(debit, credit, available_source_quanta=available, at=quote.send_at) is None


def test_gap_sizing_does_not_accept_boolean_or_expired_quote():
    quote = terms()
    with pytest.raises(ValueError):
        quote.size_within_cash_gaps(True, 100, available_source_quanta=100, at=quote.send_at)
    with pytest.raises(ValueError):
        quote.size_within_cash_gaps(1_000_000, 100, available_source_quanta=1_000_000, at=quote.quote_expires_at)
