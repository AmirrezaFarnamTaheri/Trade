"""Exploratory daily proxies for asymmetric and common volatility. No future interpolation."""

from collections import defaultdict

import numpy as np
from score_sequences import paired, scores, write
from sequence_challenge import DATA, masks, panel
from sklearn.linear_model import LogisticRegression


def additions(d, x, v):
    # No local bar contributes to the reference market factor.
    ref = v == "binance"
    dates, groups = np.unique(d[ref], return_inverse=True)
    by_day = defaultdict(list)
    for group, row in zip(groups, x[ref, -1], strict=True):
        by_day[dates[group]].append(row)
    market = {}
    for day, rows in by_day.items():
        a = np.array(rows)
        market[day + 1] = [np.median(a[:, 7]), np.mean(a[:, 4] > 0), np.median(a[:, 0])]
    common = np.array([market.get(t, [np.nan] * 3) for t in d])
    r = x[:, :, 0]
    asymmetric = np.column_stack(
        [
            np.log1p(np.mean(np.minimum(sign * r[:, -k:], 0) ** 2, axis=1))
            for k in (7, 21)
            for sign in (1, -1)
        ]
    )
    return asymmetric, common


def run():
    d, x, y, v, s = panel()
    # Factor membership may grow with listings, never shrink ahead of a gap.
    # The comparison ends after the last common labeled reference date.
    for symbol in np.unique(s[v == "binance"]):
        days = d[(v == "binance") & (s == symbol)]
        if days[-1] != np.datetime64("2026-10-17") or np.any(
            np.diff(days).astype(int) != 1
        ):
            raise ValueError(f"Discontinuous factor membership: {symbol}")
    signed, common = additions(d, x, v)
    usable = np.isfinite(common).all(1)
    results = []
    tables = defaultdict(lambda: defaultdict(list))
    sizes = defaultdict(list)
    for year in (2024, 2025, 2026):
        train, val, test = masks(d, v, year)
        # Keep training and validation identical to the original panel.
        # Missing lag for the first training date becomes a training-mean feature.
        tr = x[train]
        last = np.clip(
            (x[:, -1] - tr.mean((0, 1))) / np.maximum(tr.std((0, 1)), 1e-6), -6, 6
        )
        for arm, feat in {
            "linear": None,
            "signed": signed,
            "common": common,
            "both": np.c_[signed, common],
        }.items():
            a = last
            if feat is not None:
                z = (feat - np.nanmean(feat[train], 0)) / np.maximum(
                    np.nanstd(feat[train], 0), 1e-6
                )
                a = np.c_[last, np.clip(np.nan_to_num(z), -6, 6)]
            fit = LogisticRegression(C=0.1, max_iter=500).fit(a[train], y[train])
            logits = fit.decision_function(a)
            if arm == "linear":
                with np.load(DATA / "research/sequence-challenge" / f"{year}.npz") as f:
                    np.testing.assert_allclose(
                        np.r_[logits[val], logits[test]], f["linear"], atol=1e-6
                    )
            cut = np.quantile(logits[val], 0.8)
            for venue in np.unique(v[test]):
                keep = test & (v == venue) & usable
                dates = np.unique(d[keep])
                labels = []
                decisions = []
                metrics = []
                for base in np.unique(s[keep]):
                    ix = keep & (s == base)
                    np.testing.assert_array_equal(d[ix], dates)
                    alarm = logits[ix] > cut
                    labels.append(y[ix])
                    decisions.append(alarm.astype(float))
                    metrics.append(scores(y[ix], alarm, logits[ix], 1.0))
                tables[venue][arm].append(np.stack(decisions, 1))
                if arm == "linear":
                    tables[venue]["y"].append(np.stack(labels, 1))
                    sizes[venue].append(len(dates))
                results.append(
                    dict(
                        year=year,
                        venue=venue,
                        model=arm,
                        markets=len(metrics),
                        start=str(dates[0]),
                        end=str(dates[-1]),
                        days=len(dates),
                        **{
                            k: np.mean([r[k] for r in metrics])
                            for k in (
                                "accuracy",
                                "precision",
                                "recall",
                                "f1",
                                "alert_rate",
                                "ap",
                                "brier",
                            )
                        },
                    )
                )
    write("features", results)
    intervals = []
    for venue, parts in tables.items():
        for block in (28, 56):
            m = {k: np.vstack(a) for k, a in parts.items()}
            intervals.extend(
                dict(venue=venue, **r)
                for r in paired(
                    m,
                    sizes[venue],
                    block,
                    comparisons=[(a, "linear") for a in ("signed", "common", "both")],
                )
            )
    write("feature-pairs", intervals)


if __name__ == "__main__":
    run()
