"""Acquire public hourly taker imbalance, delayed one hour after close."""

import csv
import io
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from opportunity_study import OUT, START, T
from wide_data import BASE


def fetch(item):
    symbol, month = item
    name = f"{symbol}-1h-{month}.zip"
    path = BASE / name
    try:
        if not path.exists():
            url = f"https://data.binance.vision/data/spot/monthly/klines/{symbol}/1h/{name}"
            with urllib.request.urlopen(url, timeout=12) as res:
                payload = res.read(2000000)
            with zipfile.ZipFile(io.BytesIO(payload)) as z:
                if z.testzip():
                    raise ValueError("archive CRC")
            path.write_bytes(payload)
        with zipfile.ZipFile(path) as z:
            rows = list(csv.reader(z.read(z.namelist()[0]).decode().splitlines()))
            return symbol, month, rows, "ok"
    except (OSError, zipfile.BadZipFile) as exc:
        return symbol, month, [], str(exc)


def run():
    months = ["2025-12"] + [f"2026-{i:02}" for i in range(1, 13)]
    symbols = ("BTCUSDT", "ETHUSDT")
    a = np.full((2, len(T)), np.nan)
    with (
        ThreadPoolExecutor(2) as pool,
        (OUT / "wide-global.csv").open("w", newline="") as f,
    ):
        w = csv.writer(f)
        w.writerow(["symbol", "month", "hours", "status"])
        for s, m, rows, status in pool.map(
            fetch, [(s, m) for s in symbols for m in months]
        ):
            w.writerow([s, m, len(rows), status])
            for r in rows:
                t = int(r[6]) // 3600000000 + 2 - START
                if 0 <= t < len(T) and float(r[5]) > 0:
                    a[symbols.index(s), t] = 2 * float(r[9]) / float(r[5]) - 1
    np.save(BASE / "flow.npy", a)
    print(np.isfinite(a).sum(1))


if __name__ == "__main__":
    run()
