"""Verify and normalize official Binance spot five-minute archives."""

import argparse
import hashlib
import io
import json
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

SYMBOLS = ("BTCUSDT", "ETHUSDT", "XRPUSDT")
BASE = "https://data.binance.vision/data/spot/monthly/klines"
STEP = 300


def epoch(value):
    return int(datetime.fromisoformat(value).replace(tzinfo=UTC).timestamp())


def month_bounds(year, month):
    next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)
    return epoch(f"{year}-{month:02d}-01"), epoch(f"{next_year}-{next_month:02d}-01")


def fetch(url):
    for attempt in range(3):
        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": "TradingGYM-research/1"}
            )
            with urllib.request.urlopen(request, timeout=18) as response:
                return response.read()
        except OSError:
            if attempt == 2:
                raise
            time.sleep(1 + attempt)


def decode(body, year, month):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        names = archive.namelist()
        if len(names) != 1 or not names[0].endswith(".csv"):
            raise ValueError(f"Unexpected kline archive members: {names}")
        with archive.open(names[0]) as member:
            raw = np.loadtxt(
                member, delimiter=",", usecols=(0, 1, 2, 3, 4, 7, 8, 10), ndmin=2
            )
    if not np.isfinite(raw).all():
        raise ValueError("Nonfinite archive row")
    start, stop = month_bounds(year, month)
    exact = raw[:, 0].astype(np.int64)
    scale = 1_000_000 if year >= 2025 else 1_000
    if np.any(exact != raw[:, 0]) or np.any(exact % scale):
        raise ValueError("Invalid archive timestamp precision")
    timestamps = exact // scale
    if (
        timestamps[0] < start
        or timestamps[-1] >= stop
        or np.any(timestamps % STEP)
        or np.any(np.diff(timestamps) <= 0)
    ):
        raise ValueError("Duplicate, off-grid or unsorted bars")
    prices = raw[:, 1:5]
    if (
        np.any(prices <= 0)
        or np.any(prices[:, 1] < prices.max(axis=1))
        or np.any(prices[:, 2] > prices.min(axis=1))
    ):
        raise ValueError("Invalid OHLC")
    if np.any(raw[:, 5:] < 0) or np.any(raw[:, 7] > raw[:, 5] + 1e-5):
        raise ValueError("Invalid trade count or quote turnover")
    return timestamps, raw[:, 1:]


def obtain(work, symbol, year, month):
    identifier = f"{symbol}-5m-{year}-{month:02d}"
    path = work / f"{identifier}.npz"
    url = f"{BASE}/{symbol}/5m/{identifier}.zip"
    if not path.exists():
        body = fetch(url)
        expected = fetch(url + ".CHECKSUM").decode("ascii").split()[0].lower()
        actual = hashlib.sha256(body).hexdigest()
        if expected != actual:
            raise ValueError(f"Checksum mismatch: {url}")
        timestamps, values = decode(body, year, month)
        temp = path.with_suffix(".tmp")
        with temp.open("wb") as stream:
            np.savez_compressed(
                stream, timestamps=timestamps, values=values, source_sha256=actual
            )
        temp.replace(path)
    with np.load(path, allow_pickle=False) as archive:
        return identifier, {
            "url": url,
            "zip_sha256": str(archive["source_sha256"]),
            "normalized_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "rows": len(archive["timestamps"]),
        }


def acquire(work, stage):
    lower, upper = (2020, 2024) if stage == "development" else (2024, 2026)
    if stage == "test" and not (work / "long-frozen.json").is_file():
        raise ValueError(
            "Freeze the development experiment before retrieving held-out data"
        )
    work.mkdir(parents=True, exist_ok=True)
    items = [
        (symbol, year, month)
        for year in range(lower, upper)
        for month in range(1, 13)
        for symbol in SYMBOLS
    ]
    months = {}
    with ThreadPoolExecutor(max_workers=10) as pool:
        jobs = {pool.submit(obtain, work, *item): item for item in items}
        for job in as_completed(jobs):
            name, info = job.result()
            months[name] = info
            if len(months) % 12 == 0:
                print(stage, len(months), "/", len(items), flush=True)
    manifest = work / f"bars-{stage}.json"
    manifest.write_text(
        json.dumps(months, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("development", "test"))
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    acquire(args.work, args.stage)


if __name__ == "__main__":
    main()
