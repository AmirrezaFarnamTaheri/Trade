"""Sample a causal rotating phase per UTC day for each supported clock."""

from collections import defaultdict

import numpy as np
import torch
from campaign import (
    FOLDS,
    ROOT,
    Encoder,
    assemble,
    context,
    held,
    prepare,
    read,
    sequence,
    targets,
    universe,
    write,
)
from campaign_train import recipes
from loss_replay import cost_rules, replay
from opportunity_study import books, round_trip
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression


def sources(groups, fold, allowed):
    key = None
    for g in groups:
        v, s, u, h, t, r, w, x, z, p = g
        clocks = allowed[v, s, u, h, fold]
        if not clocks:
            continue
        if key != (v, s, u):
            seq = sequence(p, x, u)
            key = v, s, u
        origins = {}
        for c in clocks:
            d = np.arange(fold, fold + 60)
            a = d * 24 + c * ((5 * d + 7) % (24 // c))
            a = a[a + u + h < len(p)]
            origins[c] = a[np.isfinite(p[a] + p[a - 24] + p[a - 168])]
        times = np.unique(np.concatenate(list(origins.values())))
        if not len(times):
            continue
        yield g, origins, times, seq[times], context(g, times), targets(g, times)


def flat(a, b):
    return torch.cat([a.mean(1), b], 1).numpy()


def logistic(x, y, weights=None):
    return LogisticRegression(C=0.03, max_iter=1500).fit(x, y, sample_weight=weights)


def predictors(raw, fold):
    params, (tr, va, cal, test) = prepare(raw, fold)
    models = defaultdict(list)
    for name, loss, seed in recipes():
        net = Encoder(name, tr[1].size(1))
        net.load_state_dict(
            torch.load(ROOT / f"{fold}-{name}-{loss}-{seed}.pt", weights_only=True)
        )
        models[name + "_" + loss].append(net.eval())

    @torch.no_grad()
    def neural(a, b):
        result = {}
        for key, ensemble in models.items():
            output = torch.stack([net(a, b) for net in ensemble])
            result[key] = output[:, :, 0].sigmoid().mean(0).numpy()
            if key == "gru32_joint":
                result["dynamic_target"] = output[:, :, 1].sigmoid().mean(0).numpy()
                result["barrier_target"] = output[:, :, 2].sigmoid().mean(0).numpy()
                result["aux"] = output[:, :, 3:].mean(0).numpy() / 10
        return result

    tx = flat(*tr[:2])
    y = tr[2][:, 0].numpy()
    recent = raw[-1][raw[-1][:, 1] < (fold - 90) * 24, 0] / 24
    keep = recent > fold - 180
    high = tx[:, -2] > np.median(tx[:, -2])
    split = np.median(tx[:, -2])
    clfs = {
        "linear": logistic(tx, y),
        "rolling": logistic(tx[keep], y[keep]),
        "decay": logistic(tx, y, 2 ** ((recent - recent.max()) / 45)),
        "trees": HistGradientBoostingClassifier(
            max_iter=60, max_leaf_nodes=9, early_stopping=False, random_state=13
        ).fit(tx, y),
    }
    experts = [logistic(tx[high == k], y[high == k]) for k in (0, 1)]

    def core(a, b):
        res = neural(a, b)
        res["prior"] = np.full(len(a), y.mean(), dtype=float)
        f = flat(a, b)
        for k, m in clfs.items():
            res[k] = m.predict_proba(f)[:, 1]
        local = np.where(
            f[:, -2] > split,
            experts[1].predict_proba(f)[:, 1],
            experts[0].predict_proba(f)[:, 1],
        )
        res["regime"] = (local + res["linear"]) / 2
        res["blend"] = (res["trees"] + res["mixer_bce"] + res["gru32_bce"]) / 3
        return res

    q = core(*cal[:2])
    cy = cal[2][:, 0].numpy()
    iso = IsotonicRegression(out_of_bounds="clip").fit(q["blend"], cy)
    platt = LogisticRegression().fit(q["blend"][:, None], cy)

    def calibrate(r):
        r["isotonic"] = iso.predict(r["blend"])
        r["platt"] = platt.predict_proba(r["blend"][:, None])[:, 1]
        return r

    calibrate(q)
    cuts = {k: np.quantile(v, 0.8) for k, v in q.items() if k != "aux"}

    def predict(s, x):
        a, b = [
            torch.tensor(np.clip((a - mu) / sd, -6, 6), dtype=torch.float32)
            for a, (mu, sd) in zip([s, x], params, strict=True)
        ]
        return calibrate(core(a, b))

    return predict, cuts


def tied_ap(p, truth):
    order = np.argsort(-p)
    ends = np.flatnonzero(np.r_[np.diff(p[order]) != 0, True])
    hits = np.cumsum(truth[order])[ends]
    return (np.diff(hits, prepend=0) * hits / (ends + 1)).sum() / max(1, hits[-1])


def run():
    torch.set_num_threads(2)
    with np.load(ROOT / "development.npz") as f:
        raw = [f[k] for k in f.files]
    cases = universe()
    excluded = held()
    groups = assemble(cases)
    allowed = defaultdict(list)
    for row in read("opportunity-coverage.csv"):
        if row["status"] == "tested":
            allowed[
                row["venue"],
                row["symbol"],
                int(row["source"]),
                int(row["horizon"]),
                int(row["fold"]),
            ].append(int(row["clock"]))
    rows = [
        [
            "fold",
            "venue",
            "sample",
            "symbol",
            "clock",
            "horizon",
            "model",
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
    ]
    econ = [
        [
            "fold",
            "venue",
            "symbol",
            "clock",
            "horizon",
            "size",
            "model",
            "trades",
            "net",
            "stress",
            "depth",
            "depth_net",
        ]
    ]
    targets_log = [
        [
            "fold",
            "venue",
            "symbol",
            "clock",
            "horizon",
            "mae_net",
            "mae_adverse",
            "mae_favorable",
            "mean_time_up_hours",
            "paths",
        ]
    ]
    paired = [["fold", "venue", "day", "model", "count", "delta"]]
    book = books()
    for fold in FOLDS:
        import time

        for _ in range(240):
            if (ROOT / f"{fold}-gru32-tversky-71.pt").exists():
                break
            time.sleep(5)
        predict, cuts = predictors(raw, fold)
        sums = defaultdict(lambda: np.zeros(2))

        def batches(fold=fold):
            batch = []
            for item in sources(groups, fold, allowed):
                batch.append(item)
                if len(batch) == 32:
                    yield batch
                    batch = []
            if batch:
                yield batch

        for batch in batches():
            out = predict(
                np.concatenate([g[3] for g in batch]),
                np.concatenate([g[4] for g in batch]),
            )
            start = 0
            for g, origins, t, _, _, y in batch:
                v, s, u, h = g[:4]
                sample = "transfer" if v == "nobitex" and s in excluded else "base"
                returns = g[-1][t + u + h] / g[-1][t + u] - 1
                for c, a in origins.items():
                    ids = np.searchsorted(t, a)
                    ok = np.isfinite(returns[ids])
                    path = ok & np.isfinite(y[ids, 4])
                    if not ok.any():
                        continue
                    aux = out["aux"][ids + start]
                    key = [fold, v, s, c, h]
                    if path.any():
                        times = y[ids[path], 6]
                        targets_log.append(
                            [
                                *key,
                                np.mean(abs(aux[ok, 0] - returns[ids[ok]] + 0.01)),
                                *np.mean(abs(aux[path, 1:] - y[ids[path], 4:6]), 0),
                                np.nanmean(times) if np.isfinite(times).any() else "",
                                path.sum(),
                            ]
                        )
                    masks = {"trend": g[7][a, 2] > 0}
                    for model, cut in cuts.items():
                        k = {"dynamic_target": 1, "barrier_target": 2}.get(model, 0)
                        mask = path if k == 2 else ok
                        if not mask.any():
                            continue
                        prob = out[model][ids + start]
                        p = prob[mask]
                        truth = y[ids[mask], k].astype(bool)
                        signal = p > cut
                        tp = (signal & truth).sum()
                        ap = tied_ap(p, truth)
                        rows.append(
                            [
                                fold,
                                v,
                                sample,
                                s,
                                c,
                                h,
                                model,
                                len(p),
                                truth.sum(),
                                signal.sum(),
                                tp,
                                (signal == truth).mean(),
                                tp / max(1, signal.sum()),
                                tp / max(1, truth.sum()),
                                2 * tp / max(1, truth.sum() + signal.sum()),
                                np.mean((p - truth) ** 2),
                                ap,
                                signal.mean(),
                            ]
                        )
                        if k == 0:
                            delta = (p - truth) ** 2 - (
                                out["linear"][ids[ok] + start] - truth
                            ) ** 2
                            for d, value in zip(a[ok] // 24, delta, strict=True):
                                b = sums[v, d, model]
                                b[0] += 1
                                b[1] += value
                        if model in (
                            "linear",
                            "trees",
                            "gru32_bce",
                            "gru32_hybrid",
                            "gru32_focal",
                            "tcn_bce",
                            "mixer_bce",
                            "blend",
                            "regime",
                            "dynamic_target",
                            "barrier_target",
                        ):
                            masks[model] = prob > cut
                    keep = a + u + h < (fold + 60) * 24
                    paths = {
                        name: replay(a, m & keep, returns[ids], h, u)
                        for name, m in masks.items()
                    }
                    if any(path is None for path in paths.values()):
                        continue
                    for size, (fee, stress) in cost_rules(cases[v, s], h, c).items():
                        for name, chosen in paths.items():
                            gross = returns[ids[chosen]].sum()
                            fills = []
                            if v == "nobitex" and s.endswith("USDT"):
                                for entry in a[chosen] + u:
                                    val = round_trip(
                                        book.get((s, entry)),
                                        book.get((s, entry + h)),
                                        size,
                                    )
                                    if val is not None:
                                        fills.append(val)
                            n = len(chosen)
                            econ.append(
                                [
                                    *key,
                                    size,
                                    name,
                                    n,
                                    gross - n * fee,
                                    gross - n * stress,
                                    len(fills),
                                    sum(fills) if fills else "",
                                ]
                            )
                start += len(t)
        for key, val in sums.items():
            paired.append([fold, *key, *val])
        for name, records in [
            ("scores", rows),
            ("economics", econ),
            ("excursions", targets_log),
            ("paired", paired),
        ]:
            write(name, records)
        print(fold, len(rows), flush=True)


if __name__ == "__main__":
    run()
