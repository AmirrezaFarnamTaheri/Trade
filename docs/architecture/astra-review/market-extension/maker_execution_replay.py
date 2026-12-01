"""Matched paper execution comparison on already-approved reference portfolio orders."""
import csv
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from unittest.mock import patch

from candle_study import OUT, ROOT

from gym.adapters.candle_reader import load_book_and_trades
from gym.domain.execution_schedule import compare_execution_timing_arms
from gym.domain.venue_contracts import FeeSchedule, FeeTier
from gym.services import promoted_portfolio as engine
from gym.services.portfolio_engine import HistoricalPortfolioLedger

START = datetime(2026, 11, 7, tzinfo=UTC)
END = datetime(2026, 11, 28, tzinfo=UTC)
WAIT = timedelta(minutes=30)
MAX_AGE = timedelta(seconds=30)


def observed_at(books, instant):
    return any(instant - MAX_AGE <= b.ts_avail <= instant and b.bid and b.ask for b in books)


def execution_row(con, at, intent, maker_bp):
    later = at + timedelta(hours=10)
    deadline = later + WAIT
    books, trades = load_book_and_trades(con, intent.symbol, (at - MAX_AGE).isoformat(),
                                       until_iso=deadline.isoformat(), max_books=100000, max_trades=100000)
    books = [b for b in books if b.bid and b.ask and b.bid < b.ask and not b.flags]
    row = dict(date=at.date(), symbol=intent.symbol, side=intent.side,
               qty=str(intent.quantity), maker_bp=maker_bp,
               opening_observed=observed_at(books, at), later_observed=observed_at(books, later),
               deadline_observed=observed_at(books, deadline), prints=len(trades))
    if not all(row[k] for k in ("opening_observed", "later_observed", "deadline_observed")):
        return row
    fees = FeeSchedule("wallex", "SPOT_BOOK", "USDT",
                       (FeeTier("modeled", None, D(maker_bp)/10000, D(".0016")),),
                       D(0), None, True, at, "scenario")
    args = (intent.symbol, intent.side, intent.quantity)
    opening = compare_execution_timing_arms(*args, at, 0.0, books, [], fees,
                                            enforce_displayed_size=True).immediate
    delayed = compare_execution_timing_arms(*args, later, WAIT.total_seconds(), books, trades, fees,
                                            p35_spread_bps=None, enforce_displayed_size=True)
    for key, arm in (("opening", opening), ("passive", delayed.fixed_passive),
                     ("spread_gated", delayed.opportunistic_recovery)):
        # Translate delayed fills back to the original decision mid.
        change = (arm.avg_exec_price/opening.decision_mid - 1) * (1 if intent.side == "BUY" else -1)
        gross = arm.filled_qty * opening.decision_mid
        row[key + "_filled"] = str(arm.filled_qty)
        row[key + "_cost_bp"] = str(change * 10000 + arm.fee_quote_equiv/gross*10000) if gross else ""
    return row


def main():
    intents = []
    original = HistoricalPortfolioLedger.execute_snapshot

    def capture(ledger, snapshot):
        from gym.services.portfolio_engine import plan_rebalance

        if START <= snapshot.at < END:
            intents.extend((snapshot.at, intent) for intent in plan_rebalance(snapshot).intents)
        return original(ledger, snapshot)

    with closing(engine.open_readonly_market_db(ROOT/"data/live/market.db")) as con:
        with engine.readonly_snapshot(con):
            panel = {s: engine.load_keyed_candles(con, s, "1d", as_of=END)
                     for s in engine.BASE_13_SYMBOLS}
            caps = engine._load_opening_capacity(con, END)
            targets, _, _ = engine.build_frozen_slow_targets(panel)
            dates = sorted(t for t in targets if datetime(2025, 7, 1, tzinfo=UTC) <= t < END)
            with patch.object(HistoricalPortfolioLedger, "execute_snapshot", capture):
                engine.run_reference_portfolio_arm(panel, targets, dates, engine.SlowCorePolicy(),
                                                   D(1000), fill_limits=caps)
            rows = [execution_row(con, at, intent, maker)
                    for at, intent in intents for maker in (0, 5)]
    with (OUT/"maker_execution_replay.csv").open("w", newline="", encoding="utf8") as file:
        fields = list(dict.fromkeys(k for row in rows for k in row))
        writer = csv.DictWriter(file, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    paired = [row for row in rows if all(row[k] for k in
              ("opening_observed", "later_observed", "deadline_observed"))]
    print(f"parent orders={len(intents)} complete quote paths={len(paired)//2}")


if __name__ == "__main__":
    main()
