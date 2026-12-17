"""Frozen-date retrospective screen. Never authorizes execution."""

import csv
import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import datetime

import numpy as np
import torch
from lower_clock_replay import DATA, OUT, prices
from sklearn.linear_model import LogisticRegression, Ridge
from torch import nn

CLOCKS = (1, 2, 4, 6, 12, 24)
START = int(np.datetime64("2025-12-17", "h").astype(int))
T = np.arange(360 * 24)
DAY = T // 24


def load(db, v, s, daily_only=False):
    raw = {} if daily_only else dict(prices(db, None, v, s, 60))
    if raw:
        return np.array(
            [
                raw.get(int(t) * 60 - (30 if v == "nobitex" else 0), np.nan)
                for t in START + T
            ]
        ), 1
    if v == "nobitex":
        path = DATA / "research/dominance-dec17" / (s.replace("TMN", "IRT") + ".json")
        if not path.exists():
            return np.full(len(T), np.nan), 24
        j = json.loads(path.read_text())
        # use only after the next UTC midnight
        daily = {
            int(t) // 86400 + 2: float(c)
            for t, c, q in zip(j["t"], j["c"], j["v"], strict=True)
            if float(q) > 0 and float(c) > 0
        }
    else:
        daily = {
            int(np.datetime64(t[:10], "D").astype(int)) + 1: float(c)
            for t, c in db.execute(
                "SELECT t,c FROM venue_candles WHERE instrument_id=? AND resolution='1d' AND CAST(v AS REAL)>0 AND CAST(c AS REAL)>0",
                ("wallex:" + s,),
            )
        }
    return np.array(
        [daily.get(int(t) // 24, np.nan) if t % 24 == 0 else np.nan for t in START + T]
    ), 24


def rolling(x, n):
    z = np.r_[0, np.cumsum(np.nan_to_num(x))]
    count = np.r_[0, np.cumsum(np.isfinite(x))]
    k = count[n:] - count[:-n]
    return np.r_[
        np.full(n - 1, np.nan),
        np.where(k >= 0.9 * n, (z[n:] - z[:-n]) * n / np.maximum(k, 1), np.nan),
    ]


def features(price, u):
    p = np.log(price[::u])
    r = np.diff(p, prepend=np.nan)
    n = 24 // u

    def rv(days):
        return np.maximum(rolling(r * r, n * days) / days, 1e-10)

    a, b, c = rv(1), rv(7), rv(30)
    down = rolling(np.minimum(r, 0) ** 2, n * 7) / 7
    quart = np.sqrt(rolling(r**4, n) * n / 3)
    jump = np.maximum(0, a - np.pi / 2 * rolling(abs(r * np.r_[np.nan, r[:-1]]), n))
    z = np.log(a / c)
    cols = [z, np.log(b / c), np.log(c), down / b, quart / a * z, jump / a]
    for h in (1, 2, 4, 6, 12, 24):
        k = max(1, h // u)
        cols.append((p - np.roll(p, k)) / np.sqrt(c))
    seq = np.stack([np.roll(z, i * n) for i in reversed(range(14))], 1)
    target = np.log(np.roll(b, -7 * n) / c)
    alert = np.log(np.roll(rv(14), -14 * n) / c)
    valid = (
        np.isfinite(p)
        & (np.arange(len(p)) >= 44 * n)
        & (np.arange(len(p)) < len(p) - 14 * n)
    )
    x = np.column_stack(cols)
    ix = np.flatnonzero(valid & np.isfinite(np.c_[x, seq, target, alert]).all(1))
    return ix * u, x[ix], seq[ix], target[ix], alert[ix]


def neural(cell, pretrain, x, y, train):
    torch.manual_seed(77)
    net = cell(1, 12, batch_first=True)
    head = nn.Linear(12, 1)
    a = torch.tensor(x[:, :, None], dtype=torch.float32)
    b = torch.tensor(y, dtype=torch.float32)
    ids = torch.tensor(np.flatnonzero(train))
    for pre in [True, False] if pretrain else [False]:
        opt = torch.optim.AdamW([*net.parameters(), *head.parameters()], lr=0.005)
        for _ in range(4 if pre else 8):
            for batch in ids[torch.randperm(len(ids))[:4096]].split(256):
                t = a[batch]
                pred = head(net(t)[0]).squeeze(-1)
                loss = (
                    nn.functional.smooth_l1_loss(pred[:, :-1], t[:, 1:, 0])
                    if pre
                    else nn.functional.smooth_l1_loss(pred[:, -1], b[batch])
                )
                opt.zero_grad()
                loss.backward()
                nn.utils.clip_grad_norm_(net.parameters(), 1.0)
                opt.step()
    with torch.no_grad():
        return (
            torch.cat([head(net(t)[0][:, -1]) for t in a.split(1024)]).flatten().numpy()
        )


def stats(y, a):
    tp = (y & a).sum()
    return [
        (y == a).mean(),
        tp / max(1, a.sum()),
        tp / max(1, y.sum()),
        2 * tp / max(1, y.sum() + a.sum()),
        a.mean(),
    ]


def write(name, rows):
    with (OUT / f"eight-{name}.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerows(rows)


def books():
    result = {}
    with closing(
        sqlite3.connect(
            (DATA / "live/multi_venue_quotes.sqlite3").as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        for s, t, d in db.execute(
            "SELECT symbol,ts_avail,depth_json FROM venue_quotes WHERE venue='nobitex' AND ts_avail>='2026-09-03' AND ts_avail<'2026-12-12' AND depth_json IS NOT NULL ORDER BY ts_avail"
        ):
            stamp = datetime.fromisoformat(t).timestamp()
            if stamp % 3600 <= 60:
                result.setdefault((s, int(stamp // 3600) - START), json.loads(d))
    return result


def round_trip(entry, exit_book, size):
    if (
        not entry
        or not exit_book
        or any(
            not b or not a or float(b[0][0]) >= float(a[0][0])
            for b, a in (entry, exit_book)
        )
    ):
        return None
    cash = size
    units = 0.0
    for price, qty in entry[1]:
        value = min(cash, float(price) * float(qty))
        units += value / float(price)
        cash -= value
    if cash > 1e-8:
        return None
    for price, qty in exit_book[0]:
        sale = min(units, float(qty))
        cash += sale * float(price)
        units -= sale
    return cash / size * (1 - 0.0013) ** 2 - 1 if units <= 1e-12 else None


def main():
    book = books()
    fills = [
        [
            "venue",
            "symbol",
            "hours",
            "size",
            "days",
            "policy",
            "entry_hour",
            "exit_hour",
            "net",
        ]
    ]
    torch.set_num_threads(2)
    cases = defaultdict(list)
    for name in ("small-order-audit", "model-universe"):
        with (OUT / (name + ".csv")).open() as f:
            for r in csv.DictReader(f):
                if r["tier"] != "reference":
                    cases[r["venue"], r["symbol"]].append(r)
    coverage = [
        [
            "venue",
            "symbol",
            "hours",
            "source_hours",
            "train",
            "validation",
            "test",
            "status",
        ]
    ]
    metrics = [
        [
            "venue",
            "symbol",
            "hours",
            "model",
            "n",
            "mae7",
            "accuracy",
            "precision",
            "recall",
            "f1",
            "rate",
            "brier",
            "delay_mae",
            "outage_mae",
        ]
    ]
    trades = [
        [
            "venue",
            "symbol",
            "hours",
            "size",
            "days",
            "policy",
            "trades",
            "missing",
            "net_stakes",
            "stress_stakes",
            "status",
        ]
    ]
    records = []
    with closing(
        sqlite3.connect((DATA / "live/market.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        for v, s in sorted(cases):
            p, u = load(db, v, s)
            t, x, z, y, event = features(p, u)
            for h in CLOCKS:
                mask = t % h == 0 if h >= u else np.zeros(len(t), bool)
                d = DAY[t[mask]]
                counts = [int(q.sum()) for q in splits(d)]
                ok = min(np.array(counts) * h / 24 >= [45, 15, 30])
                if h == 24 and not ok and u == 1:
                    p, u = load(db, v, s, True)
                    t, x, z, y, event = features(p, u)
                    mask = t % 24 == 0
                    counts = [int(q.sum()) for q in splits(DAY[t[mask]])]
                    ok = all(np.array(counts) >= [45, 15, 30])
                coverage.append(
                    [
                        v,
                        s,
                        h,
                        u,
                        *counts,
                        "tested" if ok else "no_hourly" if h < u else "insufficient",
                    ]
                )
                if ok:
                    records.append(
                        (v, s, h, p, u, t[mask], x[mask], z[mask], y[mask], event[mask])
                    )
    write("coverage", coverage)
    for h in CLOCKS:
        for u in (1, 24):
            group = [r for r in records if r[2] == h and r[4] == u]
            if not group:
                continue
            t, x, z, y, e = [
                np.concatenate([r[j] for r in group]) for j in range(5, 10)
            ]
            tr, va, te = splits(DAY[t])
            loc = np.concatenate([np.repeat(r[0], len(r[5])) for r in group])
            x = np.clip((x - x[tr].mean(0)) / np.maximum(x[tr].std(0), 1e-6), -5, 5)
            predictions = {"persistence": np.concatenate([r[6][:, 1] for r in group])}
            for model, k in [("har", 3), ("asym_q_jump", 6), ("multi", 12)]:
                predictions[model] = (
                    Ridge(alpha=50).fit(x[tr, :k], y[tr]).predict(x[:, :k])
                )
            for model, cell, pre in [
                ("gru", nn.GRU, False),
                ("lstm", nn.LSTM, False),
                ("pre_gru", nn.GRU, True),
            ]:
                predictions[model] = neural(cell, pre, np.clip(z, -6, 6), y, tr)
            label = e > np.quantile(e[tr], 0.8)
            clf = LogisticRegression().fit(x[tr], label[tr])
            prob = clf.predict_proba(x)[:, 1]
            calibrated = prob.copy()
            tune = va & (DAY[t] >= 228)
            if not tune.any():
                raise ValueError("No matured validation for threshold selection")
            for venue in set(loc):
                use = va & (DAY[t] < 214) & (loc == venue)
                if len(np.unique(label[use])) == 2:
                    cal = LogisticRegression(C=0.05).fit(prob[use, None], label[use])
                    ix = loc == venue
                    calibrated[ix] = (
                        0.5 * prob[ix] + 0.5 * cal.predict_proba(prob[ix, None])[:, 1]
                    )
            policies = {}
            for name, q in [("fixed", prob), ("calibrated", calibrated)]:
                policies[name] = (
                    q,
                    np.quantile(q[tr] if name == "fixed" else q[tune], 0.8),
                )
            policies["matched"] = (prob, np.quantile(prob[tune], 0.8))
            for j, name in [(1, "precision"), (2, "recall"), (3, "f1")]:
                cuts = np.quantile(prob[tune], [0.65, 0.75, 0.8, 0.85, 0.9])
                policies[name] = (
                    prob,
                    max(cuts, key=lambda c: stats(label[tune], prob[tune] > c)[j]),
                )
            start = 0
            for v, s, _, p, _, times, *_ in group:
                ix = np.arange(start, start + len(times))
                start += len(times)
                ii = ix[te[ix]]
                for model, pred in predictions.items():
                    good = ii[(t[ii] - t[ii - 1] == h) & (ii > ix[0])]
                    lag = 24 // h
                    gap = ii[
                        (ii >= ix[0] + lag) & (t[ii] - t[np.maximum(0, ii - lag)] == 24)
                    ]

                    def mae(ids, shift=0, forecast=pred, actual=y):
                        return (
                            np.mean(abs(forecast[ids - shift] - actual[ids]))
                            if len(ids)
                            else ""
                        )

                    metrics.append(
                        [
                            v,
                            s,
                            h,
                            model,
                            len(ii),
                            mae(ii),
                            *([""] * 6),
                            mae(good, 1),
                            mae(gap, lag),
                        ]
                    )
                for model, (q, cut) in policies.items():
                    metrics.append(
                        [
                            v,
                            s,
                            h,
                            model,
                            len(ii),
                            "",
                            *stats(label[ii], q[ii] > cut),
                            np.mean((label[ii] - q[ii]) ** 2),
                            "",
                            "",
                        ]
                    )
                for r in cases[v, s]:
                    if "clock" in r and r["clock"] != ("1day" if h == 24 else f"{h}h"):
                        continue
                    size = r.get("size", "250")
                    days = int(r.get("horizon", 7))
                    cost = float(r.get("rt_bp", r.get("rt250"))) / 10000
                    stress = float(r.get("p95_bp", r.get("p95"))) / 10000
                    for model, (q, cut) in {"trend": (prob, 1), **policies}.items():
                        last = -1
                        gross = []
                        missing = 0
                        for i in ii:
                            a = t[i] + u
                            b = a + 24 * days
                            if b >= len(p) or a <= last or q[i] > cut:
                                continue
                            if (
                                not np.isfinite(p[t[i] - 24 * days])
                                or p[t[i]] <= p[t[i] - 24 * days]
                            ):
                                continue
                            if not np.isfinite(p[a] + p[b]):
                                missing += 1
                                break
                            gross.append(p[b] / p[a] - 1)
                            result = None
                            if v == "nobitex" and s.endswith("USDT"):
                                result = round_trip(
                                    book.get((s, a)), book.get((s, b)), float(size)
                                )
                            fills.append([v, s, h, size, days, model, a, b, result])
                            last = b
                        n = len(gross)
                        trades.append(
                            [
                                v,
                                s,
                                h,
                                size,
                                days,
                                model,
                                n,
                                missing,
                                "" if missing else sum(gross) - n * cost,
                                ""
                                if missing
                                else sum(gross) - n * max(cost * 2, stress),
                                "unverified_execution",
                            ]
                        )
            print(h, u, len(group), flush=True)
    write("scores", metrics)
    write("proxy", trades)
    write("fills", fills)


def splits(d):
    return d < 166, (d >= 180) & (d < 246), d >= 260


if __name__ == "__main__":
    main()
