"""Exploratory spot timing comparison, one position per independent simulation."""

import csv
import gzip
import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "evidence/h2a-studies"
DATA = ROOT / "data"


def prices(db, quotes, v, s, unit):
    if v == "wallex":
        resolution = "1h" if unit == 60 else "1min"
        for t, c in db.execute(
            "SELECT t,c FROM packed_venue_candles WHERE instrument_id=? AND resolution=? AND CAST(v AS REAL)>0 AND CAST(c AS REAL)>0 AND t>='2025-11-15' ORDER BY t",
            ("wallex:" + s, resolution),
        ):
            yield (
                int(datetime.fromisoformat(t).timestamp()) // 60 + unit,
                float(c) / 1e8 if isinstance(c, int) else float(c),
            )
    elif unit == 60:
        for path in (DATA / "research/dominance-dec17").glob(f"hour-{s}-*.json.gz"):
            with gzip.open(path) as src:
                d = json.load(src)
            for t, c, vol in zip(d["t"], d["c"], d["v"], strict=True):
                if float(c) > 0 and float(vol) > 0:
                    yield t // 60 + 60, float(c)
    else:
        for t, b, a in quotes.execute(
            "SELECT ts_avail,bid,ask FROM venue_quotes WHERE venue=? AND symbol=? AND ts_avail<'2026-12-17T14:00:00.000000Z' ORDER BY ts_avail",
            (v, s),
        ):
            if float(a) > float(b) > 0:
                yield (
                    int(datetime.fromisoformat(t).timestamp()) // 60 + 1,
                    (float(a) + float(b)) / 2,
                )


def simulate(x, clock, h, cost):
    # Last completed observation at each UTC decision. Enter one base interval later.
    starts = np.arange(((h + clock - 1) // clock) * clock, len(x) - h - 1, clock)
    entry = starts + 1
    available = (
        np.isfinite(x[starts]) & np.isfinite(x[starts - h]) & np.isfinite(x[entry])
    )
    signals = entry[available & (x[starts] > x[starts - h])]
    trades = []
    last = -1
    observed = np.flatnonzero(np.isfinite(x))
    for i in signals:
        if i <= last:
            continue
        pos = observed.searchsorted(i + h)
        if pos >= len(observed):
            return None
        last = observed[pos]
        trades.append(x[last] / x[i] - 1)
    return (
        len(trades),
        sum(trades) - len(trades) * cost / 10000,
        available.mean() if len(available) else 0,
    )


def main():
    universe = defaultdict(list)
    with (OUT / "small-order-audit.csv").open() as src:
        for r in csv.DictReader(src):
            if r["tier"] != "reference":
                universe[r["venue"], r["symbol"]].append(r)
    rows = []
    with (
        closing(
            sqlite3.connect((DATA / "live/market.db").as_uri() + "?mode=ro", uri=True)
        ) as db,
        closing(
            sqlite3.connect(
                (DATA / "live/multi_venue_quotes.sqlite3").as_uri() + "?mode=ro",
                uri=True,
            )
        ) as q,
    ):
        for (v, s), cases in universe.items():
            for unit, clocks in [
                (60, [1440, 720, 360, 240, 120, 60]),
                (1, [1440, 60, 30, 15, 5, 1]),
            ]:
                raw = dict(prices(db, q, v, s, unit))
                offset = 30 if v == "nobitex" and unit == 60 else 0
                end = (max(raw, default=0) + offset) // 1440 * 1440
                days = min(
                    365 if unit == 60 else 40,
                    (end - min(raw, default=0) - offset) // 1440,
                )
                if days <= 0:
                    continue
                t = np.arange(end - days * 1440, end + 1, unit) - offset
                x = np.array([raw.get(i, np.nan) for i in t])
                for r in cases:
                    horizon = int(r["horizon"])
                    if days < 2 * horizon + 1:
                        continue
                    for clock in clocks:
                        n = clock // unit
                        z = x[1:].reshape(-1, n)
                        coverage = np.isfinite(z).any(axis=1).mean()
                        result = simulate(
                            x, n, horizon * 1440 // unit, float(r["rt_bp"])
                        )
                        if result is None:
                            continue
                        count, net, access = result
                        rows.append(
                            dict(
                                venue=v,
                                symbol=s,
                                tier=r["tier"],
                                size=r["size"],
                                horizon=horizon,
                                base_min=unit,
                                clock_min=clock,
                                days=days,
                                coverage=round(coverage, 4),
                                usable=round(access, 4),
                                trades=count,
                                net_pct=round(net * 100, 4),
                                stress_pct=round(
                                    net * 100
                                    - count
                                    * (float(r["p95_bp"]) - float(r["rt_bp"]))
                                    / 100,
                                    4,
                                ),
                            )
                        )
    with (OUT / "lower-clock-replay.csv").open("w", newline="") as file:
        w = csv.DictWriter(file, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(len(rows))


if __name__ == "__main__":
    main()
