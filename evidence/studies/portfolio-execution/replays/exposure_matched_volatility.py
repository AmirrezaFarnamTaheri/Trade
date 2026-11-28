"""Long-history test of the combined paper challenger against equal realized gross."""
import csv
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from statistics import mean
from unittest.mock import patch

from replay_paths import OUT, ROOT
from volatility_efficiency_replay import adjusted_provider, efficiency_by_day

from gym.domain.covariance_models import build_dated_returns_index, build_pairwise_horizon_cov
from gym.services import promoted_portfolio as engine
from gym.services.portfolio_engine import HistoricalPortfolioLedger

START = datetime(2022, 1, 1, tzinfo=UTC)
TRAIN_END = datetime(2024, 7, 1, tzinfo=UTC)
END = datetime(2026, 11, 28, tzinfo=UTC)


def run(panel, targets, dates, policy, provider, gross_scale=1):
    gross = []
    original = HistoricalPortfolioLedger.rebalance_to_targets

    def observe(ledger, at, weights, prices, **kwargs):
        fills = original(ledger, at, weights, prices, **kwargs)
        nav = ledger.mark_nav(prices)
        gross.append(float(1 - ledger.cash / nav))
        return fills

    with patch.object(HistoricalPortfolioLedger, "rebalance_to_targets", observe):
        receipt = engine._simulate_reference_arm(
            panel, targets, dates, arm_name="REFERENCE_SPOT_V1", policy=policy,
            target_provider=provider, exposure_scale=gross_scale, enforce_holdings_caps=True,
            starting_cash=Decimal(1000),
        )
    return receipt, mean(gross)


def main():
    symbols = engine.BASE_13_SYMBOLS
    with closing(engine.open_readonly_market_db(ROOT / "data/live/market.db")) as db:
        with engine.readonly_snapshot(db):
            panel = {s: engine.load_keyed_candles(db, s, "1d", as_of=END) for s in symbols}
    targets, _, _ = engine.build_frozen_slow_targets(panel)
    dates = sorted(t for t in targets if START <= t < END)
    calibration = [t for t in dates if t < TRAIN_END]
    validation = [t for t in dates if t >= TRAIN_END]
    index = build_dated_returns_index(panel, symbols)
    covariances = {t: (symbols, build_pairwise_horizon_cov(index, symbols, t)) for t in dates}
    efficiencies = {s: efficiency_by_day(panel[s]) for s in symbols}
    rows = []
    for bp in (40, 65):
        policy = replace(engine.SlowCorePolicy(), leg_fee_rate=bp / 10000)
        base = engine.build_target_provider(panel, dates, policy)
        challenger = adjusted_provider(base, covariances, efficiencies, True, True)
        _, goal = run(panel, targets, calibration, policy, challenger)
        # The static scalar is selected using calibration gross exposure only.
        probes = []
        for scale in (.35, .45, .55, .65, .75, .85, .95):
            _, gross = run(panel, targets, calibration, policy, base, scale)
            probes.append((abs(gross - goal), scale))
        _, scalar = min(probes)
        for sample, span in (("calibration", calibration), ("validation", validation), ("continuous", dates)):
            for name, provider, scale in (("reference", base, 1), ("static", base, scalar),
                                           ("vol_er", challenger, 1)):
                result, mean_gross = run(panel, targets, span, policy, provider, scale)
                row = dict(bp=bp, sample=sample, arm=name, days=result["days"], gross=mean_gross,
                           scale=scale, ret_pct=result["ret_pct"], max_dd_pct=result["max_dd_pct"],
                           fills=result["fills"])
                print(row, flush=True)
                rows.append(row)
    with (OUT / "exposure_matched_volatility.csv").open("w", encoding="utf8", newline="") as file:
        writer = csv.DictWriter(file, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
