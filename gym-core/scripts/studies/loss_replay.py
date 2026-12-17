"""Paired replay using validation-only thresholds and actual available clock rows."""

from collections import defaultdict

import numpy as np
import torch
from loss_suite import ARMS, DEST, held, restore, table
from opportunity_study import (
    FOLDS,
    assemble,
    books,
    encode,
    partition,
    read,
    round_trip,
    universe,
)


@torch.inference_mode()
def predictor(fold):
    features = restore(fold)
    states = torch.load(DEST / f"{fold}.pt", weights_only=True)
    names = ARMS[:-1] + ["rank_only", "risk_only"]
    packed = []
    for group in states:
        packed.append(
            [
                torch.stack([group[n][key] for n in names])
                for key in ("0.weight", "0.bias", "2.weight", "2.bias")
            ]
        )

    @torch.inference_mode()
    def predict(x, z):
        outputs = []
        for a, (w, b, v, c) in zip(features(x, z), packed, strict=True):
            mid = torch.nn.functional.silu(
                torch.matmul(a, w.transpose(1, 2)) + b[:, None]
            )
            val = torch.bmm(mid, v.transpose(1, 2)) + c[:, None]
            val[:, :, 0] = val[:, :, 0].sigmoid()
            outputs.append(val)
        result = torch.stack(outputs).mean(0).numpy()
        result[-2, :, 0] = result[ARMS.index("bce"), :, 0]
        result[-2, :, 2:] = result[-1, :, 2:]
        return result[:-1]

    return predict


def cost_rules(rows, h, c):
    out = {}
    for rule in rows:
        if "clock" in rule and rule["clock"] != ("1day" if c == 24 else f"{c}h"):
            continue
        if "horizon" in rule and h >= 168 and int(rule["horizon"]) * 24 != h:
            continue
        cost = float(rule.get("rt_bp", rule.get("rt250"))) / 10000
        out[int(rule.get("size", 250))] = (
            cost,
            max(2 * cost, float(rule.get("p95_bp", rule.get("p95"))) / 10000),
        )
    return out


def replay(t, signal, r, h, u):
    chosen = []
    last = -1
    for i in np.flatnonzero(signal):
        if t[i] + u <= last:
            continue
        if not np.isfinite(r[i]):
            return None
        chosen.append(i)
        last = t[i] + u + h
    return chosen


def evaluate():
    cases = universe()
    coverage = defaultdict(list)
    for row in read("opportunity-coverage.csv"):
        if row["status"] == "tested":
            coverage[
                row["venue"],
                row["symbol"],
                int(row["source"]),
                int(row["horizon"]),
                int(row["fold"]),
            ].append(int(row["clock"]))
    excluded = held()
    groups = assemble(cases)
    book = books()
    perf = [
        [
            "fold",
            "venue",
            "sample",
            "symbol",
            "clock",
            "horizon",
            "loss",
            "n",
            "positives",
            "alerts",
            "tp",
            "accuracy",
            "precision",
            "recall",
            "f1",
            "rate",
            "brier",
            "ap",
            "fixed_f1",
            "top20_precision",
            "q10",
            "q50",
            "q90",
            "pinball",
            "crossing",
        ]
    ]
    econ = [
        [
            "fold",
            "venue",
            "sample",
            "clock",
            "horizon",
            "size",
            "loss",
            "paths",
            "unknown",
            "trades",
            "net",
            "stress",
            "depth_pairs",
            "depth_net",
        ]
    ]
    rank = [
        [
            "fold",
            "venue",
            "sample",
            "quote",
            "source",
            "horizon",
            "loss",
            "origins",
            "win_rate",
            "mean_spread",
        ]
    ]
    for fold in FOLDS:
        predict = predictor(fold)
        sums = defaultdict(lambda: np.zeros(7))
        panels = defaultdict(list)
        for g in groups:
            v, s, u, h, t, r, w, _, _, p = g
            clocks = coverage.get((v, s, u, h, fold))
            if not clocks:
                continue
            cohort = "transfer" if v == "nobitex" and s in excluded else "base"
            _, va, te = partition(t, h + u, fold)
            ix = np.flatnonzero(va | te)
            # Include right-censored or missing exits for every eligible replay origin.
            extra = np.arange(fold * 24, (fold + 60) * 24 - u - h, u)
            extra = extra[np.isfinite(p[extra] + p[extra - 24] + p[extra - 168])]
            times = np.union1d(t[ix], extra)
            preds = predict(*encode(g, times))
            outputs = preds[:, np.searchsorted(times, t[ix])]
            vals = outputs[:, va[ix], 0]
            tests = outputs[:, te[ix]]
            dates = t[te]
            returns = r[te]
            if 24 in clocks:
                sub = dates % 24 == 0
                scores = np.column_stack(
                    [
                        tests[ARMS.index(n), sub, k]
                        for n, k in [
                            ("bce", 0),
                            ("rank", 1),
                            ("shared", 1),
                            ("dynamic", 1),
                            ("independent", 1),
                        ]
                    ]
                )
                panels[v, cohort, s[-3:] if s.endswith("TMN") else "USDT", u, h].append(
                    (dates[sub], returns[sub], scores)
                )
            for clock in clocks:
                take = dates % clock == 0
                raw = returns[take]
                y = raw > 0.01
                q = tests[:, take, 0]
                cut = np.quantile(vals[:, t[va] % clock == 0], 0.8, axis=1)
                alerts = q > cut[:, None]
                tp = (alerts & y).sum(1)
                n = alerts.sum(1)
                pos = y.sum()
                fixed = q > 0.5
                order = np.argsort(-q, axis=1, kind="stable")
                ranked = y[order]
                ap = (
                    np.cumsum(ranked, axis=1) / np.arange(1, len(y) + 1) * ranked
                ).sum(1) / max(1, pos)
                top = ranked[:, : max(1, round(0.2 * len(y)))].mean(1)
                rates = alerts.mean(1)
                accuracy = (alerts == y).mean(1)
                bs = ((q - y) ** 2).mean(1)
                fixed_f1 = 2 * (fixed & y).sum(1) / np.maximum(1, fixed.sum(1) + pos)
                valid = extra[extra % clock == 0]
                cost = cost_rules(cases[v, s], h, clock)
                decisions = preds[:, np.searchsorted(times, valid), 0] > cut[:, None]
                rr = p[valid + u + h] / p[valid + u] - 1
                for j, name in enumerate(ARMS):
                    quant = [""] * 5
                    if name in ("shared", "independent", "quantile", "dynamic"):
                        est = tests[j, take, 3:] / 10 + 0.01
                        err = raw[:, None] - est
                        tau = np.array([0.1, 0.5, 0.9])
                        quant = [
                            *(err <= 0).mean(0),
                            np.maximum(tau * err, (tau - 1) * err).mean(),
                            (np.diff(est, axis=1) < 0).any(1).mean(),
                        ]
                    perf.append(
                        [
                            fold,
                            v,
                            cohort,
                            s,
                            clock,
                            h,
                            name,
                            len(y),
                            pos,
                            n[j],
                            tp[j],
                            accuracy[j],
                            tp[j] / max(1, n[j]),
                            tp[j] / max(1, pos),
                            2 * tp[j] / max(1, n[j] + pos),
                            rates[j],
                            bs[j],
                            ap[j],
                            fixed_f1[j],
                            top[j],
                            *quant,
                        ]
                    )
                # All policies must be observable for a paired economic comparison.
                paths = [replay(valid, a, rr, h, u) for a in decisions]
                unknown = any(path is None for path in paths)
                for size, (fee, stress) in cost.items():
                    for name, path in zip(ARMS, paths, strict=True):
                        acc = sums[v, cohort, clock, h, size, name]
                        if unknown:
                            acc[1] += 1
                            continue
                        count = len(path)
                        gross = rr[path].sum()
                        fills = []
                        if v == "nobitex" and s.endswith("USDT"):
                            for i in path:
                                entry = valid[i] + u
                                value = round_trip(
                                    book.get((s, entry)), book.get((s, entry + h)), size
                                )
                                if value is not None:
                                    fills.append(value)
                        acc += np.array(
                            [
                                1,
                                0,
                                count,
                                gross - count * fee,
                                gross - count * stress,
                                len(fills),
                                sum(fills),
                            ]
                        )
        for key, a in sums.items():
            econ.append([fold, *key, *a])
        for key, parts in panels.items():
            items = defaultdict(list)
            for d, ret, score in parts:
                for day, r, q in zip(d, ret, score, strict=True):
                    items[day].append([r, *q])
            gaps = []
            for entries in items.values():
                if len(entries) < 3:
                    continue
                a = np.array(entries)
                gaps.append(a[a[:, 1:].argmax(0), 0] - a[:, 0].mean())
            if gaps:
                for k, name in enumerate(
                    ("bce", "rank", "shared", "dynamic", "independent")
                ):
                    diff = np.array(gaps)[:, k]
                    rank.append(
                        [fold, *key, name, len(diff), (diff > 0).mean(), diff.mean()]
                    )
        print(fold, len(perf), flush=True)
        table("ranking", rank)
        table("economic", econ)
        table("cells", perf)


if __name__ == "__main__":
    torch.set_num_threads(2)
    evaluate()
