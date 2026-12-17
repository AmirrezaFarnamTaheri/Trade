"""Fifteen-day expanding-origin fits with strictly delayed outcomes."""

import csv
import json

import numpy as np
from campaign import ROOT, context, panel
from lift_predict import DIR, SMALL
from opportunity_study import FOLDS, OUT
from scipy.special import expit, logit, ndtr
from sklearn.ensemble import HistGradientBoostingClassifier

STORE = ROOT / "online"
STORE.mkdir(parents=True, exist_ok=True)
NAMES = ("posterior", "volatility", "expanding", "recent", "blend", "corrected")


def posterior(p, h, u, t, days):
    # Return ending one source step before the decision. No incomplete endpoints.
    completed = np.full(len(p), np.nan)
    completed[h + u :] = p[h:-u] / p[: -h - u] - 1

    def rolling(v):
        a = np.r_[0, np.cumsum(v)]
        return a[t + 1] - a[np.maximum(t + 1 - days * 24, 0)]

    n = rolling(np.isfinite(completed))
    wins = rolling(completed > 0.01)
    # Downweight overlapping horizons.
    effective = max(1, h / u)
    return (wins + 2 * effective) / (n + 5 * effective)


def design(g, t):
    _, _, u, h, _, _, _, x, _, p = g
    a = posterior(p, h, u, t, 14)
    b = posterior(p, h, u, t, 60)
    sigma = np.maximum(0.0005, np.sqrt(h / 24) * x[t, 22])
    flat = ndtr(-np.log1p(0.01) / sigma)
    ratios = []
    for lag in (u, max(6, u), 24, 72, 168):
        dx = np.log(p[t] / p[t - lag])
        ratios.extend(
            [np.nan_to_num(dx) / np.maximum(0.001, x[t, 22]), np.isfinite(dx)]
        )
    return np.column_stack(
        [
            b,
            flat,
            a,
            a - b,
            sigma,
            context(g, t)[:, SMALL],
            x[t, 8:15],
            x[t, 34:41],
            *ratios,
        ]
    ).astype("f")


def past(ts, cut):
    return ts[:, 1] < cut


def train(feat, y, ts, cut):
    ix = past(ts, cut)
    age = (cut - ts[ix, 1]) / 24
    models = []
    for wt in (None, 2 ** (-age / 30)):
        model = HistGradientBoostingClassifier(
            max_iter=45,
            max_leaf_nodes=9,
            learning_rate=0.07,
            early_stopping=False,
            random_state=71,
            l2_regularization=2,
        )
        models.append(model.fit(feat[ix], y[ix], sample_weight=wt))
    return models


def predict(models, z):
    p, q = [m.predict_proba(z)[:, 1] for m in models]
    blend = (p + q + z[:, 0] + z[:, 1]) / 4
    adjustment = (logit(z[:, 2]) - logit(z[:, 0])).clip(-1, 1)
    return np.column_stack(
        [
            z[:, :2],
            p,
            q,
            blend,
            expit(logit(blend.clip(1e-6, 1 - 1e-6)) + 0.4 * adjustment),
        ]
    )


def run():
    groups, chunks = panel()
    lookup = {g[:4]: g for g in groups}
    with np.load(ROOT / "development.npz") as f:
        y = f["arr_2"][:, 0]
        ts = f["arr_3"]
    feat = np.concatenate([design(groups[j], t) for j, t, _, _ in chunks])
    np.testing.assert_array_equal(
        ts[:, 0], np.concatenate([t for _, t, _, _ in chunks])
    )
    np.testing.assert_array_equal(
        y, np.concatenate([r > 0.01 for _, _, r, _ in chunks])
    )
    rows = []
    for fold in FOLDS:
        manifest = json.loads((DIR / f"index-{fold}.json").read_text())
        arrays = []
        times = []
        for v, s, u, h, path in manifest:
            with np.load(DIR / path) as ref:
                t = ref["t"]
            times.append(t)
            arrays.append(design(lookup[v, s, u, h], t))
        xx = np.concatenate(arrays)
        origins = np.concatenate(times)
        out = np.full((len(xx), len(NAMES)), np.nan)
        for day in range(fold, fold + 60, 15):
            cut = day * 24
            use = past(ts, cut)
            ix = (origins >= cut) & (origins < cut + 360)
            assert ts[use, 1].max() < origins[ix].min()
            out[ix] = predict(train(feat, y, ts, cut), xx[ix])
            rows.append(
                [fold, day, ts[use, 1].max(), use.sum(), y[use].mean(), ix.sum()]
            )
        assert np.isfinite(out).all()
        start = 0
        for item, t in zip(manifest, times, strict=True):
            np.savez(STORE / item[-1], p=out[start : start + len(t)])
            start += len(t)
        print(fold, start, flush=True)
    with (OUT / "online-updates.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            ["fold", "day", "latest_outcome_hour", "train", "prevalence", "origins"]
        )
        w.writerows(rows)


if __name__ == "__main__":
    run()
