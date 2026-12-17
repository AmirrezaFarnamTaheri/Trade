"""Paper-only multiscale architecture screen with separate chronological calibration."""

import csv

import numpy as np
import torch
from loss_suite import held
from opportunity_study import CACHE, OUT, assemble, universe
from opportunity_study import FOLDS as FOLDS
from opportunity_study import read as read
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from torch import nn
from torch.nn import functional as F

ROOT = CACHE / "campaign"
ROOT.mkdir(parents=True, exist_ok=True)
MODELS = (
    "linear trees mlp gru32 gru64 gru128 stacked cnn tcn mixer attention lstm".split()
)
STEPS = (168, 168, 168, 120, 120, 90)
CLOCKS = (1, 2, 4, 6, 12, 24)


def write(name, rows):
    with (OUT / f"campaign-{name}.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerows(rows)


def sequence(p, x, u):
    # Compress long windows to 12 chronological bins before learning.
    blocks = []
    for step, n in zip(CLOCKS, STEPS, strict=True):
        if u > step:
            blocks.append(np.zeros((len(p), 12, 5), np.float32))
            continue
        r = np.log(p / np.roll(p, step))
        r[:step] = np.nan
        v = np.column_stack(
            [r, abs(r), np.minimum(r, 0) ** 2, np.isfinite(r), x[:, 15]]
        )
        cumulative = np.nan_to_num(v)
        for offset in range(step):
            cumulative[offset::step] = np.cumsum(cumulative[offset::step], 0)
        edges = (np.linspace(n, 0, 13).round().astype(int)) * step
        idx = np.arange(len(p))[:, None] - edges
        c = cumulative[idx.clip(min=0)]
        c[idx < 0] = 0
        blocks.append(np.diff(c, axis=1) / (-np.diff(edges) / step)[None, :, None])
    return np.concatenate(blocks, axis=2).astype("f")


def splits(t, end, day):
    d = day * 24
    return (
        end < d - 90 * 24,
        (t >= d - 90 * 24) & (end < d - 45 * 24),
        (t >= d - 45 * 24) & (end < d),
        (t >= d) & (t < d + 60 * 24),
    )


def panel():
    excluded = held()
    groups = assemble(universe())
    chunks = []
    for j, g in enumerate(groups):
        v, s, u, h, t, r, w, x, z, p = g
        if v == "nobitex" and s in excluded:
            continue
        # Rotate among source-aligned hours without consulting outcomes.
        ix = np.flatnonzero(t % 24 == ((t // 24 * 5 + j) % 24 if u == 1 else 0))
        if not len(ix):
            continue
        a = t[ix]
        chunks.append((j, a, r[ix], w[ix]))
    return groups, chunks


def targets(g, t):
    v, s, u, h, _, _, _, x, z, p = g
    a = t + u
    ret = p[a + h] / p[a] - 1
    sigma = np.sqrt(np.maximum(x[t, 22] ** 2, 1e-6) * h / 24)
    hurdle = 0.005 + 0.25 * sigma
    path = (
        np.lib.stride_tricks.sliding_window_view(p[::u], h // u + 1)[a // u]
        / p[a, None]
        - 1
    )
    complete = np.isfinite(path).all(1)
    barrier = np.maximum(0.01, sigma[:, None])
    hit = np.abs(path) >= barrier
    first = hit.argmax(1)
    up = path[np.arange(len(t)), first] > 0
    return np.column_stack(
        [
            ret > 0.01,
            ret > hurdle,
            np.where(complete, up, np.nan),
            ret,
            np.where(complete, path.min(1), np.nan),
            np.where(complete, path.max(1), np.nan),
            np.where(complete & hit.any(1) & up, first * u, np.nan),
        ]
    )


def context(g, t):
    v, s, u, h, _, _, _, x, *_ = g
    return np.column_stack(
        [x[t], np.log(h) * np.ones(len(t)), x[t, 22], x[t, 1] * x[t, 22]]
    ).astype("f")


def data(groups, chunks):
    seqs = []
    features = []
    ys = []
    times = []
    key = None
    for j, t, _, _ in chunks:
        g = groups[j]
        v, s, u, h = g[:4]
        if key != (v, s, u):
            key = (v, s, u)
            seq = sequence(g[-1], g[7], u)
        seqs.append(seq[t])
        features.append(context(g, t))
        ys.append(targets(g, t))
        times.append(np.column_stack([t, t + u + h, np.repeat(v == "wallex", len(t))]))
    return tuple(map(np.concatenate, [seqs, features, ys, times]))


class Encoder(nn.Module):
    def __init__(self, name, width):
        super().__init__()
        self.name = name
        n = int(name[3:]) if name.startswith("gru") else 32
        self.project = nn.Linear(30, n)
        if name == "mlp":
            self.block = nn.Sequential(nn.Flatten(), nn.Linear(12 * n, n), nn.SiLU())
        elif name == "mixer":
            self.time = nn.Sequential(nn.Linear(12, 24), nn.GELU(), nn.Linear(24, 12))
            self.block = nn.Sequential(nn.Linear(n, 64), nn.GELU(), nn.Linear(64, n))
        elif name == "tcn":
            self.block = nn.Sequential(
                *[
                    m
                    for d in (1, 2, 4)
                    for m in (
                        nn.ConstantPad1d((2 * d, 0), 0),
                        nn.Conv1d(n, n, 3, dilation=d),
                        nn.GELU(),
                    )
                ]
            )
        else:
            if name == "cnn":
                self.conv = nn.Sequential(
                    nn.ConstantPad1d((2, 0), 0), nn.Conv1d(n, n, 3), nn.GELU()
                )
            if name == "attention":
                self.att = nn.Linear(n, 1)
            if name == "stacked":
                self.second = nn.GRU(n, n, batch_first=True)
            self.block = (nn.LSTM if name == "lstm" else nn.GRU)(n, n, batch_first=True)
        self.head = nn.Sequential(
            nn.Linear(n + width, 48), nn.SiLU(), nn.Dropout(0.1), nn.Linear(48, 6)
        )

    def forward(self, s, x):
        a = self.project(s)
        if self.name == "mlp":
            out = self.block(a) + a.mean(1)
        elif self.name == "mixer":
            z = a + self.time(a.transpose(1, 2)).transpose(1, 2)
            out = (z + self.block(z)).mean(1)
        elif self.name == "tcn":
            out = self.block(a.transpose(1, 2))[:, :, -1]
        else:
            if self.name == "cnn":
                a = self.conv(a.transpose(1, 2)).transpose(1, 2)
            z = self.block(a)[0]
            if self.name == "stacked":
                z = z + self.second(z)[0]
            out = (
                (z * self.att(z).softmax(1)).sum(1)
                if self.name == "attention"
                else z[:, -1]
            )
        return self.head(torch.cat([out, x], 1))


def objective(pred, y, name):
    z = pred[:, 0]
    p = z.sigmoid()
    a = y[:, 0]
    ce = F.binary_cross_entropy_with_logits(z, a, reduction="none")
    if name == "focal":
        return ((1 - (-ce).exp()) ** 2 * ce).mean()
    if name == "weighted":
        return (ce * (1 + a)).mean()
    alpha = 0.5 if name == "soft" else 0.3
    tp = (a * p).sum()
    tv = 1 - tp / (
        tp + alpha * ((1 - a) * p).sum() + (1 - alpha) * (a * (1 - p)).sum() + 1e-6
    )
    if name in ("soft", "tversky"):
        return tv
    if name == "hybrid":
        return ce.mean() + 0.3 * tv + 0.2 * ((a - p) ** 2).mean()
    if name == "joint":
        valid = torch.isfinite(y[:, 2])
        loss = ce.mean() + F.binary_cross_entropy_with_logits(pred[:, 1], y[:, 1])
        if valid.any():
            loss = loss + F.binary_cross_entropy_with_logits(
                pred[valid, 2], y[valid, 2]
            )
            loss = loss + 0.1 * F.smooth_l1_loss(pred[valid, 3:], 10 * y[valid, 3:6])
        return loss
    return ce.mean()


def scale(arr, m):
    return [(v[m].mean(0), np.maximum(v[m].std(0), 1e-6)) for v in arr]


def transform(arr, params):
    return [
        torch.tensor(np.clip((a - mu) / sd, -6, 6), dtype=torch.float32)
        for a, (mu, sd) in zip(arr, params, strict=True)
    ]


def train(train, val, model, loss, seed, logs, tag):
    torch.manual_seed(seed)
    net = Encoder(model, train[1].size(1))
    opt = torch.optim.AdamW(net.parameters(), lr=0.003)
    best = np.inf
    for epoch in range(1, 61):
        total = 0
        net.train()
        for ix in torch.randperm(len(train[0])).split(1024):
            value = objective(net(train[0][ix], train[1][ix]), train[2][ix], loss)
            opt.zero_grad()
            value.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 1, error_if_nonfinite=True)
            opt.step()
            total += value.item() * len(ix)
        net.eval()
        with torch.no_grad():
            pred = net(*val[:2])
            score = objective(pred, val[2], loss).item()
            ap = average_precision_score(val[2][:, 0].numpy(), pred[:, 0].numpy())
        if score < best - 1e-4:
            best = score
            at = epoch
            state = {k: v.clone() for k, v in net.state_dict().items()}
        logs.append(
            [tag, model, loss, seed, epoch, total / len(train[0]), score, ap, at]
        )
        if epoch - at >= 6:
            break
    net.load_state_dict(state)
    return net


def prepare(data, day):
    s, x, y, ts = data
    tr, va, cal, test = splits(ts[:, 0], ts[:, 1], day)
    params = scale((s, x), tr)
    a, b = transform((s, x), params)
    target = torch.tensor(y, dtype=torch.float32)
    return params, [(a[m], b[m], target[m]) for m in (tr, va, cal, test)]


def main():
    torch.set_num_threads(2)
    groups, chunks = panel()
    raw = data(groups, chunks)
    np.savez(ROOT / "development.npz", *raw)
    params, (tr, va, _, _) = prepare(raw, 180)
    print(len(tr[0]), len(va[0]), flush=True)
    logs = [
        ["stage", "model", "loss", "seed", "epoch", "train", "validation", "AP", "best"]
    ]
    results = [["model", "AP", "brier", "parameters"]]
    for name in MODELS:
        if name in ("linear", "trees"):
            clf = (
                LogisticRegression(max_iter=1000, C=0.03)
                if name == "linear"
                else HistGradientBoostingClassifier(
                    max_iter=60, max_leaf_nodes=9, early_stopping=False, random_state=13
                )
            )

            def flat(data):
                return torch.cat([data[0].mean(1), data[1]], 1).numpy()

            pred = clf.fit(flat(tr), tr[2][:, 0].numpy()).predict_proba(flat(va))[:, 1]
            n = 0
        else:
            net = train(tr, va, name, "bce", 13, logs, "screen")
            with torch.no_grad():
                pred = net(*va[:2])[:, 0].sigmoid().numpy()
            n = sum(p.numel() for p in net.parameters())
        y = va[2][:, 0].numpy()
        results.append(
            [name, average_precision_score(y, pred), np.mean((y - pred) ** 2), n]
        )
        print(results[-1], flush=True)
        write("architecture", results)
        write("curves", logs)


if __name__ == "__main__":
    main()
