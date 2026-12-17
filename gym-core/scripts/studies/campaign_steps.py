"""Validation-only resolution check for first-epoch GRU checkpoints."""

import numpy as np
import torch
from campaign import FOLDS, ROOT, Encoder, objective, prepare, write


def run():
    torch.set_num_threads(2)
    with np.load(ROOT / "development.npz") as f:
        raw = [f[k] for k in f.files]
    rows = [["fold", "lr", "step", "epoch", "validation_bce"]]
    for fold in FOLDS:
        _, (tr, va, _, _) = prepare(raw, fold)
        for lr in (0.003, 0.00075):
            torch.manual_seed(13)
            model = Encoder("gru32", tr[1].size(1))
            opt = torch.optim.AdamW(model.parameters(), lr=lr)
            step = 0
            for epoch in range(2):
                batches = torch.randperm(len(tr[0])).split(1024)
                for j, ix in enumerate(batches, 1):
                    model.train()
                    loss = objective(model(tr[0][ix], tr[1][ix]), tr[2][ix], "bce")
                    opt.zero_grad()
                    loss.backward()
                    torch.nn.utils.clip_grad_norm_(
                        model.parameters(), 1, error_if_nonfinite=True
                    )
                    opt.step()
                    step += 1
                    if j in np.ceil(np.arange(1, 5) * len(batches) / 4):
                        model.eval()
                        with torch.no_grad():
                            score = objective(model(*va[:2]), va[2], "bce").item()
                        rows.append([fold, lr, step, epoch + j / len(batches), score])
        write("steps", rows)


if __name__ == "__main__":
    run()
