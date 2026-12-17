"""Sample original quote updates without forward filling missing intervals."""

from __future__ import annotations

import gzip
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[3]
CACHE = ROOT / "data/research/dominance-dec17"
LIVE = ROOT / "data/live"


def sample(files):
    books, ticks = {}, {}
    for pid in files:
        source = LIVE / "market-history" / pid / "book_top.parquet"
        cols = ["ts_avail_int", "bid_int", "ask_int", "flags_text", "depth_text"]
        t = pq.read_table(source, columns=cols)
        stamp, bid, ask = (t[x].to_numpy() for x in cols[:3])
        flags = t["flags_text"].to_numpy()
        valid = np.isfinite(stamp) & (bid > 0) & (ask > bid)
        if not valid.any():
            continue
        good = np.fromiter(
            (not any(x in (flag or "") for x in ("STALE", "GAP")) for flag in flags),
            bool,
        )
        valid &= good
        seconds = np.nan_to_num(stamp).astype(np.int64) // 1_000_000
        for size, mask, target in (
            (7200, valid, ticks),
            (
                300,
                valid
                & t["depth_text"].is_valid().to_numpy()
                & (seconds >= START)
                & (seconds < STOP),
                books,
            ),
        ):
            idx = np.flatnonzero(mask)
            if not len(idx):
                continue
            keys = seconds[idx] // size
            if (np.diff(seconds[idx]) < 0).any():
                idx = idx[np.argsort(seconds[idx], kind="stable")]
                keys = seconds[idx] // size
            for i in idx[np.r_[keys[:-1] != keys[1:], True]]:
                key = int(seconds[i] // size)
                if key in target and target[key][0] > seconds[i]:
                    continue
                payload = (
                    [float(bid[i]) / 1e8, float(ask[i]) / 1e8]
                    if size == 7200
                    else json.loads(t["depth_text"][int(i)].as_py())
                )
                target[key] = [int(seconds[i]), *payload]
    return {"ticks": ticks, "books": books}


START = int(datetime(2026, 12, 1, tzinfo=UTC).timestamp())
STOP = int(datetime(2026, 12, 10, tzinfo=UTC).timestamp())


def main():
    CACHE.mkdir(exist_ok=True, parents=True)
    by_asset = {}
    with closing(
        sqlite3.connect((LIVE / "market.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        for pid, asset in db.execute(
            "SELECT partition_id,instrument_id FROM market_history_partitions "
            "WHERE table_name='book_top' AND observations>0 AND ends_at <= '2026-12-16T00:00:00.000000Z' "
            "AND (instrument_id LIKE 'wallex:%' OR instrument_id LIKE 'nobitex:%') ORDER BY starts_at"
        ):
            by_asset.setdefault(asset, []).append(pid)
    for i, (asset, files) in enumerate(sorted(by_asset.items())):
        dest = CACHE / (asset.replace(":", "-") + ".json.gz")
        if dest.exists():
            continue
        data = sample(files)
        with gzip.open(dest.with_suffix(".tmp"), "wt") as f:
            json.dump(data, f, separators=(",", ":"))
        dest.with_suffix(".tmp").replace(dest)
        if i % 50 == 0:
            print(i, asset, len(data["ticks"]), len(data["books"]), flush=True)


if __name__ == "__main__":
    main()
