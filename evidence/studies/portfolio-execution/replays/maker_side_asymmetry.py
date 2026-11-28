"""Matched paper execution comparison on already-approved reference portfolio orders."""
import csv
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from unittest.mock import patch

from replay_paths import OUT, ROOT

from gym.adapters.candle_reader import load_book_and_trades
from gym.domain.model import iso
from gym.domain.passive_execution import PassiveOrderSpec, simulate_passive_orders
from gym.domain.venue_contracts import FeeSchedule, FeeTier
from gym.services import promoted_portfolio as engine
from gym.services.portfolio_engine import HistoricalPortfolioLedger

START = datetime(2026, 11, 7, tzinfo=UTC)
END = datetime(2026, 11, 28, tzinfo=UTC)
WAIT = timedelta(minutes=30)
MAX_AGE = timedelta(seconds=30)


def execution_row(con, at, intent, maker_bp):
    books, trades = load_book_and_trades(
        con, intent.symbol, iso(at - MAX_AGE), until_iso=iso(at + WAIT),
    )
    books = [b for b in books if b.bid and b.ask and b.bid < b.ask and not b.flags]
    opening = next((b for b in reversed(books) if at - MAX_AGE <= b.ts_avail <= at), None)
    row = dict(date=at.date(), symbol=intent.symbol, side=intent.side,
               qty=str(intent.quantity), maker_bp=maker_bp,
               opening_observed=opening is not None, prints=len(trades))
    if opening is None:
        return row
    buy = intent.side == "BUY"
    price = opening.ask if buy else opening.bid
    opening_qty = min(intent.quantity, (opening.ask_qty if buy else opening.bid_qty) or D(0))
    mid = (opening.bid + opening.ask) / 2
    sign = 1 if buy else -1
    opening_cost = (sign * (price/mid - 1) + price/mid * D(".0016")) * 10000
    quantity, cost = opening_qty, opening_cost
    if buy:
        fees = FeeSchedule("wallex", "SPOT_BOOK", "USDT",
                           (FeeTier("modeled", None, D(maker_bp)/10000, D(".0016")),),
                           D(0), None, True, at, "scenario")
        order = PassiveOrderSpec("opening-buy", intent.symbol, "BUY", intent.quantity,
                                 opening.bid, at, post_only=True, max_wait_s=WAIT.total_seconds())
        fill, = simulate_passive_orders(
            [order], books, trades, fees, duplicate_print_mode="adversarial_lower_bound"
        )
        quantity = fill.filled_qty
        cost = D(0)
        if quantity:
            fee = fill.total_fee_quote + fill.total_fee_base * fill.avg_fill_price
            cost = ((fill.avg_fill_price/mid-1) + fee/(quantity*mid)) * 10000
    return {**row, "immediate_fill": str(opening_qty),
            "immediate_cost_bp": str(opening_cost) if opening_qty else "",
            "challenger_fill": str(quantity), "challenger_cost_bp": str(cost) if quantity else "",
            "challenger_residual": str(intent.quantity - quantity),
            "challenger_action": "POST_ONLY_BUY" if buy else "IMMEDIATE_SELL"}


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
    with (OUT/"maker_side_asymmetry.csv").open("w", newline="", encoding="utf8") as file:
        fields = list(dict.fromkeys(k for row in rows for k in row))
        writer = csv.DictWriter(file, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    paired = [row for row in rows if row["opening_observed"] and row["maker_bp"] == 0]
    print(f"parent orders={len(intents)} observed opens={len(paired)} "
          f"observed buys={sum(row['side'] == 'BUY' for row in paired)}")


if __name__ == "__main__":
    main()
