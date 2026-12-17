"""Refit shortlisted temporal architectures, leaving calibration untouched."""

import numpy as np
import torch
from campaign import FOLDS, ROOT, prepare, train, write


def recipes():
    for loss in ("bce", "focal", "tversky", "soft", "hybrid", "weighted", "joint"):
        yield "gru32", loss, 13
    for name in ("mlp", "tcn", "mixer"):
        yield name, "bce", 13
    for seed in (37, 71):
        for loss in ("bce", "hybrid", "tversky"):
            yield "gru32", loss, seed


def main():
    torch.set_num_threads(2)
    with np.load(ROOT / "development.npz") as f:
        raw = [f[k] for k in f.files]
    logs = [
        ["stage", "model", "loss", "seed", "epoch", "train", "validation", "AP", "best"]
    ]
    for fold in FOLDS:
        params, (tr, va, cal, test) = prepare(raw, fold)
        np.savez(ROOT / f"scale{fold}.npz", *[x for pair in params for x in pair])
        for name, loss, seed in recipes():
            path = ROOT / f"{fold}-{name}-{loss}-{seed}.pt"
            model = train(tr, va, name, loss, seed, logs, fold)
            torch.save(model.state_dict(), path)
            write("training", logs)
            print(path.name, logs[-1][-1], flush=True)


if __name__ == "__main__":
    main()
