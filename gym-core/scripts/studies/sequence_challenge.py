"""Paper-only daily volatility alerts. Optional offline NumPy, sklearn and CPU torch."""

from __future__ import annotations

import csv
import json
import sqlite3
import time
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as windows

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "evidence/h2a-studies"
DATA = ROOT / "data"
REF = "AAVE ADA ATOM AVAX BCH BNB BTC DOGE DOT ETH FIL LINK LTC NEAR PAXG SOL TRX UNI XRP".split()
LOCAL = {
    "wallex": ["XAUT", "PAXG", "BTC", "ETH"],
    "nobitex": ["XAUT", "PAXG", "BTC", "ETH", "ADA", "NEAR"],
}
H, STEPS, WIDTH = 14, 21, 16
SEEDS = (13, 37, 71)
ARMS = ("gru", "lstm", "gru2", "lstm2", "tcn", "cnn_gru", "gru_mix", "cnn_gru_offset")
EXTRA = ("gru19", "cnn_lstm", "cnn_lstm_offset", "gru_adam")
YEAR = np.sqrt(365.25)


def read_prices(venue, symbol):
    if venue == "binance":
        for path in sorted((DATA / "binance-public/1d").glob(symbol + "-1d-*.zip")):
            if not "2018-01" <= path.stem[-7:] <= "2026-10":
                continue
            with ZipFile(path) as z:
                for r in csv.reader(z.read(z.namelist()[0]).decode().splitlines()):
                    stamp = int(r[0])
                    yield (
                        datetime.fromtimestamp(
                            stamp / (1e6 if stamp >= 10**15 else 1e3), UTC
                        )
                        .date()
                        .isoformat(),
                        *r[2:6],
                    )
    elif venue == "wallex":
        with closing(
            sqlite3.connect((DATA / "live/market.db").as_uri() + "?mode=ro", uri=True)
        ) as con:
            yield from con.execute(
                "SELECT substr(t,1,10), h,l,c,v FROM venue_candles WHERE instrument_id=? AND resolution='1d' AND t<'2026-12-10' ORDER BY t",
                ("wallex:" + symbol,),
            )
    else:
        j = json.loads(
            (DATA / "research/dominance-dec17" / (symbol + ".json")).read_text()
        )
        for t, h, low, c, v in zip(
            *(j[k] for k in ("t", "h", "l", "c", "v")), strict=True
        ):
            yield (
                datetime.fromtimestamp(t + 12600, UTC).date().isoformat(),
                h,
                low,
                c,
                v,
            )


def examples(rows, history):
    """Split gaps before computing features. No imputation, even inside EWMA."""
    dates = np.array([r[0] for r in rows], dtype="datetime64[D]")
    if (np.diff(dates).astype(int) <= 0).any():
        raise ValueError("Duplicate or unordered daily dates")
    a = np.array([r[1:] for r in rows], dtype=float)
    high, low, c, _ = a.T
    valid = np.isfinite(a).all(1) & (a > 0).all(1) & (low <= c) & (c <= high)
    idx = np.flatnonzero(valid)
    for block in np.split(
        idx, np.flatnonzero(np.diff(dates[idx]).astype(int) != 1) + 1
    ):
        if len(block) < history + 2 * H + STEPS - 1:
            continue
        r = np.diff(np.log(c[block]))
        span = np.log(high[block[1:]] / low[block[1:]])
        var = (r * r + span**2 / (4 * np.log(2))) / 2
        decay = 0.5 ** (1 / H)
        for t in range(1, len(var)):
            var[t] = var[t - 1] * decay + (1 - decay) * var[t]

        def rv(n, returns=r):
            return np.pad(
                np.maximum(windows(returns, n).std(1) * YEAR, 0.05),
                (n - 1, 0),
                constant_values=np.nan,
            )

        vol = rv(H)
        start = H + history - 2
        cutoff = np.exp(
            np.quantile(windows(np.log(vol[H - 1 :]), history), 0.8, axis=1)
        )
        scale = np.maximum(rv(60)[start:], 0.05)
        z = r[start:] * YEAR / scale
        blend = np.maximum(np.sqrt(var[start:]) * YEAR, 0.05)
        x = np.column_stack(
            [
                z,
                abs(z),
                span[start:] * YEAR / scale,
                np.log(rv(7)[start:] / cutoff),
                np.log(vol[start:] / cutoff),
                np.log(rv(30)[start:] / cutoff),
                np.log(scale / cutoff),
                np.log(blend / cutoff),
            ]
        )
        origins = np.arange(STEPS - 1, len(x) - H)
        yield (
            dates[block[1 + start + origins]],
            windows(x, STEPS, axis=0).transpose(0, 2, 1)[:-H],
            (vol[start + origins + H] > cutoff[origins]).astype(float),
        )


def panel():
    parts = []
    for venue, bases in {"binance": REF, **LOCAL}.items():
        for base in bases:
            history = 180 if venue == "nobitex" else 365
            rows = list(read_prices(venue, base + "USDT"))
            blocks = list(examples(rows, history))
            print(venue, base, len(rows), sum(len(d) for d, _, _ in blocks), flush=True)
            for d, x, y in blocks:
                parts.append(
                    (d, x, y, np.repeat(venue, len(d)), np.repeat(base, len(d)))
                )
    return tuple(np.concatenate(a) for a in zip(*parts, strict=True))


def masks(d, v, year):
    start = np.datetime64(f"{year}-01-01")
    stop = np.datetime64(f"{year + 1}-01-01")
    ref = v == "binance"
    return (
        ref & (d + H < start - 183),
        ref & (d >= start - 183) & (d + H < start),
        (d >= start) & (d < stop) & (ref | (year == 2026)),
    )


def network(arm, features):
    from torch import nn

    class Temporal(nn.Module):
        def __init__(self):
            super().__init__()
            layers = []
            size = features
            for dilation in (
                [1, 2, 4, 8]
                if arm == "tcn"
                else [1, 2]
                if arm.startswith("cnn")
                else []
            ):
                layers.extend(
                    [
                        nn.ConstantPad1d((2 * dilation, 0), 0),
                        nn.Conv1d(size, WIDTH, 3, dilation=dilation),
                        nn.GELU(),
                    ]
                )
                size = WIDTH
            self.conv = nn.Sequential(*layers)
            cell = nn.LSTM if "lstm" in arm else nn.GRU
            width = 19 if arm == "gru19" else WIDTH
            self.cell = (
                None
                if arm == "tcn"
                else cell(
                    size,
                    width,
                    num_layers=2 if arm.endswith("2") else 1,
                    batch_first=True,
                )
            )
            self.head = nn.Linear(width, 1)
            if arm.endswith("offset"):
                nn.init.zeros_(self.head.weight)
                nn.init.zeros_(self.head.bias)

        def forward(self, x):
            if self.conv:
                x = self.conv(x.transpose(1, 2)).transpose(1, 2)
            if self.cell is not None:
                x = self.cell(x)[0]
            return self.head(x[:, -1]).squeeze(1)

    return Temporal()


def fit(arm, seed, x, y, n, m, offset):
    import torch
    from torch.nn import functional as F

    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    model = network(arm, x.shape[-1])
    opt = (
        torch.optim.Adam(model.parameters(), lr=0.003)
        if arm == "gru_adam"
        else torch.optim.AdamW(model.parameters(), lr=0.003, weight_decay=0.01)
    )
    offset = offset if arm.endswith("offset") else torch.zeros_like(offset)
    best = np.inf
    begin = time.perf_counter()
    for epoch in range(8):
        model.train()
        # One random quarter of the training panel per pass. Same draws across arms.
        for ix in torch.randperm(
            n, generator=torch.Generator().manual_seed(seed * 100 + epoch)
        )[: n // 4].split(256):
            a, b = x[ix], y[ix]
            if arm == "gru_mix":
                w = float(rng.beta(0.2, 0.2))
                a, b = (w * t + (1 - w) * t.flip(0) for t in (a, b))
            opt.zero_grad()
            loss = F.binary_cross_entropy_with_logits(model(a) + offset[ix], b)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(
                model.parameters(), 1.0, error_if_nonfinite=True
            )
            opt.step()
        model.eval()
        with torch.no_grad():
            logits = torch.cat([model(t) for t in x[n:m].split(512)]) + offset[n:m]
            score = F.binary_cross_entropy_with_logits(logits, y[n:m]).item()
            if score < best:
                best = score
                saved = {k: v.clone() for k, v in model.state_dict().items()}
                chosen = epoch + 1
    elapsed = time.perf_counter() - begin
    model.load_state_dict(saved)
    with torch.inference_mode():
        pred = (torch.cat([model(t) for t in x[n:].split(512)]) + offset[n:]).numpy()
        sample = x[n : n + 32]
        for _ in range(4):
            model(sample)
        times = []
        for _ in range(25):
            begin = time.perf_counter()
            model(sample)
            times.append((time.perf_counter() - begin) * 1000)
    return pred, (
        sum(p.numel() for p in model.parameters()),
        chosen,
        elapsed,
        np.median(times),
    )


def run(extra=False):
    import torch
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression

    torch.set_num_threads(2)
    d, raw, y, v, s = panel()
    dest = DATA / "research/sequence-challenge"
    dest.mkdir(parents=True, exist_ok=True)
    for year in (2026, 2025, 2024):
        train, val, test = masks(d, v, year)
        idx = np.concatenate([np.flatnonzero(k) for k in (train, val, test)])
        n, m = train.sum(), train.sum() + val.sum()
        print(year, n, m - n, test.sum(), flush=True)
        a = raw[idx]
        labels = y[idx]
        x = np.clip(
            (a - a[:n].mean((0, 1))) / np.maximum(a[:n].std((0, 1)), 1e-6), -6, 6
        )
        last = x[:, -1]
        linear = LogisticRegression(C=0.1, max_iter=500).fit(last[:n], labels[:n])
        offset = linear.decision_function(last)
        tree = HistGradientBoostingClassifier(
            max_iter=70,
            learning_rate=0.05,
            max_leaf_nodes=7,
            min_samples_leaf=100,
            l2_regularization=5,
            early_stopping=False,
            random_state=13,
        ).fit(last[:n], labels[:n])
        result = dict(
            d=d[idx[n:]],
            v=v[idx[n:]],
            s=s[idx[n:]],
            y=labels[n:],
            validation=m - n,
            persistence=a[n:, -1, 4],
            blend=a[n:, -1, 7],
            linear=offset[n:],
            tree=tree.decision_function(last[n:]),
        )
        X, Y, logits = (
            torch.tensor(t, dtype=torch.float32) for t in (x, labels, offset)
        )
        for arm in EXTRA if extra else ARMS:
            stats = []
            for seed in SEEDS:
                pred, details = fit(arm, seed, X, Y, n, m, logits)
                result[f"{arm}_{seed}"] = pred
                stats.append(details)
            result[arm + "_stats"] = np.array(stats)
            print(arm, np.mean(stats, 0).round(3), flush=True)
            suffix = "-extra" if extra else ""
            np.savez(dest / f"{year}{suffix}.npz", **result)


def latency():
    """Alternate model order between rounds to reduce machine-load bias."""
    import torch

    torch.set_num_threads(2)
    torch.manual_seed(13)
    x = torch.randn(32, STEPS, 8)
    models = {
        k: network(k, 8).eval()
        for k in ("gru", "gru19", "lstm", "gru2", "lstm2", "cnn_gru", "cnn_lstm", "tcn")
    }
    rng = np.random.default_rng(42)
    rows = []
    with torch.inference_mode():
        for step in range(13):
            for k in rng.permutation(list(models)):
                for batch in (1, 32):
                    a = x[:batch]
                    model = models[k]
                    start = time.perf_counter()
                    for _ in range(12):
                        model(a)
                    ms = (time.perf_counter() - start) * 1000 / 12
                    if step >= 2:
                        rows.append(
                            dict(model=k, batch=batch, round=step - 1, ms=round(ms, 6))
                        )
    with (OUT / "sequence-latency.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--extra", action="store_true")
    parser.add_argument("--latency", action="store_true")
    args = parser.parse_args()
    if args.latency:
        latency()
    else:
        run(args.extra)
