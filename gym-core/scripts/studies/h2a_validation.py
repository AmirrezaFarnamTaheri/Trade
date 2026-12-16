"""Phase 2B Kill-or-Confirm Audit on H1 (Local Discount) and H2 (Trend/Funding Rotation).

Strictly read-only against market.db, multi_venue_quotes.sqlite3, and binance-public/:
1. H1 Year-by-year decay check (2020..2026) on exact 00:00 UTC bars.
2. H1 Live L5 executable order-book audit (ask_{t+delay} -> bid_{t+delay+h} at $250 walk).
3. H2 Deep stress-test: yearly breakdown, MA x vol_target x cost plateau,
   500-shift circular excess-Sharpe placebo, and expanding chronological walk-forward.
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import statistics
import sys
from bisect import bisect_right
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

SCRIPTS_DIR = Path(__file__).resolve().parent
SRC_DIR = SCRIPTS_DIR.parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))
sys.path.insert(0, str(SCRIPTS_DIR))

import signal_audit as p2a  # noqa: E402

from gym.services.research_studies import (  # noqa: E402
    load_binance_funding,
    load_binance_ohlcv,
    load_wallex_ohlcv,
    parse_depth_levels,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MARKET_DB = REPO_ROOT / "data" / "live" / "market.db"
DEFAULT_MULTI_DB = REPO_ROOT / "data" / "live" / "multi_venue_quotes.sqlite3"
DEFAULT_BINANCE_DIR = REPO_ROOT / "data" / "binance-public"
DEFAULT_OUT = REPO_ROOT / "evidence" / "h2a-studies" / "h2a-validation.md"


def _parse_ts(ts: str) -> float:
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


def _part1_h1_yearly_decay(con_m: sqlite3.Connection, binance_dir: Path) -> list[str]:
    pairs = [
        ("BTCUSDT", "BTCUSDT", 60.0),
        ("ETHUSDT", "ETHUSDT", 60.0),
        ("PAXGUSDT", "PAXGUSDT", 60.0),
        ("XAUTUSDT", "PAXGUSDT", 55.0),
    ]
    lines = [
        "## 1. H1 Year-by-Year Decay Check (`<= -1.0%` Discount, Next-Open Execution)",
        "",
        "Checks whether H1's `2020..2026` return survived into `2025–2026` or decayed as local markets matured.",
        "",
    ]
    for w_sym, b_sym, cost_bps in pairs:
        w_map = load_wallex_ohlcv(con_m, w_sym)
        b_map = load_binance_ohlcv(binance_dir, b_sym)
        dates = sorted(set(w_map) & set(b_map))
        wo = np.array([w_map[d][0] for d in dates], dtype=np.float64)
        wc = np.array([w_map[d][3] for d in dates], dtype=np.float64)
        wv = np.array([w_map[d][4] for d in dates], dtype=np.float64)
        bc = np.array([b_map[d][3] for d in dates], dtype=np.float64)
        ratio = wc / bc
        disc = np.full(len(dates), np.nan)
        for i in range(60, len(dates)):
            disc[i] = ratio[i] / float(np.median(ratio[i - 60 : i])) - 1.0

        lines.append(f"### `Wallex {w_sym}` vs `Binance {b_sym}` (cost `{cost_bps:.0f} bps`)")
        lines.append("")
        lines.append("| Year | Med `|d_t|` | 1d N | 1d Gross | 1d Net | 1d Hit% | 3d N | 3d Gross | 3d Net | 3d Hit% |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        years = sorted({d[:4] for d in dates[60:]})
        for yr in years:
            y_idx = [i for i in range(60, len(dates) - 4) if dates[i][:4] == yr and not math.isnan(disc[i])]
            med_abs = statistics.median(abs(disc[i]) for i in y_idx) * 10000.0 if y_idx else 0.0
            row_vals: dict[int, tuple[int, float, float, float]] = {}
            for h in (1, 3):
                rets = []
                last = -h - 1
                for i in y_idx:
                    if disc[i] <= -0.010 and wv[i] > 0 and wv[i + 1] > 0 and wv[i + 1 + h] > 0 and (i - last) >= h:
                        rets.append((wo[i + 1 + h] / wo[i + 1] - 1.0) * 10000.0)
                        last = i
                if rets:
                    g = statistics.mean(rets)
                    row_vals[h] = (len(rets), g, g - cost_bps, 100.0 * sum(1 for r in rets if r > cost_bps) / len(rets))
                else:
                    row_vals[h] = (0, float("nan"), float("nan"), float("nan"))

            def _f(v: float, fmt: str) -> str:
                return "n/a" if math.isnan(v) else format(v, fmt)

            r1, r3 = row_vals[1], row_vals[3]
            lines.append(
                f"| `{yr}` | `{med_abs:.1f} bps` | {r1[0]} | `{_f(r1[1], '+.1f')} bps` | `{_f(r1[2], '+.1f')} bps` | `{_f(r1[3], '.0f')}%` | "
                f"{r3[0]} | `{_f(r3[1], '+.1f')} bps` | `{_f(r3[2], '+.1f')} bps` | `{_f(r3[3], '.0f')}%` |"
            )
        lines.append("")
    return lines


def _walk_vwap(levels: list[tuple[float, float]], target_usdt: float) -> float | None:
    rem = target_usdt
    base = 0.0
    for px, qty in levels:
        if px <= 0 or qty <= 0:
            continue
        lvl_u = px * qty
        if lvl_u >= rem:
            base += rem / px
            rem = 0.0
            break
        base += qty
        rem -= lvl_u
    return (target_usdt / base) if (rem <= 1e-6 and base > 0) else None


def _build_l5_series(rows: list[tuple], *, is_nobitex: bool, slice_usd: float = 250.0) -> list[tuple[float, float, float, float]]:
    """Return [(ts, mid_l1, bid_250, ask_250)] for snapshots supporting $250 on both sides."""
    out = []
    for ts_s, b_s, a_s, bq_s, aq_s, d_s in rows:
        fb, fa = float(b_s), float(a_s)
        if fb <= 0 or fa < fb:
            continue
        bids, asks = parse_depth_levels(d_s, fb, fa, float(bq_s or 0), float(aq_s or 0), is_nobitex=is_nobitex)
        b250 = _walk_vwap(bids, slice_usd)
        a250 = _walk_vwap(asks, slice_usd)
        if b250 is not None and a250 is not None:
            out.append((_parse_ts(ts_s), 0.5 * (fb + fa), b250, a250))
    return out


def _eval_exec_h1_events(
    exec_series: list[tuple[float, float, float, float]],
    ref_series: list[tuple[float, float]],
    *,
    thresh: float,
    delay_s: float,
    horizon_s: float,
    fee_rt_bps: float,
) -> tuple[int, float, float, float]:
    """Eval buying exec ask_250 at t+delay and selling exec bid_250 at t+delay+h."""
    if len(exec_series) < 20 or len(ref_series) < 20:
        return 0, float("nan"), float("nan"), float("nan")
    e_ts = [x[0] for x in exec_series]
    r_ts = [x[0] for x in ref_series]
    t_start = max(e_ts[0], r_ts[0])
    t_end = min(e_ts[-1], r_ts[-1])
    if t_end - t_start < horizon_s + delay_s + 300:
        return 0, float("nan"), float("nan"), float("nan")

    grid = [t_start + 300.0 * k for k in range(int((t_end - t_start) // 300.0) + 1)]
    cond_rets, uncond_rets = [], []
    last_entry_t = -1e18

    for t0 in grid:
        ei = bisect_right(e_ts, t0) - 1
        ri = bisect_right(r_ts, t0) - 1
        if ei < 0 or ri < 0 or (t0 - e_ts[ei]) > 120.0 or (t0 - r_ts[ri]) > 120.0:
            continue
        disc_mid = exec_series[ei][1] / ref_series[ri][1] - 1.0

        t_in = t0 + delay_s
        ej_in = bisect_right(e_ts, t_in) - 1
        t_out = t_in + horizon_s
        ej_out = bisect_right(e_ts, t_out) - 1
        if ej_in < 0 or ej_out <= ej_in or (t_in - e_ts[ej_in]) > 300.0 or (t_out - e_ts[ej_out]) > 300.0:
            continue
        ask_in = exec_series[ej_in][3]
        bid_out = exec_series[ej_out][2]
        gross_bps = (bid_out / ask_in - 1.0) * 10000.0
        uncond_rets.append(gross_bps - fee_rt_bps)
        if disc_mid <= thresh and (t0 - last_entry_t) >= horizon_s:
            cond_rets.append(gross_bps)
            last_entry_t = t0

    if not cond_rets:
        unc = statistics.mean(uncond_rets) if uncond_rets else float("nan")
        return 0, float("nan"), float("nan"), unc
    g_mean = statistics.mean(cond_rets)
    return len(cond_rets), g_mean, g_mean - fee_rt_bps, (statistics.mean(uncond_rets) if uncond_rets else float("nan"))


def _part2_live_executable_h1(con_m: sqlite3.Connection, con_n: sqlite3.Connection) -> list[str]:
    lines = [
        "## 2. H1 Live Executable Order-Book Audit (`$250` L5 Walk `ask_{t+delay} -> bid_{t+delay+h}`)",
        "",
        "Tests real `$250`-walked limit/market execution (no candle-open print bounce), `26 bps` L1 USDT fees.",
        "",
        "| Pair | Reference | Window | Thresh | Delay | Horizon | N (Indep) | Gross Exit | Net @ 26 bps | Uncond. Net |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for sym in ("BTCUSDT", "ETHUSDT", "XAUTUSDT"):
        w_raw = con_m.execute(
            "SELECT ts_avail, bid, ask, bid_qty, ask_qty, depth FROM book_top "
            "WHERE instrument_id=? AND ts_avail >= '2026-11-24T00:00:00Z' AND bid IS NOT NULL AND ask IS NOT NULL ORDER BY ts_avail",
            ("wallex:" + sym,),
        ).fetchall()
        w_l5 = _build_l5_series(w_raw, is_nobitex=False)

        n_raw = con_n.execute(
            "SELECT ts_avail, bid, ask, bid_qty, ask_qty, depth_json FROM venue_quotes "
            "WHERE venue='nobitex' AND symbol=? AND ts_avail <= '2026-12-10T00:00:00Z' AND bid>0 AND ask>=bid ORDER BY ts_avail",
            (sym,),
        ).fetchall()
        n_l5 = _build_l5_series(n_raw, is_nobitex=True)
        n_mid = [(x[0], x[1]) for x in n_l5]
        w_mid = [(x[0], x[1]) for x in w_l5]

        b_raw = con_m.execute(
            "SELECT ts_avail, payload_json FROM global_reference_observations "
            "WHERE venue='bybit' AND market='spot' AND symbol=? ORDER BY ts_avail",
            (sym,),
        ).fetchall()
        b_mid = [(_parse_ts(ts), float(json.loads(pj)["mid"])) for ts, pj in b_raw]

        configs = [
            (f"Wallex `{sym}`", "Nobitex", "15d", w_l5, n_mid, (-0.003, -0.005)),
            (f"Nobitex `{sym}`", "Wallex", "15d", n_l5, w_mid, (-0.003, -0.005)),
            (f"Wallex `{sym}`", "Bybit Spot", "8.5d", w_l5, b_mid, (-0.003, -0.005)),
        ]
        for pname, rname, win_lbl, ex_s, ref_s, ths in configs:
            for th in ths:
                for d_s, d_lbl in ((0.0, "0s"), (300.0, "5m")):
                    for h_s, h_lbl in ((3600.0, "1h"), (14400.0, "4h"), (86400.0, "24h")):
                        n_ev, g_b, net_b, unc_b = _eval_exec_h1_events(
                            ex_s, ref_s, thresh=th, delay_s=d_s, horizon_s=h_s, fee_rt_bps=26.0
                        )
                        if n_ev == 0 and h_lbl != "4h":
                            continue
                        g_s = "n/a" if math.isnan(g_b) else f"`{g_b:+.1f} bps`"
                        n_s = "n/a" if math.isnan(net_b) else f"`{net_b:+.1f} bps`"
                        u_s = "n/a" if math.isnan(unc_b) else f"`{unc_b:+.1f} bps`"
                        lines.append(
                            f"| {pname} | {rname} | {win_lbl} | `{th*100:.1f}%` | {d_lbl} | {h_lbl} | {n_ev} | {g_s} | {n_s} | {u_s} |"
                        )
    lines.append("")
    return lines


def _sim_h2_param(
    dates: list[str],
    btc_o: np.ndarray,
    btc_c: np.ndarray,
    gld_o: np.ndarray,
    gld_c: np.ndarray,
    btc_gate: np.ndarray,
    *,
    vol_target: float,
    rt_cost_bps: float,
    scale: float = 1.0,
    static_only: bool = False,
) -> dict:
    n = len(dates)
    fee_side = (rt_cost_bps / 2.0) / 10000.0
    btc_r = np.diff(np.log(btc_c), prepend=np.log(btc_c[0]))
    gld_r = np.diff(np.log(gld_c), prepend=np.log(gld_c[0]))
    cash, u_b, u_g, turn, prev_wb, prev_wg = 10000.0, 0.0, 0.0, 0.0, 0.0, 0.0
    eq = np.empty(n, dtype=np.float64)
    eq[0] = 10000.0
    gross_hist = [0.0]

    for t in range(n - 1):
        if t < 65:
            wb, wg = 0.0, 0.0
        else:
            vb = max(float(np.std(btc_r[t - 59 : t + 1]) * math.sqrt(365.25)), 0.05)
            vg = max(float(np.std(gld_r[t - 59 : t + 1]) * math.sqrt(365.25)), 0.05)
            ib, ig = 1.0 / vb, 1.0 / vg
            raw_wb, raw_wg = ib / (ib + ig), ig / (ib + ig)
            pv = max(float(np.std(raw_wb * btc_r[t - 59 : t + 1] + raw_wg * gld_r[t - 59 : t + 1]) * math.sqrt(365.25)), 0.05)
            gross = min(1.0, vol_target / pv) * scale
            wb_base, wg_base = raw_wb * gross, raw_wg * gross
            is_month = (t == 65) or (dates[t][:7] != dates[t - 1][:7])
            eq_c = cash + u_b * btc_c[t] + u_g * gld_c[t]
            cur_wb = (u_b * btc_c[t]) / eq_c if eq_c > 0 else 0.0
            cur_wg = (u_g * gld_c[t]) / eq_c if eq_c > 0 else 0.0

            if static_only:
                if is_month and (t == 65 or abs(wb_base - cur_wb) > 0.05 or abs(wg_base - cur_wg) > 0.05):
                    wb, wg = wb_base, wg_base
                else:
                    wb, wg = prev_wb, prev_wg
            else:
                wb = wb_base if btc_gate[t] else 0.0
                wg = wg_base if is_month else prev_wg
                if abs(wb - cur_wb) <= 0.05 and (wb > 0 or cur_wb == 0):
                    wb = prev_wb
                if abs(wg - cur_wg) <= 0.05 and (wg > 0 or cur_wg == 0):
                    wg = prev_wg
        prev_wb, prev_wg = wb, wg

        eq_o = cash + u_b * btc_o[t + 1] + u_g * gld_o[t + 1]
        tgt_ub = (wb * eq_o) / btc_o[t + 1] if btc_o[t + 1] > 0 else 0.0
        tgt_ug = (wg * eq_o) / gld_o[t + 1] if gld_o[t + 1] > 0 else 0.0
        if tgt_ub < u_b - 1e-12:
            g_s = (u_b - tgt_ub) * btc_o[t + 1]
            cash += g_s * (1.0 - fee_side)
            turn += g_s
            u_b = tgt_ub
        if tgt_ug < u_g - 1e-12:
            g_s = (u_g - tgt_ug) * gld_o[t + 1]
            cash += g_s * (1.0 - fee_side)
            turn += g_s
            u_g = tgt_ug
        if tgt_ub > u_b + 1e-12:
            g_b = min((tgt_ub - u_b) * btc_o[t + 1], max(0.0, cash / (1.0 + fee_side)))
            cash -= g_b * (1.0 + fee_side)
            turn += g_b
            u_b += g_b / btc_o[t + 1]
        if tgt_ug > u_g + 1e-12:
            g_b = min((tgt_ug - u_g) * gld_o[t + 1], max(0.0, cash / (1.0 + fee_side)))
            cash -= g_b * (1.0 + fee_side)
            turn += g_b
            u_g += g_b / gld_o[t + 1]

        eq[t + 1] = cash + u_b * btc_c[t + 1] + u_g * gld_c[t + 1]
        gross_hist.append((u_b * btc_c[t + 1] + u_g * gld_c[t + 1]) / eq[t + 1] if eq[t + 1] > 0 else 0.0)

    rets = np.diff(eq) / np.maximum(eq[:-1], 1e-12)
    yrs = max((n - 1) / 365.25, 0.1)
    sd = float(np.std(rets))
    sharpe = (float(np.mean(rets)) / sd) * math.sqrt(365.25) if sd > 1e-12 else 0.0
    peak = np.maximum.accumulate(eq)
    max_dd = float(np.max((peak - eq) / np.maximum(peak, 1e-12)) * 100.0)
    return {
        "eq": eq,
        "rets": rets,
        "cagr": ((eq[-1] / 10000.0) ** (1.0 / yrs) - 1.0) * 100.0,
        "sharpe": sharpe,
        "max_dd": max_dd,
        "avg_gross": float(np.mean(gross_hist) * 100.0),
        "turn_yr": (turn / 10000.0) / yrs,
    }


def _ma_gate(btc_c: np.ndarray, ma_len: int) -> np.ndarray:
    gate = np.zeros(len(btc_c), dtype=bool)
    for t in range(ma_len - 1, len(btc_c)):
        gate[t] = btc_c[t] > float(np.mean(btc_c[t - ma_len + 1 : t + 1]))
    return gate


def _part3_h2_stress_test(binance_dir: Path) -> list[str]:
    b_bin = load_binance_ohlcv(binance_dir, "BTCUSDT")
    g_bin = load_binance_ohlcv(binance_dir, "PAXGUSDT")
    f_bin = load_binance_funding(binance_dir, "BTCUSDT")
    dates = sorted(set(b_bin) & set(g_bin))
    btc_o = np.array([b_bin[d][0] for d in dates], dtype=np.float64)
    btc_c = np.array([b_bin[d][3] for d in dates], dtype=np.float64)
    gld_o = np.array([g_bin[d][0] for d in dates], dtype=np.float64)
    gld_c = np.array([g_bin[d][3] for d in dates], dtype=np.float64)
    f_arr = np.array([f_bin.get(d, float("nan")) for d in dates], dtype=np.float64)
    f7 = np.array([float(np.nanmean(f_arr[max(0, i - 6) : i + 1])) if not np.all(np.isnan(f_arr[max(0, i - 6) : i + 1])) else float("nan") for i in range(len(dates))])

    lines = [
        "## 3. H2 Deep Stress-Test (`Trend-Gated BTC + Permanent Gold`)",
        "",
        f"Evaluated on 6.2-year proxy (`{dates[0]}..{dates[-1]}`, `{len(dates)}` days):",
        "",
        "### 3A. Year-by-Year Return (`60 bps` RT)",
        "",
        "| Year | Static InvVol-15% | Static Matched | Trend-Gated BTC (50d MA) + Gold | Funding-Tilted InvVol |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    st = p2a._simulate_h2_portfolio(dates, btc_o, btc_c, gld_o, gld_c, f7, "static_invvol", 60.0)
    tr = p2a._simulate_h2_portfolio(dates, btc_o, btc_c, gld_o, gld_c, f7, "trend_btc_perm_gold", 60.0)
    fn = p2a._simulate_h2_portfolio(dates, btc_o, btc_c, gld_o, gld_c, f7, "funding_tilted", 60.0)
    mr = tr["avg_gross"] / max(st["avg_gross"], 1.0)
    mt = p2a._simulate_h2_portfolio(dates, btc_o, btc_c, gld_o, gld_c, f7, "static_invvol", 60.0, scale=mr)

    def _yearly_from_rets(rets: np.ndarray) -> dict[str, float]:
        out: dict[str, float] = {}
        eq = np.concatenate([[1.0], np.cumprod(1.0 + rets)])
        cur_y = dates[0][:4]
        y0 = eq[0]
        for i, d in enumerate(dates):
            if d[:4] != cur_y:
                out[cur_y] = (eq[i - 1] / y0 - 1.0) * 100.0
                y0 = eq[i - 1]
                cur_y = d[:4]
        out[cur_y] = (eq[-1] / y0 - 1.0) * 100.0
        return out

    ys, ym, yt, yf = _yearly_from_rets(st["rets"]), _yearly_from_rets(mt["rets"]), _yearly_from_rets(tr["rets"]), _yearly_from_rets(fn["rets"])
    for yr in sorted(ys):
        lines.append(f"| `{yr}` | `{ys[yr]:+.1f}%` | `{ym[yr]:+.1f}%` | `{yt[yr]:+.1f}%` | `{yf[yr]:+.1f}%` |")

    lines.extend([
        "",
        "### 3B. Plateau Grid (`MA` × `Cost`, `vol_target=15%`)",
        "",
        "| MA (days) | Cost (RT) | CAGR | Sharpe | Max DD | Turn/yr | Matched Static Sharpe | Excess Sharpe |",
        "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for cost in (45.0, 65.0, 100.0, 150.0):
        for ma in (30, 50, 75, 100, 150, 200):
            if cost in (45.0, 100.0, 150.0) and ma != 50:
                continue
            gate = _ma_gate(btc_c, ma)
            res = _sim_h2_param(dates, btc_o, btc_c, gld_o, gld_c, gate, vol_target=0.15, rt_cost_bps=cost)
            st_b = _sim_h2_param(dates, btc_o, btc_c, gld_o, gld_c, gate, vol_target=0.15, rt_cost_bps=cost, static_only=True)
            ratio = res["avg_gross"] / max(st_b["avg_gross"], 1.0)
            mt_b = _sim_h2_param(dates, btc_o, btc_c, gld_o, gld_c, gate, vol_target=0.15, rt_cost_bps=cost, scale=ratio, static_only=True)
            lines.append(
                f"| `{ma}` | `{cost:.0f} bps` | `{res['cagr']:+.1f}%` | `{res['sharpe']:.2f}` | `{res['max_dd']:.1f}%` | "
                f"`{res['turn_yr']:.1f}x` | `{mt_b['sharpe']:.2f}` | `{res['sharpe']-mt_b['sharpe']:+.2f}` |"
            )

    lines.extend(["", "### 3C. 500-Run Circular-Shift Gate Placebo & Expanding Walk-Forward OOS (`65 bps` RT)", ""])
    gate50 = _ma_gate(btc_c, 50)
    obs_res = _sim_h2_param(dates, btc_o, btc_c, gld_o, gld_c, gate50, vol_target=0.15, rt_cost_bps=65.0)
    rng = np.random.default_rng(123)
    ge_sh = 0
    for sh in rng.integers(10, len(dates) - 10, size=500):
        sh_gate = gate50.copy()
        sh_gate[65:] = np.roll(gate50[65:], int(sh))
        p_res = _sim_h2_param(dates, btc_o, btc_c, gld_o, gld_c, sh_gate, vol_target=0.15, rt_cost_bps=65.0)
        if p_res["sharpe"] >= obs_res["sharpe"]:
            ge_sh += 1
    p_gate = (ge_sh + 1.0) / 501.0

    lines.append(f"- **Circular-Shift Gate Placebo (`BTC > MA50` shifted 500× while Gold fixed):** Observed Sharpe `{obs_res['sharpe']:.2f}` vs Random Gate `p = {p_gate:.3f}`.")
    lines.append(f"- **Incremental Funding Tilt vs Trend-Gated (`60 bps`):** Proxy Sharpe `{fn['sharpe']:.2f}` vs `{tr['sharpe']:.2f}` (CAGR `{fn['cagr']:+.1f}%` vs `{tr['cagr']:+.1f}%`, MaxDD `{fn['max_dd']:.1f}%` vs `{tr['max_dd']:.1f}%`, Turnover `{fn['turn_yr']:.1f}x` vs `{tr['turn_yr']:.1f}x`).")

    oos_rets, st_oos_rets, chosen_mas = [], [], []
    ma_pool = (30, 50, 75, 100, 150, 200)
    all_ma_res = {ma: _sim_h2_param(dates, btc_o, btc_c, gld_o, gld_c, _ma_gate(btc_c, ma), vol_target=0.15, rt_cost_bps=65.0)["rets"] for ma in ma_pool}
    st_65 = _sim_h2_param(dates, btc_o, btc_c, gld_o, gld_c, gate50, vol_target=0.15, rt_cost_bps=65.0, static_only=True)["rets"]
    for yr in ("2022", "2023", "2024", "2025", "2026"):
        is_mask = np.array([d[:4] < yr for d in dates[1:]])
        oos_mask = np.array([d[:4] == yr for d in dates[1:]])
        best_ma = max(ma_pool, key=lambda m: float(np.mean(all_ma_res[m][is_mask]) / max(np.std(all_ma_res[m][is_mask]), 1e-9)))
        chosen_mas.append(f"{yr}->MA{best_ma}")
        oos_rets.extend(all_ma_res[best_ma][oos_mask].tolist())
        st_oos_rets.extend(st_65[oos_mask].tolist())
    oos_arr = np.array(oos_rets)
    st_oos_arr = np.array(st_oos_rets)
    wf_sh = float(np.mean(oos_arr) / max(np.std(oos_arr), 1e-12) * math.sqrt(365.25))
    st_wf_sh = float(np.mean(st_oos_arr) / max(np.std(st_oos_arr), 1e-12) * math.sqrt(365.25))
    wf_eq = np.cumprod(1.0 + oos_arr)
    wf_dd = float(np.max((np.maximum.accumulate(wf_eq) - wf_eq) / np.maximum.accumulate(wf_eq)) * 100.0)
    lines.append(
        f"- **Expanding Walk-Forward OOS (`2022–2026`, `65 bps`):** Selections `[{', '.join(chosen_mas)}]` → "
        f"OOS Sharpe **`{wf_sh:.2f}`** (vs Static InvVol `{st_wf_sh:.2f}`), Total OOS Return `{(wf_eq[-1]-1)*100:+.1f}%`, MaxDD `{wf_dd:.1f}%`."
    )
    lines.append("")
    return lines


def run_study(market_db: Path, multi_db: Path, binance_dir: Path, out_path: Path) -> None:
    con_m = sqlite3.connect(f"file:{market_db}?mode=ro", uri=True)
    con_n = sqlite3.connect(f"file:{multi_db}?mode=ro", uri=True)
    try:
        p1 = _part1_h1_yearly_decay(con_m, binance_dir)
        p2 = _part2_live_executable_h1(con_m, con_n)
        p3 = _part3_h2_stress_test(binance_dir)
    finally:
        con_m.close()
        con_n.close()

    header = [
        "# Phase 2B Kill-or-Confirm Audit (`H1` Local Discount & `H2` Trend/Funding Rotation)",
        "",
        f"**Generated (UTC):** `{datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}`",
        "",
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(header + p1 + p2 + p3), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--market-db", type=Path, default=DEFAULT_MARKET_DB)
    parser.add_argument("--multi-db", type=Path, default=DEFAULT_MULTI_DB)
    parser.add_argument("--binance-dir", type=Path, default=DEFAULT_BINANCE_DIR)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    run_study(args.market_db, args.multi_db, args.binance_dir, args.out)
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
