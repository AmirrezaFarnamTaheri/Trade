"""Hindsight bounds only. No fitted cutoffs leave this script."""

import csv
import json

import numpy as np
from frontier_fit import MODELS
from frontier_sources import BASE
from lift_predict import DIR, eligible
from opportunity_study import FOLDS, OUT


def oracle(p, y):
    # Sort high to low, then evaluate whole ties. Include zero alerts.
    n = len(y)
    order = np.argsort(-p, axis=0)
    scores = np.take_along_axis(p, order, axis=0)
    tp = y[order].cumsum(axis=0)
    count = np.arange(1, n + 1)[:, None]
    end = np.vstack([scores[:-1] != scores[1:], np.ones(p.shape[1], bool)])
    positives = y.sum()
    acc = np.where(end, 1 - (positives + count - 2 * tp) / n, 0)
    f1 = np.where(end, 2 * tp / (count + positives), 0)
    return np.maximum(1 - positives / n, acc.max(0)), f1.max(0)


def run():
    cells = eligible()
    rows = []
    for fold in FOLDS:
        for v, s, u, h, path in json.loads((DIR / f"index-{fold}.json").read_text()):
            with np.load(DIR / path) as ref, np.load(BASE / path) as f:
                t, r, p = ref["t"], ref["r"], f["p"]
            for c, n in cells[fold, v, s, u, h].items():
                m = (t % c == 0) & np.isfinite(r)
                assert m.sum() == n
                a, f1 = oracle(p[m], r[m] > 0.01)
                rows.append([*a, *f1])
    a = np.asarray(rows)
    assert len(a) == 14019
    k = len(MODELS)
    with (OUT / "frontier-bounds.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["model", "oracle_accuracy", "oracle_f1"])
        for j, name in enumerate(MODELS):
            writer.writerow([name, a[:, j].mean(), a[:, k + j].mean()])
        writer.writerow(
            ["choose_model_per_cell", a[:, :k].max(1).mean(), a[:, k:].max(1).mean()]
        )


if __name__ == "__main__":
    run()
