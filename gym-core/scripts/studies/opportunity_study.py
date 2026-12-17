"""Historical opportunity screen, no trading or deployment integration."""

import csv
import gzip
import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import datetime

import numpy as np
import torch
from eight_screen import DATA, OUT, START, T, books, load, round_trip
from sklearn.linear_model import LogisticRegression
from torch import nn

CACHE = DATA / "research/opportunity"
HOURS = (6, 12, 24, 72, 168, 336, 720)
CLOCKS = (1, 2, 4, 6, 12, 24)
FOLDS = (180, 240, 300)
SEEDS = (13, 37, 71, 91, 113)
HURDLE = 0.01


def read(name):
    with (OUT / name).open() as f:
        return list(csv.DictReader(f))


def write(name, rows):
    with (OUT / ("opportunity-" + name + ".csv")).open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerows(rows)


def universe():
    cases = defaultdict(list)
    for r in read("small-order-audit.csv"):
        if r["tier"] != "reference":
            cases[r["venue"], r["symbol"]].append(r)
    for r in read("model-universe.csv"):
        cases[r["venue"], r["symbol"]].append(r)
    return cases


def series(db, v, s, u):
    p = np.full(len(T), np.nan)
    vol = p.copy()
    if u == 24:
        p, _ = load(db, v, s, True)
        return p, vol
    if v == "wallex":
        for t, c, q in db.execute(
            "SELECT t,c,v FROM packed_venue_candles WHERE resolution='1h' AND instrument_id=? AND t>='2025-12-15' AND CAST(v AS REAL)>0 AND CAST(c AS REAL)>0",
            ("wallex:" + s,),
        ):
            k = int(datetime.fromisoformat(t).timestamp() // 3600) + 1 - START
            if 0 <= k < len(T):
                p[k] = float(c) / (1e8 if isinstance(c, int) else 1)
                vol[k] = float(q)
    else:
        path = CACHE / (s + ".gz")
        if path.exists():
            with gzip.open(path) as f:
                rows = json.load(f)
        else:
            rows = {}
            for path in sorted(
                (DATA / "research/dominance-dec17").glob(f"hour-{s}-*.json.gz")
            ):
                with gzip.open(path) as f:
                    j = json.load(f)
                rows.update(
                    {t: (c, q) for t, c, q in zip(j["t"], j["c"], j["v"], strict=True)}
                )
        for t, (c, q) in rows.items():
            k = (int(t) + 5400) // 3600 - START
            if 0 <= k < len(T) and float(c) > 0 and float(q) > 0:
                p[k] = float(c)
                vol[k] = float(q)
    return p, vol


def lag(a, k):
    return np.r_[np.full(k, np.nan), a[:-k]]


def design(data, v, s, family, u):
    p, vol = data[v, s]
    z = np.log(p)

    def change(a, k):
        return np.log(a / lag(a, k))

    btc = data[v, "BTCUSDT"][0]
    fx = data["wallex", "USDTTMN"][0]
    other = data.get(
        ("wallex" if v == "nobitex" else "nobitex", s), (np.full(len(T), np.nan),)
    )[0]
    one = change(p, 24)
    coeff = [one, change(p, 72), change(p, 168)]
    extra = [change(p, max(u, k)) for k in (1, 6, 12, 48, 336)]
    extra.extend(
        [
            change(btc, 24),
            change(btc, 168),
            one - change(btc, 24),
            change(fx, 24),
            one - change(fx, 24) if s.endswith("TMN") else one,
            np.log(p / other),
            change(other, 24),
            np.log(vol / lag(vol, 24)),
        ]
    )
    extra.extend(
        [
            np.sin(T * np.pi / 12),
            np.cos(T * np.pi / 12),
            np.sin(T * np.pi / 84),
            np.cos(T * np.pi / 84),
        ]
    )
    for k in (3, 7, 14):
        stack = np.array([lag(one, i * 24) if i else one for i in range(k)])
        extra.extend(
            [np.sqrt(np.mean(stack**2, 0)), np.mean(np.minimum(stack, 0) ** 2, 0)]
        )
    flags = [
        float(v == "wallex"),
        float(s.endswith("TMN")),
        float(family == "gold"),
        float(family == "fund"),
        float(u == 24),
    ]
    arr = np.column_stack(coeff + extra)
    arr = np.column_stack(
        [np.nan_to_num(arr), np.isnan(arr), np.tile(flags, (len(T), 1))]
    )
    seq = np.column_stack([z - lag(z, k * 24) for k in range(14, 0, -1)])
    return arr, np.nan_to_num(seq)


def sample(p, t, h, u):
    # Entry and exit are both after the prediction. Require observed endpoints.
    t = t[(t >= 336) & (t + u + h < len(p))]
    t = t[np.isfinite(p[t] + p[t + u] + p[t + u + h] + p[t - 24] + p[t - 168])]
    a = t + u
    b = a + h
    ret = p[b] / p[a] - 1
    # Drawdown is only scored on complete paths.
    path = np.lib.stride_tricks.sliding_window_view(p[::u], h // u + 1)
    worst = path.min(1)[a // u] / p[a] - 1
    return t, ret, worst


def assemble(cases):
    groups = []
    with closing(
        sqlite3.connect((DATA / "live/market.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        for u in (1, 24):
            data = {k: series(db, *k, u) for k in set(cases) | {("wallex", "USDTTMN")}}
            for (v, s), rules in cases.items():
                p = data[v, s][0]
                x, z = design(data, v, s, rules[0].get("family", "crypto"), u)
                for h in HOURS:
                    if h < u:
                        continue
                    t, r, w = sample(p, T[::u], h, u)
                    groups.append((v, s, u, h, t, r, w, x, z, p))
    return groups


def partition(t, span, boundary):
    test = boundary * 24
    val = test - 45 * 24
    return (
        t + span < val,
        (t >= val) & (t + span < test),
        (t >= test) & (t < test + 60 * 24),
    )


def encode(g, t):
    _, _, _, h, _, _, _, x, z, _ = g
    # First four columns form the price-only comparator.
    flags = x[t, -5:]
    return np.column_stack(
        [
            x[t, :3],
            np.full(len(t), np.log(h)),
            x[t, 3:-5],
            flags,
            flags * x[t, 1, None],
            flags * np.log(h),
        ]
    ), z[t]


class Net(nn.Module):
    def __init__(self, width):
        super().__init__()
        self.cell = nn.GRU(1, 16, batch_first=True)
        self.head = nn.Sequential(
            nn.Linear(width + 16, 32), nn.SiLU(), nn.Dropout(0.1), nn.Linear(32, 3)
        )

    def forward(self, x, z):
        return self.head(torch.cat([x, self.cell(z[:, :, None])[0][:, -1]], 1))


def objective(pred, y):
    cls = nn.functional.binary_cross_entropy_with_logits(pred[:, 0], y[:, 0])
    reg = nn.functional.smooth_l1_loss(pred[:, 1], y[:, 1])
    ix = torch.isfinite(y[:, 2])
    risk = nn.functional.smooth_l1_loss(pred[ix, 2], y[ix, 2]) if ix.any() else 0
    return cls + 0.25 * reg + 0.15 * risk


def fit_net(train, val, seed, fold, logs, loss_fn=objective):
    torch.manual_seed(seed)
    net = Net(train[0].shape[1])
    opt = torch.optim.AdamW(net.parameters(), lr=0.002, weight_decay=0.01)
    best = np.inf
    saved = None
    for epoch in range(1, 101):
        net.train()
        total = 0.0
        for ix in torch.randperm(len(train[0])).split(1024):
            loss = loss_fn(net(train[0][ix], train[1][ix]), train[2][ix])
            opt.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 1.0, error_if_nonfinite=True)
            opt.step()
            total += loss.item() * len(ix)
        net.eval()
        with torch.no_grad():
            score = loss_fn(net(*val[:2]), val[2]).item()
        if score < best - 1e-4:
            best = score
            chosen = epoch
            saved = {k: t.clone() for k, t in net.state_dict().items()}
        logs.append([fold, seed, epoch, total / len(train[0]), score, chosen])
        if epoch - chosen >= 10:
            break
    net.load_state_dict(saved)
    print(fold, seed, epoch, chosen, flush=True)
    return net


def fit(groups, fold, logs):
    chunks = [[], []]
    for j, g in enumerate(groups):
        v, s, u, h, t, r, w, *_ = g
        # Sample one phase per day, rotated across markets, to limit near-duplicates.
        for k, mask in enumerate(partition(t, h + u, fold)[:2]):
            ix = np.flatnonzero(mask)
            if not len(ix):
                continue
            if u == 1:
                ix = ix[t[ix] % 24 == (j + 3 * (t[ix] // 24)) % 24]
            if k == 0:
                ix = ix[(t[ix] // 24) % 3 == j % 3]
            if not len(ix):
                continue
            x, z = encode(g, t[ix])
            y = np.column_stack(
                [r[ix] > HURDLE, np.clip((r[ix] - HURDLE) * 10, -5, 5), 10 * w[ix]]
            )
            chunks[k].append((x, z, y))
    train, val = [list(map(np.vstack, zip(*parts, strict=True))) for parts in chunks]
    mu = train[0].mean(0)
    sd = np.maximum(train[0].std(0), 1e-6)

    def scale(x, z):
        return np.clip((x - mu) / sd, -6, 6), np.clip(z * 10, -6, 6)

    def tensor(arr):
        return torch.tensor(arr, dtype=torch.float32)

    def pack(a):
        return [tensor(t) for t in (*scale(*a[:2]), a[2])]

    tr, va = pack(train), pack(val)
    controls = []
    for k in (4, len(mu) - 15, len(mu)):
        clf = LogisticRegression(C=0.1, max_iter=1500, tol=1e-6).fit(
            tr[0].numpy()[:, :k], train[2][:, 0]
        )
        assert clf.n_iter_[0] < 1500
        controls.append((k, clf))
    nets = [fit_net(tr, va, seed, fold, logs) for seed in SEEDS]

    @torch.inference_mode()
    def predict(x, z):
        a, b = scale(x, z)
        out = torch.stack([net(tensor(a), tensor(b)) for net in nets])
        return np.column_stack(
            [
                *[clf.predict_proba(a[:, :k])[:, 1] for k, clf in controls],
                out[:, :, 0].sigmoid().mean(0).numpy(),
                out[:, :, 1:].mean(0).numpy() / 10,
                out[:, :, 0].sigmoid().std(0, correction=0).numpy(),
            ]
        )

    torch.save(
        {
            "mean": torch.tensor(mu),
            "sd": torch.tensor(sd),
            "models": [net.state_dict() for net in nets],
            "controls": [
                (k, torch.tensor(clf.coef_), torch.tensor(clf.intercept_))
                for k, clf in controls
            ],
        },
        CACHE / f"fold-{fold}.pt",
    )
    return predict


def evaluate(groups, cases):
    logs = [["fold", "seed", "epoch", "train", "validation", "best_epoch"]]
    metrics = [
        [
            "venue",
            "symbol",
            "clock",
            "horizon",
            "fold",
            "source",
            "model",
            "n",
            "positives",
            "alerts",
            "tp",
            "accuracy",
            "precision",
            "recall",
            "f1",
            "brier",
            "mean_net_alert",
            "mae_net",
            "mae_downside",
            "n_downside",
        ]
    ]
    trades = [
        [
            "venue",
            "symbol",
            "clock",
            "horizon",
            "fold",
            "source",
            "size",
            "policy",
            "trades",
            "missing",
            "gross",
            "net",
            "stress",
            "depth_pairs",
            "depth_net",
        ]
    ]
    coverage = [
        [
            "venue",
            "symbol",
            "clock",
            "horizon",
            "fold",
            "source",
            "train",
            "validation",
            "test",
            "status",
        ]
    ]
    book = books()
    held = {
        r["symbol"] for r in read("eight-coverage.csv") if r["status"] == "no_hourly"
    }
    train_groups = [g for g in groups if g[0] == "wallex" or g[1] not in held]
    predictors = {}
    for fold in FOLDS:
        predictors[fold] = fit(train_groups, fold, logs)
        write("learning", logs)
    if len(cases) == 133:
        import time

        for _ in range(240):
            if all((CACHE / (s + ".gz")).exists() for s in held):
                break
            time.sleep(5)
        else:
            raise RuntimeError("Hourly downloads incomplete")
        time.sleep(2)
        groups = assemble(cases)
    for fold, predict in predictors.items():
        print("Scoring", fold, flush=True)
        covered = set()
        for g in groups:
            v, s, u, h, t, r, w, x, z, p = g
            tr, va, te = partition(t, h + u, fold)
            ix = np.flatnonzero(te)
            if not len(ix):
                continue
            outputs = None
            for clock in CLOCKS:
                if clock < u or (v, s, h, clock) in covered:
                    continue
                pick = t % clock == 0
                counts = [int((pick & mask).sum()) for mask in (tr, va, te)]
                if min(np.array(counts) * clock / 24 - [30, 5, 10]) < 0:
                    continue
                covered.add((v, s, h, clock))
                key = [v, s, clock, h, fold, u]
                coverage.append([*key, *counts, "tested"])
                if outputs is None:
                    outputs = predict(*encode(g, t[ix]))
                i = ix[pick[ix]]
                q = outputs[pick[ix]]
                ret = r[i]
                y = ret > HURDLE
                risk = np.isfinite(w[i])
                strategies = {"trend": x[t[i], 2] > 0}
                for name, col, mask in [
                    ("price", 0, q[:, 0] > 0.5),
                    ("expanded", 1, q[:, 1] > 0.5),
                    ("specialized", 2, q[:, 2] > 0.5),
                    ("gru", 3, q[:, 3] > 0.5),
                    (
                        "selective",
                        3,
                        (q[:, 3] > 0.6)
                        & (q[:, 6] < 0.06)
                        & (q[:, 4] > 0)
                        & (q[:, 5] > -0.10),
                    ),
                    ("meta", 3, (q[:, 3] > 0.5) & strategies["trend"]),
                ]:
                    tp = int((y & mask).sum())
                    alerts = int(mask.sum())
                    metrics.append(
                        [
                            *key,
                            name,
                            len(i),
                            y.sum(),
                            alerts,
                            tp,
                            (mask == y).mean(),
                            tp / max(1, alerts),
                            tp / max(1, y.sum()),
                            2 * tp / max(1, alerts + y.sum()),
                            np.mean((q[:, col] - y) ** 2),
                            np.mean(ret[mask] - HURDLE) if alerts else "",
                            np.mean(abs(q[:, 4] - ret + HURDLE))
                            if name == "gru"
                            else "",
                            np.mean(abs(q[risk, 5] - w[i][risk]))
                            if name == "gru" and risk.any()
                            else "",
                            risk.sum(),
                        ]
                    )
                    strategies[name] = mask
                rules = []
                for rule in cases[v, s]:
                    if "clock" in rule and rule["clock"] != (
                        "1day" if clock == 24 else f"{clock}h"
                    ):
                        continue
                    if (
                        "horizon" in rule
                        and h >= 168
                        and int(rule["horizon"]) * 24 != h
                    ):
                        continue
                    size = int(rule.get("size", 250))
                    cost = float(rule.get("rt_bp", rule.get("rt250"))) / 10000
                    stress = float(rule.get("p95_bp", rule.get("p95"))) / 10000
                    if size not in [a[0] for a in rules]:
                        rules.append((size, cost, max(stress, 2 * cost)))
                # Missing future observations must not filter entry decisions.
                origins = T[
                    (T % clock == 0) & (T >= fold * 24) & (T + u + h < (fold + 60) * 24)
                ]
                origins = origins[
                    np.isfinite(p[origins] + p[origins - 24] + p[origins - 168])
                ]
                unseen = origins[~np.isin(origins, t[i])]
                invalid = {}
                if len(unseen):
                    m = predict(*encode(g, unseen))
                    trend = x[unseen, 2] > 0
                    invalid = {
                        "trend": trend,
                        "price": m[:, 0] > 0.5,
                        "expanded": m[:, 1] > 0.5,
                        "specialized": m[:, 2] > 0.5,
                        "gru": m[:, 3] > 0.5,
                        "selective": (m[:, 3] > 0.6)
                        & (m[:, 6] < 0.06)
                        & (m[:, 4] > 0)
                        & (m[:, 5] > -0.10),
                        "meta": (m[:, 3] > 0.5) & trend,
                    }
                for name, signal in strategies.items():
                    last = -1
                    chosen = []
                    unknown = False
                    events = [
                        (t[j], j) for j in i[signal] if t[j] + u + h < (fold + 60) * 24
                    ]
                    if invalid:
                        events.extend((a, None) for a in unseen[invalid[name]])
                    for when, j in sorted(events):
                        if when + u > last:
                            if j is None:
                                unknown = True
                                break
                            chosen.append(j)
                            last = t[j] + u + h
                    gross = np.nan if unknown else sum(r[j] for j in chosen)
                    for size, cost, stress in rules:
                        pairs = []
                        if v == "nobitex" and s.endswith("USDT"):
                            for j in chosen:
                                a = t[j] + u
                                fill = round_trip(
                                    book.get((s, a)), book.get((s, a + h)), size
                                )
                                if fill is not None:
                                    pairs.append(fill)
                        n = len(chosen)
                        trades.append(
                            [
                                *key,
                                size,
                                name,
                                n,
                                n - len(pairs),
                                gross,
                                gross - n * cost,
                                gross - n * stress,
                                len(pairs),
                                sum(pairs) if pairs else "",
                            ]
                        )
        for v, s in cases:
            for h in HOURS:
                for c in CLOCKS:
                    if (v, s, h, c) not in covered:
                        coverage.append(
                            [v, s, c, h, fold, "", "", "", "", "insufficient"]
                        )
        write("coverage", coverage)
        write("metrics", metrics)
        write("returns", trades)


if __name__ == "__main__":
    torch.set_num_threads(2)
    cases = universe()
    held_out = {
        r["symbol"] for r in read("eight-coverage.csv") if r["status"] == "no_hourly"
    }
    evaluate(
        assemble(
            {k: v for k, v in cases.items() if k[0] == "wallex" or k[1] not in held_out}
        ),
        cases,
    )
