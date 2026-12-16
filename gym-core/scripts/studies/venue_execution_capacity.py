"""Lean $10,000 Economic Go/No-Go Study (Wallex + Nobitex: BTC, ETH, XAUT, PAXG, USDT).

Runs strictly read-only against local databases and Yahoo reference JSONs:
1. Part 1 — Actual staggered L5 order-book capacity & walk cost ($100, $250, $500 slices).
2. Part 2 — Multi-year $10,000 core spot portfolio replay on Wallex 1d bars (next-open fill).
3. Part 3 — XAUT local discount -> future local bid exit test (Wallex vs GC=F/PAXG & Nobitex).
4. Part 4 — Nobitex liquidity pools & ta'ahodi margin economic hurdle screen.
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import statistics
from bisect import bisect_right
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MARKET_DB = REPO_ROOT / "data" / "live" / "market.db"
DEFAULT_MULTI_DB = REPO_ROOT / "data" / "live" / "multi_venue_quotes.sqlite3"
DEFAULT_GC_JSON = REPO_ROOT / "data" / "yahoo" / "GC_F.json"
DEFAULT_OUT = REPO_ROOT / "evidence" / "h2a-studies" / "venue-execution-capacity.md"

SLICES_USD = (100.0, 250.0, 500.0)
WALLEX_PART1_SYMS = (
    "BTCUSDT", "ETHUSDT", "XAUTUSDT", "PAXGUSDT", "USDTTMN",
    "SLVONUSDT", "USOONUSDT", "COPXONUSDT",
)
NOBITEX_PART1_SYMS = ("BTCUSDT", "ETHUSDT", "XAUTUSDT", "PAXGUSDT", "USDTTMN")


def _parse_ts(ts: str) -> float:
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


def _walk_side_cost_bps(
    levels: list[tuple[float, float]], target_quote: float, mid: float, is_buy: bool
) -> float | None:
    """Return slippage vs mid (bps) to fill `target_quote` walking displayed levels, or None if short."""
    if mid <= 0 or target_quote <= 0:
        return None
    rem = target_quote
    base_filled = 0.0
    for px, qty in levels:
        if px <= 0 or qty <= 0:
            continue
        lvl_quote = px * qty
        if lvl_quote >= rem:
            base_filled += rem / px
            rem = 0.0
            break
        base_filled += qty
        rem -= lvl_quote
    if rem > 1e-6 or base_filled <= 0:
        return None
    vwap = target_quote / base_filled
    return ((vwap / mid - 1.0) if is_buy else (1.0 - vwap / mid)) * 10000.0


def _parse_depth_levels(
    raw_depth: str | None, bid: float, ask: float, bq: float, aq: float, *, is_nobitex: bool
) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    bids: list[tuple[float, float]] = [(bid, bq)]
    asks: list[tuple[float, float]] = [(ask, aq)]
    if not raw_depth:
        return bids, asks
    try:
        d = json.loads(raw_depth)
        if is_nobitex and isinstance(d, dict):
            rb, ra = d.get("bids") or [], d.get("asks") or []
        elif isinstance(d, list) and len(d) == 2:
            rb, ra = d[0] or [], d[1] or []
        else:
            return bids, asks
        if rb:
            bids = sorted([(float(p), float(q)) for p, q in rb if float(p) > 0 and float(q) > 0], reverse=True)
        if ra:
            asks = sorted([(float(p), float(q)) for p, q in ra if float(p) > 0 and float(q) > 0])
    except Exception:
        pass
    return bids, asks


def _grid_asof_rows(
    rows: list[tuple], grid_ts: list[float], max_age_s: float = 300.0
) -> list[tuple | None]:
    """Backward as-of join onto fixed 15m UTC grid (returns None if stale > max_age_s)."""
    if not rows:
        return [None] * len(grid_ts)
    ts_list = [r[0] for r in rows]
    out: list[tuple | None] = []
    for g in grid_ts:
        idx = bisect_right(ts_list, g) - 1
        if idx >= 0 and (g - ts_list[idx]) <= max_age_s:
            out.append(rows[idx])
        else:
            out.append(None)
    return out


def _part1_capacity(con_m: sqlite3.Connection, con_n: sqlite3.Connection) -> tuple[list[str], dict[tuple[str, str], float]]:
    lines = [
        "## 1. Staggered L5 Order-Book Capacity & Walk Cost (`$100`, `$250`, `$500`)",
        "",
        "- Sampled on a fixed **15-minute UTC grid** (backward as-of within `<= 300s`), walking displayed L5 levels on **both** buy & sell sides.",
        "- Base fees: Wallex USDT `26 bps` RT (`60 bps` TMN); Nobitex USDT `26 bps` base / `18.2 bps` `-30%` tier (`50 bps` / `35 bps` TMN).",
        "",
        "| Venue | Symbol | Grid Window | Slice | Both-Side Fill Rate | Med RT Cost (Base) | P90 RT Cost (Base) | Med RT (-30% Tier) |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    med_costs: dict[tuple[str, str], float] = {}

    u_row = con_m.execute(
        "SELECT bid, ask FROM book_top WHERE instrument_id='wallex:USDTTMN' AND bid IS NOT NULL AND ask IS NOT NULL ORDER BY ts_avail DESC LIMIT 1"
    ).fetchone()
    usdt_tmn = 0.5 * (float(u_row[0]) + float(u_row[1])) if u_row else 110000.0

    w_start = _parse_ts("2026-12-01T00:00:00Z")
    w_end = _parse_ts("2026-12-10T00:00:00Z")
    w_grid = [w_start + 900.0 * k for k in range(int((w_end - w_start) // 900.0) + 1)]
    for sym in WALLEX_PART1_SYMS:
        raw = con_m.execute(
            "SELECT ts_avail, bid, ask, bid_qty, ask_qty, depth FROM book_top "
            "WHERE instrument_id=? AND ts_avail >= '2026-11-30T23:50:00Z' AND ts_avail <= '2026-12-10T00:05:00Z' "
            "AND bid IS NOT NULL AND ask IS NOT NULL ORDER BY ts_avail",
            ("wallex:" + sym,),
        ).fetchall()
        parsed = []
        for ts_s, b_s, a_s, bq_s, aq_s, d_s in raw:
            fb, fa = float(b_s), float(a_s)
            if fb <= 0 or fa < fb:
                continue
            parsed.append((_parse_ts(ts_s), fb, fa, float(bq_s or 0), float(aq_s or 0), d_s))
        aligned = _grid_asof_rows(parsed, w_grid)
        fee_rt = 60.0 if sym.endswith("TMN") else 26.0
        scale = usdt_tmn if sym.endswith("TMN") else 1.0
        for sl in SLICES_USD:
            costs = []
            for item in aligned:
                if item is None:
                    continue
                _, fb, fa, bq, aq, d_s = item
                mid = 0.5 * (fb + fa)
                bids, asks = _parse_depth_levels(d_s, fb, fa, bq, aq, is_nobitex=False)
                c_buy = _walk_side_cost_bps(asks, sl * scale, mid, True)
                c_sell = _walk_side_cost_bps(bids, sl * scale, mid, False)
                if c_buy is not None and c_sell is not None:
                    costs.append(c_buy + c_sell + fee_rt)
            fill_pct = 100.0 * len(costs) / len(w_grid)
            if costs:
                med_c = statistics.median(costs)
                p90_c = float(np.percentile(costs, 90))
                if sl == 250.0:
                    med_costs[("wallex", sym)] = med_c
                lines.append(
                    f"| Wallex | `{sym}` | 9d (`{len(w_grid)}`) | `${int(sl)}` | "
                    f"{len(costs)}/{len(w_grid)} (`{fill_pct:.1f}%`) | `{med_c:.1f} bps` | `{p90_c:.1f} bps` | n/a |"
                )
            else:
                lines.append(
                    f"| Wallex | `{sym}` | 9d (`{len(w_grid)}`) | `${int(sl)}` | "
                    f"`0/{len(w_grid)} (0.0%)` | n/a | n/a | n/a |"
                )

    n_span = con_n.execute("SELECT MIN(ts_avail), MAX(ts_avail) FROM venue_quotes WHERE venue='nobitex'").fetchone()
    n_start = _parse_ts(n_span[0])
    n_end = _parse_ts(n_span[1])
    n_grid = [n_start + 900.0 * k for k in range(int((n_end - n_start) // 900.0) + 1)]
    for sym in NOBITEX_PART1_SYMS:
        raw = con_n.execute(
            "SELECT ts_avail, bid, ask, bid_qty, ask_qty, depth_json FROM venue_quotes "
            "WHERE venue='nobitex' AND symbol=? AND bid>0 AND ask>=bid ORDER BY ts_avail",
            (sym,),
        ).fetchall()
        parsed = [(_parse_ts(r[0]), float(r[1]), float(r[2]), float(r[3] or 0), float(r[4] or 0), r[5]) for r in raw]
        aligned = _grid_asof_rows(parsed, n_grid)
        fee_base = 50.0 if sym.endswith("TMN") else 26.0
        fee_disc = 35.0 if sym.endswith("TMN") else 18.2
        scale = usdt_tmn if sym.endswith("TMN") else 1.0
        for sl in SLICES_USD:
            costs = []
            for item in aligned:
                if item is None:
                    continue
                _, fb, fa, bq, aq, d_s = item
                mid = 0.5 * (fb + fa)
                bids, asks = _parse_depth_levels(d_s, fb, fa, bq, aq, is_nobitex=True)
                c_buy = _walk_side_cost_bps(asks, sl * scale, mid, True)
                c_sell = _walk_side_cost_bps(bids, sl * scale, mid, False)
                if c_buy is not None and c_sell is not None:
                    costs.append(c_buy + c_sell + fee_base)
            fill_pct = 100.0 * len(costs) / len(n_grid)
            if costs:
                med_c = statistics.median(costs)
                p90_c = float(np.percentile(costs, 90))
                med_disc = med_c - (fee_base - fee_disc)
                if sl == 250.0:
                    med_costs[("nobitex", sym)] = med_c
                lines.append(
                    f"| Nobitex | `{sym}` | {len(n_grid)} slots | `${int(sl)}` | "
                    f"{len(costs)}/{len(n_grid)} (`{fill_pct:.1f}%`) | `{med_c:.1f} bps` | `{p90_c:.1f} bps` | `{med_disc:.1f} bps` |"
                )
            else:
                lines.append(
                    f"| Nobitex | `{sym}` | {len(n_grid)} slots | `${int(sl)}` | "
                    f"`0/{len(n_grid)} (0.0%)` | n/a | n/a | n/a |"
                )
    lines.append("")
    return lines, med_costs


def _replay_daily_weights(
    dates: list[str],
    opens: dict[str, np.ndarray],
    closes: dict[str, np.ndarray],
    target_fn,
    rt_cost_bps: float,
    initial_cash: float = 10000.0,
) -> dict:
    """Strict causal next-open execution: signal decided at close t, filled at open t+1."""
    syms = list(closes.keys())
    n = len(dates)
    one_way_fee = (rt_cost_bps / 2.0) / 10000.0
    cash = initial_cash
    units = dict.fromkeys(syms, 0.0)
    equity = np.empty(n, dtype=np.float64)
    equity[0] = initial_cash
    gross_hist = [0.0]
    turnover_notional = 0.0
    cost_paid = 0.0
    prev_w = dict.fromkeys(syms, 0.0)

    for t in range(n - 1):
        eq_close = cash + sum(units[s] * closes[s][t] for s in syms)
        w_cur = {s: (units[s] * closes[s][t]) / eq_close if eq_close > 0 else 0.0 for s in syms}
        w_tgt = target_fn(t, w_cur, prev_w)
        prev_w = w_tgt

        eq_open = cash + sum(units[s] * opens[s][t + 1] for s in syms)
        for s in syms:
            px = opens[s][t + 1]
            tgt_u = (w_tgt[s] * eq_open) / px if px > 0 else 0.0
            delta = tgt_u - units[s]
            if delta < -1e-12:
                gross = (-delta) * px
                fee = gross * one_way_fee
                cash += gross - fee
                units[s] += delta
                turnover_notional += gross
                cost_paid += fee
        for s in syms:
            px = opens[s][t + 1]
            tgt_u = (w_tgt[s] * eq_open) / px if px > 0 else 0.0
            delta = tgt_u - units[s]
            if delta > 1e-12:
                max_buy_gross = cash / (1.0 + one_way_fee)
                gross = min(delta * px, max(0.0, max_buy_gross))
                fee = gross * one_way_fee
                cash -= gross + fee
                units[s] += gross / px if px > 0 else 0.0
                turnover_notional += gross
                cost_paid += fee

        eq_next = cash + sum(units[s] * closes[s][t + 1] for s in syms)
        equity[t + 1] = eq_next
        gross_hist.append(sum(units[s] * closes[s][t + 1] for s in syms) / eq_next if eq_next > 0 else 0.0)

    rets = np.diff(equity) / np.maximum(equity[:-1], 1e-12)
    yrs = max((n - 1) / 365.25, 0.1)
    tot_ret = (equity[-1] / initial_cash - 1.0) * 100.0
    cagr = ((equity[-1] / initial_cash) ** (1.0 / yrs) - 1.0) * 100.0
    sd = float(np.std(rets))
    sharpe = (float(np.mean(rets)) / sd) * math.sqrt(365.25) if sd > 1e-12 else 0.0
    peak = np.maximum.accumulate(equity)
    max_dd = float(np.max((peak - equity) / np.maximum(peak, 1e-12)) * 100.0)

    yearly = {}
    y_start_eq = equity[0]
    cur_y = dates[0][:4]
    for i, d in enumerate(dates):
        if d[:4] != cur_y:
            yearly[cur_y] = (equity[i - 1] / y_start_eq - 1.0) * 100.0
            y_start_eq = equity[i - 1]
            cur_y = d[:4]
    yearly[cur_y] = (equity[-1] / y_start_eq - 1.0) * 100.0

    return {
        "final_usd": equity[-1],
        "tot_pct": tot_ret,
        "cagr_pct": cagr,
        "ann_usd": (equity[-1] - initial_cash) / yrs,
        "sharpe": sharpe,
        "max_dd": max_dd,
        "avg_gross": float(np.mean(gross_hist) * 100.0),
        "ann_turn": (turnover_notional / initial_cash) / yrs,
        "cost_usd": cost_paid,
        "yearly": yearly,
    }


def _part2_core_portfolios(con_m: sqlite3.Connection) -> list[str]:
    syms = ("BTCUSDT", "ETHUSDT", "XAUTUSDT")
    series = {}
    for sym in syms:
        rows = con_m.execute(
            "SELECT t, o, c FROM venue_candles WHERE instrument_id=? AND resolution='1d' AND o IS NOT NULL AND c IS NOT NULL ORDER BY t",
            ("wallex:" + sym,),
        ).fetchall()
        series[sym] = {r[0][:10]: (float(r[1]), float(r[2])) for r in rows if float(r[1]) > 0 and float(r[2]) > 0}

    common_dates = sorted(set.intersection(*(set(series[s]) for s in syms)))
    opens = {s: np.array([series[s][d][0] for d in common_dates], dtype=np.float64) for s in syms}
    closes = {s: np.array([series[s][d][1] for d in common_dates], dtype=np.float64) for s in syms}
    log_rets = {s: np.diff(np.log(closes[s]), prepend=np.log(closes[s][0])) for s in syms}

    lines = [
        "## 2. Multi-Year `$10,000` Core Spot Portfolio Replay (Wallex `1d` Bars, Next-Open Execution)",
        "",
        f"- Common span across `BTCUSDT`, `ETHUSDT`, `XAUTUSDT`: **`{common_dates[0]}` .. `{common_dates[-1]}`** (`{len(common_dates)}` daily bars).",
        "- Decision at close `t`, executed at **next-day open `t+1`** (no lookahead). Monthly rebalance uses a `5%` drift band.",
        "",
    ]

    def _inv_vol_weights(t: int, active_syms: tuple[str, ...], scale: float = 1.0) -> dict[str, float]:
        if t < 65:
            return dict.fromkeys(syms, 0.0)
        vols = {s: max(float(np.std(log_rets[s][t - 59 : t + 1]) * math.sqrt(365.25)), 0.05) for s in active_syms}
        inv = {s: 1.0 / vols[s] for s in active_syms}
        inv_sum = sum(inv.values())
        raw_w = {s: inv[s] / inv_sum for s in active_syms}
        p_rets = sum(raw_w[s] * log_rets[s][t - 59 : t + 1] for s in active_syms)
        p_vol = max(float(np.std(p_rets) * math.sqrt(365.25)), 0.05)
        gross = min(1.0, 0.15 / p_vol) * scale
        out = dict.fromkeys(syms, 0.0)
        for s in active_syms:
            out[s] = raw_w[s] * gross
        return out

    def make_rebal(target_calc):
        def fn(t: int, w_cur: dict[str, float], prev_w: dict[str, float]) -> dict[str, float]:
            if t < 65:
                return dict.fromkeys(syms, 0.0)
            is_month_start = (t == 65) or (common_dates[t][:7] != common_dates[t - 1][:7])
            if not is_month_start:
                return prev_w
            tgt = target_calc(t)
            if t == 65 or any(abs(tgt[s] - w_cur[s]) > 0.05 for s in syms):
                return tgt
            return prev_w
        return fn

    def bh(sym: str):
        return lambda t, wc, pw: {s: (1.0 if s == sym else 0.0) for s in syms}

    def eq50(t: int):
        return {"BTCUSDT": 0.5, "ETHUSDT": 0.0, "XAUTUSDT": 0.5}

    def downside_btc_xaut(t: int):
        w = _inv_vol_weights(t, ("BTCUSDT", "XAUTUSDT"))
        if t >= 252:
            v20 = float(np.std(log_rets["BTCUSDT"][t - 19 : t + 1]))
            hist = [float(np.std(log_rets["BTCUSDT"][k - 19 : k + 1])) for k in range(t - 232, t + 1, 5)]
            if v20 > float(np.percentile(hist, 80)):
                return {s: 0.5 * v for s, v in w.items()}
        return w

    ds_probe = _replay_daily_weights(common_dates, opens, closes, make_rebal(downside_btc_xaut), 65.0)
    iv_probe = _replay_daily_weights(common_dates, opens, closes, make_rebal(lambda t: _inv_vol_weights(t, ("BTCUSDT", "XAUTUSDT"))), 65.0)
    match_ratio = ds_probe["avg_gross"] / max(iv_probe["avg_gross"], 1.0)

    strategies = [
        ("Idle USDT (0%)", lambda t, wc, pw: dict.fromkeys(syms, 0.0)),
        ("Buy & Hold BTCUSDT", bh("BTCUSDT")),
        ("Buy & Hold XAUTUSDT (Gold)", bh("XAUTUSDT")),
        ("50/50 BTC + XAUT (Monthly 5% band)", make_rebal(eq50)),
        ("InvVol-15% BTC + XAUT", make_rebal(lambda t: _inv_vol_weights(t, ("BTCUSDT", "XAUTUSDT")))),
        ("InvVol-15% BTC + ETH + XAUT", make_rebal(lambda t: _inv_vol_weights(t, ("BTCUSDT", "ETHUSDT", "XAUTUSDT")))),
        ("Downside-Scaled BTC + XAUT", make_rebal(downside_btc_xaut)),
        (f"Static Matched-Exp ({match_ratio:.2f}x InvVol)", make_rebal(lambda t: _inv_vol_weights(t, ("BTCUSDT", "XAUTUSDT"), scale=match_ratio))),
    ]

    for cost_bps in (45.0, 65.0, 100.0):
        lines.append(f"### Cost Scenario: `{cost_bps:.0f} bps` Round-Trip")
        lines.append("")
        lines.append("| Strategy | Final ($) | Net Ret | CAGR | Ann. Profit | Sharpe | Max DD | Avg Gross | Turn/yr | Cost ($) | By Year |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |")
        for name, fn in strategies:
            res = _replay_daily_weights(common_dates, opens, closes, fn, cost_bps)
            y_str = ", ".join(f"{y}:{v:+.0f}%" for y, v in res["yearly"].items())
            lines.append(
                f"| {name} | `${res['final_usd']:,.0f}` | `{res['tot_pct']:+.1f}%` | `{res['cagr_pct']:+.1f}%` | "
                f"`${res['ann_usd']:+,.0f}` | `{res['sharpe']:.2f}` | `{res['max_dd']:.1f}%` | "
                f"`{res['avg_gross']:.0f}%` | `{res['ann_turn']:.2f}x` | `${res['cost_usd']:,.0f}` | {y_str} |"
            )
        lines.append("")
    return lines


def _part3_xaut_discount(con_m: sqlite3.Connection, con_n: sqlite3.Connection, gc_path: Path) -> list[str]:
    lines = [
        "## 3. `XAUT` Local Discount -> Future Local Selling Bid Test (\"Which Leg Moves?\")",
        "",
        "Tests whether buying local `XAUT` at a discount vs. reference earns net USDT when exiting at the **future local price** (not merely gap closure from reference falling).",
        "",
    ]
    x_rows = con_m.execute(
        "SELECT t, c FROM venue_candles WHERE instrument_id='wallex:XAUTUSDT' AND resolution='1d' AND c IS NOT NULL ORDER BY t"
    ).fetchall()
    x_map = {r[0][:10]: float(r[1]) for r in x_rows if float(r[1]) > 0}
    gc_map = {k: float(v) for k, v in json.loads(gc_path.read_text(encoding="utf-8")).items() if float(v) > 0}
    p_rows = con_m.execute(
        "SELECT t, c FROM venue_candles WHERE instrument_id='wallex:PAXGUSDT' AND resolution='1d' AND c IS NOT NULL ORDER BY t"
    ).fetchall()
    p_map = {r[0][:10]: float(r[1]) for r in p_rows if float(r[1]) > 0}

    for ref_name, ref_map in (("Global Gold Futures (GC=F)", gc_map), ("Wallex PAXGUSDT", p_map)):
        dates = sorted(set(x_map) & set(ref_map))
        if len(dates) < 90:
            continue
        xv = np.array([x_map[d] for d in dates], dtype=np.float64)
        rv = np.array([ref_map[d] for d in dates], dtype=np.float64)
        ratio = xv / rv
        disc = np.full(len(dates), np.nan)
        for i in range(60, len(dates)):
            med_r = float(np.median(ratio[i - 60 : i]))
            disc[i] = ratio[i] / med_r - 1.0

        lines.append(f"### 3A. Historical Daily `XAUTUSDT` vs `{ref_name}` (`{dates[60]}..{dates[-1]}`, `{len(dates)-60}` causal days)")
        lines.append("")
        lines.append("| Signal Filter | Horizon | N | Gap Change (`d_{t+h}-d_t`) | Gross Local Exit (`X_{t+h}/X_t-1`) | Net @ 55 bps | Net @ 77 bps | Uncond. Net @ 55 bps |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        valid_idx = [i for i in range(60, len(dates)) if not math.isnan(disc[i])]
        q10 = float(np.percentile([disc[i] for i in valid_idx], 10))
        for label, thresh in (("Cheapest Decile", q10), ("Discount <= -1.0%", -0.010), ("Discount <= -1.5%", -0.015), ("Discount <= -2.0%", -0.020)):
            for h in (1, 3, 7, 14):
                sel = [i for i in valid_idx if i + h < len(dates) and disc[i] <= thresh]
                uncond = [xv[i + h] / xv[i] - 1.0 for i in valid_idx if i + h < len(dates)]
                if not sel:
                    lines.append(f"| {label} | `{h}d` | 0 | n/a | n/a | n/a | n/a | `{10000*(statistics.mean(uncond)-0.0055):+.1f} bps` |")
                    continue
                gap_chg = statistics.mean(disc[i + h] - disc[i] for i in sel) * 10000.0
                loc_ret = statistics.mean(xv[i + h] / xv[i] - 1.0 for i in sel) * 10000.0
                unc_net = statistics.mean(uncond) * 10000.0 - 55.0
                lines.append(
                    f"| {label} | `{h}d` | {len(sel)} | `{gap_chg:+.1f} bps` | `{loc_ret:+.1f} bps` | "
                    f"`{loc_ret - 55.0:+.1f} bps` | `{loc_ret - 77.0:+.1f} bps` | `{unc_net:+.1f} bps` |"
                )
        lines.append("")

    w_q = [
        (_parse_ts(r[0]), float(r[1]), float(r[2]))
        for r in con_m.execute(
            "SELECT ts_avail, bid, ask FROM book_top WHERE instrument_id='wallex:XAUTUSDT' "
            "AND ts_avail >= '2026-11-24T00:00:00Z' AND bid IS NOT NULL AND ask IS NOT NULL ORDER BY ts_avail"
        )
        if float(r[1]) > 0 and float(r[2]) >= float(r[1])
    ]
    n_q = [
        (_parse_ts(r[0]), float(r[1]), float(r[2]))
        for r in con_n.execute(
            "SELECT ts_avail, bid, ask FROM venue_quotes WHERE venue='nobitex' AND symbol='XAUTUSDT' "
            "AND ts_avail <= '2026-12-10T00:00:00Z' AND bid>0 AND ask>=bid ORDER BY ts_avail"
        )
        if float(r[1]) > 0 and float(r[2]) >= float(r[1])
    ]
    lines.append("### 3B. Live Paired Wallex vs. Nobitex `XAUTUSDT` (2026-11-24..2026-12-09)")
    if w_q and n_q:
        w_ts = [x[0] for x in w_q]
        paired = []
        for nt, nb, na in n_q:
            wi = bisect_right(w_ts, nt) - 1
            if wi >= 0 and (nt - w_ts[wi]) <= 60.0:
                paired.append((nt, w_q[wi][1], w_q[wi][2], nb, na))
        w_cheaper = sum(1 for _, wb, wa, nb, na in paired if wa < nb)
        n_cheaper = sum(1 for _, wb, wa, nb, na in paired if na < wb)
        lines.append(f"- Aligned pairs (`<= 60s` skew): **`{len(paired)}`** · Wallex ask < Nobitex bid: `{w_cheaper}` · Nobitex ask < Wallex bid: `{n_cheaper}`.")
        if len(paired) >= 100:
            p_ts = [p[0] for p in paired]
            rel_d = [((0.5 * (p[1] + p[2])) / (0.5 * (p[3] + p[4])) - 1.0) for p in paired]
            q10_live = float(np.percentile(rel_d, 10))
            lines.append(f"- Wallex vs Nobitex `XAUTUSDT` 10th-percentile discount threshold: `{q10_live*10000:+.1f} bps`.")
            lines.append("")
            lines.append("| Condition | Horizon | N | Same-Venue Wallex Exit (`bid_{t+h}/ask_t - 1 - 26bps`) | Unconditional Wallex Exit |")
            lines.append("| --- | ---: | ---: | ---: | ---: |")
            for h_hr in (1, 4, 12, 24):
                h_s = h_hr * 3600.0
                cond_r, uncond_r = [], []
                for i, (t0, _wb0, wa0, _, _) in enumerate(paired):
                    j = bisect_right(p_ts, t0 + h_s) - 1
                    if j > i and abs(p_ts[j] - (t0 + h_s)) <= 1800.0:
                        ret_bps = (paired[j][1] / wa0 - 1.0) * 10000.0 - 26.0
                        uncond_r.append(ret_bps)
                        if rel_d[i] <= q10_live:
                            cond_r.append(ret_bps)
                c_str = f"`{statistics.mean(cond_r):+.1f} bps`" if cond_r else "n/a"
                u_str = f"`{statistics.mean(uncond_r):+.1f} bps`" if uncond_r else "n/a"
                lines.append(f"| Wallex cheapest decile | `{h_hr}h` | {len(cond_r)} | {c_str} | {u_str} |")
    lines.append("")
    return lines


def _part4_pools_and_margin(con_n: sqlite3.Connection, med_costs: dict[tuple[str, str], float]) -> list[str]:
    lines = [
        "## 4. Nobitex Liquidity Pools & `تعهدی` Margin Hurdle Screen",
        "",
        "### 4A. Nobitex Liquidity Pool Yields (`venue_liquidity_pools`)",
        "",
        "| Currency | Samples | Latest APR | Median APR | Latest Util % | Latest Capacity |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    rows = con_n.execute(
        "SELECT currency, apr_pct, utilization_pct, capacity, ts_avail FROM venue_liquidity_pools WHERE venue='nobitex' ORDER BY ts_avail"
    ).fetchall()
    by_cur: dict[str, list[tuple]] = {}
    for cur, apr, util, cap, ts in rows:
        by_cur.setdefault(cur, []).append((float(apr or 0), float(util or 0), float(cap or 0), ts))

    priority = ["USDT", "BTC", "ETH", "XAUT", "SOL"]
    top_others = sorted(
        [(vals[-1][0], c) for c, vals in by_cur.items() if c not in priority and vals[-1][2] > 0],
        reverse=True,
    )[:8]
    for cur in priority + [c for _, c in top_others]:
        vals = by_cur.get(cur)
        if not vals:
            continue
        med_apr = statistics.median(v[0] for v in vals)
        lat_apr, lat_util, lat_cap, _ = vals[-1]
        lines.append(
            f"| `{cur}` | {len(vals)} | `{lat_apr:.2f}%` | `{med_apr:.2f}%` | `{lat_util:.1f}%` | `{lat_cap:,.2f}` |"
        )

    lines.extend([
        "",
        "### 4B. `تعهدی` Margin Analytical Break-Even Hurdle (Before Building Margin Engine)",
        "",
        "Using Part 1 actual `$250`-slice L5 round-trip execution costs + public position fees:",
        "",
        "| Venue & Pair | `$250` RT Walk Cost | Position Fee (RT) | Total 1x Short Hurdle | 2x L/S Pair-Trade Hurdle | Note |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ])
    for sym in ("BTCUSDT", "ETHUSDT", "XAUTUSDT"):
        n_cost = med_costs.get(("nobitex", sym), 45.0)
        w_cost = med_costs.get(("wallex", sym), 65.0)
        lines.append(
            f"| Nobitex `{sym}` | `{n_cost:.1f} bps` | `10 bps` (`5/side`) | **`{n_cost+10:.1f} bps`** | **`{2*(n_cost+10):.1f} bps`** | Plus renewal fee + pool availability |"
        )
        lines.append(
            f"| Wallex `{sym}` | `{w_cost:.1f} bps` | `~35 bps` + `0.09%/d` | **`{w_cost+35:.1f} bps` + `32.85%/yr`** | **`{2*(w_cost+35):.1f} bps` + carry** | 21d forced reopen |"
        )
    lines.extend([
        "",
        "- **Engineering verdict:** Do **NOT** build the 9–16 day dual-venue margin simulation engine (`P2.1/P2.2`) until a spot/signal hypothesis first proves it can beat `45–65 bps` (spot) and `55–110 bps` (hedged/short) with real capacity.",
        "",
    ])
    return lines


def run_study(market_db: Path, multi_db: Path, gc_json: Path, out_path: Path) -> None:
    con_m = sqlite3.connect(f"file:{market_db}?mode=ro", uri=True)
    con_n = sqlite3.connect(f"file:{multi_db}?mode=ro", uri=True)
    try:
        p1_lines, med_costs = _part1_capacity(con_m, con_n)
        p2_lines = _part2_core_portfolios(con_m)
        p3_lines = _part3_xaut_discount(con_m, con_n, gc_json)
        p4_lines = _part4_pools_and_margin(con_n, med_costs)
    finally:
        con_m.close()
        con_n.close()

    header = [
        "# Lean `$10,000` Economic Go/No-Go Study (`BTC`, `ETH`, `XAUT`, `PAXG`, `USDT`)",
        "",
        f"**Generated (UTC):** `{datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}`",
        "",
        "Read-only evaluation on local Wallex (`market.db`), Nobitex (`multi_venue_quotes.sqlite3`), and Yahoo `GC=F` (`GC_F.json`) before committing engineering time to new frameworks or margin engines.",
        "",
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(header + p1_lines + p2_lines + p3_lines + p4_lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--market-db", type=Path, default=DEFAULT_MARKET_DB)
    parser.add_argument("--multi-db", type=Path, default=DEFAULT_MULTI_DB)
    parser.add_argument("--gc-json", type=Path, default=DEFAULT_GC_JSON)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    run_study(args.market_db, args.multi_db, args.gc_json, args.out)
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
