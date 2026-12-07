"""Expanding-window development diagnostics and paired block uncertainty."""

import argparse
import json
from pathlib import Path

import numpy as np
from adaptive_allocation import (
    CLOCKS,
    CONTROLS,
    COSTS,
    PANELS,
    START_CASH,
    learn,
    replay,
    simulate,
    universe,
)
from binance_bars import STEP, SYMBOLS, epoch
from low_turnover import END, sources
from receipts import check_manifest, digest

ORIGINS = (
    ("2022-01-01", "2022-07-01"),
    ("2022-07-01", "2023-01-01"),
    ("2023-01-01", "2023-07-01"),
    ("2023-07-01", "2024-01-01"),
)
PRIMARY = COSTS["30bp"]


def audit_cutoff(train, score, boundary):
    """A fitted transition is available only after its second arrival clock."""
    mature = max(int(tape["time"][-1]) + STEP for tape in train)
    forecast = min(int(tape["time"][0]) for tape in score)
    if not mature < epoch(boundary) <= forecast:
        raise ValueError(
            f"A transition reaches across the {boundary} validation boundary"
        )
    return {
        "last_training_outcome_utc_seconds": mature,
        "first_validation_decision_utc_seconds": forecast,
        "gap_seconds": forecast - mature,
    }


def walk_forward(base):
    path = base / "bars-development.json"
    source = json.loads(path.read_bytes())
    report = {}
    for cadence in CLOCKS:
        folds = []
        for origin, stop in ORIGINS:
            train = universe(
                base, source, SYMBOLS, "2021-01-01", "2021-07-01", origin, cadence
            )
            valid = universe(base, source, SYMBOLS, "2021-01-01", origin, stop, cadence)
            bounds = audit_cutoff(train, valid, origin)
            trials = {name: replay(valid, name, PRIMARY) for name in CONTROLS[:4]}
            for rate in (1.0, 4.0):
                trials[f"adaptive_blend_{rate:g}"] = replay(
                    valid, "adaptive_blend", PRIMARY, rate=rate
                )
            for support in (20, 50):
                for downside in (0.0, 0.5):
                    action, empirical = learn(train, support, downside)
                    action = np.where(empirical >= support, action, -1)
                    trials[f"offline_rl_{support}_{downside:g}"] = replay(
                        valid, "offline_rl", PRIMARY, table=action
                    )
            folds.append(
                {
                    "origin": origin,
                    "ends_exclusively": stop,
                    "boundary_audit": bounds,
                    "trials": trials,
                    "universe": SYMBOLS,
                    "training_slots_per_asset": len(train[0]["time"]),
                    "scored_slots_per_asset": len(valid[0]["time"]),
                }
            )
        consistency = {}
        for name in folds[0]["trials"]:
            objective = np.asarray(
                [fold["trials"][name]["validation_objective"] for fold in folds]
            )
            returns = np.asarray([fold["trials"][name]["return_pct"] for fold in folds])
            baseline = np.asarray(
                [
                    fold["trials"]["weekly_consensus"]["validation_objective"]
                    for fold in folds
                ]
            )
            consistency[name] = {
                "median_validation_objective": float(np.median(objective)),
                "worst_fold_return_pct": float(returns.min()),
                "positive_folds": int((returns > 0).sum()),
                "folds_beating_weekly_consensus_objective": int(
                    (objective > baseline).sum()
                ),
            }
        report[cadence] = {"folds": folds, "consistency": consistency}
    return {"development_manifest_sha256": digest(path), "clocks": report}


def paired_growth_interval(challenger, control, expected_block, iterations=4000):
    """Resample time blocks of aligned log wealth changes and retain that alignment."""
    if challenger.shape != control.shape or not len(challenger):
        raise ValueError("Both series must share the same nonempty evaluation clock")
    delta = challenger - control
    size = len(delta)
    rng = np.random.default_rng(20261207)
    starts = rng.integers(0, size, size=(size, iterations))
    restarts = rng.random((size, iterations)) < 1 / expected_block
    index = starts[0]
    growth = delta[index].copy()
    for offset in range(1, size):
        index = np.where(restarts[offset], starts[offset], (index + 1) % size)
        growth += delta[index]
    return {
        "relative_terminal_wealth_pct": float(100 * np.expm1(delta.sum())),
        "paired_95pct_interval": (
            100 * np.expm1(np.quantile(growth, [0.025, 0.975]))
        ).tolist(),
    }


def log_growth(tapes, method, **config):
    end = np.sum(
        [simulate(tape, method, PRIMARY, **config)[0] for tape in tapes], axis=0
    )
    portfolio = np.r_[START_CASH * len(tapes), end]
    return np.diff(np.log(portfolio))


def paired_historical(base, work):
    frozen = check_manifest(work, "adaptive", Path(__file__).parent)
    manifest, receipts = sources(base)
    extra = base / "bars-adaptive-assets.json"
    manifest.update(json.loads(extra.read_bytes()))
    receipts[extra.stem] = digest(extra)
    results = {}
    for label, assets in PANELS.items():
        tapes = universe(
            base, manifest, assets, "2023-01-01", "2024-01-01", END, "weekly"
        )
        # Compare the selected blend with its equal-weight control and with the trend reference.
        blend = log_growth(
            tapes,
            "adaptive_blend",
            rate=frozen["configuration"]["weekly"]["blend"]["rate"],
        )
        equal = log_growth(tapes, "equal_blend")
        consensus = log_growth(tapes, "weekly_consensus")
        results[label] = {
            "weeks": len(blend),
            "adaptive_vs_equal": {
                str(length): paired_growth_interval(blend, equal, length)
                for length in (4, 8)
            },
            "adaptive_vs_weekly_consensus": {
                str(length): paired_growth_interval(blend, consensus, length)
                for length in (4, 8)
            },
        }
    return {
        "manifests": receipts,
        "frozen_sha256": digest(work / "adaptive-frozen.json"),
        "panels": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    results = {
        "development_expanding_folds": walk_forward(args.base),
        "fixed_historical_comparisons_descriptive_only": paired_historical(
            args.base, args.work
        ),
        "analysis_source_sha256": digest(Path(__file__)),
    }
    args.out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
