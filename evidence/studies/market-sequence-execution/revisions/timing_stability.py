"""Use whole-day resampling to vet learned timing actions on later tapes."""

import argparse
import json
from pathlib import Path

import numpy as np
from binance_bars import epoch
from order_timing import STEPS, Parents, immediate
from receipts import digest
from replay import PRIMARY, STEP, STRESS

from .rl_revision import BASELINE, learn_timing, order_policy_at, parent_subset

DAY = 86400
MIN_AGREEMENT = 0.75


def stable_timing(parents):
    base, _ = learn_timing(parents)
    days = parents.t // DAY
    unique = np.unique(days)
    if len(unique) < 3:
        raise ValueError("At least three development days are needed")
    refits = np.stack(
        [learn_timing(parent_subset(parents, days != day))[0] for day in unique]
    )
    agreements = (refits == base).mean(axis=0)
    stable = np.where(agreements >= MIN_AGREEMENT, base, BASELINE)
    return (
        base,
        stable,
        {
            "fit_days": len(unique),
            "base_overrides": int((base != BASELINE).sum()),
            "stable_overrides": int((stable != BASELINE).sum()),
        },
    )


def metrics(score, candidate, control):
    change_cost = candidate["cost_bps"] - control["cost_bps"]
    change_completion = candidate["completion"] - control["completion"]
    return {
        "parent_orders": len(score.t),
        "mean_cost_bps": float(candidate["cost_bps"].mean()),
        "mean_completion_pct": float(100 * candidate["completion"].mean()),
        "delta_mean_cost_bps": float(change_cost.mean()),
        "delta_completion_points": float(100 * change_completion.mean()),
        "daily_deltas": [
            {
                "utc_day": int(day),
                "orders": int(group.sum()),
                "cost_bps": float(change_cost[group].mean()),
                "completion_points": float(100 * change_completion[group].mean()),
            }
            for day in np.unique(score.t // DAY)
            if (group := score.t // DAY == day).any()
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    fit_path, validate_path = (
        args.base / name for name in ("train.npz", "validation.npz")
    )
    fit = Parents(fit_path)
    cases = []
    for boundary, path in (("2026-11-28", fit_path), ("2026-11-30", validate_path)):
        origin = epoch(boundary)
        history = parent_subset(fit, fit.t + STEPS * STEP < origin)
        base, stable, support = stable_timing(history)
        scenarios = {}
        for scenario, friction in (("primary", PRIMARY), ("stress", STRESS)):
            parents = Parents(path, friction)
            score = parent_subset(parents, parents.t >= origin)
            control = score.simulate(immediate)
            scenarios[scenario] = {
                name: metrics(score, score.simulate(rule), control)
                for name, rule in (
                    ("immediate", immediate),
                    ("full_timing", order_policy_at(base)),
                    ("stable_timing", order_policy_at(stable)),
                )
            }
        cases.append(
            {
                "score_origin": boundary,
                "fit_last_outcome_utc": int(history.t.max()) + STEPS * STEP,
                "support": support,
                "scenarios": scenarios,
            }
        )
    args.out.write_text(
        json.dumps(
            {
                "scope": "development simulator, leave-one-day-out retraining stability",
                "inputs": {
                    path.name: digest(path) for path in (fit_path, validate_path)
                },
                "minimum_agreement": MIN_AGREEMENT,
                "folds": cases,
            },
            indent=2,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
