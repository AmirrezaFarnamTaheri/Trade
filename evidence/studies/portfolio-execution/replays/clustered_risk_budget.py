"""Risk-budget control for the fixed reference universe, using the existing HRP implementation."""
import csv
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal as D

from replay_paths import OUT, ROOT

from gym.domain.covariance_models import build_dated_returns_index, build_pairwise_horizon_cov
from gym.domain.hrp import hierarchical_risk_parity
from gym.services import promoted_portfolio as engine


def provider(base, covariances, symbols):
    def propose(day, current):
        target = base(day, current)
        active = [i for i, symbol in enumerate(symbols)
                  if symbol != "XAUTUSDT" and target.get(symbol, 0) > 0]
        if len(active) < 2:
            return target
        covariance = covariances[day]
        cluster_weights, _ = hierarchical_risk_parity([
            [(D(str(covariance[i][j])) + D(str(covariance[j][i]))) / 2 for j in active] for i in active
        ])
        gross = sum(target[symbols[i]] for i in active)
        result = dict(target)
        for i, risk_budget in zip(active, cluster_weights, strict=True):
            symbol = symbols[i]
            result[symbol] = 0.5 * (target[symbol] + gross * float(risk_budget))
        return result
    return propose


def main():
    start, end = [datetime.fromisoformat(value).replace(tzinfo=UTC)
                  for value in ("2025-07-01", "2026-11-28")]
    symbols = engine.BASE_13_SYMBOLS
    with closing(engine.open_readonly_market_db(ROOT/"data/live/market.db")) as db:
        with engine.readonly_snapshot(db):
            panel = {s: engine.load_keyed_candles(db, s, "1d", as_of=end) for s in symbols}
            capacity = engine._load_opening_capacity(db, end)
    frozen, _, _ = engine.build_frozen_slow_targets(panel)
    dates = sorted(day for day in frozen if start <= day < end)
    returns = build_dated_returns_index(panel, symbols)
    cv = {day: build_pairwise_horizon_cov(returns, symbols, day) for day in dates}
    rows = []
    for bp in (16, 40, 65):
        policy = replace(engine.SlowCorePolicy(), leg_fee_rate=bp/10000)
        baseline = engine.build_target_provider(panel, dates, policy)
        for arm, fn in (("reference", baseline), ("hrp_blend", provider(baseline, cv, symbols))):
            r = engine._simulate_reference_arm(
                panel, frozen, dates, arm_name="REFERENCE_SPOT_V1", policy=policy, target_provider=fn,
                include_nav=True, fill_limits=capacity, enforce_holdings_caps=True,
            )
            metrics = {key: r[key] for key in ("ret_pct", "max_dd_pct", "fills")}
            print(bp, arm, metrics, flush=True)
            rows.extend(dict(bp=bp, arm=arm, date=day, nav=nav, **metrics)
                        for day, nav in r["daily_nav"].items())
    with (OUT/"clustered_risk_budget.csv").open("w", encoding="utf8", newline="") as file:
        writer = csv.DictWriter(file, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
