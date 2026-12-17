"""Portable numeric model snapshot. No fitted Python objects are deserialized."""

import json

import numpy as np
import torch
from campaign import context, sequence
from frontier_fit import architecture, extra, fit, matrices, overlay, training_data
from frontier_sources import BASE, micro_arrays
from lift_predict import DIR
from scipy.special import expit


def save(trees, market, regime, cuts, state, sm, ss, xm, xs):
    arrays = dict(cuts=cuts, state=state, sm=sm, ss=ss, xm=xm, xs=xs)
    for i, model in enumerate(trees):
        arrays[f"baseline{i}"] = model._baseline_prediction.item()
        for j, stage in enumerate(model._predictors):
            arrays[f"tree{i}_{j}"] = stage[0].nodes
        arrays[f"stages{i}"] = len(model._predictors)
    for label, models in (("market", market), ("regime", regime)):
        for k, model in models.items():
            arrays[f"{label}{k}"] = np.r_[model.intercept_, model.coef_[0]]
    return arrays


def tree_prob(a, i, x):
    if not np.isfinite(x).all():
        raise ValueError("nonfinite predictors")
    logit = np.full(len(x), float(a[f"baseline{i}"]))
    rows = np.arange(len(x))
    for j in range(int(a[f"stages{i}"])):
        nodes = a[f"tree{i}_{j}"]
        idx = np.zeros(len(x), int)
        for _ in range(len(nodes)):
            node = nodes[idx]
            active = ~node["is_leaf"].astype(bool)
            if not active.any():
                break
            left = x[rows, node["feature_idx"]] <= node["num_threshold"]
            idx = np.where(active, np.where(left, node["left"], node["right"]), idx)
        if active.any():
            raise ValueError("cyclic tree")
        logit += node["value"]
    return expit(logit)


def forecast(a, encoder, seq, x, aux, asset, micro):
    norm = ((x - a["xm"]) / a["xs"]).clip(-6, 6)
    with torch.no_grad():
        z = encoder(
            torch.tensor(((seq - a["sm"]) / a["ss"]).clip(-6, 6), dtype=torch.float32)
        ).numpy()
    mat = matrices(norm, aux, z)
    scores = [tree_prob(a, i, b) for i, b in enumerate(mat)]
    state = np.searchsorted(a["state"], norm[:, 22])
    for label, keys in (("market", asset), ("regime", state)):
        p = scores[4].copy()
        for k in np.unique(keys):
            name = f"{label}{k}"
            if name in a:
                m = keys == k
                p[m] = 0.65 * p[m] + 0.35 * expit(a[name][0] + mat[0][m] @ a[name][1:])
        scores.append(p)
    scores.append(overlay(scores[4], micro))
    return np.column_stack(scores), a["cuts"][state]


def run():
    groups, raw, extras, ids, mapping = training_data()
    models = {}
    fit(raw, extras, ids, 300, export=lambda *args: models.update(save(*args)))
    models["assets"] = np.array(
        [v + ":" + s for v, s in sorted(mapping, key=mapping.get)]
    )
    encoder = architecture()
    encoder.load_state_dict(torch.load(BASE / "encoder-300.pt", weights_only=True))
    encoder.eval()
    tape = micro_arrays()
    source = {g[:4]: g for g in groups}
    samples = []
    prev = None
    for v, s, u, h, path in json.loads((DIR / "index-300.json").read_text()):
        g = source[v, s, u, h]
        with np.load(DIR / path) as ref, np.load(BASE / path) as out:
            t = ref["t"][-1:]
            if prev != (v, s, u):
                cached = sequence(g[-1], g[7], u)
                prev = (v, s, u)
            samples.append(
                (
                    cached[t],
                    context(g, t),
                    extra(g, t),
                    np.array([mapping[v, s]]),
                    tape[v + ":" + s][t]
                    if v + ":" + s in tape
                    else np.full((1, 3), np.nan),
                    out["p"][-1:],
                )
            )
    seq, x, aux, asset, micro, expected = map(
        np.concatenate, zip(*samples, strict=True)
    )
    pred, _ = forecast(models, encoder, seq, x, aux, asset, micro)
    np.testing.assert_allclose(pred, expected, atol=1e-6)
    np.savez(BASE / "forward.npz", **models)
    print("verified", pred.shape, np.max(abs(pred - expected)))


if __name__ == "__main__":
    run()
