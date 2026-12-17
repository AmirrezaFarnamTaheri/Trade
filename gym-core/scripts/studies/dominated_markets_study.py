"""Formal Strictly Dominated Markets & Pareto Frontier Audit across Nobitex, Wallex, and Binance."""
from __future__ import annotations

import csv
import math
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

if __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from gym.research.studies.loaders import (
    load_binance_ohlcv,
    load_wallex_ohlcv,
    parse_depth_levels,
    walk_book_vwap,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
QUOTES_DB = REPO_ROOT / "data" / "live" / "multi_venue_quotes.sqlite3"
MARKET_DB = REPO_ROOT / "data" / "live" / "market.db"
BINANCE_DIR = REPO_ROOT / "data" / "binance-public"
NBX_CSV = REPO_ROOT / "docs" / "research" / "2026-12-16-nobitex-markets.csv"
REPORT_PATH = REPO_ROOT / "evidence" / "h2a-studies" / "dominated-markets-study.md"


def _quote_metrics(db_path: Path) -> list[dict]:
    out: list[dict] = []
    with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)) as con:
        pairs = con.execute(
            "SELECT venue, symbol, COUNT(*) FROM venue_quotes WHERE symbol LIKE '%USDT' "
            "GROUP BY venue, symbol HAVING COUNT(*) >= 100 ORDER BY venue, symbol",
        ).fetchall()
        for venue, sym, cnt in pairs:
            rows = con.execute(
                "SELECT bid, ask, bid_qty, ask_qty, depth_json FROM venue_quotes "
                "WHERE venue=? AND symbol=? ORDER BY id DESC LIMIT 1500",
                (venue, sym),
            ).fetchall()
            rts: list[float] = []
            for bid, ask, bq, aq, dj in rows:
                fb, fa = float(bid or 0), float(ask or 0)
                if fb <= 0 or fa < fb:
                    continue
                bids, asks = parse_depth_levels(dj, fb, fa, float(bq or 0), float(aq or 0), is_nobitex=(venue == "nobitex"))
                bv, av = walk_book_vwap(bids, 250.0), walk_book_vwap(asks, 250.0)
                if bv is not None and av is not None and bv > 0:
                    rts.append(((av / bv) - 1.0) * 10000.0 + 26.0)
            fit_pct = 100.0 * len(rts) / max(len(rows), 1)
            med_rt = float(np.median(rts)) if rts else float("inf")
            out.append({"venue": venue, "symbol": sym, "obs": cnt, "fit_250": fit_pct, "rt_250": med_rt})
    return out


def _nobitex_catalog() -> dict[str, tuple[float, bool]]:
    out: dict[str, tuple[float, bool]] = {}
    with NBX_CSV.open(encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            sym = f"{r['symbol']}USDT"
            try:
                vol = float(r.get("usdt_volume_quote") or 0.0)
            except ValueError:
                vol = 0.0
            lev = bool(r.get("usdt_public_max_leverage"))
            out[sym] = (vol, lev)
    return out


def _return_series(symbols: set[str]) -> dict[str, dict[str, float]]:
    series: dict[str, dict[str, float]] = {}
    for sym in sorted(symbols):
        ohlcv = load_binance_ohlcv(BINANCE_DIR, sym)
        if ohlcv:
            dates = sorted(ohlcv)
            series[sym] = {
                dates[i]: math.log(ohlcv[dates[i]][3] / ohlcv[dates[i - 1]][3])
                for i in range(1, len(dates))
                if dates[i] >= "2022-01-01"
            }
    with closing(sqlite3.connect(f"file:{MARKET_DB}?mode=ro", uri=True)) as con:
        for sym in ("SLVONUSDT", "USOONUSDT", "COPXONUSDT", "XAUTUSDT"):
            if sym in series:
                continue
            ohlcv = load_wallex_ohlcv(con, sym)
            if len(ohlcv) >= 30:
                dates = sorted(ohlcv)
                series[sym] = {
                    dates[i]: math.log(ohlcv[dates[i]][3] / ohlcv[dates[i - 1]][3])
                    for i in range(1, len(dates))
                }
    return series


def _pair_corr(a: dict[str, float] | None, b: dict[str, float] | None) -> float:
    if not a or not b:
        return 0.0
    common = sorted(set(a) & set(b))
    if len(common) < 30:
        return 0.0
    va = np.array([a[d] for d in common])
    vb = np.array([b[d] for d in common])
    if np.std(va) <= 1e-12 or np.std(vb) <= 1e-12:
        return 0.0
    return float(np.corrcoef(va, vb)[0, 1])


def _sharpe_from_map(r_map: dict[str, float] | None) -> float:
    if not r_map or len(r_map) < 60:
        return float("nan")
    arr = np.array([r_map[d] for d in sorted(r_map)])
    sd = float(np.std(arr))
    return float(np.mean(arr)) / sd * math.sqrt(365.25) if sd > 1e-12 else 0.0


def main() -> None:
    quotes = _quote_metrics(QUOTES_DB)
    nbx_cat = _nobitex_catalog()
    syms = {q["symbol"] for q in quotes} | {"BTCUSDT", "PAXGUSDT", "XAUTUSDT"}
    rets = _return_series(syms)

    for q in quotes:
        vol, margin = nbx_cat.get(q["symbol"], (0.0, False))
        q["vol24h"] = vol if q["venue"] == "nobitex" else 0.0
        q["margin"] = margin if q["venue"] == "nobitex" else False
        q["corr_btc"] = _pair_corr(rets.get(q["symbol"]), rets.get("BTCUSDT"))
        q["corr_xaut"] = _pair_corr(rets.get(q["symbol"]), rets.get("PAXGUSDT") or rets.get("XAUTUSDT"))
        q["sr"] = _sharpe_from_map(rets.get(q["symbol"]))

    same_asset_dom: list[str] = []
    cross_asset_dom: list[str] = []
    for q in quotes:
        if math.isinf(q["rt_250"]) or q["fit_250"] < 50.0:
            cross_asset_dom.append(
                f"| `{q['venue']}:{q['symbol']}` | `ILLIQUID (<50% $250 fit)` | `{q['fit_250']:.1f}%` | N/A | Drop (capacity fail) |",
            )
            continue
        for p in quotes:
            if p is q:
                continue
            rho = 1.0 if p["symbol"] == q["symbol"] else _pair_corr(rets.get(p["symbol"]), rets.get(q["symbol"]))
            if rho >= 0.85 and p["rt_250"] <= q["rt_250"] and p["fit_250"] >= q["fit_250"] and (
                p["rt_250"] < q["rt_250"] - 1.0 or p["fit_250"] > q["fit_250"] + 1.0
            ):
                same_asset_dom.append(
                    f"| `{q['venue']}:{q['symbol']}` | `{p['venue']}:{p['symbol']}` | `{rho:.2f}` | "
                    f"`{q['rt_250']:.1f}` vs `{p['rt_250']:.1f} bps` | `{q['fit_250']:.1f}%` vs `{p['fit_250']:.1f}%` |",
                )
                break

    nbx_liq = [q for q in quotes if q["venue"] == "nobitex" and q["fit_250"] >= 70.0 and not math.isinf(q["rt_250"])]
    pareto_rows: list[str] = []
    for q in sorted(nbx_liq, key=lambda x: x["rt_250"]):
        dominated_by = [
            p["symbol"] for p in nbx_liq
            if p is not q
            and p["rt_250"] <= q["rt_250"]
            and p["fit_250"] >= q["fit_250"]
            and (p["sr"] >= q["sr"] if (not math.isnan(p["sr"]) and not math.isnan(q["sr"])) else True)
            and _pair_corr(rets.get(p["symbol"]), rets.get(q["symbol"])) >= 0.70
            and (p["rt_250"] < q["rt_250"] - 1.0 or p["fit_250"] > q["fit_250"] + 1.0)
        ]
        status = "PARETO CORE" if not dominated_by else f"DOMINATED by `{','.join(dominated_by[:2])}`"
        sr_s = f"`{q['sr']:.2f}`" if not math.isnan(q["sr"]) else "`N/A`"
        pareto_rows.append(
            f"| `{q['symbol']}` | `{q['rt_250']:.1f} bps` | `{q['fit_250']:.1f}%` | `${q['vol24h']:,.0f}` | "
            f"`{q['corr_btc']:+.2f}` | {sr_s} | {status} |",
        )

    lines = [
        "# Formal Strictly Dominated Markets & Pareto Frontier Audit",
        "",
        f"**Generated (UTC):** `{datetime.now(UTC).isoformat(timespec='seconds').replace('+00:00', 'Z')}`",
        "**Definition:** Market `B` is *strictly dominated* by `A` if `corr(A, B) >= 0.85` (or `>= 0.70` cross-asset), `RT_cost(A) <= RT_cost(B)`, and `L5_fit_250(A) >= L5_fit_250(B)` with at least one strict advantage.",
        "",
        "## 1. Same-Asset / High-Correlation (`rho >= 0.85`) Strictly Dominated Venues & Pairs",
        "",
        "| Dominated Market | Dominated By | `rho` | `$250` RT Cost | `$250` Fit |",
        "| --- | --- | ---: | ---: | ---: |",
        *(same_asset_dom or ["| _None_ | - | - | - | - |"]),
        "",
        "## 2. Illiquid / Unfit Markets (`$250` Two-Sided Fit < 50%)",
        "",
        "| Market | Reason | `$250` Fit | `$250` RT | Action |",
        "| --- | --- | ---: | ---: | --- |",
        *(cross_asset_dom or ["| _None_ | - | - | - | - |"]),
        "",
        "## 3. Nobitex Liquid Universe (`>= 70%` Fit): Cost vs BTC Correlation vs Sharpe",
        "",
        "| Symbol | `$250` RT Cost | `$250` Fit | 24h Vol (USDT) | `corr(BTC)` | 5y Sharpe | Status |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
        *pareto_rows,
    ]
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
