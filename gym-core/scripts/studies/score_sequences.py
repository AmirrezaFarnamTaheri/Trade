"""Evaluate the research-only annual predictions from sequence_challenge.py."""

from __future__ import annotations

import csv

import numpy as np
from sequence_challenge import ARMS as CORE
from sequence_challenge import DATA, EXTRA, OUT, SEEDS
from sklearn.metrics import average_precision_score

ARMS = CORE + EXTRA
BASE = ("persistence", "blend", "linear", "tree")
PAIRS = (
    ("lstm", "gru"),
    ("lstm2", "gru2"),
    ("lstm2", "lstm"),
    ("gru2", "gru"),
    ("gru_mix", "gru"),
    ("cnn_gru", "gru"),
    ("cnn_gru_offset", "linear"),
    ("lstm", "gru19"),
    ("cnn_lstm", "cnn_gru"),
    ("cnn_lstm_offset", "cnn_gru_offset"),
    ("gru", "gru_adam"),
    ("linear", "gru"),
    ("linear", "lstm"),
    ("linear", "tree"),
    ("gru2", "linear"),
    ("cnn_gru", "linear"),
    ("lstm2", "linear"),
    ("cnn_lstm", "linear"),
    ("linear", "persistence"),
    ("gru2", "persistence"),
    ("cnn_gru", "persistence"),
    *((arm, "blend") for arm in ("linear", "tree", *ARMS)),
)
FIXED = "validation80"


def sigmoid(a):
    return 1 / (1 + np.exp(-np.clip(a, -40, 40)))


def scores(y, alarm, z, temperature):
    y = y.astype(bool)
    tp = int((alarm & y).sum())
    fp = int((alarm & ~y).sum())
    fn = int((~alarm & y).sum())
    return dict(
        n=len(y),
        positive=int(y.sum()),
        alerts=int(alarm.sum()),
        tp=tp,
        fp=fp,
        fn=fn,
        accuracy=1 - (fp + fn) / len(y),
        precision=tp / max(tp + fp, 1),
        recall=tp / max(tp + fn, 1),
        f1=2 * tp / max(2 * tp + fp + fn, 1),
        alert_rate=alarm.mean(),
        ap=average_precision_score(y, z) if y.any() else np.nan,
        brier=((sigmoid(z) - y) ** 2).mean() if temperature else np.nan,
        calibrated_brier=((sigmoid(z / temperature) - y) ** 2).mean()
        if temperature
        else np.nan,
    )


def temperature_fit(z, y):
    # Positive scaling preserves ranking and the quantile-based alert set.
    grid = np.geomspace(0.5, 2, 41)
    q = z[:, None] / grid
    return grid[np.mean(np.logaddexp(0, q) - y[:, None] * q, axis=0).argmin()]


def rolling_alarm(history, test):
    past = np.r_[history[-120:], test]
    if len(history) < 120:
        raise ValueError("Need 120 prior scores")
    windows = np.lib.stride_tricks.sliding_window_view(past, 120)[:-1]
    return test > np.quantile(windows, 0.8, axis=1)


def paired(matrices, year_sizes, block, reps=2000, comparisons=None):
    """Resample the same blocks of dates across assets and models within each year."""
    rng = np.random.default_rng(20261217)
    y = matrices["y"]
    weights = []
    for n in year_sizes:
        starts = rng.integers(n, size=(reps, (n + block - 1) // block))
        indices = ((starts[:, :, None] + np.arange(block)) % n).reshape(reps, -1)[:, :n]
        weights.append(
            np.array([np.bincount(ix, minlength=n) for ix in indices], float)
        )
    bounds = np.r_[0, np.cumsum(year_sizes)]
    if bounds[-1] != len(y):
        raise ValueError("Inconsistent year boundaries")
    result = {}
    for arm, a in matrices.items():
        if arm == "y":
            continue

        def macro_f1(tp, denom):
            return (2 * tp / np.maximum(denom, 1)).mean(axis=-1)

        observed, sampled = [], []
        for w, lo, hi in zip(weights, bounds[:-1], bounds[1:], strict=True):
            tp = a[lo:hi] * y[lo:hi]
            denom = a[lo:hi] + y[lo:hi]
            observed.append(macro_f1(tp.sum(0), denom.sum(0)))
            sampled.append(macro_f1(w @ tp, w @ denom))
        result[arm] = (np.mean(observed), np.mean(sampled, axis=0))
    for a, b in PAIRS if comparisons is None else comparisons:
        delta = result[a][1] - result[b][1]
        lower, upper = np.quantile(delta, [0.025, 0.975])
        yield dict(
            first=a,
            second=b,
            block_days=block,
            delta_f1=result[a][0] - result[b][0],
            lower=lower,
            upper=upper,
        )


def write(name, rows):
    with (OUT / f"sequence-{name}.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    k: round(float(v), 7) if isinstance(v, (float, np.floating)) else v
                    for k, v in row.items()
                }
            )


def evaluate(years):
    details = []
    timings = []
    summary = []
    paired_rows = []
    panels = {p: {} for p in (FIXED, "trailing120")}
    local = {}
    year_sizes = []
    for year in years:
        with np.load(DATA / "research/sequence-challenge" / f"{year}.npz") as f:
            data = dict(f)
        with np.load(DATA / "research/sequence-challenge" / f"{year}-extra.npz") as f:
            for k in f.files:
                if k in data and not np.array_equal(data[k], f[k]):
                    raise ValueError(f"{year} input or baseline differs: {k}")
                data[k] = f[k]
        n = int(data["validation"])
        y, v, s, d = (data[k] for k in ("y", "v", "s", "d"))
        names = np.unique(s[v == "binance"])
        dates = np.unique(d[n:][v[n:] == "binance"])
        if any(
            not np.array_equal(d[n:][(v[n:] == "binance") & (s[n:] == b)], dates)
            for b in names
        ):
            raise ValueError("Unbalanced reference panel")
        year_sizes.append(len(dates))
        arms = {name: data[name] for name in BASE}
        for name in ARMS:
            samples = []
            for seed, (count, epoch, seconds, ms) in zip(
                SEEDS, data[name + "_stats"], strict=True
            ):
                key = f"{name}_{seed}"
                arms[key] = data[key]
                samples.append(arms[key])
                timings.append(
                    dict(
                        year=year,
                        model=name,
                        seed=seed,
                        parameters=int(count),
                        selected_epoch=int(epoch),
                        train_seconds=seconds,
                        ms_batch32=ms,
                    )
                )
            arms[name] = np.mean(samples, axis=0)
        for key, z in arms.items():
            cut = np.quantile(z[:n], 0.8)
            temp = temperature_fit(z[:n], y[:n]) if key not in BASE[:2] else None
            for venue in np.unique(v):
                policies = list(panels) if venue == "binance" else [FIXED]
                if key in BASE[:2]:
                    policies.append("native")
                for policy in policies:
                    by_market = []
                    decisions = []
                    labels = []
                    for base in np.unique(s[v == venue]):
                        mask = (v == venue) & (s == base)
                        ix = np.flatnonzero(mask & (np.arange(len(v)) >= n))
                        if not len(ix):
                            continue
                        cutoff = 0 if policy == "native" else cut
                        alert = (
                            z[ix] > cutoff
                            if policy != "trailing120"
                            else rolling_alarm(z[:n][mask[:n]], z[ix])
                        )
                        metrics = scores(y[ix], alert, z[ix], temp)
                        by_market.append(metrics)
                        decisions.append(alert.astype(float))
                        labels.append(y[ix])
                        if key in BASE + ARMS:
                            details.append(
                                dict(
                                    year=year,
                                    venue=venue,
                                    asset=base,
                                    model=key,
                                    policy=policy,
                                    start=str(d[ix[0]]),
                                    end=str(d[ix[-1]]),
                                    cut=cutoff if policy != "trailing120" else "",
                                    temperature=temp,
                                    **metrics,
                                )
                            )
                    if key in BASE + ARMS and policy in panels:
                        table = (
                            panels[policy]
                            if venue == "binance"
                            else local.setdefault(venue, {})
                        )
                        table.setdefault(key, []).append(np.stack(decisions, axis=1))
                        if key == BASE[0]:
                            table.setdefault("y", []).append(np.stack(labels, axis=1))
                    record = dict(
                        year=year,
                        venue=venue,
                        model=key,
                        policy=policy,
                        markets=len(by_market),
                    )
                    for metric in by_market[0]:
                        vals = np.array([r[metric] for r in by_market])
                        record[metric] = (
                            int(vals.sum())
                            if metric in ("n", "positive", "alerts", "tp", "fp", "fn")
                            else np.nanmean(vals)
                            if np.isfinite(vals).any()
                            else np.nan
                        )
                    summary.append(record)
    for policy, tables in panels.items():
        matrices = {k: np.vstack(a) for k, a in tables.items()}
        for block in (28, 56):
            paired_rows.extend(
                dict(venue="binance", policy=policy, **r)
                for r in paired(matrices, year_sizes, block)
            )
    for venue, tables in local.items():
        matrices = {k: np.vstack(a) for k, a in tables.items()}
        for block in (28, 56):
            paired_rows.extend(
                dict(venue=venue, policy=FIXED, **r)
                for r in paired(matrices, [len(matrices["y"])], block)
            )
    write("scores", summary)
    write("markets", details)
    write("runtime", timings)
    write("paired", paired_rows)


if __name__ == "__main__":
    evaluate((2024, 2025, 2026))
