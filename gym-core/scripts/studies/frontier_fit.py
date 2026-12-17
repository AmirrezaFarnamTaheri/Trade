"""Masked self-supervision and pooled, local and regime forecasts."""

import csv
import json
from itertools import groupby

import numpy as np
import torch
from campaign import FOLDS, ROOT, context, panel, sequence, splits
from frontier_sources import BASE, international, micro_arrays
from lift_predict import DIR, SMALL, key
from opportunity_study import OUT, T
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from torch import nn

MODELS = ("compact", "world", "lag", "masked", "combined", "market", "regime", "micro")


def extra(g, t):
    _, s, u, _, _, _, _, x, *_ = g
    world = international(s)[t]
    btc = international("BTCUSDT")[t]
    features = [
        np.nan_to_num(world),
        np.nan_to_num(btc),
        np.isfinite(world[:, 0]),
        np.isfinite(btc[:, 0]),
    ]
    for shift in sorted([0, max(u, 1), max(u, 6), 24]):
        j = t - shift
        if j.min() < 0:
            raise ValueError("insufficient lag")
        features.append(x[j][:, [8, 9, 10, 11, 12, 13, 14, 34, 37, 39, 40]])
    return np.column_stack(features).astype("f")


def architecture():
    return nn.Sequential(nn.Flatten(), nn.Linear(360, 64), nn.SiLU(), nn.Linear(64, 16))


def pretrain(seq, fold):
    torch.manual_seed(71)
    encoder = architecture()
    net = nn.Sequential(encoder, nn.Linear(16, 64), nn.SiLU(), nn.Linear(64, 360))
    opt = torch.optim.AdamW(net.parameters(), lr=0.002)
    history = []
    # Hide complete time bins and score reconstruction only on hidden entries.
    for _ in range(6):
        losses = []
        for ix in torch.randperm(len(seq)).split(512):
            x = seq[ix]
            mask = torch.rand(len(ix), 12).argsort(1) < 3
            pred = net(x.masked_fill(mask.unsqueeze(-1), 0)).reshape_as(x)
            loss = (pred[mask] - x[mask]).square().mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            losses.append(loss.item() * len(ix))
        history.append(sum(losses) / len(seq))
    torch.save(encoder.state_dict(), BASE / f"encoder-{fold}.pt")
    return encoder.eval().requires_grad_(False), history


def matrices(x, extra_features, z):
    a = x[:, SMALL]
    return [
        a,
        np.c_[a, extra_features[:, :12]],
        np.c_[a, extra_features[:, 12:]],
        np.c_[a, z],
        np.c_[a, extra_features, z],
    ]


def overlay(p, micro):
    pressure = np.nan_to_num(micro[:, 1:]).clip(-1, 1).sum(1)
    return p / (p + (1 - p) * np.exp(-0.25 * pressure))


def expert_fit(x, y, groups):
    result = {}
    for k in np.unique(groups):
        m = groups == k
        if m.sum() >= 150 and np.unique(y[m]).size == 2:
            result[k] = LogisticRegression(C=0.04, max_iter=400).fit(x[m], y[m])
    return result


def expert_score(p, x, groups, models):
    out = p.copy()
    for k in np.unique(groups):
        if k not in models:
            continue
        ix = groups == k
        out[ix] = 0.65 * p[ix] + 0.35 * models[k].predict_proba(x[ix])[:, 1]
    return out


def fit(raw, extras, assets, fold, export=None):
    seq, x, y, ts = raw
    tr, va, cal, test = splits(ts[:, 0], ts[:, 1], fold)
    assert (
        ts[tr, 1].max() < ts[va, 0].min()
        and ts[va, 1].max() < ts[cal, 0].min()
        and ts[cal, 1].max() < ts[test, 0].min()
    )
    with np.load(DIR / f"params-{fold}.npz") as f:
        sm, ss, xm, xs = [f[k] for k in ("sm", "ss", "xm", "xs")]
    for arr, m, s in [(seq, sm, ss), (x, xm, xs)]:
        np.testing.assert_allclose(arr[tr].mean(0), m, atol=1e-5)
        np.testing.assert_allclose(arr[tr].std(0).clip(1e-6), s, atol=1e-5)

    def normalize(a):
        return ((a - xm) / xs).clip(-6, 6)

    def tensor(a):
        return torch.tensor(((a - sm) / ss).clip(-6, 6), dtype=torch.float32)

    if export is None:
        encoder, hist = pretrain(tensor(seq[tr]), fold)
    else:
        encoder = architecture()
        encoder.load_state_dict(
            torch.load(BASE / f"encoder-{fold}.pt", weights_only=True)
        )
        encoder.eval().requires_grad_(False)

    def embed(a):
        return torch.cat([encoder(v) for v in tensor(a).split(2048)]).numpy()

    z = embed(seq[tr])
    xx = normalize(x[tr])
    mats = matrices(xx, extras[tr], z)
    target = y[tr, 0]
    trees = [
        HistGradientBoostingClassifier(
            max_iter=60, max_leaf_nodes=9, early_stopping=False, random_state=13
        ).fit(a, target)
        for a in mats
    ]
    boundary = np.quantile(xx[:, 22], [0.33, 0.67])

    def state(a):
        return np.searchsorted(boundary, a[:, 22])

    market = expert_fit(mats[0], target, assets[tr])
    regime = expert_fit(mats[0], target, state(xx))

    def predict(x, aux, z, ids, micro):
        norm = normalize(x)
        mat = matrices(norm, aux, z)
        p = [tree.predict_proba(a)[:, 1] for tree, a in zip(trees, mat, strict=True)]
        group = state(norm)
        return np.column_stack(
            [
                *p,
                expert_score(p[-1], mat[0], ids, market),
                expert_score(p[-1], mat[0], group, regime),
                overlay(p[-1], micro),
            ]
        ), group

    cp, cs = predict(
        x[cal], extras[cal], embed(seq[cal]), assets[cal], np.zeros((cal.sum(), 3))
    )
    cuts = np.stack(
        [
            np.median(cp[cs == k], axis=0)
            if (cs == k).sum() >= 100
            else np.median(cp, axis=0)
            for k in range(3)
        ]
    )
    if export is not None:
        with np.load(BASE / f"cut-{fold}.npz") as saved:
            np.testing.assert_allclose(cuts, saved["cuts"], atol=1e-8)
            np.testing.assert_array_equal(boundary, saved["state"])
        export(trees, market, regime, cuts, boundary, sm, ss, xm, xs)
        return predict, embed
    np.savez(BASE / f"cut-{fold}.npz", cuts=cuts, state=boundary)
    with (OUT / f"frontier-fit-{fold}.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "fold",
                "epoch",
                "reconstruction",
                "market_experts",
                "regimes",
                "training",
                "calibration",
                "prior",
            ]
        )
        for i, v in enumerate(hist):
            w.writerow(
                [
                    fold,
                    i + 1,
                    v,
                    len(market),
                    len(regime),
                    tr.sum(),
                    cal.sum(),
                    target.mean(),
                ]
            )
    return predict, embed


def training_data():
    torch.set_num_threads(2)
    groups, chunks = panel()
    with np.load(ROOT / "development.npz") as f:
        raw = [f[k] for k in f.files]
    asset_ids = {k: i for i, k in enumerate(sorted(set(g[:2] for g in groups)))}
    ids = np.concatenate(
        [np.full(len(t), asset_ids[groups[j][:2]]) for j, t, _, _ in chunks]
    )
    extra_train = np.concatenate([extra(groups[j], t) for j, t, _, _ in chunks])
    np.testing.assert_array_equal(
        raw[3][:, 0], np.concatenate([t for _, t, _, _ in chunks])
    )
    np.testing.assert_allclose(
        raw[2][:, 3], np.concatenate([r for _, _, r, _ in chunks])
    )
    np.testing.assert_array_equal(
        raw[1], np.concatenate([context(groups[j], t) for j, t, _, _ in chunks])
    )
    return groups, raw, extra_train, ids, asset_ids


def run():
    groups, raw, extra_train, ids, asset_ids = training_data()
    tapes = micro_arrays()
    empty = np.full((len(T), 3), np.nan)
    for fold in FOLDS:
        predict, embed = fit(raw, extra_train, ids, fold)
        paths = {
            (v, s, u, h): path
            for v, s, u, h, path in json.loads((DIR / f"index-{fold}.json").read_text())
        }
        count = 0
        for (v, s, u), bundle in groupby(groups, key):
            selected = [g for g in bundle if g[:4] in paths]
            if not selected:
                continue
            base = selected[0]
            p = base[-1]
            with np.load(DIR / paths[base[:4]]) as f:
                t = f["t"]
            z = embed(sequence(p, base[7], u)[t])
            aux = extra(base, t)
            micro = tapes.get(v + ":" + s, empty)[t]
            who = np.full(len(t), asset_ids[v, s])
            for g in selected:
                h = g[3]
                path = paths[g[:4]]
                with np.load(DIR / path) as f:
                    np.testing.assert_array_equal(t, f["t"])
                    r = f["r"]
                valid = t + u + h < len(T)
                expected = np.full(len(t), np.nan)
                expected[valid] = p[t[valid] + u + h] / p[t[valid] + u] - 1
                np.testing.assert_allclose(r, expected, equal_nan=True)
                scores, reg = predict(context(g, t), aux, z, who, micro)
                assert np.isfinite(scores).all()
                delayed = np.full(len(t), np.nan)
                ok = t + 2 * u + h < len(T)
                delayed[ok] = p[t[ok] + 2 * u + h] / p[t[ok] + 2 * u] - 1
                np.savez(
                    BASE / path,
                    p=scores,
                    reg=reg,
                    world=aux[:, 10],
                    book=np.isfinite(micro[:, 1]),
                    flow=np.isfinite(micro[:, 2]),
                    delayed=delayed,
                )
                count += 1
        assert count == len(paths)
        print(fold, count, flush=True)


if __name__ == "__main__":
    run()
