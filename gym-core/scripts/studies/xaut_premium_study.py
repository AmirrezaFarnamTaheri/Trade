"""XAUT/PAXG Local-Premium Arbitrage & Convergence Mechanism Study (Roadmap E2)."""
from __future__ import annotations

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
REPORT_PATH = REPO_ROOT / "evidence" / "h2a-studies" / "xaut-premium-study.md"
QUOTES_DB = REPO_ROOT / "data" / "live" / "multi_venue_quotes.sqlite3"
BINANCE_DIR = REPO_ROOT / "data" / "binance-public"
MARKET_DB = REPO_ROOT / "data" / "live" / "market.db"


def _ols_slope_tstat(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    if len(x) < 10 or np.std(x) <= 1e-12:
        return 0.0, 0.0
    xm = x - x.mean()
    ym = y - y.mean()
    beta = float(np.dot(xm, ym) / np.dot(xm, xm))
    resid = ym - beta * xm
    se = math.sqrt(float(np.dot(resid, resid)) / max(len(x) - 2, 1) / float(np.dot(xm, xm)))
    return beta, (beta / se if se > 0 else 0.0)


def _measure_xaut_costs(db_path: Path, order_usdt: float) -> dict[str, float]:
    out: dict[str, float] = {}
    with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)) as conn:
        for venue, sym in (("nobitex", "XAUTUSDT"), ("nobitex", "PAXGUSDT"), ("wallex", "XAUTUSDT")):
            rows = conn.execute(
                "SELECT bid, ask, bid_qty, ask_qty, depth_json FROM venue_quotes WHERE venue=? AND symbol=? ORDER BY id DESC LIMIT 1500",
                (venue, sym),
            ).fetchall()
            rts: list[float] = []
            for bid, ask, bq, aq, dj in rows:
                fb, fa = float(bid or 0), float(ask or 0)
                if fb <= 0 or fa <= 0 or fa < fb:
                    continue
                bids, asks = parse_depth_levels(dj, fb, fa, float(bq or 0), float(aq or 0), is_nobitex=(venue == "nobitex"))
                b_vwap = walk_book_vwap(bids, order_usdt)
                a_vwap = walk_book_vwap(asks, order_usdt)
                if b_vwap is not None and a_vwap is not None and b_vwap > 0:
                    rts.append(((a_vwap / b_vwap) - 1.0) * 10000.0 + 26.0)
            out[f"{venue}:{sym}"] = float(np.median(rts)) if rts else float("nan")
    return out


def _simulate_discount_rule(spread: np.ndarray, local_c: np.ndarray, threshold: float, rt_bps: float) -> tuple[int, float, float]:
    pos = 0
    trades = 0
    eq = 1.0
    rets: list[float] = []
    cost = rt_bps / 10000.0
    for i in range(1, len(local_c)):
        r = local_c[i] / local_c[i - 1] - 1.0
        day_r = pos * r
        want = 1 if spread[i - 1] <= threshold else (0 if spread[i - 1] >= 0.0 else pos)
        if want != pos:
            day_r -= abs(want - pos) * (cost / 2.0)
            if want == 1:
                trades += 1
        pos = want
        eq *= 1.0 + day_r
        rets.append(day_r)
    arr = np.array(rets, dtype=float)
    sr = float(arr.mean() / arr.std() * math.sqrt(365.25)) if arr.std() > 1e-12 else 0.0
    return trades, (eq - 1.0) * 100.0, sr


def main() -> None:
    with closing(sqlite3.connect(f"file:{MARKET_DB}?mode=ro", uri=True)) as m_con:
        wallex_xaut = {d: v[3] for d, v in load_wallex_ohlcv(m_con, "XAUTUSDT").items()}
    bin_paxg = {d: v[3] for d, v in load_binance_ohlcv(BINANCE_DIR, "PAXGUSDT").items()}
    dates = sorted(set(wallex_xaut) & set(bin_paxg))
    loc = np.array([wallex_xaut[d] for d in dates], dtype=float)
    glb = np.array([bin_paxg[d] for d in dates], dtype=float)
    spread = np.log(loc / glb)

    costs_250 = _measure_xaut_costs(QUOTES_DB, 250.0)
    costs_500 = _measure_xaut_costs(QUOTES_DB, 500.0)
    wallex_rt = costs_500.get("wallex:XAUTUSDT", float("nan"))
    if math.isnan(wallex_rt):
        wallex_rt = costs_250.get("nobitex:XAUTUSDT", 55.0)

    lines = [
        "# Roadmap E2: XAUT vs Global Gold (PAXG) Local-Premium & Convergence Study",
        "",
        f"**Generated (UTC):** `{datetime.now(UTC).isoformat(timespec='seconds').replace('+00:00', 'Z')}`",
        f"**Aligned Daily Sample:** `Wallex XAUTUSDT` vs `Binance PAXGUSDT` (`{dates[0]}..{dates[-1]}`, `{len(dates)}` days)",
        f"**Spread Summary `log(local/global)`:** median `{np.median(spread)*10000:+.1f} bps`, p10 `{np.percentile(spread, 10)*10000:+.1f} bps`, p90 `{np.percentile(spread, 90)*10000:+.1f} bps`",
        "",
        "## 1. Live Orderbook Round-Trip Costs (`multi_venue_quotes.sqlite3`, incl. `26 bps` fee)",
        "",
        "| Market | `$250` L5 RT Cost | `$500` L5 RT Cost |",
        "| --- | ---: | ---: |",
    ]
    for k in ("nobitex:XAUTUSDT", "nobitex:PAXGUSDT", "wallex:XAUTUSDT"):
        c250 = f"`{costs_250[k]:.1f} bps`" if not math.isnan(costs_250[k]) else "`N/A`"
        c500 = f"`{costs_500[k]:.1f} bps`" if not math.isnan(costs_500[k]) else "`N/A`"
        lines.append(f"| `{k}` | {c250} | {c500} |")

    lines.extend([
        "",
        "## 2. Convergence Mechanism Regression (`r_future ~ alpha + beta * spread_t`)",
        "_Negative `beta_local` means local price rises when discounted; positive `beta_global` means global price falls instead._",
        "",
        "| Horizon | `beta_local` (`t`) | `beta_global` (`t`) | Primary Adjuster |",
        "| --- | ---: | ---: | --- |",
    ])
    for h in (1, 3, 7, 14):
        s_t = spread[:-h]
        r_loc = np.log(loc[h:] / loc[:-h])
        r_glb = np.log(glb[h:] / glb[:-h])
        bl, tl = _ols_slope_tstat(s_t, r_loc)
        bg, tg = _ols_slope_tstat(s_t, r_glb)
        adj = "Local moves" if abs(tl) > abs(tg) and bl < 0 else "Global / mixed"
        lines.append(f"| `{h}d` | `{bl:+.3f}` (`{tl:+.2f}`) | `{bg:+.3f}` (`{tg:+.2f}`) | {adj} |")

    lines.extend([
        "",
        f"## 3. Executable Discount-Capture Backtest (Wallex `XAUTUSDT`, `{wallex_rt:.1f} bps` RT cost)",
        "",
        "| Entry Threshold | Entries | Total Net Return | Annualized Sharpe |",
        "| --- | ---: | ---: | ---: |",
    ])
    for thr in (-0.010, -0.015, -0.020):
        tr, ret_pct, sr = _simulate_discount_rule(spread, loc, thr, wallex_rt)
        lines.append(f"| `{thr*100:.1f}%` | `{tr}` | `{ret_pct:+.1f}%` | `{sr:.2f}` |")

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
