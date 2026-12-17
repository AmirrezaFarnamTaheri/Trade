"""Audit signal clocks on archive quote updates and independent hourly candle history."""

from __future__ import annotations

import gzip
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import clock_feasibility as cf
from sample_dominance_books import CACHE, LIVE

from gym.domain.bars import FEASIBLE_SIGNAL_RESOLUTIONS, RESOLUTIONS
from gym.research.studies.signal_grid import clock_replacements

CLOCKS = FEASIBLE_SIGNAL_RESOLUTIONS


def fast_mc(bid, ask, fee, ic, detrend, seed=42, draws=25):
    """Same default draws and long/flat decisions as clock_feasibility, vectorized by seed."""
    mid = (bid + ask) / 2
    r = np.diff(np.log(mid))
    mu, sd = r.mean(), r.std()
    if sd <= 1e-12:
        return 0.0
    z = (r - mu) / sd
    spread = (ask - bid) / mid
    if detrend:
        price = mid[0] * np.exp(np.r_[0, np.cumsum(r - mu)])
        bid, ask = price * (1 - spread / 2), price * (1 + spread / 2)
        mu = 0.0
    cut = np.median(spread) / 2 + fee
    rng = np.random.default_rng(seed + int(ic * 1000))
    score = ic * z + np.sqrt(1 - ic**2) * rng.standard_normal((draws, len(r)))
    forecast = mu + ic * sd * score
    rows, times = np.where(np.abs(forecast) > cut)
    if not len(rows):
        return 0.0
    buy = forecast[rows, times] > cut
    first = np.r_[True, rows[1:] != rows[:-1]]
    change = np.where(first, buy, buy != np.roll(buy, 1))
    multiplier = np.where(buy, (1 - fee) / ask[times], (1 - fee) * bid[times])
    value = np.ones(draws)
    np.multiply.at(value, rows[change], multiplier[change])
    close = buy & np.r_[rows[1:] != rows[:-1], True]
    value[rows[close]] *= bid[-1] * (1 - fee)
    return float((value.mean() - 1) * 100)


def evaluate(ts, bid, ask, taker, maker, history, seed=42, draws=25):
    metrics, coverage = {}, {}
    for clock in CLOCKS:
        step = RESOLUTIONS[clock]
        if len(ts) == 0:
            coverage[clock] = (0, 0)
            continue
        times, b, a = cf._resample_last(ts, bid, ask, step)
        fraction = len(b) / (1 + (times[-1] - times[0]) // step)
        coverage[clock] = (len(b), round(float(fraction), 5))
        if len(b) < 30 or fraction < 0.8:
            continue
        mid = (a + b) / 2
        sd = np.diff(np.log(mid)).std()
        if sd <= 1e-12:
            continue
        vals = [-float((np.median((a - b) / mid) + 2 * taker) / sd)]
        vals.extend(
            fast_mc(b, a, taker, ic, True, seed, draws)
            for ic in ((0.03, 0.05, 0.1) if history else (0.05, 0.1))
        )
        vals.extend(fast_mc(b, a, taker, ic, False, seed, draws) for ic in (0.05, 0.1))
        if not history:
            vals.append(fast_mc(mid, mid, maker, 0.1, False, seed, draws))
        metrics[clock] = tuple(vals)
    return metrics, coverage


def clock_audit(db, quotes, key, seed=42, draws=25):
    venue, sym = key
    usdt = sym.endswith("USDT")
    taker, maker = (
        ((0.0013, 0.001) if usdt else (0.003, 0.0025))
        if venue == "wallex"
        else ((0.00091, 0.00070) if usdt else (0.00175, 0.00140))
    )
    path = CACHE / f"{venue}-{sym}.json.gz"
    ticks = {}
    if path.exists():
        with gzip.open(path) as src:
            ticks = {int(k): v for k, v in json.load(src)["ticks"].items()}
    if venue == "nobitex":
        for ts, b, a in quotes.execute(
            "SELECT ts_avail,bid,ask FROM venue_quotes WHERE venue=? AND symbol=? "
            "AND ts_avail<'2026-12-17T14:00:00.000000Z' ORDER BY ts_avail",
            key,
        ):
            stamp = cf._parse_iso_epoch(ts)
            if 0 < float(b) < float(a) and stamp >= ticks.get(stamp // 7200, [0])[0]:
                ticks[stamp // 7200] = [stamp, float(b), float(a)]
    ts, b, a = np.array(sorted(ticks.values()), float).reshape(-1, 3).T
    live, cov = evaluate(ts, b, a, taker, maker, False, seed, draws)
    hist, hcov = {}, dict.fromkeys(CLOCKS, (0, 0))
    if venue == "wallex":
        data = db.execute(
            "SELECT t,c FROM packed_venue_candles WHERE instrument_id=? AND resolution='1h' "
            "AND t>='2024-11-15' AND t<'2026-11-15' AND c>0 ORDER BY t",
            ("wallex:" + sym,),
        ).fetchall()
        if data:
            t = np.array([cf._parse_iso_epoch(row[0]) for row in data])
            prices = np.array(
                [float(c) / 1e8 if isinstance(c, int) else float(c) for _, c in data]
            )
            spread = np.median((a - b) / (a + b)) if len(a) else 0
            ok = prices > 0
            hist, hcov = evaluate(
                t[ok],
                prices[ok] * (1 - spread),
                prices[ok] * (1 + spread),
                taker,
                maker,
                True,
                seed,
                draws,
            )
            if not len(a) or t[-1] - t[0] < 365 * 86400:
                hist = {}
    elif live:
        # Nobitex UDF timestamps are opens at :30. Bucket by completed time.
        completed = {}
        for file in sorted(CACHE.glob(f"hour-{sym}-*.json.gz")):
            with gzip.open(file) as src:
                page = json.load(src)
            for time, close, volume in zip(
                page["t"], page["c"], page["v"], strict=True
            ):
                if float(volume) > 0 and float(close) > 0 and time + 3600 <= 1797292800:
                    completed[time + 3600] = float(close)
        if completed:
            t = np.array(sorted(completed))
            prices = np.array([completed[time] for time in t])
            spread = np.median((a - b) / (a + b))
            hist, hcov = evaluate(
                t,
                prices * (1 - spread),
                prices * (1 + spread),
                taker,
                maker,
                True,
                seed,
                draws,
            )
            if t[-1] - t[0] < 365 * 86400:
                hist = {}
    cuts = clock_replacements(live, hist)
    return {
        "quote": live,
        "hourly": hist,
        "quote_coverage": cov,
        "hourly_coverage": hcov,
        "cuts": cuts,
    }


def main():
    from build_signal_grid import candidates

    with (
        closing(
            sqlite3.connect((LIVE / "market.db").as_uri() + "?mode=ro", uri=True)
        ) as db,
        closing(
            sqlite3.connect(
                (LIVE / "multi_venue_quotes.sqlite3").as_uri() + "?mode=ro", uri=True
            )
        ) as quotes,
    ):
        for i, key in enumerate(sorted(set(candidates()), reverse=True)):
            out = CACHE / ("clock-" + "-".join(key) + ".json")
            if not out.exists() or key[0] == "nobitex":
                result = clock_audit(db, quotes, key)
                out.write_text(json.dumps(result, allow_nan=False))
                if result["cuts"] or i % 100 == 0:
                    print(i, key, result["cuts"], flush=True)


if __name__ == "__main__":
    main()
