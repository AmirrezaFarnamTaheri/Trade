"""Forward-filtered state and input ablations on development cohort only."""

import numpy as np
from campaign import FOLDS, ROOT, splits, write
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.mixture import GaussianMixture


def filter_states(features, n):
    # Gaussian emissions and smoothed empirical transitions from training only.
    g = GaussianMixture(
        n_components=3, covariance_type="diag", random_state=13, n_init=3
    ).fit(features[:n])
    r = g.predict_proba(features)
    a = 0.5 + r[: n - 1].T @ r[1:n]
    a /= a.sum(1, keepdims=True)
    prev = g.weights_
    result = []
    for likelihood in r / g.weights_:
        prev = (prev @ a) * likelihood
        prev = prev / prev.sum()
        result.append(prev)
    return np.array(result)


def state_inputs(x, ts, day):
    # BTC return at the same origin is shared across symbols, use Wallex daily UTC.
    import sqlite3
    from contextlib import closing

    from opportunity_study import DATA, series

    with closing(
        sqlite3.connect((DATA / "live/market.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        btc = series(db, "wallex", "BTCUSDT", 24)[0][::24]
    ret = np.diff(np.log(btc), prepend=np.nan)
    r = np.nan_to_num(ret)
    stats = []
    for t in range(len(r)):
        a = r[max(0, t - 6) : t + 1]
        z = r[max(0, t - 29) : t + 1]
        stats.append([a.sum(), a.std(), z.std(), np.isfinite(ret[t])])
    stats = np.asarray(stats)
    n = day - 90
    state = filter_states(stats[:, :3], n)
    change = np.abs(stats[:, 1] - stats[:, 2]) > np.quantile(
        np.abs(stats[:n, 1] - stats[:n, 2]), 0.8
    )
    d = ts[:, 0] // 24
    return state[d], change[d], stats[d, 3]


def run():
    with np.load(ROOT / "development.npz") as f:
        s, x, y, ts = [f[k] for k in f.files]
    rows = [["fold", "venue", "model", "n", "ap", "brier", "f1", "rate"]]
    for fold in FOLDS:
        tr, va, cal, test = splits(ts[:, 0], ts[:, 1], fold)
        a = np.column_stack([x, s.mean(1)])
        a = np.clip((a - a[tr].mean(0)) / np.maximum(a[tr].std(0), 1e-6), -6, 6)
        state, drift, observed = state_inputs(x, ts, fold)
        variants = {
            "full": a,
            "state": np.c_[a, state, state * a[:, 1, None], drift, observed],
            "price": a[:, [0, 1, 2, 57]],
            "no_temporal": a[:, :60],
        }
        for key, ids in {
            "no_volume": [15, 41],
            "no_reference": [8, 9, 10, 11, 12, 13, 14],
            "no_calendar": [16, 17, 18, 19],
            "no_regime": [20, 21, 22, 23, 24, 25, 58, 59],
            "no_groups": list(range(52, 57)),
        }.items():
            mask = np.ones(a.shape[1], bool)
            mask[ids] = False
            if key == "no_reference":
                mask[34:41] = False
            if key == "no_volume":
                mask[64::5] = False
            variants[key] = a[:, mask]
        for j, c in enumerate([1, 2, 4, 6, 12, 24]):
            variants[f"minus_{c}h"] = np.delete(
                a, np.arange(60 + 5 * j, 65 + 5 * j), axis=1
            )
        for key, inputs in variants.items():
            clf = LogisticRegression(C=0.03, max_iter=1500).fit(inputs[tr], y[tr, 0])
            p = clf.predict_proba(inputs)[:, 1]
            for venue in (0, 1):
                ix = test & (ts[:, 2] == venue)
                truth = y[ix, 0].astype(bool)
                for method in (
                    [key, "drift_pause", "state_cut"] if key == "state" else [key]
                ):
                    cut = np.repeat(np.quantile(p[cal], 0.8), len(y))
                    if method == "state_cut":
                        for k in range(3):
                            m = state.argmax(1) == k
                            if (m & cal).sum() >= 100:
                                cut[m] = np.quantile(p[m & cal], 0.8)
                    alert = p > cut
                    if method == "drift_pause":
                        alert[drift] = False
                    alert = alert[ix]
                    rows.append(
                        [
                            fold,
                            venue,
                            method,
                            ix.sum(),
                            average_precision_score(truth, p[ix]),
                            np.mean((p[ix] - truth) ** 2),
                            2
                            * (alert & truth).sum()
                            / max(1, alert.sum() + truth.sum()),
                            alert.mean(),
                        ]
                    )
    write("regimes", rows)


if __name__ == "__main__":
    run()
