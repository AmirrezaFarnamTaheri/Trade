"""Bounded paired public capture. Never mix with pre-existing replay inputs."""

import gzip
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

OUT = Path(__file__).resolve().parents[3] / "data/research/opportunity/campaign/books"
URL = {
    "wallex": "https://api.wallex.ir/v2/depth/all",
    "nobitex": "https://apiv2.nobitex.ir/v3/orderbook/all",
}


def capture(venue):
    sent = time.time_ns()
    with urllib.request.urlopen(URL[venue], timeout=15) as f:
        obj = json.load(f)
    received = time.time_ns()
    data = obj["result"] if venue == "wallex" else obj
    if len(data) < 300:
        raise ValueError("Incomplete book")
    with gzip.open(OUT / f"{venue}-{sent}.json.gz", "wt") as dest:
        json.dump(dict(sent=sent, received=received, raw=obj), dest)
    return received


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(2) as pool:
        for i in range(24):
            a, b = pool.map(capture, URL)
            print(i, abs(a - b) / 1e9, flush=True)
            if i < 23:
                time.sleep(10)
