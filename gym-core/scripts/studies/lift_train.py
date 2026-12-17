"""Paired optimization study. Never use a test example for model selection."""

import csv
import math

import numpy as np
import torch
from campaign import FOLDS, ROOT, Encoder, objective, prepare
from opportunity_study import OUT

DIR = ROOT / "lift"
SEEDS = (13, 37, 71)
LOSSES = ("bce", "focal", "hybrid")


def fit(tr, va, loss, seed, fold):
    torch.manual_seed(seed)
    net = Encoder("gru32", tr[1].size(1))
    opt = torch.optim.AdamW(net.parameters(), lr=0.00075, weight_decay=0.05)
    best = float("inf")
    history = []
    step = 0
    for epoch in range(8):
        batches = torch.randperm(len(tr[0])).split(1024)
        checks = {math.ceil(j * len(batches) / 4) for j in range(1, 5)}
        for j, ix in enumerate(batches, 1):
            step += 1
            opt.param_groups[0]["lr"] = 0.00075 * min(1, 2 * step / len(batches))
            net.train()
            value = objective(net(tr[0][ix], tr[1][ix]), tr[2][ix], loss)
            opt.zero_grad()
            value.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1, error_if_nonfinite=True)
            opt.step()
            if j not in checks:
                continue
            net.eval()
            with torch.no_grad():
                p = net(*va[:2])[:, 0].sigmoid()
                brier = ((p - va[2][:, 0]) ** 2).mean().item()
            if brier < best - 1e-5:
                best = brier
                at = len(history)
                state = {k: v.clone() for k, v in net.state_dict().items()}
            history.append(
                (fold, seed, loss, step, epoch + j / len(batches), brier, at + 1)
            )
            if len(history) - 1 - at >= 6:
                break
        if len(history) - 1 - at >= 6:
            break
    torch.save(state, DIR / f"{fold}-{loss}-{seed}.pt")
    return history


def main():
    DIR.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(2)
    with np.load(ROOT / "development.npz") as f:
        raw = [f[k] for k in f.files]
    for fold in FOLDS:
        _, (tr, va, _, _) = prepare(raw, fold)
        for loss in LOSSES:
            for seed in SEEDS:
                path = OUT / f"lift-{fold}-{loss}-{seed}.csv"
                history = fit(tr, va, loss, seed, fold)
                with path.open("w", newline="") as f:
                    writer = csv.writer(f)
                    writer.writerow(
                        [
                            "fold",
                            "seed",
                            "loss",
                            "step",
                            "epoch",
                            "validation_brier",
                            "best_check",
                        ]
                    )
                    writer.writerows(history)
                print(history[-1], flush=True)


if __name__ == "__main__":
    main()
