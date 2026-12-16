"""Phase 2A Economic Signal Verification & Placebo/CPCV Audit.

Tests two primary economic hypotheses strictly read-only on exact 00:00 UTC
aligned multi-year data (Wallex 1d, Binance 1d + funding, Yahoo GC=F):
1. Part 1 — Forensic close-vs-next-open lookahead check on XAUTUSDT vs GC=F.
2. Part 2 — H1: Local Iran discount (Wallex vs Binance) with non-overlapping
   next-open event study, self-financing $10k replay, 500-shift placebo, CPCV/PBO.
3. Part 3 — H2: Global funding + regime rotation (BTC <-> Gold <-> USDT) on
   6.2yr Binance proxy + 2.2yr real Wallex, with matched-exposure control, placebo, CPCV.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import sqlite3
import zipfile
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MARKET_DB = REPO_ROOT / "data" / "live" / "market.db"
DEFAULT_BINANCE_DIR = REPO_ROOT / "data" / "binance-public"
DEFAULT_GC_JSON = REPO_ROOT / "data" / "yahoo" / "GC_F.json"
DEFAULT_OUT = REPO_ROOT / "evidence" / "h2a-studies" / "signal-audit.md"


def _load_wallex_daily(con: sqlite3.Connection, sym: str) -> dict[str, tuple[float, float, float]]:
    """Return {YYYY-MM-DD: (open, close, volume)} for Wallex 1d candles."""
    rows = con.execute(
        "SELECT t, o, c, v FROM venue_candles WHERE instrument_id=? AND resolution='1d' "
        "AND o IS NOT NULL AND c IS NOT NULL ORDER BY t",
        ("wallex:" + sym,),
    ).fetchall()
    out: dict[str, tuple[float, float, float]] = {}
    for t_s, o_s, c_s, v_s in rows:
        fo, fc = float(o_s), float(c_s)
        fv = float(v_s) if v_s is not None else 0.0
        if fo > 0 and fc > 0:
            out[t_s[:10]] = (fo, fc, fv)
    return out


def _ts_to_date(stamp_raw: str) -> str:
    val = int(stamp_raw)
    sec = val / 1e6 if val > 1e14 else val / 1e3
    return datetime.fromtimestamp(sec, UTC).strftime("%Y-%m-%d")


def _load_binance_daily(binance_dir: Path, sym: str) -> dict[str, tuple[float, float, float]]:
    """Return {YYYY-MM-DD: (open, close, volume)} from binance-public/1d zips."""
    out: dict[str, tuple[float, float, float]] = {}
    for zpath in sorted((binance_dir / "1d").glob(f"{sym}-1d-*.zip")):
        with zipfile.ZipFile(zpath) as zf:
            for name in zf.namelist():
                for row in csv.reader(io.TextIOWrapper(zf.open(name), encoding="utf-8")):
                    if not row or not row[0].isdigit():
                        continue
                    fo, fc, fv = float(row[1]), float(row[4]), float(row[5])
                    if fo > 0 and fc > 0:
                        out[_ts_to_date(row[0])] = (fo, fc, fv)
    return out


def _load_binance_funding(binance_dir: Path, sym: str) -> dict[str, float]:
    """Return {YYYY-MM-DD: daily_sum_funding_rate} from binance-public/funding zips."""
    daily: dict[str, float] = {}
    for zpath in sorted((binance_dir / "funding").glob(f"{sym}-fundingRate-*.zip")):
        with zipfile.ZipFile(zpath) as zf:
            for name in zf.namelist():
                for row in csv.reader(io.TextIOWrapper(zf.open(name), encoding="utf-8")):
                    if not row or not row[0].isdigit():
                        continue
                    d = _ts_to_date(row[0])
                    daily[d] = daily.get(d, 0.0) + float(row[-1])
    return daily


def _circular_placebo_p(
    signal_mask: np.ndarray,
    bar_rets: np.ndarray,
    *,
    min_gap: int = 1,
    n_perm: int = 500,
    seed: int = 42,
) -> tuple[float, float, int]:
    """Non-overlapping mean return, 500-run circular-shift placebo p-value, and episode count."""
    n = len(bar_rets)

    def _eval_mask(mask: np.ndarray) -> tuple[float, int]:
        vals = []
        last = -min_gap - 1
        for i in range(n):
            if mask[i] and (i - last) >= min_gap and not math.isnan(bar_rets[i]):
                vals.append(bar_rets[i])
                last = i
        return (float(np.mean(vals)) if vals else float("nan")), len(vals)

    obs, cnt = _eval_mask(signal_mask)
    if cnt == 0 or math.isnan(obs):
        return float("nan"), 1.0, 0
    rng = np.random.default_rng(seed)
    ge = 0
    valid_perm = 0
    for sh in rng.integers(1, max(2, n - 1), size=n_perm):
        perm_val, p_cnt = _eval_mask(np.roll(signal_mask, int(sh)))
        if p_cnt > 0 and not math.isnan(perm_val):
            valid_perm += 1
            if perm_val >= obs:
                ge += 1
    p_val = (ge + 1.0) / (valid_perm + 1.0)
    return obs, p_val, cnt


def _part1_gcf_lookahead_audit(
    wallex_xaut: dict[str, tuple[float, float, float]], gc_path: Path
) -> list[str]:
    gc_map = {k: float(v) for k, v in json.loads(gc_path.read_text(encoding="utf-8")).items() if float(v) > 0}
    dates = sorted(set(wallex_xaut) & set(gc_map))
    xo = np.array([wallex_xaut[d][0] for d in dates], dtype=np.float64)
    xc = np.array([wallex_xaut[d][1] for d in dates], dtype=np.float64)
    rv = np.array([gc_map[d] for d in dates], dtype=np.float64)
    ratio = xc / rv
    disc = np.full(len(dates), np.nan)
    for i in range(60, len(dates)):
        disc[i] = ratio[i] / float(np.median(ratio[i - 60 : i])) - 1.0

    lines = [
        "## 1. Forensic Lookahead Audit (`XAUTUSDT` vs. `GC=F`, `2024-10-30..2026-11-18`)",
        "",
        "Tests whether Part 3A's apparent edge survives switching from same-day close (`X_t`) to causal **next-day open (`open_{t+1}`)** and **non-overlapping** episodes.",
        "",
        "| Filter | Horizon | Alignment | N (Indep) | Gross Local Ret | Net @ 55 bps | Uncond. Net | 500-Shift p |",
        "| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for label, thresh in (("Discount <= -1.0%", -0.010), ("Discount <= -1.5%", -0.015)):
        mask = (~np.isnan(disc)) & (disc <= thresh)
        for h in (1, 3, 7):
            r_cc = np.full(len(dates), np.nan)
            r_oo = np.full(len(dates), np.nan)
            r_dc = np.full(len(dates), np.nan)
            for i in range(60, len(dates) - h - 1):
                r_cc[i] = xc[i + h] / xc[i] - 1.0
                r_oo[i] = xo[i + 1 + h] / xo[i + 1] - 1.0
                r_dc[i] = xc[i + 1 + h] / xc[i + 1] - 1.0
            for aname, arr in (
                ("Same-Day Close (t -> t+h)", r_cc),
                ("Next-Day Open (t+1 -> t+1+h)", r_oo),
                ("24h-Delayed Close (t+1 -> t+1+h)", r_dc),
            ):
                obs, p_val, cnt = _circular_placebo_p(mask, arr, min_gap=h, n_perm=500)
                unc = float(np.nanmean(arr[60 : len(dates) - h - 1]))
                gross_bps = obs * 10000.0 if not math.isnan(obs) else float("nan")
                net_bps = gross_bps - 55.0 if not math.isnan(gross_bps) else float("nan")
                unc_bps = unc * 10000.0 - 55.0
                lines.append(
                    f"| {label} | `{h}d` | {aname} | {cnt} | `{gross_bps:+.1f} bps` | "
                    f"`{net_bps:+.1f} bps` | `{unc_bps:+.1f} bps` | `{p_val:.3f}` |"
                )
    lines.append("")
    return lines


def _replay_h1_pair(
    dates: list[str],
    wo: np.ndarray,
    wv: np.ndarray,
    disc: np.ndarray,
    entry_thresh: float,
    max_hold: int,
    rt_cost_bps: float,
    *,
    exit_thresh: float = 0.0,
) -> dict:
    """Self-financing $10k next-open H1 local discount replay."""
    n = len(dates)
    fee_side = (rt_cost_bps / 2.0) / 10000.0
    cash, units, holding, held_days, trades = 10000.0, 0.0, False, 0, 0
    eq = np.empty(n, dtype=np.float64)
    eq[0] = 10000.0
    for t in range(n - 1):
        want_buy = (not holding) and (not math.isnan(disc[t])) and disc[t] <= entry_thresh and wv[t] > 0
        want_sell = holding and (held_days >= max_hold or (not math.isnan(disc[t]) and disc[t] >= exit_thresh))
        px = wo[t + 1]
        if want_buy and px > 0:
            units = (cash / (1.0 + fee_side)) / px
            cash, holding, held_days = 0.0, True, 0
            trades += 1
        elif want_sell and px > 0:
            cash = units * px * (1.0 - fee_side)
            units, holding, held_days = 0.0, False, 0
        elif holding:
            held_days += 1
        eq[t + 1] = (units * wo[t + 1]) if holding else cash
    if holding:
        eq[-1] = units * wo[-1] * (1.0 - fee_side)

    rets = np.diff(eq) / np.maximum(eq[:-1], 1e-12)
    yrs = max((n - 1) / 365.25, 0.1)
    sd = float(np.std(rets))
    sharpe = (float(np.mean(rets)) / sd) * math.sqrt(365.25) if sd > 1e-12 else 0.0
    peak = np.maximum.accumulate(eq)
    max_dd = float(np.max((peak - eq) / np.maximum(peak, 1e-12)) * 100.0)
    return {
        "rets": rets,
        "net_pct": (eq[-1] / 10000.0 - 1.0) * 100.0,
        "cagr": ((eq[-1] / 10000.0) ** (1.0 / yrs) - 1.0) * 100.0,
        "sharpe": sharpe,
        "max_dd": max_dd,
        "trades": trades,
    }


def _cpcv_pbo(
    returns_matrix: np.ndarray,
    *,
    n_blocks: int = 6,
    purge_days: int = 7,
) -> tuple[float, float, float]:
    """Combinatorial Purged CV across C(6,3)=20 splits."""
    n_strat, n_days = returns_matrix.shape
    block_edges = np.linspace(0, n_days, n_blocks + 1, dtype=int)
    oos_sharpes = []
    logits = []
    for train_blocks in combinations(range(n_blocks), n_blocks // 2):
        train_set = set(train_blocks)
        is_idx, oos_idx = [], []
        for b in range(n_blocks):
            lo, hi = int(block_edges[b]), int(block_edges[b + 1])
            lo_p = lo + (purge_days if b > 0 else 0)
            hi_p = hi - (purge_days if b < n_blocks - 1 else 0)
            if hi_p <= lo_p:
                lo_p, hi_p = lo, hi
            (is_idx if b in train_set else oos_idx).extend(range(lo_p, hi_p))

        def _sh(mat: np.ndarray) -> np.ndarray:
            mu = np.mean(mat, axis=1)
            sd = np.std(mat, axis=1)
            return np.where(sd > 1e-12, (mu / sd) * math.sqrt(365.25), 0.0)

        is_sh = _sh(returns_matrix[:, is_idx])
        oos_sh = _sh(returns_matrix[:, oos_idx])
        best = int(np.argmax(is_sh))
        oos_sharpes.append(float(oos_sh[best]))
        rank = float(np.sum(oos_sh <= oos_sh[best])) / max(1, n_strat)
        rank = min(max(rank, 1.0 / (n_strat + 1)), n_strat / (n_strat + 1))
        logits.append(math.log(rank / (1.0 - rank)))

    return float(np.median(oos_sharpes)), float(np.mean([s > 0 for s in oos_sharpes])), float(np.mean([lg < 0 for lg in logits]))


def _part2_h1_wallex_vs_binance(con_m: sqlite3.Connection, binance_dir: Path) -> list[str]:
    pairs = [
        ("BTCUSDT", "BTCUSDT", 60.0),
        ("ETHUSDT", "ETHUSDT", 60.0),
        ("PAXGUSDT", "PAXGUSDT", 60.0),
        ("XAUTUSDT", "PAXGUSDT", 55.0),
    ]
    lines = [
        "## 2. Hypothesis H1: Exact `00:00 UTC` Local Iran Discount (`Wallex` vs. `Binance`)",
        "",
        "Strict **next-day open (`t+1`)** execution, non-overlapping episodes, and `Wallex volume > 0` filter.",
        "",
    ]
    for w_sym, b_sym, cost_bps in pairs:
        w_map = _load_wallex_daily(con_m, w_sym)
        b_map = _load_binance_daily(binance_dir, b_sym)
        dates = sorted(set(w_map) & set(b_map))
        if len(dates) < 120:
            continue
        wo = np.array([w_map[d][0] for d in dates], dtype=np.float64)
        wc = np.array([w_map[d][1] for d in dates], dtype=np.float64)
        wv = np.array([w_map[d][2] for d in dates], dtype=np.float64)
        bc = np.array([b_map[d][1] for d in dates], dtype=np.float64)
        ratio = wc / bc
        disc = np.full(len(dates), np.nan)
        for i in range(60, len(dates)):
            disc[i] = ratio[i] / float(np.median(ratio[i - 60 : i])) - 1.0

        lines.append(f"### H1 Pair: `Wallex {w_sym}` vs `Binance {b_sym}` (`{dates[60]}..{dates[-1]}`, `{len(dates)-60}` causal days, cost `{cost_bps:.0f} bps`)")
        lines.append("")
        lines.append("| Threshold | Horizon | N (Indep) | ΔWallex Gross | -ΔBinance | Net @ Cost | Uncond. Net | 500-Shift p |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        for thresh in (-0.005, -0.010, -0.015, -0.020):
            mask = (~np.isnan(disc)) & (disc <= thresh) & (wv > 0)
            for h in (1, 3, 7):
                r_w = np.full(len(dates), np.nan)
                r_b = np.full(len(dates), np.nan)
                for i in range(60, len(dates) - h - 1):
                    if wv[i + 1] > 0 and wv[min(i + 1 + h, len(dates) - 1)] > 0:
                        r_w[i] = wo[i + 1 + h] / wo[i + 1] - 1.0
                        r_b[i] = bc[i + 1 + h] / bc[i + 1] - 1.0
                obs_w, p_w, cnt = _circular_placebo_p(mask, r_w, min_gap=h, n_perm=500)
                obs_b, _, _ = _circular_placebo_p(mask, r_b, min_gap=h, n_perm=10)
                unc = float(np.nanmean(r_w[60 : len(dates) - h - 1])) * 10000.0 - cost_bps
                gw = obs_w * 10000.0 if not math.isnan(obs_w) else float("nan")
                gb = -obs_b * 10000.0 if not math.isnan(obs_b) else float("nan")
                net = gw - cost_bps if not math.isnan(gw) else float("nan")
                lines.append(
                    f"| `<= {thresh*100:.1f}%` | `{h}d` | {cnt} | `{gw:+.1f} bps` | `{gb:+.1f} bps` | "
                    f"`{net:+.1f} bps` | `{unc:+.1f} bps` | `{p_w:.3f}` |"
                )

        grid_rets = [
            _replay_h1_pair(dates, wo, wv, disc, th, mh, cost_bps)["rets"]
            for th in (-0.005, -0.010, -0.015, -0.020)
            for mh in (3, 7)
        ]
        rep_10 = _replay_h1_pair(dates, wo, wv, disc, -0.010, 7, cost_bps)
        rep_15 = _replay_h1_pair(dates, wo, wv, disc, -0.015, 7, cost_bps)
        med_oos, frac_pos, pbo = _cpcv_pbo(np.vstack(grid_rets), n_blocks=6, purge_days=7)
        lines.extend([
            "",
            f"- **Self-financing `$10k` replay (`<= -1.0%`, max 7d):** Net `{rep_10['net_pct']:+.1f}%` (CAGR `{rep_10['cagr']:+.1f}%`), Sharpe `{rep_10['sharpe']:.2f}`, MaxDD `{rep_10['max_dd']:.1f}%`, Trades `{rep_10['trades']}`.",
            f"- **Self-financing `$10k` replay (`<= -1.5%`, max 7d):** Net `{rep_15['net_pct']:+.1f}%` (CAGR `{rep_15['cagr']:+.1f}%`), Sharpe `{rep_15['sharpe']:.2f}`, MaxDD `{rep_15['max_dd']:.1f}%`, Trades `{rep_15['trades']}`.",
            f"- **Purged CPCV (`6` blocks, `7d` purge, 8-config grid):** Median OOS Sharpe `{med_oos:.2f}`, OOS > 0: `{frac_pos*100:.0f}%`, **PBO: `{pbo:.2f}`**.",
            "",
        ])
    return lines


def _compute_h2_targets(
    t: int,
    dates: list[str],
    btc_c: np.ndarray,
    btc_r: np.ndarray,
    gld_r: np.ndarray,
    fund_7d: np.ndarray,
    mode: str,
    scale: float,
    cur_wb: float,
    cur_wg: float,
    prev_wb: float,
    prev_wg: float,
) -> tuple[float, float]:
    if t < 65:
        return 0.0, 0.0
    vb = max(float(np.std(btc_r[t - 59 : t + 1]) * math.sqrt(365.25)), 0.05)
    vg = max(float(np.std(gld_r[t - 59 : t + 1]) * math.sqrt(365.25)), 0.05)
    ib, ig = 1.0 / vb, 1.0 / vg
    raw_wb, raw_wg = ib / (ib + ig), ig / (ib + ig)
    pv = max(float(np.std(raw_wb * btc_r[t - 59 : t + 1] + raw_wg * gld_r[t - 59 : t + 1]) * math.sqrt(365.25)), 0.05)
    gross = min(1.0, 0.15 / pv) * scale
    wb_base, wg_base = raw_wb * gross, raw_wg * gross
    btc_up = btc_c[t] > float(np.mean(btc_c[t - 49 : t + 1]))
    is_month = (t == 65) or (dates[t][:7] != dates[t - 1][:7])

    if mode == "static_invvol":
        if is_month and (t == 65 or abs(wb_base - cur_wb) > 0.05 or abs(wg_base - cur_wg) > 0.05):
            return wb_base, wg_base
        return prev_wb, prev_wg

    if mode == "trend_btc_perm_gold":
        wb = wb_base if btc_up else 0.0
        wg = wg_base if is_month else prev_wg
    elif mode == "funding_tilted":
        crowded = False
        if t >= 365 and not math.isnan(fund_7d[t]):
            crowded = fund_7d[t] >= float(np.nanpercentile(fund_7d[t - 364 : t + 1], 70))
        if btc_up and crowded:
            wb, wg = min(1.0 - wg_base, 1.5 * wb_base), wg_base
        elif btc_up:
            wb, wg = wb_base, wg_base
        else:
            wb, wg = 0.0, min(1.0, wg_base * 1.25)
    else:
        wb, wg = wb_base, wg_base

    if abs(wb - cur_wb) <= 0.05 and (wb > 0 or cur_wb == 0):
        wb = prev_wb
    if abs(wg - cur_wg) <= 0.05 and (wg > 0 or cur_wg == 0):
        wg = prev_wg
    return wb, wg


def _simulate_h2_portfolio(
    dates: list[str],
    btc_o: np.ndarray,
    btc_c: np.ndarray,
    gld_o: np.ndarray,
    gld_c: np.ndarray,
    fund_7d: np.ndarray,
    mode: str,
    rt_cost_bps: float,
    *,
    scale: float = 1.0,
) -> dict:
    """Strict causal next-open BTC + Gold + USDT portfolio."""
    n = len(dates)
    fee_side = (rt_cost_bps / 2.0) / 10000.0
    btc_r = np.diff(np.log(btc_c), prepend=np.log(btc_c[0]))
    gld_r = np.diff(np.log(gld_c), prepend=np.log(gld_c[0]))
    cash, u_b, u_g, turn, prev_wb, prev_wg = 10000.0, 0.0, 0.0, 0.0, 0.0, 0.0
    eq = np.empty(n, dtype=np.float64)
    eq[0] = 10000.0
    gross_hist = [0.0]

    for t in range(n - 1):
        eq_c = cash + u_b * btc_c[t] + u_g * gld_c[t]
        cur_wb = (u_b * btc_c[t]) / eq_c if eq_c > 0 else 0.0
        cur_wg = (u_g * gld_c[t]) / eq_c if eq_c > 0 else 0.0
        wb, wg = _compute_h2_targets(t, dates, btc_c, btc_r, gld_r, fund_7d, mode, scale, cur_wb, cur_wg, prev_wb, prev_wg)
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
        "rets": rets,
        "final": eq[-1],
        "net_pct": (eq[-1] / 10000.0 - 1.0) * 100.0,
        "cagr": ((eq[-1] / 10000.0) ** (1.0 / yrs) - 1.0) * 100.0,
        "sharpe": sharpe,
        "max_dd": max_dd,
        "avg_gross": float(np.mean(gross_hist) * 100.0),
        "turn_yr": (turn / 10000.0) / yrs,
    }


def _part3_h2_funding_regime(con_m: sqlite3.Connection, binance_dir: Path) -> list[str]:
    fund_map = _load_binance_funding(binance_dir, "BTCUSDT")
    spans = [
        ("6.2-Year Global Proxy (`Binance BTC + PAXG`, `60 bps`)", _load_binance_daily(binance_dir, "BTCUSDT"), _load_binance_daily(binance_dir, "PAXGUSDT"), 60.0),
        ("2.2-Year Real Wallex (`Wallex BTC + XAUT`, `60 bps`)", _load_wallex_daily(con_m, "BTCUSDT"), _load_wallex_daily(con_m, "XAUTUSDT"), 60.0),
    ]
    lines = ["## 3. Hypothesis H2: Global Funding & Trend-Regime Rotation (`BTC <-> Gold <-> USDT`)", ""]

    for title, b_map, g_map, cost_bps in spans:
        dates = sorted(set(b_map) & set(g_map))
        btc_o = np.array([b_map[d][0] for d in dates], dtype=np.float64)
        btc_c = np.array([b_map[d][1] for d in dates], dtype=np.float64)
        gld_o = np.array([g_map[d][0] for d in dates], dtype=np.float64)
        gld_c = np.array([g_map[d][1] for d in dates], dtype=np.float64)
        f_arr = np.array([fund_map.get(d, float("nan")) for d in dates], dtype=np.float64)
        f7 = np.full(len(dates), np.nan)
        for i in range(6, len(dates)):
            win = f_arr[i - 6 : i + 1]
            if not np.all(np.isnan(win)):
                f7[i] = float(np.nanmean(win))

        static_res = _simulate_h2_portfolio(dates, btc_o, btc_c, gld_o, gld_c, f7, "static_invvol", cost_bps)
        trend_res = _simulate_h2_portfolio(dates, btc_o, btc_c, gld_o, gld_c, f7, "trend_btc_perm_gold", cost_bps)
        fund_res = _simulate_h2_portfolio(dates, btc_o, btc_c, gld_o, gld_c, f7, "funding_tilted", cost_bps)
        match_ratio = trend_res["avg_gross"] / max(static_res["avg_gross"], 1.0)
        matched_res = _simulate_h2_portfolio(dates, btc_o, btc_c, gld_o, gld_c, f7, "static_invvol", cost_bps, scale=match_ratio)
        cpcv_sh = _cpcv_pbo(np.vstack([static_res["rets"], trend_res["rets"], fund_res["rets"]]), n_blocks=6, purge_days=14)

        lines.append(f"### {title} (`{dates[0]}..{dates[-1]}`, `{len(dates)}` days)")
        lines.append("")
        lines.append("| Strategy | Final ($) | Net Ret | CAGR | Sharpe | Max DD | Avg Gross | Turn/yr |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        for sname, res in (
            ("Static InvVol-15% (BTC + Gold)", static_res),
            (f"Static Matched-Exp ({match_ratio:.2f}x)", matched_res),
            ("Trend-Gated BTC + Perm Gold", trend_res),
            ("Funding-Tilted InvVol", fund_res),
        ):
            lines.append(
                f"| {sname} | `${res['final']:,.0f}` | `{res['net_pct']:+.1f}%` | `{res['cagr']:+.1f}%` | "
                f"`{res['sharpe']:.2f}` | `{res['max_dd']:.1f}%` | `{res['avg_gross']:.0f}%` | `{res['turn_yr']:.2f}x` |"
            )
        lines.extend([
            "",
            f"- **Purged CPCV (`6` blocks, `14d` purge):** Median selected OOS Sharpe `{cpcv_sh[0]:.2f}`, OOS > 0: `{cpcv_sh[1]*100:.0f}%`, PBO: `{cpcv_sh[2]:.2f}`.",
            "",
        ])
    return lines


def run_audit(market_db: Path, binance_dir: Path, gc_json: Path, out_path: Path) -> None:
    con_m = sqlite3.connect(f"file:{market_db}?mode=ro", uri=True)
    try:
        p1 = _part1_gcf_lookahead_audit(_load_wallex_daily(con_m, "XAUTUSDT"), gc_json)
        p2 = _part2_h1_wallex_vs_binance(con_m, binance_dir)
        p3 = _part3_h2_funding_regime(con_m, binance_dir)
    finally:
        con_m.close()

    header = [
        "# Phase 2A Economic Signal Verification & Placebo/CPCV Audit",
        "",
        f"**Generated (UTC):** `{datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}`",
        "",
        "Read-only audit of **H1 (Local Iran Discount)** and **H2 (Global Funding & Trend Rotation)** using exact `00:00 UTC` bars, next-open fills, non-overlapping episodes, 500-shift placebos, and Purged CPCV.",
        "",
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(header + p1 + p2 + p3), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--market-db", type=Path, default=DEFAULT_MARKET_DB)
    parser.add_argument("--binance-dir", type=Path, default=DEFAULT_BINANCE_DIR)
    parser.add_argument("--gc-json", type=Path, default=DEFAULT_GC_JSON)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    run_audit(args.market_db, args.binance_dir, args.gc_json, args.out)
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
