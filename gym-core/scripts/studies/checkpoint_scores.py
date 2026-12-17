"""Evaluate the frozen GRU ensemble on training, validation and matched test samples."""

import numpy as np
import torch
from opportunity_study import (
    CACHE,
    FOLDS,
    HURDLE,
    Net,
    assemble,
    encode,
    partition,
    read,
    universe,
    write,
)
from sklearn.metrics import average_precision_score, roc_auc_score


@torch.no_grad()
def main(compare=False):
    torch.set_num_threads(2)
    held = {
        r["symbol"] for r in read("eight-coverage.csv") if r["status"] == "no_hourly"
    }
    cases = universe()
    primary = {k: v for k, v in cases.items() if k[0] == "wallex" or k[1] not in held}
    groups = assemble(primary)
    hist = read("opportunity-learning.csv")
    rows = [
        [
            "fold",
            "split",
            "venue",
            "n",
            "loss",
            "logloss",
            "accuracy",
            "precision",
            "recall",
            "f1",
            "brier",
            "ap",
            "auc",
            "prevalence",
            "alert_rate",
            "tp",
            "fp",
            "fn",
        ]
    ]
    for fold in FOLDS:
        obj = torch.load(CACHE / f"fold-{fold}.pt", weights_only=True)
        nets = []
        for state in obj["models"]:
            net = Net(len(obj["mean"]))
            net.load_state_dict(state)
            nets.append(net.eval())
        for k, split in enumerate(("Train", "Validation", "Test")):
            chunks = []
            for j, g in enumerate(groups):
                v, s, u, h, t, r, w, *_ = g
                ix = np.flatnonzero(partition(t, h + u, fold)[k])
                if u == 1:
                    ix = ix[t[ix] % 24 == (j + 3 * (t[ix] // 24)) % 24]
                if k == 0:
                    ix = ix[(t[ix] // 24) % 3 == j % 3]
                if len(ix):
                    x, z = encode(g, t[ix])
                    chunks.append(
                        (
                            x,
                            z,
                            np.column_stack(
                                [
                                    r[ix] > HURDLE,
                                    np.clip((r[ix] - HURDLE) * 10, -5, 5),
                                    10 * w[ix],
                                ]
                            ),
                            np.repeat(v, len(ix)),
                        )
                    )
            x, z, y, venues = map(np.concatenate, zip(*chunks, strict=True))
            if k == 0:
                np.testing.assert_allclose(x.mean(0), obj["mean"].numpy(), atol=1e-8)
            a = ((torch.tensor(x) - obj["mean"]) / obj["sd"]).clip(-6, 6).float()
            b = torch.tensor(z.clip(-0.6, 0.6) * 10).float()
            pred = torch.stack([net(a, b) for net in nets])
            target = torch.tensor(y, dtype=torch.float32)
            prob = pred[:, :, 0].sigmoid().mean(0)
            if k == 1:
                from opportunity_study import SEEDS, objective

                for seed, out in zip(SEEDS, pred, strict=True):
                    run = [
                        r
                        for r in hist
                        if int(r["fold"]) == fold and int(r["seed"]) == seed
                    ]
                    expected = float(run[int(run[-1]["best_epoch"]) - 1]["validation"])
                    assert abs(objective(out, target).item() - expected) < 1e-5
            if compare:
                if k == 0:
                    train = [a, b, target]
                if k == 1:
                    val = [a, b, target]
                if k == 2:
                    compare_losses(train, val, [a, b, target], fold, nets, venues)
                continue
            for venue in ("Both", "wallex", "nobitex"):
                m = venues == venue if venue != "Both" else np.ones(len(y), bool)
                p = prob[m].numpy()
                label = y[m, 0].astype(bool)
                alert = p > 0.5
                tp = sum(label & alert)
                ce = torch.nn.functional.binary_cross_entropy(
                    prob[m], target[m, 0]
                ).item()
                reg = torch.nn.functional.smooth_l1_loss(
                    pred[:, m, 1:].mean(0), target[m, 1:], reduction="none"
                )
                total = (
                    ce
                    + 0.25 * reg[:, 0].mean().item()
                    + 0.15 * reg[:, 1].nanmean().item()
                )
                rows.append(
                    [
                        fold,
                        split,
                        venue,
                        len(p),
                        total,
                        ce,
                        (label == alert).mean(),
                        tp / max(1, alert.sum()),
                        tp / max(1, label.sum()),
                        2 * tp / max(1, label.sum() + alert.sum()),
                        np.mean((p - label) ** 2),
                        average_precision_score(label, p),
                        roc_auc_score(label, p),
                        label.mean(),
                        alert.mean(),
                        tp,
                        alert.sum() - tp,
                        label.sum() - tp,
                    ]
                )
        print(fold, flush=True)
    if not compare:
        write("checkpoints", rows)


def compare_losses(train, val, test, fold, nets, venues):
    import opportunity_study as study
    import torch.nn.functional as F

    weight = (1 - train[2][:, 0].mean()) / train[2][:, 0].mean()

    def bce(out, y):
        return F.binary_cross_entropy_with_logits(out[:, 0], y[:, 0])

    def weighted(out, y):
        return F.binary_cross_entropy_with_logits(out[:, 0], y[:, 0], pos_weight=weight)

    def focal(out, y):
        ce = F.binary_cross_entropy_with_logits(out[:, 0], y[:, 0], reduction="none")
        return ((1 - torch.exp(-ce)) ** 2 * ce).mean()

    rows = [
        [
            "fold",
            "loss",
            "venue",
            "threshold",
            "accuracy",
            "precision",
            "recall",
            "f1",
            "rate",
            "brier",
            "ap",
            "auc",
        ]
    ]
    for name, fn in [
        ("combined", None),
        ("bce", bce),
        ("weighted", weighted),
        ("focal", focal),
    ]:
        if fn is not None:
            with torch.inference_mode(False), torch.enable_grad():
                tr = [x.clone() for x in train]
                va = [x.clone() for x in val]
                models = [
                    study.fit_net(tr, va, seed, fold, [], fn)
                    for seed in study.SEEDS[:3]
                ]
        else:
            models = nets[:3]

        def predict(data, models=models):
            return (
                torch.stack([net(*data[:2])[:, 0].sigmoid() for net in models])
                .mean(0)
                .numpy()
            )

        pv = predict(val)
        p = predict(test)
        for venue in ("Both", "wallex", "nobitex"):
            ix = venues == venue if venue != "Both" else np.ones(len(venues), bool)
            y = test[2].numpy()[ix, 0].astype(bool)
            q = p[ix]
            for policy, cut in [
                ("fixed", 0.5),
                ("validation80", np.quantile(pv, 0.8)),
                ("test_top20_diagnostic", np.quantile(q, 0.8)),
            ]:
                a = q > cut
                tp = (a & y).sum()
                rows.append(
                    [
                        fold,
                        name,
                        venue,
                        policy,
                        (a == y).mean(),
                        tp / max(1, a.sum()),
                        tp / y.sum(),
                        2 * tp / (a.sum() + y.sum()),
                        a.mean(),
                        np.mean((q - y) ** 2),
                        average_precision_score(y, q),
                        roc_auc_score(y, q),
                    ]
                )
        write(f"loss-{fold}", rows)


if __name__ == "__main__":
    import sys

    main("--compare" in sys.argv)
