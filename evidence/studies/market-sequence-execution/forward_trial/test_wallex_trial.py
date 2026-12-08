import sqlite3
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from gym.domain.model import iso
from gym.domain.paper_ledger import SelfFinancingLedger
from gym.domain.rebalance_planner import LotRule

from .wallex_trial import DELAY, capture_quote, run_slot


def test_wallex_uses_first_eligible_book_and_caps_fill_at_displayed_top():
    slot = datetime(2026, 12, 14, tzinfo=UTC)
    with sqlite3.connect(":memory:") as con:
        con.execute(
            "CREATE TABLE book_top(instrument_id, ts_avail, ts_event, bid, ask, bid_qty, ask_qty)"
        )
        for offset, event_offset, bid, ask in (
            (-1, -1, "99", "100"),
            (0, 0, "101", "100"),
            (1, 2, "99", "100"),
            (2, 1, "99", "101"),
            (3, 3, "99", "103"),
        ):
            available = iso(slot + DELAY + timedelta(seconds=offset))
            event = iso(slot + DELAY + timedelta(seconds=event_offset))
            con.execute(
                "INSERT INTO book_top VALUES(?,?,?,?,?,?,?)",
                ("wallex:BTCUSDT", available, event, bid, ask, "0.5", "0.5"),
            )
        observed = capture_quote(con, "BTCUSDT", slot)
    assert observed[0] == slot + DELAY + timedelta(seconds=2)
    ledger = SelfFinancingLedger(Decimal(100))
    result = run_slot(
        ledger,
        "BTCUSDT",
        (Decimal(100), [0, 0, 0, 0]),
        observed,
        LotRule(3, Decimal("0.001"), Decimal(5)),
        "buy_hold",
    )
    assert result["fills"] == 1
    assert result["observed_top_binding"]
    assert ledger.units["BTCUSDT"] == Decimal("0.499")
    assert ledger.total_fees_quote_equiv == Decimal("0.101")
