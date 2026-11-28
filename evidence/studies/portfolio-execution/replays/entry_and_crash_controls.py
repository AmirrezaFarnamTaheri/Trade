"""Causal tests of overextension add damping and a market volatility brake."""
import csv
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from math import log, sqrt
from statistics import mean

from replay_paths import OUT, ROOT

from gym.services import promoted_portfolio as engine

START = datetime(2025, 7, 1, tzinfo=UTC)
END = datetime(2026, 11, 28, tzinfo=UTC)


def daily_state(panel, dates):
    index = {s: {b.ts_avail: b for b in bars if b.clock_complete and b.high >= b.low > 0}
             for s, bars in panel.items()}
    result = {}
    for cutoff in dates:
        crypto_returns, volatility_ratios, stretched = [], [], set()
        for symbol, history in index.items():
            days = [history.get(cutoff - timedelta(days=k)) for k in range(30)]
            if symbol == "XAUTUSDT" or not all(days):
                continue
            rv = [log(bar.high / bar.low)**2 / (4*log(2)) for bar in days]
            sigma = sqrt(mean(rv[:20]))
            if sigma and log(days[0].close / days[3].close) > 2 * sqrt(3) * sigma:
                stretched.add(symbol)
            if sum(rv):
                volatility_ratios.append(sqrt(mean(rv[:5]) / mean(rv)))
                crypto_returns.append(log(days[0].close / days[1].close))
        crash = (len(crypto_returns) >= 8 and mean(crypto_returns) < 0
                 and mean(volatility_ratios) > 1.6)
        result[cutoff] = (stretched, crash)
    return result


def overlay(base, states, add_damp, brake):
    def propose(at, current):
        target = base(at, current)
        stretched, crash = states[at]
        if add_damp:
            for symbol in stretched & target.keys():
                if 0 < current[symbol] < target[symbol]:
                    target[symbol] = current[symbol] + .5 * (target[symbol] - current[symbol])
        if brake and crash:
            target = {s: value if s == "XAUTUSDT" else min(current[s], .5*value)
                      for s, value in target.items()}
        return target
    return propose


def main():
    with closing(engine.open_readonly_market_db(ROOT/"data/live/market.db")) as db:
        with engine.readonly_snapshot(db):
            panel = {s: engine.load_keyed_candles(db, s, "1d", as_of=END) for s in engine.BASE_13_SYMBOLS}
            caps = engine._load_opening_capacity(db, END)
    targets, _, _ = engine.build_frozen_slow_targets(panel)
    dates = sorted(t for t in targets if START <= t < END)
    states = daily_state(panel, dates)
    rows = []
    for bp in (40, 65):
        policy = replace(engine.SlowCorePolicy(), leg_fee_rate=bp / 10000)
        base = engine.build_target_provider(panel, dates, policy)
        for arm, add, brake in (("reference", False, False), ("add_damp", True, False),
                                ("crash_brake", False, True), ("combined", True, True)):
            r = engine._simulate_reference_arm(
                panel, targets, dates, arm_name="REFERENCE_SPOT_V1", policy=policy,
                target_provider=overlay(base, states, add, brake), include_nav=True,
                enforce_holdings_caps=True, fill_limits=caps, starting_cash=Decimal(1000),
            )
            rows.extend(dict(bp=bp, arm=arm, date=day, nav=nav, ret_pct=r["ret_pct"],
                             max_dd_pct=r["max_dd_pct"], fills=r["fills"],
                             crash_days=sum(crash for _, crash in states.values()))
                        for day, nav in r["daily_nav"].items())
            print(bp, arm, r["ret_pct"], r["max_dd_pct"], r["fills"], flush=True)
    with (OUT/"entry_and_crash_controls.csv").open("w", encoding="utf8", newline="") as file:
        writer = csv.DictWriter(file, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
