"""Cross-market research audit. Inputs are local, dated public data only."""

from __future__ import annotations

import csv
import gzip
import json
import math
import sqlite3
import sys
from collections import defaultdict
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from build_signal_grid import candidates
from sample_dominance_books import CACHE, LIVE, ROOT

from gym.domain.bars import FEASIBLE_SIGNAL_RESOLUTIONS
from gym.research.studies.loaders import load_wallex_ohlcv, walk_book_vwap
from gym.research.studies.signal_grid import clock_replacements

OUT = ROOT / "evidence/h2a-studies"
NAN = float("nan")


def source_symbol(s):
    return s[:-3] + "IRT" if s.endswith("TMN") else s


def book_metrics(books, fee):
    costs = []
    large = 0
    for buy, sell, fx in books:
        if not buy or not sell or not math.isfinite(fx) or fx <= 0:
            continue
        bid = sorted(
            [(float(p), float(q)) for p, q in buy[:5] if float(q) > 0 and float(p) > 0],
            reverse=True,
        )
        ask = sorted(
            [(float(p), float(q)) for p, q in sell[:5] if float(q) > 0 and float(p) > 0]
        )
        if not bid or not ask or bid[0][0] >= ask[0][0]:
            continue
        b, a = (walk_book_vwap(x, 250 * fx) for x in (bid, ask))
        if not a or not b:
            continue
        costs.append((a / b - 1) * 10000 + fee)
        large += int(all(walk_book_vwap(x, 500 * fx) for x in (bid, ask)))
    n = len(books)
    return dict(
        n=n,
        rt250=float(np.median(costs)) if costs else NAN,
        fit250=100 * len(costs) / max(1, n),
        p95=float(np.quantile(costs, 0.95)) if costs else NAN,
        fit500=100 * large / max(1, n),
    )


def recent(venue, symbols):
    prefix = "wbooks" if venue == "wallex" else "books"
    files = sorted(CACHE.glob(prefix + "-*.json.gz"))[:110]
    if len(files) != 110:
        raise ValueError(f"{venue}: expected 110 public book snapshots")
    collected = defaultdict(list)
    for f in files:
        with gzip.open(f) as src:
            data = json.load(src)
        wx = venue == "wallex"
        _, b, a = data["USDTTMN" if wx else "USDTIRT"]
        fx = (float(b[0][0]) + float(a[0][0])) / 2 if a and b else NAN
        for s in symbols:
            _, b, a = data.get(s if wx else source_symbol(s), (None, [], []))
            collected[s].append((b, a, fx if s.endswith("TMN") else 1))
    return collected


def history(venue, s, quotes):
    if venue == "nobitex" and s.endswith("USDT"):
        records = quotes.execute(
            "SELECT depth_json FROM venue_quotes WHERE venue=? AND symbol=? "
            "AND ts_avail<'2026-12-17T14:00:00.000000Z' ORDER BY id DESC LIMIT 1500",
            (venue, s),
        )
        return [(*json.loads(d), 1) if d else ([], [], 1) for (d,) in records]
    dest = CACHE / f"{venue}-{s}.json.gz"
    if not dest.exists():
        return []
    with gzip.open(dest) as f:
        raw = json.load(f)["books"]
    if not s.endswith("TMN"):
        return [(b, a, 1) for _, b, a in raw.values()]
    fxfile = CACHE / f"{venue}-USDTTMN.json.gz"
    if not fxfile.exists():
        return []
    with gzip.open(fxfile) as f:
        fx = json.load(f)["books"]
    return [
        (b, a, (float(fx[k][1][0][0]) + float(fx[k][2][0][0])) / 2)
        for k, (_, b, a) in raw.items()
        if k in fx and fx[k][1] and fx[k][2]
    ]


def daily(venue, s, db):
    if venue == "wallex":
        return {k: (r[3], r[4]) for k, r in load_wallex_ohlcv(db, s).items()}
    file = CACHE / (source_symbol(s) + ".json")
    if not file.exists():
        return {}
    j = json.loads(file.read_text())
    return {
        datetime.fromtimestamp(t + 12600, UTC).date().isoformat(): (float(c), float(v))
        for t, c, v in zip(j.get("t", []), j.get("c", []), j.get("v", []), strict=True)
    }


def implied_fx(series, days):
    """Diagnostic common factor for Nobitex when direct daily FX is unavailable."""
    roots = [s[:-3] for s in series if s.endswith("TMN") and s[:-3] + "USDT" in series]
    fx = {}
    for day in days:
        ratios = []
        for root in roots:
            local, lv = series[root + "TMN"].get(day, (0, 0))
            dollar, dv = series[root + "USDT"].get(day, (0, 0))
            if min(local, lv, dollar, dv) > 0:
                ratios.append(local / dollar)
        if len(ratios) >= 20:
            fx[day] = (float(np.median(ratios)), len(ratios))
    return fx


def returns(data, fx, days):
    a = np.array([data.get(d, (NAN, 0.0)) for d in days])
    rate = (
        np.array([fx.get(d, (NAN, 0))[0] for d in days])
        if fx is not None
        else np.ones(len(days))
    )
    valid = (a[:, 0] > 0) & (a[:, 1] > 0) & (rate > 0)
    price = np.where(valid, a[:, 0], np.nan)
    notional = np.where(valid, a[:, 0] * a[:, 1] / rate, 0.0)
    return (
        np.diff(np.log(price)),
        np.diff(np.log(price / rate)),
        float(np.median(notional[-30:])),
        int(valid.sum()),
        float(notional[-1]),
    )


def risk(r):
    sd = np.std(r)
    if sd < 1e-10:
        return NAN, NAN
    return float(np.mean(r) / sd * np.sqrt(365.25)), float(
        -np.mean(np.sort(r)[: math.ceil(0.05 * len(r))])
    )


def pairwise(a, b):
    # All comparisons use the same dated return intersections for both names.
    good = np.isfinite(a[0]) & np.isfinite(b[0])
    if good.sum() < 180 or good[-90:].sum() < 60:
        return None

    def corr(x, y):
        x = x - x.mean()
        y = y - y.mean()
        denom = math.sqrt((x @ x) * (y @ y))
        return float((x @ y) / denom) if denom > 1e-12 else NAN

    ix = np.flatnonzero(good)
    sub = ix[ix >= len(good) - 90]
    full = corr(a[0][ix], b[0][ix])
    if not full >= 0.7:
        return None
    vals = (
        full,
        corr(a[0][sub], b[0][sub]),
        corr(a[1][ix], b[1][ix]),
        corr(a[1][sub], b[1][sub]),
    )
    if not all(map(math.isfinite, vals)):
        return None
    return min(vals[0::2]), min(vals[1::2]), *risk(a[0][ix]), *risk(b[0][ix]), len(ix)


def book_win(a, b):
    return (
        min(a["n"], b["n"]) >= 100
        and min(a["fit250"], b["fit250"]) >= 70
        and a["rt250"] <= b["rt250"]
        and a["fit250"] >= b["fit250"]
        and a["p95"] <= b["p95"]
        and a["fit500"] >= b["fit500"]
        and (a["rt250"] + 1 < b["rt250"] or a["fit250"] > b["fit250"] + 1)
    )


def market_screen(symbols, ret, cur, old):
    pairs = []
    for a in symbols:
        for b in symbols:
            if a == b or a.endswith("TMN") != b.endswith("TMN") or "USDTTMN" in (a, b):
                continue
            if ret[a][2] < ret[b][2] or not book_win(cur[a], cur[b]):
                continue
            stats = pairwise(ret[a], ret[b])
            if not stats:
                continue
            full, near, sa, ta, sb, tb, n = stats
            if near >= 0.7 and sa >= sb and ta <= tb:
                pairs.append(
                    (a, b, full, near, sa, ta, sb, tb, n, book_win(old[a], old[b]))
                )
    return pairs


def select(pairs, cur, threshold, confirm=True):
    # Never use a rejected instrument as an indirect proxy.
    kept = set()
    removed = {}
    for b in sorted(
        cur,
        key=lambda k: (
            cur[k]["rt250"] if cur[k]["fit250"] else math.inf,
            -cur[k]["fit250"],
            k,
        ),
    ):
        matches = [
            row
            for row in pairs
            if row[1] == b
            and row[0] in kept
            and row[2] >= threshold
            and (row[-1] or not confirm)
        ]
        if matches:
            removed[b] = max(matches, key=lambda r: r[2])
        else:
            kept.add(b)
    return removed


def robust_clock(data, previous=()):
    q, h = data["quote"], data["hourly"]
    result = {}
    for b, a in clock_replacements(
        {k: tuple(v) for k, v in q.items()}, {k: tuple(v) for k, v in h.items()}
    ).items():
        # Require a tradable taker gain in each panel. Flat scenarios and the
        # optimistic zero-spread maker alone cannot justify elimination.
        if any(
            a in panel
            and b in panel
            and any(x < y for x, y in zip(panel[a], panel[b], strict=True))
            for panel in previous
        ):
            continue
        if all(
            any(j > i + 1e-8 for i, j in zip(d[b][1:5], d[a][1:5], strict=True))
            for d in (q, h)
        ):
            result[b] = a
    return result


def clean(d):
    return {
        k: (round(v, 6) if math.isfinite(v) else "") if isinstance(v, float) else v
        for k, v in d.items()
    }


def write(name, rows):
    with (OUT / name).open("w", newline="", encoding="utf-8") as file:
        w = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(clean(r) for r in rows)


def run():
    from audit_signal_clocks import clock_audit
    from build_signal_grid import clock_panels

    previous = clock_panels()
    universe = set(candidates())
    audits, clock_rows, witnesses = [], [], []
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
        for venue in ("wallex", "nobitex"):
            names = sorted(s for v, s in universe if v == venue)
            snap = recent(venue, names)
            end = date(2026, 11, 14) if venue == "wallex" else date(2026, 12, 15)
            days = [(end - timedelta(days=i)).isoformat() for i in reversed(range(365))]
            series = {s: daily(venue, s, db) for s in names}
            fx = series["USDTTMN"]
            if venue == "nobitex" and not fx:
                fx = implied_fx(series, days)
            old, cur, ret = {}, {}, {}
            for s in names:
                tmn = s.endswith("TMN")
                fee = (60 if tmn else 26) if venue == "wallex" else (35 if tmn else 26)
                ret[s] = returns(series[s], fx if tmn else None, days)
                cur[s] = book_metrics(snap[s], fee)
                old[s] = book_metrics(history(venue, s, quotes), fee)
            pairs = market_screen(names, ret, cur, old)
            for a, b, r, t, sa, ta, sb, tb, n, ok in pairs:
                witnesses.append(
                    dict(
                        venue=venue,
                        removed=b,
                        alternative=a,
                        correlation=r,
                        recent90=t,
                        alternative_sharpe=sa,
                        alternative_tail=ta,
                        candidate_sharpe=sb,
                        candidate_tail=tb,
                        matched_returns=n,
                        archive_win=ok,
                    )
                )
            for limit in (0.70, 0.80, 0.85):
                print(
                    venue,
                    limit,
                    "recent",
                    len(select(pairs, cur, limit, False)),
                    "confirmed",
                    len(select(pairs, cur, limit)),
                )
            selected = select(pairs, cur, 0.8)
            watch = select(pairs, cur, 0.8, False)
            for s in names:
                c = cur[s]
                h = old[s]
                _, _, med, valid, last = ret[s]
                flags = []
                if s == "USDTTMN":
                    flags.append("FX")
                if c["n"] < 100:
                    flags.append("short_sample")
                if c["fit250"] < 70:
                    flags.append("depth")
                if valid < 181:
                    flags.append("history")
                if h["n"] < 100 or h["fit250"] < 70:
                    flags.append("archive")
                audits.append(
                    dict(
                        venue=venue,
                        symbol=s,
                        positive_days=valid,
                        median30_usdt=med,
                        last_day_usdt=last,
                        **c,
                        **{"old_" + k: v for k, v in h.items()},
                        limitations=" ".join(flags),
                        recent_proxy=watch[s][0] if s in watch else "",
                        removed_for=selected[s][0] if s in selected else "",
                    )
                )
                data = json.loads((CACHE / f"clock-{venue}-{s}.json").read_text())
                prior = (
                    [v for (k, _), v in previous.items() if k == s]
                    if venue == "wallex"
                    else []
                )
                shortlist = robust_clock(data, prior)
                repeat = (
                    clock_audit(db, quotes, (venue, s), 2433, 250) if shortlist else {}
                )
                stable = robust_clock(repeat, prior) if repeat else {}
                for k in FEASIBLE_SIGNAL_RESOLUTIONS:
                    qn, qf = data["quote_coverage"][k]
                    hn, hf = data["hourly_coverage"][k]
                    scores = {}
                    for key in ["quote", "hourly"]:
                        for j, num in enumerate(data[key].get(k, [""] * 6)):
                            scores[
                                key
                                + (
                                    "_negative_cost_sigma"
                                    if j == 0
                                    else f"_scenario{j}"
                                )
                            ] = num
                    alternative = shortlist.get(k, "")
                    deltas = {}
                    for panel in ["quote", "hourly"]:
                        diff = ""
                        if alternative:
                            diff = min(
                                y - x
                                for x, y in zip(
                                    repeat[panel][k][1:],
                                    repeat[panel][alternative][1:],
                                    strict=True,
                                )
                            )
                        deltas[panel + "_worst_repeat_delta"] = diff
                    clock_rows.append(
                        dict(
                            venue=venue,
                            symbol=s,
                            clock=k,
                            quote_bars=qn,
                            quote_coverage=qf,
                            hourly_bars=hn,
                            hourly_coverage=hf,
                            **scores,
                            raw_witness=data["cuts"].get(k, ""),
                            shortlist=alternative,
                            **deltas,
                            replacement=alternative
                            if alternative == stable.get(k)
                            else "",
                        )
                    )
    write("market-audit.csv", audits)
    write("clock-audit.csv", clock_rows)
    if witnesses:
        write("market-witnesses.csv", witnesses)
    print("counts", len(audits), len(clock_rows), len(witnesses))


if __name__ == "__main__":
    run()
