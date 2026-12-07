"""Compare random-row, random-window and forward fits on identical score rows."""

import argparse
import json
from pathlib import Path

import numpy as np
from binance_bars import STEP, epoch
from long_window import HORIZON, SEQUENCE
from receipts import digest
from sklearn.ensemble import HistGradientBoostingRegressor

from .data import load_development, summaries

DAY = 86400
LOOKBACK = (SEQUENCE + HORIZON) * STEP
LABEL_LAG = (HORIZON + 2) * STEP
WINDOW_DAYS = 7
COUNT = 1400


def overlaps(decisions, score):
    """Audit the closed interval covering each raw input stack and target."""
    starts = np.sort(score - LOOKBACK)
    ends = np.sort(score + LABEL_LAG)
    begin = decisions - LOOKBACK
    finish = decisions + LABEL_LAG
    return np.searchsorted(starts, finish, side="right") > np.searchsorted(ends, begin)


def draw_splits(times, start, rng):
    end = start + WINDOW_DAYS * DAY
    same_window = (times >= start) & (times < end)
    inside = np.flatnonzero(same_window)
    if not len(inside):
        raise ValueError("Empty score window")
    score = np.sort(rng.choice(inside, size=int(0.4 * len(inside)), replace=False))
    available = (times >= start - 42 * DAY) & (times < end + 42 * DAY)
    released = times + LABEL_LAG < start - LOOKBACK
    possible = {
        "random_rows": available.copy(),
        "whole_window": available & ~same_window,
        "purged_window": available & ~same_window & ~overlaps(times, times[inside]),
        "strictly_prior": available & released,
    }
    possible["random_rows"][score] = False
    count = min(COUNT, *(int(mask.sum()) for mask in possible.values()))
    if count < COUNT:
        raise ValueError(f"Only {count} matched fit rows")
    return score, {
        name: rng.choice(np.flatnonzero(mask), size=count, replace=False)
        for name, mask in possible.items()
    }


def residual_correlation(times, symbols, residual):
    earlier, later = [], []
    for symbol in np.unique(symbols):
        indices = np.flatnonzero(symbols == symbol)
        indices = indices[np.argsort(times[indices])]
        first = indices[:-1][np.diff(times[indices]) == 1800]
        second = indices[1:][np.diff(times[indices]) == 1800]
        earlier.extend(residual[first])
        later.extend(residual[second])
    return len(earlier), float(np.corrcoef(earlier, later)[0, 1]) if len(
        earlier
    ) > 1 else None


def audit_window(times, inputs, targets, symbols, start, rng):
    score, train_groups = draw_splits(times, start, rng)
    before, after = times[score].min(), times[score].max()
    y = targets[score]
    arms = {}
    for name, fit in train_groups.items():
        model = HistGradientBoostingRegressor(
            max_iter=80,
            max_leaf_nodes=15,
            min_samples_leaf=40,
            l2_regularization=2,
            early_stopping=False,
            random_state=42,
        ).fit(inputs[fit], targets[fit])
        estimate = model.predict(inputs[score])
        residual = y - estimate
        pairs, correlation = residual_correlation(
            times[score], symbols[score], residual
        )
        arms[name] = {
            "fit_rows": len(fit),
            "mae_bps": float(np.abs(residual).mean()),
            "median_mae_bps": float(np.abs(y - np.median(targets[fit])).mean()),
            "fit_rows_after_first_score": int(np.count_nonzero(times[fit] > before)),
            "fit_rows_after_last_score": int(np.count_nonzero(times[fit] > after)),
            "fit_rows_sharing_score_timestamp": int(
                np.isin(times[fit], times[score]).sum()
            ),
            "fit_rows_intersecting_score_information": int(
                overlaps(times[fit], times[score]).sum()
            ),
            "adjacent_score_pairs": pairs,
            "residual_correlation_at_30m": correlation,
        }
    return {"start_utc": start, "scored_rows": len(score), "arms": arms}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    source, data = load_development(args.base, 1800)
    use = np.isfinite(data["y"])
    inputs = summaries(data["raw"][use])
    times, targets, symbols = (data[key][use] for key in ("decision", "y", "symbol"))
    rng = np.random.default_rng(20261207)
    starts = [
        epoch(f"2023-{month:02d}-01") + int(rng.integers(0, 21)) * DAY
        for month in range(3, 12)
    ]
    windows = [
        audit_window(times, inputs, targets, symbols, start, rng) for start in starts
    ]
    args.out.write_text(
        json.dumps(
            {
                "scope": "split sensitivity on matched retrospective score rows, no strategy P&L",
                "source_manifest_sha256": digest(source),
                "raw_lookback_seconds": LOOKBACK,
                "label_availability_lag_seconds": LABEL_LAG,
                "windows": windows,
            },
            indent=2,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
