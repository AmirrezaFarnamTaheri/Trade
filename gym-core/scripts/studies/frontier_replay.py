"""Evaluate forecasts separately from scarce position slots."""

import csv
import json
from collections import defaultdict

import numpy as np
from frontier_fit import MODELS
from frontier_sources import BASE
from lift_predict import DIR, eligible
from lift_replay import economic, quota, rotate, score
from loss_replay import cost_rules
from opportunity_study import FOLDS, OUT, books, universe


def diagnostics(t, r, p, w, b, f, delayed):
    valid = np.isfinite(r)
    paired = valid & np.isfinite(delayed)
    flips = (r[paired] > 0.01) != (delayed[paired] > 0.01)
    observed = valid & (b | f)
    return [
        len(t),
        valid.sum(),
        (valid & w.astype(bool)).sum(),
        (valid & b).sum(),
        (valid & f).sum(),
        (np.abs(r - 0.01) <= 0.0025).sum(),
        paired.sum(),
        flips.sum(),
        observed.sum(),
        (
            ((p[observed, -1] - (r[observed] > 0.01)) ** 2)
            - ((p[observed, 4] - (r[observed] > 0.01)) ** 2)
        ).sum(),
        np.count_nonzero((p[observed, -1] > 0.5) != (p[observed, 4] > 0.5)),
    ]


def run(folds):
    cells = eligible()
    cases = universe()
    book = books()
    fields = ["fold", "venue", "symbol", "clock", "horizon"]
    for fold in folds:
        with np.load(BASE / f"cut-{fold}.npz") as f:
            cuts = f["cuts"]
        bundles = defaultdict(list)
        for v, s, u, h, path in json.loads((DIR / f"index-{fold}.json").read_text()):
            bundles[v, h].append((s, u, path))
        with (
            (OUT / f"frontier-scores-{fold}.csv").open("w", newline="") as sf,
            (OUT / f"frontier-orders-{fold}.csv").open("w", newline="") as ef,
            (OUT / f"frontier-quality-{fold}.csv").open("w", newline="") as qf,
        ):
            sw, ew, qw = [csv.writer(x, lineterminator="\n") for x in (sf, ef, qf)]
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
            qw.writerow(
                [
                    *fields,
                    "origins",
                    "scored",
                    "world",
                    "book",
                    "flow",
                    "near",
                    "paired",
                    "flips",
                    "micro_n",
                    "micro_delta",
                    "micro_changes",
                ]
            )
            for (v, h), items in sorted(bundles.items()):
                data = {}
                for s, u, path in sorted(items):
                    with np.load(DIR / path) as ref, np.load(BASE / path) as f:
                        data[s, u] = (
                            ref["t"],
                            ref["r"],
                            f["p"],
                            f["reg"],
                            f["world"],
                            f["book"],
                            f["flow"],
                            f["delayed"],
                        )
                for c in (1, 2, 4, 6, 12, 24):
                    keys = [(s, u) for s, u in data if c in cells[fold, v, s, u, h]]
                    if not keys:
                        continue
                    assert len({s for s, _ in keys}) == len(keys)
                    matrix = np.full((len(keys), 1440 // c, len(MODELS)), np.nan)
                    for i, k in enumerate(keys):
                        t, _, pred, *_ = data[k]
                        sel = t % c == 0
                        matrix[i, (t[sel] - fold * 24) // c] = pred[sel]
                    ranked = quota(matrix)
                    for i, (s, u) in enumerate(keys):
                        raw = data[s, u]
                        sel = raw[0] % c == 0
                        t, r, p, reg, w, b, f, late = [a[sel] for a in raw]
                        flags = ranked[i, (t - fold * 24) // c]
                        key = (fold, v, s, c, h)
                        signals = {}
                        positions = {}
                        for j, name in enumerate(MODELS):
                            signals[name + "_half"] = (j, p[:, j] > 0.5)
                            signals[name + "_adaptive"] = (j, p[:, j] > cuts[reg, j])
                            positions[name] = (j, flags[:, j])
                        score(sw, ("full", *key), r, p, signals, np.ones(len(t), bool))
                        score(sw, ("daily", *key), r, p, signals, rotate(t, c))
                        qw.writerow([*key, *diagnostics(t, r, p, w, b, f, late)])
                        economic(
                            ew,
                            key,
                            t,
                            r,
                            positions,
                            cost_rules(cases[v, s], h, c),
                            u,
                            book,
                        )
                print(fold, v, h, flush=True)


if __name__ == "__main__":
    import sys

    run(tuple(map(int, sys.argv[1:])) or FOLDS)
