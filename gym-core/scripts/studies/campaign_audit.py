"""Paired, within-fold date resampling. Positive differences favor the price control."""

from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parents[3] / "evidence/h2a-studies"


def read(key):
    return pd.read_csv(OUT / f"campaign-{key}.csv")


def adjust(p):
    order = np.argsort(p)
    vals = np.maximum.accumulate(np.asarray(p)[order] * (len(p) - np.arange(len(p))))
    return np.minimum(1, vals[np.argsort(order)])


def paired(df, block, reps=5000, control="linear"):
    rng = np.random.default_rng(20261217)
    records = []
    for venue, group in df.groupby("venue"):
        m = group.pivot(index=["fold", "day"], columns="model", values="delta")
        counts = group.pivot(index=["fold", "day"], columns="model", values="count")
        assert counts.notna().all().all() and counts.nunique(axis=1).eq(1).all()
        m = m.sub(m[control], axis=0).drop(columns=control)
        c = (
            group[group.model == "linear"]
            .set_index(["fold", "day"])["count"]
            .reindex(m.index)
        )
        assert not m.isna().any().any()
        scores = m.div(c, axis=0)
        boot = []
        for _, fold in scores.groupby(level=0):
            a = fold.to_numpy()
            n = len(a)
            starts = rng.integers(n, size=(reps, (n + block - 1) // block))
            ix = ((starts[:, :, None] + np.arange(block)) % n).reshape(reps, -1)[:, :n]
            boot.append(a[ix].mean(1))
        sampled = np.mean(boot, 0)
        mean = scores.groupby(level=0).mean().mean().to_numpy()
        lo, hi = np.quantile(sampled, [0.025, 0.975], axis=0)
        p = (1 + np.sum((sampled - mean) <= mean, axis=0)) / (reps + 1)
        for i, k in enumerate(scores.columns):
            records.append([venue, k, block, mean[i], lo[i], hi[i], p[i]])
    return pd.DataFrame(
        records, columns=["venue", "model", "block", "delta", "lo", "hi", "p"]
    )


def main():
    m = read("scores")
    assert set(m.fold) == {180, 240, 300}
    keys = ["venue", "symbol", "clock", "horizon", "fold"]
    assert not m.duplicated(keys + ["model"]).any()
    assert (m.tp <= m.alerts).all() and (m.tp <= m.positive).all()
    base = m[m.model == "linear"]
    primary = m[~m.model.isin(["barrier_target", "dynamic_target"])]
    cells = primary.groupby(keys)
    assert cells.size().eq(primary.model.nunique()).all()
    assert cells[["n", "positive"]].nunique().eq(1).all().all()
    assert (
        m[["accuracy", "precision", "recall", "f1", "brier", "ap"]]
        .apply(lambda s: s.between(0, 1 + 1e-10).all())
        .all()
    )
    assert all(
        len(g) == len(base)
        for name, g in m.groupby("model")
        if name != "barrier_target"
    )
    m["prevalence"] = m.positive / m.n
    metrics = [
        "accuracy",
        "precision",
        "recall",
        "f1",
        "brier",
        "ap",
        "rate",
        "prevalence",
    ]
    for fields, name in [
        (["model"], "summary"),
        (["venue", "sample", "fold", "model"], "cohorts"),
        (["venue", "clock", "horizon", "model"], "horizons"),
    ]:
        g = m.groupby(fields)
        g[metrics].mean().join(g.size().rename("cells")).to_csv(
            OUT / f"campaign-{name}.csv"
        )
    daily = read("paired")
    test = pd.concat(
        [
            paired(daily, b, control=control).assign(control=control)
            for control in ("linear", "prior", "trees")
            for b in (14, 28)
        ]
    )
    test["holm"] = adjust(test.p.to_numpy())
    test.to_csv(OUT / "campaign-intervals.csv", index=False)
    e = read("economics")
    assert not e.duplicated(keys + ["size", "model"]).any()
    assert (e.stress <= e.net + 1e-12).all()
    common = e[e.model != "barrier_target"]
    assert common.groupby(keys + ["size"]).size().eq(e.model.nunique() - 1).all()
    e = e[e.groupby(keys + ["size"]).model.transform("size").eq(e.model.nunique())]
    assert len(e) and e.model.nunique() == common.model.nunique() + 1
    size = e.groupby(["venue", "size", "model"])
    size[["net", "stress"]].mean().join(size.size().rename("scenarios")).join(
        size[["trades", "depth"]].sum()
    ).to_csv(OUT / "campaign-sizes.csv")
    e.groupby(["venue", "fold", "model"])[
        ["net", "stress", "depth", "trades", "depth_net"]
    ].agg(
        {
            "net": "mean",
            "stress": "mean",
            "depth": "sum",
            "trades": "sum",
            "depth_net": "sum",
        }
    ).to_csv(OUT / "campaign-execution.csv")
    print(
        len(m),
        len(base),
        len(base.drop_duplicates(keys[:-1])),
        len(base.drop_duplicates(keys[:2])),
        len(e),
    )


if __name__ == "__main__":
    main()
