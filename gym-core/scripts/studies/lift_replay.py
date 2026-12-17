"""Full clock and rotating phase diagnostics, with synchronized market quotas."""

import csv
import json
from collections import defaultdict

import numpy as np
from campaign import FOLDS
from campaign_replay import tied_ap
from lift_predict import DIR, NAMES, eligible
from loss_replay import cost_rules, replay
from opportunity_study import OUT, books, round_trip, universe


def quota(scores):
    """Markets x time x methods. Allocate floor(N/5) before inspecting outcomes."""
    valid = np.isfinite(scores)
    k = valid.sum(axis=0) // 5
    ranks = np.argsort(
        np.argsort(-scores, axis=0, kind="stable"), axis=0, kind="stable"
    )
    return valid & (ranks < k[None, :, :])


def rotate(t, c):
    return t % 24 == c * ((5 * (t // 24) + 7) % (24 // c))


def score(writer, key, r, probs, decisions, mask):
    ix = mask & np.isfinite(r)
    y = r[ix] > 0.01
    n = len(y)
    if not n:
        return
    stats = {}
    for policy, (j, signals) in decisions.items():
        if j not in stats:
            p = probs[ix, j]
            stats[j] = np.mean((p - y) ** 2), tied_ap(p, y)
        flag = signals[ix]
        tp = np.count_nonzero(flag & y)
        pos = y.sum()
        count = flag.sum()
        writer.writerow(
            [
                *key,
                policy,
                n,
                pos,
                count,
                tp,
                1 - (pos + count - 2 * tp) / n,
                tp / max(1, count),
                tp / max(1, pos),
                2 * tp / max(1, count + pos),
                *stats[j],
                count / n,
            ]
        )


def economic(writer, key, t, r, decisions, fee_rules, u, book):
    fold, v, s, c, h = key
    inside = t + u + h < (fold + 60) * 24
    paths = {
        name: replay(t, signal & inside, r, h, u)
        for name, (_, signal) in decisions.items()
    }
    for size, (fee, stress) in fee_rules.items():
        for name, ix in paths.items():
            if ix is None:
                writer.writerow([*key, size, name, 0, "", "", "", "", ""])
                continue
            gross = r[ix].sum()
            fills = []
            if v == "nobitex" and s.endswith("USDT"):
                for entry in t[ix] + u:
                    val = round_trip(
                        book.get((s, entry)), book.get((s, entry + h)), size
                    )
                    if val is not None:
                        fills.append(val)
            writer.writerow(
                [
                    *key,
                    size,
                    name,
                    1,
                    len(ix),
                    gross - fee * len(ix),
                    gross - stress * len(ix),
                    len(fills),
                    sum(fills) if fills else "",
                ]
            )


def run(folds=FOLDS):
    cells = eligible()
    cases = universe()
    book = books()
    fields = ["fold", "venue", "symbol", "clock", "horizon"]
    for fold in folds:
        manifest = DIR / f"index-{fold}.json"
        if not manifest.exists():
            raise RuntimeError(f"Missing prediction fold {fold}")
        with np.load(DIR / f"params-{fold}.npz") as f:
            cuts = f["cuts"]
        bundles = defaultdict(list)
        for v, s, u, h, path in json.loads(manifest.read_text()):
            bundles[v, h].append((s, u, path))
        with (
            (OUT / f"lift-scores-{fold}.csv").open("w", newline="") as sf,
            (OUT / f"lift-orders-{fold}.csv").open("w", newline="") as ef,
        ):
            sw = csv.writer(sf, lineterminator="\n")
            ew = csv.writer(ef, lineterminator="\n")
            sw.writerow(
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
                ]
            )
            ew.writerow(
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
                ]
            )
            for (v, h), items in sorted(bundles.items()):
                data = {}
                for s, u, path in sorted(items):
                    with np.load(DIR / path) as f:
                        data[s, u] = (f["t"], f["r"], f["out"])
                for c in (1, 2, 4, 6, 12, 24):
                    keys = [(s, u) for s, u in data if c in cells[fold, v, s, u, h]]
                    if not keys:
                        continue
                    assert len(set(s for s, _ in keys)) == len(keys)
                    matrix = np.full((len(keys), 1440 // c, len(NAMES)), np.nan)
                    for i, k in enumerate(keys):
                        t, _, pred = data[k]
                        sel = t % c == 0
                        matrix[i, (t[sel] - fold * 24) // c] = pred[sel, : len(NAMES)]
                    ranked = quota(matrix)
                    for i, (s, u) in enumerate(keys):
                        times, returns, pred = data[s, u]
                        sel = times % c == 0
                        t, r, p = times[sel], returns[sel], pred[sel]
                        flags = ranked[i, (t - fold * 24) // c]
                        key = (fold, v, s, c, h)
                        rules = cost_rules(cases[v, s], h, c)
                        signals = {}
                        for j, name in enumerate(NAMES):
                            signals[name + "_q80"] = (j, p[:, j] > cuts[0, j])
                            signals[name + "_median"] = (j, p[:, j] > cuts[1, j])
                            signals[name + "_quota"] = (j, flags[:, j])
                        # Use the same fixed 1% hurdle in every classification cell.
                        signals["selective"] = (
                            1,
                            (p[:, 1] > cuts[0, 1])
                            & (p[:, 5] < 0.06)
                            & (p[:, 6] > 0.01),
                        )
                        score(sw, ("full", *key), r, p, signals, np.ones(len(t), bool))
                        score(sw, ("daily", *key), r, p, signals, rotate(t, c))
                        if rules:
                            for size, (fee, stress) in rules.items():
                                # Fixed size costs are known scenario inputs, not future fills.
                                extra = {
                                    "net_return": (1, p[:, 6] > fee),
                                    "stress_select": (
                                        1,
                                        flags[:, 1]
                                        & (p[:, 6] > stress)
                                        & (p[:, 5] < 0.06),
                                    ),
                                }
                                economic(
                                    ew,
                                    key,
                                    t,
                                    r,
                                    {**signals, **extra},
                                    {size: (fee, stress)},
                                    u,
                                    book,
                                )
                print(fold, v, h, flush=True)


if __name__ == "__main__":
    import sys

    run(tuple(map(int, sys.argv[1:])) or FOLDS)
