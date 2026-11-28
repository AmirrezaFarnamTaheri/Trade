"""Evaluate a fixed volatility ceiling and efficiency modulation on the canonical replay."""
from collections import deque
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import numpy as np
import pandas as pd
from replay_paths import OUT, ROOT

from gym.domain.covariance_models import build_dated_returns_index, build_pairwise_horizon_cov
from gym.services import promoted_portfolio as engine


def efficiency_by_day(bars):
    window = deque(maxlen=21)
    scores = {}
    for bar in bars:
        if not bar.clock_complete:
            window.clear()
            continue
        window.append(bar)
        if len(window) < 21 or window[-1].ts_start - window[0].ts_start != timedelta(days=20):
            continue
        closes = np.array([item.close for item in window])
        distance = np.abs(np.diff(closes)).sum()
        cutoff = max(item.ts_avail for item in window)
        scores[cutoff] = abs(closes[-1] - closes[0]) / distance if distance else 0.0
    return scores


def adjusted_provider(base, covariances, efficiencies, use_vol, use_efficiency):
    def propose(day, current):
        weights = base(day, current)
        if use_efficiency:
            weights = {
                s: value * (0.5 + 0.5 * efficiencies[s].get(day, 1.0))
                if s != "XAUTUSDT" else value
                for s, value in weights.items()
            }
        if use_vol:
            names, covariance = covariances[day]
            vector = np.array([weights.get(s, 0.0) for s in names])
            vol = np.sqrt(max(0.0, vector @ covariance @ vector) * 365 / 20)
            if vol > 0.12:
                weights = {s: value * 0.12 / vol for s, value in weights.items()}
        return weights

    return propose


def reset_windows():
    records = pd.read_csv(OUT / "metals_holdings_caps.csv")
    calendar = records[records.window.str.match(r"^(1m|3m|6m)-")]
    for row in calendar.drop_duplicates("window").itertuples():
        yield row.window, pd.Timestamp(row.start, tz="UTC"), pd.Timestamp(row.end, tz="UTC")


def main():
    cutoff = datetime(2026, 11, 28, tzinfo=UTC)
    start = datetime(2025, 7, 1, tzinfo=UTC)
    symbols = engine.BASE_13_SYMBOLS
    with closing(engine.open_readonly_market_db(ROOT / "data/live/market.db")) as db:
        with engine.readonly_snapshot(db):
            panel = {s: engine.load_keyed_candles(db, s, "1d", as_of=cutoff) for s in symbols}
            caps = engine._load_opening_capacity(db, cutoff)
    targets, _, _ = engine.build_frozen_slow_targets(panel)
    dates = sorted(day for day in targets if start <= day < cutoff)
    returns = build_dated_returns_index(panel, symbols)
    covariances = {
        day: (symbols, build_pairwise_horizon_cov(returns, symbols, day))
        for day in dates
    }
    efficiencies = {s: efficiency_by_day(panel[s]) for s in symbols}
    receipts = []
    paths = []
    resets = []
    for bp in (16, 40, 65):
        policy = replace(engine.SlowCorePolicy(), leg_fee_rate=bp / 10_000)
        base = engine.build_target_provider(panel, dates, policy)
        for label, vol, er in (("reference", False, False), ("volatility", True, False),
                               ("efficiency", False, True), ("combined", True, True)):
            provider = adjusted_provider(base, covariances, efficiencies, vol, er)
            result = engine._simulate_reference_arm(
                panel, targets, dates, arm_name="REFERENCE_SPOT_V1", policy=policy,
                target_provider=provider, include_nav=True, fill_limits=caps,
                enforce_holdings_caps=True, starting_cash=Decimal(1000),
            )
            row = dict(bp=bp, arm=label, ret_pct=result["ret_pct"],
                       max_dd_pct=result["max_dd_pct"], fills=result["fills"])
            print(row, flush=True)
            receipts.append(row)
            if bp in (40, 65) and label in ("reference", "combined"):
                for name, first, last in reset_windows():
                    subset = [day for day in dates if first <= day <= last]
                    run = engine._simulate_reference_arm(
                        panel, targets, subset, arm_name="REFERENCE_SPOT_V1", policy=policy,
                        target_provider=provider, fill_limits=caps, enforce_holdings_caps=True,
                        starting_cash=Decimal(1000),
                    )
                    resets.append(dict(bp=bp, arm=label, window=name, days=len(subset),
                                       ret_pct=run["ret_pct"], max_dd_pct=run["max_dd_pct"],
                                       fills=run["fills"]))
            paths.extend(dict(bp=bp, arm=label, date=day, nav=nav)
                         for day, nav in result["daily_nav"].items())
    pd.DataFrame(receipts).to_csv(OUT / "volatility_efficiency_summary.csv", index=False)
    pd.DataFrame(resets).to_csv(OUT / "volatility_efficiency_resets.csv", index=False)
    pd.DataFrame(paths).to_csv(OUT / "volatility_efficiency_daily.csv", index=False)


if __name__ == "__main__":
    main()
