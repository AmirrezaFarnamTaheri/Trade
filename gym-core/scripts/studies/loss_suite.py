"""Paired offline loss experiments. Freeze GRU representations before training new heads."""

import csv

import numpy as np
import torch
from opportunity_study import (
    CACHE,
    FOLDS,
    OUT,
    SEEDS,
    Net,
    assemble,
    encode,
    partition,
    read,
    universe,
)
from torch import nn
from torch.nn import functional as F

DEST = CACHE / "loss-study"
ARMS = "combined bce weighted focal asymmetric rank quantile cost dynamic brier logcosh soft_f1 tversky dro utility shared independent".split()
TAU = (0.1, 0.5, 0.9)


def table(name, rows):
    with (OUT / f"loss-study-{name}.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerows(rows)


def head(n):
    return nn.Sequential(nn.Linear(n, 32), nn.SiLU(), nn.Linear(32, 6))


def pinball(q, r):
    error = r[:, None] - q
    tau = q.new_tensor(TAU)
    return torch.maximum(tau * error, (tau - 1) * error).mean()


def loss(name, out, y, weight):
    label, r, w, group, key, days = y.T
    z = out[:, 0]
    p = z.sigmoid()
    ce = F.binary_cross_entropy_with_logits(z, label, reduction="none")
    base = ce.mean()
    if name == "bce":
        return base
    if name == "weighted":
        return (ce * (1 + (weight - 1) * label)).mean()
    if name == "brier":
        return ((p - label) ** 2).mean()
    if name == "focal":
        return ((1 - (-ce).exp()) ** 2 * ce).mean()
    if name == "asymmetric":
        return (ce * (label * (1 - p) + (1 - label) * p**3)).mean()
    if name in ("soft_f1", "tversky"):
        a = 0.5 if name == "soft_f1" else 0.3
        tp = (label * p).mean()
        return 1 - tp / (
            tp
            + a * (p * (1 - label)).mean()
            + (1 - a) * ((1 - p) * label).mean()
            + 1e-7
        )
    if name == "cost":
        return (ce * (0.25 + r.abs().clamp(max=2))).mean()
    if name == "utility":
        # Fractional stake, flat when score is low, log utility net of fixed hurdle.
        exposure = (4 * z).sigmoid()
        return (
            base
            - 2
            * (torch.log1p(exposure * r.clamp(-5, 5) / 10) / days.clamp_min(1)).mean()
        )
    if name == "dro":
        sums = z.new_zeros(12).scatter_add_(0, group.long(), ce)
        counts = torch.bincount(group.long(), minlength=12)
        means = sums[counts > 0] / counts[counts > 0]
        return 0.5 * base + 0.5 * torch.logsumexp(10 * means, 0) / 10
    score = out[:, 1]
    residual = score - r
    risk = torch.isfinite(w)
    downside = F.smooth_l1_loss(out[risk, 2], w[risk]) if risk.any() else base * 0
    if name == "combined":
        return base + 0.25 * F.smooth_l1_loss(score, r) + 0.15 * downside
    if name == "logcosh":
        return (
            base
            + 0.25
            * (residual.abs() + F.softplus(-2 * residual.abs()) - np.log(2)).mean()
            + 0.15 * downside
        )
    quant = pinball(out[:, 3:], r)
    if name == "quantile":
        return base + 0.5 * quant
    # Inputs sorted by venue, quote, source, horizon, exact origin.
    mask = (key[1:] == key[:-1]) & (r[1:] != r[:-1])
    rank = (
        F.softplus(
            -(score[1:] - score[:-1])[mask] * (r[1:] - r[:-1])[mask].sign()
        ).mean()
        if mask.any()
        else score.sum() * 0
    )
    if name == "rank":
        return base + 0.4 * rank
    if name == "rank_only":
        return rank
    if name == "risk_only":
        return quant + downside
    parts = torch.stack([base, rank, quant, downside, ((p - label) ** 2).mean()])
    if name == "dynamic":
        weights = (parts.detach() + 0.05).reciprocal()
        return (weights * parts).sum() / weights.sum()
    return (parts * parts.new_tensor([1, 0.3, 0.3, 0.15, 0.25])).sum()


def fit(x, y, a, b, name, seed, fold, log):
    torch.manual_seed(seed)
    net = head(x.shape[1])
    optim = torch.optim.AdamW(net.parameters(), lr=0.008)
    weight = (1 - y[:, 0].mean()) / y[:, 0].mean()
    best = float("inf")
    for epoch in range(1, 101):
        optim.zero_grad()
        obj = loss(name, net(x), y, weight)
        obj.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 1, error_if_nonfinite=True)
        optim.step()
        with torch.no_grad():
            pred = net(a)
            # Common validation objective for probability heads.
            score = (
                loss(name, pred, b, weight)
                if name.endswith("_only")
                else F.binary_cross_entropy_with_logits(pred[:, 0], b[:, 0])
            ).item()
        if score < best - 1e-5:
            best = score
            at = epoch
            state = {k: v.clone() for k, v in net.state_dict().items()}
        log.append([fold, seed, name, epoch, obj.item(), score, at])
        if epoch - at >= 10:
            break
    net.load_state_dict(state)
    return net


def restore(fold):
    obj = torch.load(CACHE / f"fold-{fold}.pt", weights_only=True)
    nets = []
    for state in obj["models"][:3]:
        model = Net(len(obj["mean"]))
        model.load_state_dict(state)
        nets.append(model.eval())

    @torch.no_grad()
    def features(x, z):
        a = ((torch.as_tensor(x) - obj["mean"]) / obj["sd"]).clamp(-6, 6).float()
        b = torch.as_tensor(z).clamp(-0.6, 0.6).float() * 10
        return [torch.cat([a, net.cell(b[:, :, None])[0][:, -1]], 1) for net in nets]

    return features


def training(groups, fold, features):
    parts = [[], []]
    for g in groups:
        v, s, u, h, t, r, w, *_ = g
        for k, m in enumerate(partition(t, h + u, fold)[:2]):
            # One synchronized UTC origin per day permits cross-market ranking.
            i = np.flatnonzero(m & (t % 24 == 0))
            if not len(i):
                continue
            x, z = encode(g, t[i])
            group = (
                int(v == "wallex") * 6
                + int(s.endswith("TMN")) * 3
                + int(x[0, -13])
                + 2 * int(x[0, -12])
            )
            key = (
                ((int(v == "wallex") * 2 + int(s.endswith("TMN"))) * 2 + int(u == 24))
                * 1000
                + h
            ) * 9000 + t[i]
            y = np.column_stack(
                [
                    r[i] > 0.01,
                    np.clip(10 * (r[i] - 0.01), -5, 5),
                    10 * w[i],
                    np.full(len(i), group),
                    key,
                    np.full(len(i), h / 24),
                ]
            )
            parts[k].append((x, z, y))
    for part in parts:
        x, z, y = map(np.vstack, zip(*part, strict=True))
        order = np.argsort(y[:, 4], kind="stable")
        # Compress integer keys before float32 conversion.
        y[:, 4] = np.unique(y[:, 4], return_inverse=True)[1]
        yield features(x[order], z[order]), torch.tensor(y[order], dtype=torch.float32)


def held():
    return {
        r["symbol"] for r in read("eight-coverage.csv") if r["status"] == "no_hourly"
    }


def train():
    DEST.mkdir(parents=True, exist_ok=True)
    excluded = held()
    groups = assemble(
        {
            k: v
            for k, v in universe().items()
            if k[0] == "wallex" or k[1] not in excluded
        }
    )
    log = [["fold", "seed", "loss", "epoch", "objective", "validation", "best"]]
    for fold in FOLDS:
        (x, y), (a, b) = training(groups, fold, restore(fold))
        print(fold, len(y), len(b), flush=True)
        saved = []
        for i, seed in enumerate(SEEDS[:3]):
            models = {}
            for name in ARMS[:-1] + ["rank_only", "risk_only"]:
                model = fit(x[i], y, a[i], b, name, seed, fold, log)
                models[name] = model.state_dict()
            saved.append(models)
            print(fold, seed, len(log), flush=True)
        torch.save(saved, DEST / f"{fold}.pt")
        table("training", log)


if __name__ == "__main__":
    torch.set_num_threads(2)
    train()
