"""Small-order research screen using frozen market data. No order placement."""

import gzip
import json
import sqlite3
import sys
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_market_space import (
    CACHE,
    LIVE,
    book_metrics,
    daily,
    history,
    implied_fx,
    recent,
    write,
)


def family(base):
    if base in ("XAUT", "PAXG"):
        return "gold"
    if base in ("SLVON", "COPXON", "USOON", "UNGON"):
        return "fund"
    if (
        base
        in "AAPLX AMZNX COINX HOODX METAX NVDAX TSLAX AAPL AMZN GOOGL MSFT NVDA TSLA BABA TSM SKHY SPCX".split()
    ):
        return "equity"
    if base.startswith("NX") or base == "PMN":
        return "verify"
    if base in ("USDT", "USDC", "DAI", "USDS", "USDE"):
        return "currency"
    return "crypto"


def evaluate(v, s, kind, days, series, fx, books, archive):
    tmn = s.endswith("TMN")
    fee = (60 if tmn else 26) if v == "wallex" else (35 if tmn else 26)
    vals = np.array([series.get(day, (0.0, 0.0)) for day in days])
    rate = (
        np.array([fx.get(day, (0.0, 0.0))[0] for day in days]) if tmn else np.ones(365)
    )
    price = vals[:, 0] / np.where(rate > 0, rate, np.nan)
    volume = np.nan_to_num(price * vals[:, 1])
    ok = (volume > 0) & (price > 0)
    vol = float(np.median(volume[-30:]))
    traditional = kind in ("fund", "equity")
    weekday = np.array([date.fromisoformat(d).weekday() < 5 for d in days])
    active = ok & weekday if traditional else ok
    floor = {"gold": 120, "fund": 90, "equity": 90, "crypto": 180}.get(kind, 180)
    for size in (25, 50, 100):

        def walk(data, size=size):
            return book_metrics([(b, a, fx * size / 250) for b, a, fx in data], fee)

        now, old = walk(books), walk(archive)
        seen = old["n"] >= 100
        cost = max(now["rt250"], old["rt250"]) if seen else now["rt250"]
        stress = max(now["p95"], old["p95"]) if seen else now["p95"]
        fit = min(now["fit250"], old["fit250"]) if seen else now["fit250"]
        for h in (7, 14, 30):
            # Count elapsed calendar days, with both endpoints liquid.
            use = active[h:] & active[:-h]
            change = price[h:][use] / price[:-h][use] - 1
            move = float(np.median(abs(change)) * 10000) if len(change) else 0
            failures = []
            if kind in ("verify", "currency"):
                failures.append("separate_product")
            if (
                active.sum() < floor
                or use.sum() < 60
                or active[-30:].sum() < (15 if traditional else 25)
            ):
                failures.append("history")
            if vol < size * (200 if traditional else 100):
                failures.append("participation")
            if fit < 85 or now["n"] < 100:
                failures.append("depth")
            if (
                not np.isfinite(cost + stress)
                or cost > (150 if traditional else 100)
                or stress > (300 if traditional else 200)
            ):
                failures.append("cost")
            if not move >= max(3 * cost, 1.5 * stress):
                failures.append("movement")
            flags = []
            if not seen:
                flags.append("archive")
            if tmn and v == "nobitex":
                flags.append("FX")
            if traditional:
                flags.append("session_and_tracking")
            if not (
                active.sum() >= 350
                and vol >= size * 200
                and fit >= 95
                and cost <= 80
                and stress <= 160
                and move >= 4 * cost
            ):
                flags.append("core_margin")
            tier = "reference" if failures else ("conditional" if flags else "core")
            yield dict(
                venue=v,
                symbol=s,
                family=kind,
                size=size,
                horizon=h,
                tier=tier,
                days=int(active.sum()),
                windows=int(use.sum()),
                median30=vol,
                fit=fit,
                rt_bp=cost,
                p95_bp=stress,
                move_bp=move,
                archive_n=old["n"],
                failed=" ".join(failures),
                conditions=" ".join(flags),
            )


def main():
    rows = []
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
        for v, prefix in [("nobitex", "books"), ("wallex", "wbooks")]:
            with gzip.open(next(CACHE.glob(prefix + "-*.json.gz"))) as f:
                names = sorted(
                    {
                        s[:-3] + "TMN" if s.endswith("IRT") else s
                        for s in json.load(f)
                        if s.endswith(("IRT", "TMN", "USDT"))
                    }
                )
            end = date(2026, 12, 15) if v == "nobitex" else date(2026, 11, 14)
            days = [(end - timedelta(days=i)).isoformat() for i in reversed(range(365))]
            series = {s: daily(v, s, db) for s in names}
            fx = series["USDTTMN"] or implied_fx(series, days)
            books = recent(v, names)
            for s in names:
                kind = family(s[:-4] if s.endswith("USDT") else s[:-3])
                rows.extend(
                    evaluate(
                        v, s, kind, days, series[s], fx, books[s], history(v, s, quotes)
                    )
                )
    write("small-order-audit.csv", rows)
    print(len(rows))


if __name__ == "__main__":
    main()
