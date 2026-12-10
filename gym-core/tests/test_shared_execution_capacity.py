"""A gross receipt budget is shared without merging cash, fees, sides or venues."""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction

import pytest

from gym.domain.model import EVENT_CLOCK_PROVEN, InstrumentId
from gym.domain.shared_execution_capacity import SharedExecutionCapacity
from gym.domain.sim import CashBook, CostModel, Spec
from tests.support import START, quote


def execute(capacity, account, book, top, *, side="BUY", venue="wallex", ref="fill", participation="1"):
    return capacity.execute((venue, account, "USDT"), book, InstrumentId(venue, "BTCUSDT", "BTC", "USDT"),
        side, Decimal(1), START, Decimal(100), [top], 0,
        CostModel(fee_rate=Decimal("0.01"), max_participation=Decimal(participation)),
        Spec(qty_decimals=8, min_qty=Decimal("0.00000001"), min_notional=Decimal("0.000001")), [], {}, ref)


def test_accounts_share_gross_capacity_without_sharing_funds_or_fees():
    cap = SharedExecutionCapacity("0.5")
    top = replace(quote(START + timedelta(seconds=1), "99", "101"), ask_qty=Decimal(6), bid_qty=Decimal(8))
    first, second = CashBook({"USDT": Decimal(202)}), CashBook({"USDT": Decimal(404), "BTC": Decimal(5)})
    a = execute(cap, "a", first, top)
    b = execute(cap, "b", second, top)
    sell = execute(cap, "b", second, top, side="SELL", ref="sell")
    assert (Decimal(a["qty"]), Decimal(b["qty"]), Decimal(sell["qty"])) == (2, 1, 4)
    assert first.balances == {"USDT": Decimal(0), "BTC": Decimal("1.98")}
    assert second.balances == {"USDT": Decimal("695.04"), "BTC": Decimal("1.99")}
    assert [row["used_after"] for row in cap.events] == ["2", "3", "4"]
    exhausted = execute(cap, "c", CashBook({"USDT": Decimal(1000)}), top)
    assert exhausted["reason"] == "SHARED_DISPLAYED_CAPACITY_EXHAUSTED"
    other_venue = execute(cap, "a", CashBook({"USDT": Decimal(1000)}), top, venue="nobitex")
    assert Decimal(other_venue["qty"]) == 3


def test_redelivered_proven_event_does_not_replenish_capacity_and_conflicts_refused():
    cap = SharedExecutionCapacity("0.5")
    top = replace(quote(START + timedelta(seconds=1), "99", "101"), ask_qty=Decimal(2),
                  ts_event=START, clock_status=EVENT_CLOCK_PROVEN)
    first = execute(cap, "a", CashBook({"USDT": Decimal(1000)}), top)
    assert Decimal(first["qty"]) == 1
    repeated = replace(top, ts_avail=START + timedelta(seconds=2))
    assert execute(cap, "b", CashBook({"USDT": Decimal(1000)}), repeated)["status"] == "NONFILL"
    with pytest.raises(ValueError, match="conflicting book contents"):
        execute(cap, "c", CashBook({"USDT": Decimal(1000)}), replace(repeated, ask_qty=Decimal(3)))


def test_nonfill_keeps_capacity_and_account_participation_does_not_multiply_residual():
    cap = SharedExecutionCapacity("0.5")
    top = replace(quote(START + timedelta(seconds=1), "99", "101"), ask_qty=Decimal(8))
    poor = CashBook({"USDT": Decimal(0)})
    assert execute(cap, "poor", poor, top)["status"] == "NONFILL"
    a = execute(cap, "a", CashBook({"USDT": Decimal(1000)}), top, participation="0.25")
    b = execute(cap, "b", CashBook({"USDT": Decimal(1000)}), top, participation="0.25")
    assert Fraction(a["qty"]) == Fraction(b["qty"]) == 2
    assert cap.events[-1]["used_after"] == "4"


def test_sequence_aliases_and_duplicate_order_cannot_replenish_consumed_quantity():
    cap = SharedExecutionCapacity("0.5")
    top = replace(quote(START + timedelta(seconds=1), "99", "101"), ask_qty=Decimal(2),
                  provider_seq=17, connection_epoch=3)
    book = CashBook({"USDT": Decimal(1000)})
    execute(cap, "a", book, top)
    with pytest.raises(ValueError, match="cannot settle twice"):
        execute(cap, "a", book, top)
    later = replace(top, ts_avail=START + timedelta(seconds=2))
    assert execute(cap, "b", CashBook({"USDT": Decimal(1000)}), later)["status"] == "NONFILL"
    new_sequence = replace(later, provider_seq=18)
    assert Fraction(execute(cap, "b", CashBook({"USDT": Decimal(1000)}), new_sequence)["qty"]) == 1


def test_invalid_order_side_cannot_mutate_account_book_or_capacity():
    cap = SharedExecutionCapacity("0.5")
    top = quote(START + timedelta(seconds=1), "99", "101")
    book = CashBook({"USDT": Decimal(1000), "BTC": Decimal(2)})
    with pytest.raises(ValueError, match="named BUY or SELL"):
        execute(cap, "a", book, top, side="SHORT")
    assert book.postings == [] and cap.events == []
