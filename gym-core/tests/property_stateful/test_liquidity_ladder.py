"""Optional property oracle; ordinary liquidity contracts run without Hypothesis."""

import pytest

from tests.test_liquidity_ladder import account, assess, debt, receipt

hypothesis = pytest.importorskip("hypothesis")
st = pytest.importorskip("hypothesis.strategies")
given = hypothesis.given


@given(cash=st.integers(0, 100000), claim=st.integers(1, 100000), bill=st.integers(1, 100000))
def test_exact_conservation_and_deadline_oracle_for_late_receipts(cash, claim, bill):
    report = assess((account(cash=cash, receivable_quanta=claim),), (debt(bill),), (receipt(claim),))
    latest = report.latest_settlement
    row, = latest.liabilities
    assert row.paid_on_time_quanta == min(cash, bill)
    assert row.missed_at_due_quanta == max(0, bill - cash)
    assert row.remaining_quanta == max(0, bill - cash - claim)
    assert latest.balances[0].available_quanta + row.paid_on_time_quanta + row.paid_late_quanta == cash + claim

