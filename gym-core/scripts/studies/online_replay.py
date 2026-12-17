"""Paired evaluation of updated models and position ranks."""

import csv
import json
from collections import defaultdict

import numpy as np
from frontier_bounds import oracle
from lift_predict import DIR, eligible
from lift_replay import economic, quota, rotate, score
from loss_replay import cost_rules
from online_fit import NAMES, STORE
from opportunity_study import FOLDS, OUT, books, universe


def run():
    for fold in FOLDS:
        for *_, path in json.loads((DIR / f"index-{fold}.json").read_text()):
            if not (STORE / path).is_file():
                raise FileNotFoundError(
                    f"Finish online_fit before replay. Missing {path}"
                )
    cells = eligible()
    cases = universe()
    book = books()
    fields = ["fold", "venue", "symbol", "clock", "horizon"]
    with (
        (OUT / "online-scores.csv").open("w", newline="") as sf,
        (OUT / "online-orders.csv").open("w", newline="") as ef,
        (OUT / "online-ceilings.csv").open("w", newline="") as of,
    ):
        sw, ew, ow = [csv.writer(x, lineterminator="\n") for x in (sf, ef, of)]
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
        ow.writerow([*fields, "accuracy", "f1"])
        for fold in FOLDS:
            bundles = defaultdict(list)
            for v, s, u, h, path in json.loads(
                (DIR / f"index-{fold}.json").read_text()
            ):
                bundles[v, h].append((s, u, path))
            for (v, h), items in sorted(bundles.items()):
                data = defaultdict(list)
                for s, u, path in sorted(items):
                    with np.load(DIR / path) as ref, np.load(STORE / path) as f:
                        t, r, p = ref["t"], ref["r"], f["p"]
                    for c, n in cells[fold, v, s, u, h].items():
                        j = t % c == 0
                        assert np.isfinite(r[j]).sum() == n
                        data[c].append((s, u, t[j], r[j], p[j]))
                for c, panel in data.items():
                    mat = np.full((len(panel), 1440 // c, len(NAMES)), np.nan)
                    for i, (_, _, t, _, p) in enumerate(panel):
                        mat[i, (t - fold * 24) // c] = p
                    ranked = quota(mat)
                    for i, (s, u, t, r, p) in enumerate(panel):
                        flags = ranked[i, (t - fold * 24) // c]
                        key = (fold, v, s, c, h)
                        signals = {
                            f"{name}_{level}": (j, p[:, j] > level / 100)
                            for j, name in enumerate(NAMES)
                            for level in (35, 50)
                        }
                        positions = {
                            name: (j, flags[:, j]) for j, name in enumerate(NAMES)
                        }
                        score(sw, ("full", *key), r, p, signals, np.ones(len(t), bool))
                        score(sw, ("daily", *key), r, p, signals, rotate(t, c))
                        m = np.isfinite(r)
                        acc, f1 = oracle(p[m], r[m] > 0.01)
                        ow.writerow([*key, acc.max(), f1.max()])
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
            print(fold, flush=True)


if __name__ == "__main__":
    run()
