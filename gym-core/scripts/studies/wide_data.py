"""Every non-dominated venue symbol plus the expanded small-order inventory."""

import sqlite3
import zipfile
from contextlib import closing

import numpy as np
from opportunity_study import CACHE, DATA, read, series

BASE = CACHE / "wide"
BASE.mkdir(parents=True, exist_ok=True)


def inventory():
    grid = {(r["venue"], r["symbol"]) for r in read("signal-grid.csv")}
    small = {(r["venue"], r["symbol"]) for r in read("small-order-audit.csv")}
    return grid, grid | small


def run():
    grid, all_pairs = inventory()
    print(len(grid), len(all_pairs))
    with closing(
        sqlite3.connect((DATA / "live/market.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        for i, (v, s) in enumerate(sorted(all_pairs)):
            assert s.replace("_", "").isalnum()
            path = BASE / f"{v}-{s}.npz"
            if path.exists() and zipfile.is_zipfile(path):
                with np.load(path) as old:
                    if len(old.files) == 3 and old["daily"].shape == (8640,):
                        continue
            hourly, vol = series(db, v, s, 1)
            daily, _ = series(db, v, s, 24)
            np.savez_compressed(path, hourly=hourly, volume=vol, daily=daily)
            if i % 100 == 0:
                print(
                    i,
                    v,
                    s,
                    np.isfinite(hourly).sum(),
                    np.isfinite(daily).sum(),
                    flush=True,
                )


if __name__ == "__main__":
    run()
