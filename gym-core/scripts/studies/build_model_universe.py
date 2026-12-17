"""Frozen Dec 17 research funnel. Run after build_signal_grid.py."""

import csv
import gzip
import json
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_market_space import CACHE, LIVE, OUT, daily, write


def read(name):
    with (OUT / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def quality(day, series):
    days = [(day - timedelta(days=i)).isoformat() for i in reversed(range(365))]
    c = np.array(
        [series[d][0] if d in series and min(series[d]) > 0 else np.nan for d in days]
    )
    c[~np.isfinite(c)] = np.nan
    chunks = np.lib.stride_tricks.sliding_window_view(c, 8)
    valid = chunks[np.isfinite(chunks).all(axis=1)]
    move = (
        float(np.median(np.abs(valid[:, -1] / valid[:, 0] - 1)) * 10000)
        if len(valid)
        else 0.0
    )
    return int(np.isfinite(c).sum()), len(valid), move


def hours(db, v, s):
    if v == "wallex":
        start = int(datetime(2025, 11, 15, tzinfo=UTC).timestamp())
        points = {
            int(datetime.fromisoformat(t).timestamp())
            for (t,) in db.execute(
                "SELECT t FROM packed_venue_candles WHERE instrument_id=? AND resolution='1h' AND t>='2025-11-15' AND t<'2026-11-15' AND CAST(v AS REAL)>0 AND CAST(c AS REAL)>0",
                ("wallex:" + s,),
            )
        }
    else:
        start = int(datetime(2025, 12, 15, tzinfo=UTC).timestamp()) - 1800
        points = set()
        for path in CACHE.glob(f"hour-{s}-*.json.gz"):
            with gzip.open(path) as f:
                d = json.load(f)
            points.update(
                t
                for t, c, q in zip(d["t"], d["c"], d["v"], strict=True)
                if float(c) > 0 and float(q) > 0
            )
    return np.array([start + 3600 * i in points for i in range(8760)])


def screen(r, n, windows, move):
    fails = []
    for prefix in ("", "old_"):
        if int(r[prefix + "n"]) < 100:
            fails.append(prefix + "missing_book")
            continue
        for field, bound in (("rt250", 80), ("p95", 160), ("fit250", 80)):
            val = r[prefix + field]
            if not val or (
                float(val) < bound if field == "fit250" else float(val) > bound
            ):
                fails.append(prefix + field)
    if float(r["median30_usdt"]) < 50000:
        fails.append("turnover")
    if n < 350 or windows < 300:
        fails.append("daily_history")
    costs = [float(r[k]) for k in ["rt250", "old_rt250"] if r[k]]
    ratio = move / max(costs) if costs and windows >= 300 else None
    if ratio is not None and ratio < 2:
        fails.append("move_vs_cost")
    if r["symbol"].endswith("TMN") and r["venue"] == "nobitex":
        fails.append("direct_fx_unavailable")
    return fails, ratio


def run():
    data = {(r["venue"], r["symbol"]): r for r in read("market-audit.csv")}
    rows = []
    with closing(
        sqlite3.connect((LIVE / "market.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        for record in read("signal-grid.csv"):
            v, s = record["venue"], record["symbol"]
            r = data[v, s]
            day = date(2026, 11, 14) if v == "wallex" else date(2026, 12, 15)
            n, w, move = quality(day, daily(v, s, db))
            fails, ratio = screen(r, n, w, move)
            available = hours(db, v, s)
            for clock in record["signal_clocks"].split():
                issues = fails.copy()
                if clock == "1day":
                    coverage = n / 365
                else:
                    width = int(clock[:-1])
                    coverage = float(available.reshape(-1, width).all(axis=1).mean())
                    if coverage < 0.95:
                        issues.append(
                            "incomplete_hours" if available.any() else "missing_hours"
                        )
                rows.append(
                    dict(
                        venue=v,
                        symbol=s,
                        clock=clock,
                        positive_days=n,
                        complete_7d_windows=w,
                        median_abs_7d_bp=move if w else "",
                        move_to_cost=ratio if ratio is not None else "",
                        coverage=coverage,
                        median30_usdt=r["median30_usdt"],
                        rt250=r["rt250"],
                        old_rt250=r["old_rt250"],
                        p95=r["p95"],
                        old_p95=r["old_p95"],
                        fit250=r["fit250"],
                        old_fit250=r["old_fit250"],
                        fit500=r["fit500"],
                        old_fit500=r["old_fit500"],
                        reasons=" ".join(issues),
                        tier="defer"
                        if issues
                        else ("primary" if clock in ("12h", "1day") else "challenger"),
                    )
                )
    active = [r for r in rows if r["tier"] != "defer"]
    if not active:
        raise ValueError("No candidates passed")
    write("model-screen.csv", rows)
    write("model-universe.csv", active)
    print(len(rows), len(active))


if __name__ == "__main__":
    run()
