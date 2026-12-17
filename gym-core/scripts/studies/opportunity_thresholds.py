"""Post-hoc sensitivity using frozen parameters and matured validation only."""

import numpy as np
import torch
from opportunity_study import (
    CACHE,
    FOLDS,
    Net,
    assemble,
    encode,
    partition,
    read,
    universe,
    write,
)
from sklearn.metrics import average_precision_score


@torch.inference_mode()
def restore(fold):
    obj = torch.load(CACHE / f"fold-{fold}.pt", weights_only=True)
    nets = []
    for state in obj["models"]:
        net = Net(len(obj["mean"]))
        net.load_state_dict(state)
        nets.append(net.eval())

    @torch.inference_mode()
    def predict(x, z):
        a = ((torch.tensor(x) - obj["mean"]) / obj["sd"]).clip(-6, 6).float()
        b = torch.tensor(z.clip(-0.6, 0.6) * 10).float()
        return torch.stack([net(a, b)[:, 0].sigmoid() for net in nets]).mean(0).numpy()

    return predict


def run():
    torch.set_num_threads(2)
    groups = assemble(universe())
    cells = {}
    for r in read("opportunity-coverage.csv"):
        if r["status"] == "tested":
            cells.setdefault(
                (
                    r["venue"],
                    r["symbol"],
                    int(r["source"]),
                    int(r["horizon"]),
                    int(r["fold"]),
                ),
                [],
            ).append(int(r["clock"]))
    rows = [
        [
            "venue",
            "symbol",
            "source",
            "horizon",
            "fold",
            "clock",
            "cut",
            "n",
            "tp",
            "alerts",
            "positives",
            "f1",
            "prevalence",
            "ap",
            "brier",
        ]
    ]
    for fold in FOLDS:
        predict = restore(fold)
        for g in groups:
            v, s, u, h, t, r = g[:6]
            clocks = cells.get((v, s, u, h, fold))
            if not clocks:
                continue
            _, va, te = partition(t, h + u, fold)
            ix = np.flatnonzero(va | te)
            q = predict(*encode(g, t[ix]))
            for c in clocks:
                sel = t[ix] % c == 0
                prev = q[sel & va[ix]]
                test = sel & te[ix]
                y = r[ix[test]] > 0.01
                z = q[test]
                ap = average_precision_score(y, z) if y.any() else 0
                for cut in (0.5, np.quantile(prev, 0.8), np.quantile(prev, 0.5)):
                    a = z > cut
                    tp = int((a & y).sum())
                    rows.append(
                        [
                            v,
                            s,
                            u,
                            h,
                            fold,
                            c,
                            cut,
                            len(y),
                            tp,
                            a.sum(),
                            y.sum(),
                            2 * tp / max(1, a.sum() + y.sum()),
                            y.mean(),
                            ap,
                            np.mean((z - y) ** 2),
                        ]
                    )
        print(fold, len(rows), flush=True)
    write("thresholds", rows)


if __name__ == "__main__":
    run()
