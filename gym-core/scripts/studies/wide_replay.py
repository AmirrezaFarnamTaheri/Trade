"""Streaming replay across both the dominance grid and the enlarged inventory."""

import csv
from contextlib import ExitStack
from functools import lru_cache

import numpy as np
from lift_replay import economic, rotate, score
from loss_replay import cost_rules
from opportunity_study import CLOCKS, FOLDS, HOURS, OUT, T, books, partition, universe
from scipy.special import expit, logit
from wide_data import BASE, inventory

NAMES = ("two_stage", "basis", "shock", "joint", "global_flow")


@lru_cache(maxsize=1)
def global_flow():
    return np.nan_to_num(np.load(BASE / "flow.npy")).mean(0)


@lru_cache(maxsize=48)
def bars(v, s, u):
    path = BASE / f"{v}-{s}.npz"
    if not path.exists():
        return np.full(len(T), np.nan)
    with np.load(path) as a:
        return a["hourly" if u == 1 else "daily"]


def lag(a, k):
    return np.r_[np.full(k, np.nan), a[:-k]]


def rolling(a, width):
    z = np.r_[0, np.cumsum(a)]
    return z[1:] - z[np.maximum(T + 1 - width, 0)]


def events(v, s, u, p, vol):
    other = bars("wallex" if v == "nobitex" else "nobitex", s, u)
    fx = bars("wallex", "USDTTMN", u)
    parity = (
        bars(v, s[:-3] + "USDT", u) * fx
        if s.endswith("TMN")
        else bars(v, s[:-4] + "TMN", u) / fx
    )
    gap = np.log(other / p)
    parity_gap = np.log(parity / p)
    basis = (np.nan_to_num(gap) + np.nan_to_num(parity_gap)) / (
        np.isfinite(gap).astype(int) + np.isfinite(parity_gap)
    ).clip(1)
    ret = np.log(p / lag(p, u))
    rms = np.sqrt(
        rolling(np.nan_to_num(ret) ** 2, 168) / rolling(np.isfinite(ret), 168).clip(1)
    ).clip(0.0005)
    z = np.nan_to_num(ret / rms)
    burst = np.nan_to_num(vol / lag(vol, 24)) > 3
    shock = (np.abs(z) > 2) | burst
    return (
        (basis / rms).clip(-2, 2),
        z.clip(-3, 3),
        shock,
        np.isfinite(gap) | np.isfinite(parity_gap),
    )


def forecast(p, u, h, features):
    basis, z, shock, observed = features
    r = lag(p, u) / lag(p, h + u) - 1
    effective = h / u
    n = rolling(np.isfinite(r), 1440) / effective
    moves = rolling(abs(r) > 0.01, 1440) / effective
    ups = rolling(r > 0.01, 1440) / effective
    prob = (moves + 3) / (n + 5)
    direction = (ups + 1) / (moves + 2)
    hit = expit(logit(prob) + 0.6 * shock)
    adjusted = expit(logit(direction) + 0.45 * basis)
    return np.column_stack(
        [
            prob * direction,
            prob * adjusted,
            hit * expit(logit(direction) - 0.18 * z * shock),
            hit * expit(logit(direction) + 0.45 * basis - 0.18 * z * shock),
            hit
            * expit(
                logit(direction) + 0.45 * basis - 0.18 * z * shock + 0.5 * global_flow()
            ),
        ]
    )


def run():
    grid, pairs = inventory()
    cases = universe()
    book = books()
    fields = ["fold", "venue", "symbol", "clock", "horizon"]
    with ExitStack() as stack:

        def writer(name, header):
            f = stack.enter_context((OUT / f"wide-{name}.csv").open("w", newline=""))
            w = csv.writer(f, lineterminator="\n")
            w.writerow(header)
            return w

        sw = writer(
            "scores",
            [
                "schedule",
                *fields,
                "policy",
                "n",
                "positive",
                "alerts",
                "tp",
                "accuracy",
                "precision",
                "recall",
                "f1",
                "brier",
                "ap",
                "rate",
            ],
        )
        cw = writer(
            "coverage",
            [
                *fields,
                "source",
                "train",
                "validation",
                "test",
                "status",
                "basis",
                "shock",
            ],
        )
        ew = writer(
            "orders",
            [
                *fields,
                "size",
                "policy",
                "complete",
                "trades",
                "net",
                "stress",
                "depth",
                "depth_net",
            ],
        )
        for i, (v, s) in enumerate(sorted(pairs)):
            seen = set()
            with np.load(BASE / f"{v}-{s}.npz") as f:
                volume = f["volume"]
            for u in (1, 24):
                p = bars(v, s, u)
                if np.isfinite(p).sum() < 45:
                    continue
                features = events(v, s, u, p, volume if u == 1 else p * np.nan)
                for h in HOURS:
                    if h < u:
                        continue
                    a = T[336 : len(T) - u - h : u]
                    a = a[np.isfinite(p[a] + p[a - 24] + p[a - 168])]
                    r = p[a + u + h] / p[a + u] - 1
                    ok = np.isfinite(r)
                    if not ok.any():
                        continue
                    probs = forecast(p, u, h, features)
                    for fold in FOLDS:
                        masks = partition(a, u + h, fold)
                        for c in CLOCKS:
                            key = (fold, v, s, c, h)
                            if c < u or key in seen:
                                continue
                            aligned = a % c == 0
                            counts = [np.count_nonzero(aligned & ok & m) for m in masks]
                            if any(
                                n * c < days * 24
                                for n, days in zip(counts, (30, 5, 10), strict=True)
                            ):
                                continue
                            seen.add(key)
                            ix = aligned & masks[2]
                            t = a[ix]
                            y = r[ix]
                            pred = probs[t]
                            valid = np.isfinite(y)
                            cw.writerow(
                                [
                                    *key,
                                    u,
                                    *counts,
                                    "tested",
                                    features[3][t[valid]].sum(),
                                    features[2][t[valid]].sum(),
                                ]
                            )
                            signals = {
                                name: (j, pred[:, j] > 0.35)
                                for j, name in enumerate(NAMES)
                            }
                            score(sw, ("full", *key), y, pred, signals, valid)
                            if (v, s) in cases:
                                score(
                                    sw, ("daily", *key), y, pred, signals, rotate(t, c)
                                )
                                rules = cost_rules(cases[v, s], h, c)
                                actions = {
                                    name: (j, m & features[2][t])
                                    for name, (j, m) in signals.items()
                                }
                                economic(ew, key, t, y, actions, rules, u, book)
            for fold in FOLDS:
                for c in CLOCKS:
                    for h in HOURS:
                        key = (fold, v, s, c, h)
                        if key not in seen:
                            cw.writerow([*key, "", "", "", "", "insufficient", "", ""])
            if i % 100 == 0:
                print(i, v, s, len(seen), flush=True)


if __name__ == "__main__":
    run()
