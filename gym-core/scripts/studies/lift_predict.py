"""One causal prediction per source bar, reused across eligible clocks."""

import hashlib
import json
from itertools import groupby

import numpy as np
import torch
from campaign import FOLDS, ROOT, Encoder, context, prepare, sequence, transform
from lift_train import DIR, LOSSES, SEEDS
from opportunity_study import OUT, assemble, read, universe
from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
)

NAMES = ("bce", "focal", "hybrid", "compact", "trees")
SMALL = [0, 1, 2, 3, 4, 5, 6, 7, 20, 22, 24, 52, 53, 56, 57]


def key(g):
    return g[0], g[1], g[2]


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def eligible():
    cells = {}
    for row in read("opportunity-coverage.csv"):
        if row["status"] != "tested":
            continue
        k = (
            int(row["fold"]),
            row["venue"],
            row["symbol"],
            int(row["source"]),
            int(row["horizon"]),
        )
        cells.setdefault(k, {})[int(row["clock"])] = int(row["test"])
    return cells


def ensemble(fold):
    models = []
    for loss in LOSSES:
        for seed in SEEDS:
            net = Encoder("gru32", 60)
            net.load_state_dict(
                torch.load(DIR / f"{fold}-{loss}-{seed}.pt", weights_only=True)
            )
            models.append(net.eval())
    return models


def encode(models, a):
    return [net.block(net.project(a))[0][:, -1] for net in models]


def scores(models, hidden, b, feat, trees):
    preds = torch.stack(
        [
            net.head(torch.cat([z, b], 1))[:, 0].sigmoid()
            for net, z in zip(models, hidden, strict=True)
        ]
    )
    pp = preds.reshape(len(LOSSES), len(SEEDS), -1)
    return np.column_stack(
        [
            pp.mean(1).T.numpy(),
            trees[0].predict_proba(b.numpy()[:, SMALL])[:, 1],
            trees[1].predict_proba(feat)[:, 1],
            pp[1].std(0, unbiased=False).numpy(),
            trees[2].predict(b.numpy()[:, SMALL]),
        ]
    )


def fit_controls(tr):
    a, b, y = tr
    x = b.numpy()[:, SMALL]
    full = torch.cat([a.mean(1), b], 1).numpy()
    config = dict(max_iter=60, max_leaf_nodes=9, early_stopping=False, random_state=13)
    return (
        HistGradientBoostingClassifier(**config).fit(x, y[:, 0].numpy()),
        HistGradientBoostingClassifier(**config).fit(full, y[:, 0].numpy()),
        HistGradientBoostingRegressor(**config).fit(
            x, np.clip(y[:, 3].numpy(), -0.3, 0.3)
        ),
    )


@torch.no_grad()
def run():
    torch.set_num_threads(2)
    cells = eligible()
    with np.load(ROOT / "development.npz") as f:
        raw = [f[k] for k in f.files]
    groups = assemble(universe())
    for fold in FOLDS:
        # Regenerate even when previous indices exist. The archive or weights may change.
        (DIR / f"index-{fold}.json").unlink(missing_ok=True)
        models = ensemble(fold)
        params, (tr, _, cal, _) = prepare(raw, fold)
        trees = fit_controls(tr)
        a, b = cal[:2]
        q = scores(
            models, encode(models, a), b, torch.cat([a.mean(1), b], 1).numpy(), trees
        )
        cuts = np.quantile(q[:, : len(NAMES)], [0.8, 0.5], axis=0)
        np.savez(
            DIR / f"params-{fold}.npz",
            cuts=cuts,
            sm=params[0][0],
            ss=params[0][1],
            xm=params[1][0],
            xs=params[1][1],
        )
        index = []
        for (v, s, u), bundle in groupby(groups, key):
            selected = [g for g in bundle if (fold, v, s, u, g[3]) in cells]
            if not selected:
                continue
            base = selected[0]
            p = base[-1]
            t = np.arange(fold * 24, (fold + 60) * 24, u)
            t = t[np.isfinite(p[t] + p[t - 24] + p[t - 168])]
            seq = sequence(p, base[7], u)[t]
            a = transform([seq], params[:1])[0]
            hidden = encode(models, a)
            for g in selected:
                h = g[3]
                b = transform([context(g, t)], params[1:])[0]
                out = scores(
                    models, hidden, b, torch.cat([a.mean(1), b], 1).numpy(), trees
                )
                assert np.isfinite(out).all()
                valid = t + u + h < len(p)
                r = np.full(len(t), np.nan)
                r[valid] = p[t[valid] + u + h] / p[t[valid] + u] - 1
                for c, n in cells[fold, v, s, u, h].items():
                    assert ((t % c == 0) & np.isfinite(r)).sum() == n, (
                        v,
                        s,
                        u,
                        h,
                        c,
                        n,
                    )
                path = f"raw-{fold}-{len(index)}.npz"
                np.savez(DIR / path, t=t, r=r, out=out)
                index.append([v, s, u, h, path])
        (DIR / f"index-{fold}.json").write_text(json.dumps(index))
        print(fold, len(index), flush=True)
    files = [
        *DIR.glob("*.pt"),
        *DIR.glob("params-*.npz"),
        ROOT / "development.npz",
        OUT / "lift-protocol.md",
        OUT / "lift-benchmarks.csv",
        OUT / "opportunity-coverage.csv",
    ]
    (OUT / "lift-freeze.json").write_text(
        json.dumps({f.name: digest(f) for f in files}, indent=2)
    )


if __name__ == "__main__":
    run()
