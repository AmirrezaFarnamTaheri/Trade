"""Compare the 100k capacity challenger against a static exposure control."""
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

from capacity_bounded_optimizer import END, START, expected_capacity, run, write_rows
from replay_paths import ROOT

from gym.services import promoted_portfolio as engine


def main():
    with closing(engine.open_readonly_market_db(ROOT/"data/live/market.db")) as db:
        with engine.readonly_snapshot(db):
            panel = {s: engine.load_keyed_candles(db, s, "1d", as_of=END)
                     for s in engine.BASE_13_SYMBOLS}
            actual = engine._load_opening_capacity(db, END)
    targets, _, _ = engine.build_frozen_slow_targets(panel)
    dates = sorted(t for t in targets if START <= t < END)
    expected = expected_capacity(actual, dates)
    split = datetime(2026, 1, 1, tzinfo=UTC)
    train = [t for t in dates if t < split]
    validation = [t for t in dates if t >= split]
    capital = Decimal(100000)
    policy = replace(engine.SlowCorePolicy(), leg_fee_rate=.004)
    _, _, gross_target = run(panel, targets, train, policy, actual, expected, capital, True)
    probes = []
    for scalar in (.20, .30, .40, .50, .60, .70):
        _, _, exposure = run(panel, targets, train, policy, actual, expected, capital, False,
                             exposure_scale=scalar)
        probes.append((abs(gross_target-exposure), scalar))
    _, scalar = min(probes)
    rows = []
    for sample, span in (("calibration", train), ("later", validation), ("continuous", dates)):
        for arm, bounded, scale in (("reference", False, 1), ("static", False, scalar),
                                     ("bounded", True, 1)):
            r, _, gross = run(panel, targets, span, policy, actual, expected, capital, bounded,
                               exposure_scale=scale)
            row = dict(sample=sample, arm=arm, scale=scale, exposure=gross,
                       **{k: r[k] for k in ("days", "ret_pct", "max_dd_pct", "fills")})
            print(row, flush=True)
            rows.append(row)
    write_rows("capacity_matched_exposure.csv", rows)


if __name__ == "__main__":
    main()
