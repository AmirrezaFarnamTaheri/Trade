"""Compare causal in-solver liquidity limits with post-solve opening-volume clipping."""
import csv
from collections import defaultdict, deque
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from statistics import mean, median
from unittest.mock import patch

from replay_paths import OUT, ROOT

from gym.domain.convex_optimizer import InfeasibleTradeBounds
from gym.services import promoted_portfolio as engine
from gym.services.portfolio_engine import HistoricalPortfolioLedger

START = datetime(2025, 7, 1, tzinfo=UTC)
END = datetime(2026, 11, 28, tzinfo=UTC)


def expected_capacity(actual, dates):
    """Use 28 prior daily opening slots, with at least ten observed hours."""
    windows = defaultdict(deque)
    result = {}
    for day in sorted(set(actual) | set(dates)):
        trailing = {}
        for symbol, points in windows.items():
            while points and points[0][0] < day - timedelta(days=28):
                points.popleft()
            if len(points) >= 10:
                trailing[symbol] = median(quantity for _, quantity in points)
        result[day] = trailing
        for symbol, units in actual.get(day, {}).items():
            windows[symbol].append((day, units))
    return result


def run(panel, targets, dates, policy, capacity, expected, capital, bounded, *, exposure_scale=1.0):
    nav = [capital]
    fallback = []
    exposures = []
    last_mark = {s: {bar.ts_avail: Decimal(str(bar.close)) for bar in bars}
                 for s, bars in panel.items()}
    original = HistoricalPortfolioLedger.execute_snapshot

    def limits(at, names):
        # Use prior realized NAV and the last completed daily candle, never today's volume.
        return tuple(float(expected[at].get(s, 0) * last_mark[s].get(at, 0) / nav[0])
                     for s in names)

    propose = engine.build_target_provider(panel, dates, policy,
                                           trade_limits=limits if bounded else None)

    def target(at, current):
        try:
            return propose(at, current)
        except InfeasibleTradeBounds as error:
            fallback.append((at, str(error)))
            return current

    def observe(ledger, snapshot):
        fills = original(ledger, snapshot)
        nav[0] = ledger.mark_nav({s: q.mark for s, q in snapshot.quotes.items()})
        exposures.append(float(1 - ledger.cash / nav[0]))
        return fills

    with patch.object(HistoricalPortfolioLedger, "execute_snapshot", observe):
        result = engine._simulate_reference_arm(
            panel, targets, dates, arm_name="REFERENCE_SPOT_V1", policy=policy,
            target_provider=target, include_nav=True, enforce_holdings_caps=True,
            fill_limits=capacity, starting_cash=capital, exposure_scale=exposure_scale,
        )
    return result, fallback, mean(exposures)


def main():
    with closing(engine.open_readonly_market_db(ROOT/"data/live/market.db")) as db:
        with engine.readonly_snapshot(db):
            panel = {s: engine.load_keyed_candles(db, s, "1d", as_of=END)
                     for s in engine.BASE_13_SYMBOLS}
            actual = engine._load_opening_capacity(db, END)
    targets, _, _ = engine.build_frozen_slow_targets(panel)
    dates = sorted(day for day in targets if START <= day < END)
    expected = expected_capacity(actual, dates)
    rows = []
    for bp in (16, 40, 65):
        policy = replace(engine.SlowCorePolicy(), leg_fee_rate=bp / 10000)
        for capital in (1000, 10000, 50000, 100000):
            for label, bounded in (("reference", False), ("bounded", True)):
                result, fallback, gross = run(panel, targets, dates, policy, actual, expected,
                                       Decimal(capital), bounded)
                row = dict(bp=bp, capital=capital, arm=label,
                           infeasible_days=len(fallback), average_gross=gross, **{
                               key: result[key] for key in
                               ("days", "ending_nav", "ret_pct", "max_dd_pct", "fills")
                           })
                rows.append(row)
                print(row, flush=True)
    resets = []
    with (OUT/"metals_holdings_caps.csv").open(encoding="utf8", newline="") as file:
        windows = {row["window"]: (row["start"], row["end"]) for row in csv.DictReader(file)
                   if row["window"].startswith(("1m-", "3m-", "6m-"))}
    policy = replace(engine.SlowCorePolicy(), leg_fee_rate=.004)
    for name, (start, end) in windows.items():
        span = [t for t in dates if start <= t.date().isoformat() <= end]
        for label, bounded in (("reference", False), ("bounded", True)):
            metrics, fallback, gross = run(panel, targets, span, policy, actual, expected,
                                           Decimal(100000), bounded)
            resets.append(dict(window=name, arm=label, days=metrics["days"],
                               ret_pct=metrics["ret_pct"], max_dd_pct=metrics["max_dd_pct"],
                               fills=metrics["fills"], infeasible_days=len(fallback), average_gross=gross))
    write_rows("capacity_bounded_optimizer.csv", rows)
    write_rows("capacity_bounded_resets.csv", resets)


def write_rows(name, rows):
    with (OUT/name).open("w", encoding="utf8", newline="") as file:
        writer = csv.DictWriter(file, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
