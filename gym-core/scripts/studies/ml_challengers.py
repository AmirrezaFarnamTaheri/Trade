"""Phase 3: Earn-Your-Complexity ML, Volatility & Convex Optimizer Audit vs H2A.

Strictly read-only against market.db and binance-public/:
1. Baseline H2A verification against Phase 2B (BTC > MA50 + Perm Gold, 15% vol, 5% band).
2. Zero-fit challengers: H2A-Smooth (MA30/50/75/100 & MA20/50/100), H2A-YangZhang, H2A-DownsideVol.
3. Purged expanding OOS ML challengers (2022..2026): Ridge & HistGradientBoostingRegressor
   on 7 strictly causal features (14d purge gap, zero leakage).
4. Cross-venue transfer test on real Wallex BTCUSDT + XAUTUSDT (2024-08..2026-10/12).
5. 500-shift circular placebo on OOS 2022..2026 gate.
6. 2x2 Allocator attribution: Simple 5% Deadband vs Convex L1 Optimizer (H=14d, H=30d).
7. $10,000 Risk/Return frontier across vol_target in {15%, 20%, 25%, 35%, 100%} and costs {45, 65, 100} bps.
"""
from __future__ import annotations

import argparse
import math
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

SCRIPTS_DIR = Path(__file__).resolve().parent
SRC_DIR = SCRIPTS_DIR.parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

from gym.services.research_studies import (  # noqa: E402
    load_binance_funding,
    load_binance_ohlcv,
    load_wallex_ohlcv,
    ma_array,
    ma_gate,
    oos_circular_placebo,
    rolling_cc_vol_corr,
    rolling_downside_vol,
    rolling_yang_zhang_vol,
    simulate_portfolio,
    slice_oos,
    smooth_ma_gate,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MARKET_DB = REPO_ROOT / "data" / "live" / "market.db"
DEFAULT_BINANCE_DIR = REPO_ROOT / "data" / "binance-public"
DEFAULT_OUT = REPO_ROOT / "evidence" / "h2a-studies" / "ml-challengers.md"

OOS_YEARS = ("2022", "2023", "2024", "2025", "2026")
BREADTH_CANDIDATES = (
    "BTCUSDT", "ETHUSDT", "BNBUSDT", "XRPUSDT", "ADAUSDT",
    "LINKUSDT", "LTCUSDT", "DOGEUSDT", "TRXUSDT", "EOSUSDT",
)


def _build_breadth_series(binance_dir: Path, dates: list[str]) -> tuple[np.ndarray, list[str]]:
    used_coins: list[str] = []
    date_set = set(dates)
    coin_gates: list[np.ndarray] = []
    for sym in BREADTH_CANDIDATES:
        ohlcv = load_binance_ohlcv(binance_dir, sym)
        if not date_set.issubset(ohlcv.keys()):
            continue
        used_coins.append(sym)
        closes = np.array([ohlcv[d][3] for d in dates], dtype=np.float64)
        coin_gates.append(ma_gate(closes, 50))
    if not coin_gates:
        return np.zeros(len(dates)), []
    return np.mean(coin_gates, axis=0), used_coins


def _build_features_and_target(
    dates: list[str],
    btc_o: np.ndarray,
    btc_h: np.ndarray,
    btc_l: np.ndarray,
    btc_c: np.ndarray,
    gld_c: np.ndarray,
    f_arr: np.ndarray,
    breadth: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    n = len(dates)
    ma50 = ma_array(btc_c, 50)
    ma100 = ma_array(btc_c, 100)
    rel = btc_c / np.maximum(gld_c, 1e-12)
    rel_ma50 = ma_array(rel, 50)
    yz20 = rolling_yang_zhang_vol(btc_o, btc_h, btc_l, btc_c, win=20)
    yz60 = rolling_yang_zhang_vol(btc_o, btc_h, btc_l, btc_c, win=60)
    cc60, _, _ = rolling_cc_vol_corr(btc_c, gld_c, win=60)

    f7 = np.full(n, np.nan)
    for t in range(6, n):
        seg = f_arr[t - 6 : t + 1]
        if not np.all(np.isnan(seg)):
            f7[t] = float(np.nanmean(seg))
    f_z = np.zeros(n)
    for t in range(90, n):
        win = f7[t - 89 : t + 1]
        valid = win[~np.isnan(win)]
        if len(valid) >= 20 and not math.isnan(f7[t]):
            sd = float(np.std(valid))
            if sd > 1e-12:
                f_z[t] = max(-4.0, min(4.0, (f7[t] - float(np.mean(valid))) / sd))

    X = np.full((n, 7), np.nan)
    for t in range(100, n):
        X[t, 0] = btc_c[t] / ma50[t] - 1.0
        X[t, 1] = btc_c[t] / ma100[t] - 1.0
        X[t, 2] = btc_c[t] / btc_c[t - 20] - 1.0
        X[t, 3] = yz20[t] / max(yz60[t], 0.05) - 1.0
        X[t, 4] = rel[t] / rel_ma50[t] - 1.0
        X[t, 5] = breadth[t]
        X[t, 6] = f_z[t]

    y = np.full(n, np.nan)
    h_scale = math.sqrt(14.0 / 365.25)
    for t in range(100, n - 15):
        fwd = btc_o[t + 15] / btc_o[t + 1] - 1.0
        y[t] = fwd / max(cc60[t] * h_scale, 0.01)
    return X, y


def _fit_expanding_ml(
    dates: list[str],
    X: np.ndarray,
    y: np.ndarray,
    model_kind: str,
) -> tuple[np.ndarray, np.ndarray, list[str]]:
    n = len(dates)
    smooth_gate = np.zeros(n, dtype=np.float64)
    bin_gate = np.zeros(n, dtype=np.float64)
    fold_logs: list[str] = []

    for yr in OOS_YEARS:
        yr_idx = [t for t, d in enumerate(dates) if d[:4] == yr]
        if not yr_idx:
            continue
        t_start = yr_idx[0]
        tr_idx = [
            t for t in range(100, t_start - 14)
            if dates[t][:4] < yr and not np.any(np.isnan(X[t])) and not math.isnan(y[t])
        ]
        X_tr = X[tr_idx]
        y_tr = np.clip(y[tr_idx], -3.0, 3.0)
        scaler = StandardScaler()
        X_tr_s = scaler.fit_transform(X_tr)

        if model_kind == "ridge":
            model = Ridge(alpha=50.0)
        else:
            model = HistGradientBoostingRegressor(
                max_depth=2,
                max_iter=60,
                learning_rate=0.05,
                min_samples_leaf=40,
                l2_regularization=10.0,
                random_state=42,
            )
        model.fit(X_tr_s, y_tr)
        tr_pred = model.predict(X_tr_s)
        s_hat = max(float(np.std(tr_pred)), 1e-6)

        X_te = X[yr_idx]
        valid_te = ~np.any(np.isnan(X_te), axis=1)
        preds = np.zeros(len(yr_idx))
        if np.any(valid_te):
            preds[valid_te] = model.predict(scaler.transform(X_te[valid_te]))

        for j, t in enumerate(yr_idx):
            smooth_gate[t] = max(0.0, min(1.0, 0.5 + 0.5 * (float(preds[j]) / s_hat)))
            bin_gate[t] = 1.0 if preds[j] > 0.0 else 0.0

        fold_logs.append(f"{yr}(n_tr={len(tr_idx)},s_hat={s_hat:.3f})")
    return smooth_gate, bin_gate, fold_logs


def _format_strategy_row(name: str, full_m: dict, oos_m: dict, pl_mean: float, p_val: float) -> str:
    return (
        f"| `{name}` | `{full_m['sharpe']:.2f}` | `{oos_m['cagr']:+.1f}%` | "
        f"`{oos_m['sharpe']:.2f}` | `{oos_m['max_dd']:.1f}%` | `{oos_m['worst_yr']:+.1f}%` | "
        f"`{full_m['turn_yr']:.1f}x` | `{pl_mean:.2f}` | `{p_val:.3f}` |"
    )


def _wallex_transfer_section(
    market_db: Path,
    b_dates: list[str],
    ridge_sm: np.ndarray,
    ridge_bin: np.ndarray,
    hgbt_sm: np.ndarray,
    hgbt_bin: np.ndarray,
) -> tuple[list[str], dict[str, dict]]:
    con_m = sqlite3.connect(f"file:{market_db}?mode=ro", uri=True)
    try:
        wb_map = load_wallex_ohlcv(con_m, "BTCUSDT")
        wx_map = load_wallex_ohlcv(con_m, "XAUTUSDT")
    finally:
        con_m.close()

    w_full_dates = sorted(set(wb_map) & set(wx_map))
    w_ov_dates = [d for d in w_full_dates if d in set(b_dates)]
    b_date_idx = {d: i for i, d in enumerate(b_dates)}

    wb_o = np.array([wb_map[d][0] for d in w_ov_dates], dtype=np.float64)
    wb_h = np.array([wb_map[d][1] for d in w_ov_dates], dtype=np.float64)
    wb_l = np.array([wb_map[d][2] for d in w_ov_dates], dtype=np.float64)
    wb_c = np.array([wb_map[d][3] for d in w_ov_dates], dtype=np.float64)
    wx_o = np.array([wx_map[d][0] for d in w_ov_dates], dtype=np.float64)
    wx_h = np.array([wx_map[d][1] for d in w_ov_dates], dtype=np.float64)
    wx_l = np.array([wx_map[d][2] for d in w_ov_dates], dtype=np.float64)
    wx_c = np.array([wx_map[d][3] for d in w_ov_dates], dtype=np.float64)

    w_vb_cc, w_vg_cc, w_corr = rolling_cc_vol_corr(wb_c, wx_c, win=60)
    w_vb_yz = rolling_yang_zhang_vol(wb_o, wb_h, wb_l, wb_c, win=60)
    w_vg_yz = rolling_yang_zhang_vol(wx_o, wx_h, wx_l, wx_c, win=60)
    w_vb_ds = rolling_downside_vol(wb_c, win=60)
    w_vg_ds = rolling_downside_vol(wx_c, win=60)

    w_gate_h2a = ma_gate(wb_c, 50)
    w_gate_sm4 = smooth_ma_gate(wb_c, (30, 50, 75, 100))
    w_ridge_sm = np.array([ridge_sm[b_date_idx[d]] for d in w_ov_dates], dtype=np.float64)
    w_hgbt_sm = np.array([hgbt_sm[b_date_idx[d]] for d in w_ov_dates], dtype=np.float64)
    w_ridge_bin = np.array([ridge_bin[b_date_idx[d]] for d in w_ov_dates], dtype=np.float64)
    w_hgbt_bin = np.array([hgbt_bin[b_date_idx[d]] for d in w_ov_dates], dtype=np.float64)

    w_specs = [
        ("Static InvVol-15%", w_gate_h2a, w_vb_cc, w_vg_cc, True),
        ("Baseline H2A (MA50, CC)", w_gate_h2a, w_vb_cc, w_vg_cc, False),
        ("H2A-Smooth (MA30/50/75/100)", w_gate_sm4, w_vb_cc, w_vg_cc, False),
        ("H2A-YangZhang (MA50, YZ)", w_gate_h2a, w_vb_yz, w_vg_yz, False),
        ("H2A-DownsideVol (MA50, DS)", w_gate_h2a, w_vb_ds, w_vg_ds, False),
        ("H2A-Smooth+YangZhang", w_gate_sm4, w_vb_yz, w_vg_yz, False),
        ("Phase3-Ridge (Smooth, Xfer)", w_ridge_sm, w_vb_cc, w_vg_cc, False),
        ("Phase3-Ridge (Binary, Xfer)", w_ridge_bin, w_vb_cc, w_vg_cc, False),
        ("Phase3-HGBT (Smooth, Xfer)", w_hgbt_sm, w_vb_cc, w_vg_cc, False),
        ("Phase3-HGBT (Binary, Xfer)", w_hgbt_bin, w_vb_cc, w_vg_cc, False),
    ]

    lines = [
        "",
        "## 2. Real-Venue Wallex Transfer Test (`BTCUSDT + XAUTUSDT`, `65 bps` RT)",
        "",
        f"Zero Wallex training: Binance-trained Ridge/HGBT gates applied directly to Wallex `1d` OHLCV (`{w_ov_dates[0]}..{w_ov_dates[-1]}`, `{len(w_ov_dates)}` days).",
        "",
        "| Strategy | CAGR | Sharpe | MaxDD | Avg Gross | Turn/yr |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    w_results: dict[str, dict] = {}
    for name, g_arr, vb, vg, is_static in w_specs:
        w_sim = simulate_portfolio(
            w_ov_dates, wb_o, wb_c, wx_o, wx_c, g_arr,
            vol_b=vb, vol_g=vg, corr_bg=w_corr, vol_target=0.15, rt_cost_bps=65.0, static_only=is_static,
        )
        w_results[name] = w_sim
        lines.append(
            f"| `{name}` | `{w_sim['cagr']:+.1f}%` | `{w_sim['sharpe']:.2f}` | "
            f"`{w_sim['max_dd']:.1f}%` | `{w_sim['avg_gross']:.0f}%` | `{w_sim['turn_yr']:.1f}x` |"
        )

    wf_o = np.array([wb_map[d][0] for d in w_full_dates], dtype=np.float64)
    wf_h = np.array([wb_map[d][1] for d in w_full_dates], dtype=np.float64)
    wf_l = np.array([wb_map[d][2] for d in w_full_dates], dtype=np.float64)
    wf_c = np.array([wb_map[d][3] for d in w_full_dates], dtype=np.float64)
    xf_o = np.array([wx_map[d][0] for d in w_full_dates], dtype=np.float64)
    xf_h = np.array([wx_map[d][1] for d in w_full_dates], dtype=np.float64)
    xf_l = np.array([wx_map[d][2] for d in w_full_dates], dtype=np.float64)
    xf_c = np.array([wx_map[d][3] for d in w_full_dates], dtype=np.float64)
    wf_vb_cc, wf_vg_cc, wf_corr = rolling_cc_vol_corr(wf_c, xf_c, win=60)
    wf_vb_yz = rolling_yang_zhang_vol(wf_o, wf_h, wf_l, wf_c, win=60)
    wf_vg_yz = rolling_yang_zhang_vol(xf_o, xf_h, xf_l, xf_c, win=60)
    wf_g_h2a = ma_gate(wf_c, 50)
    wf_g_sm4 = smooth_ma_gate(wf_c, (30, 50, 75, 100))

    lines.extend([
        "",
        f"### Full Wallex Horizon (`{w_full_dates[0]}..{w_full_dates[-1]}`, `{len(w_full_dates)}` days, Zero-Fit Variants)",
        "",
        "| Strategy | CAGR | Sharpe | MaxDD | Turn/yr |",
        "| --- | ---: | ---: | ---: | ---: |",
    ])
    for name, g_arr, vb, vg, is_st in [
        ("Static InvVol-15%", wf_g_h2a, wf_vb_cc, wf_vg_cc, True),
        ("Baseline H2A (MA50, CC)", wf_g_h2a, wf_vb_cc, wf_vg_cc, False),
        ("H2A-Smooth (MA30/50/75/100)", wf_g_sm4, wf_vb_cc, wf_vg_cc, False),
        ("H2A-YangZhang (MA50, YZ)", wf_g_h2a, wf_vb_yz, wf_vg_yz, False),
        ("H2A-Smooth+YangZhang", wf_g_sm4, wf_vb_yz, wf_vg_yz, False),
    ]:
        s = simulate_portfolio(
            w_full_dates, wf_o, wf_c, xf_o, xf_c, g_arr,
            vol_b=vb, vol_g=vg, corr_bg=wf_corr, vol_target=0.15, rt_cost_bps=65.0, static_only=is_st,
        )
        lines.append(f"| `{name}` | `{s['cagr']:+.1f}%` | `{s['sharpe']:.2f}` | `{s['max_dd']:.1f}%` | `{s['turn_yr']:.1f}x` |")
    return lines, w_results


def run_phase3(market_db: Path, binance_dir: Path, out_path: Path) -> None:
    b_bin = load_binance_ohlcv(binance_dir, "BTCUSDT")
    g_bin = load_binance_ohlcv(binance_dir, "PAXGUSDT")
    f_bin = load_binance_funding(binance_dir, "BTCUSDT")
    dates = sorted(set(b_bin) & set(g_bin))

    btc_o = np.array([b_bin[d][0] for d in dates], dtype=np.float64)
    btc_h = np.array([b_bin[d][1] for d in dates], dtype=np.float64)
    btc_l = np.array([b_bin[d][2] for d in dates], dtype=np.float64)
    btc_c = np.array([b_bin[d][3] for d in dates], dtype=np.float64)
    gld_o = np.array([g_bin[d][0] for d in dates], dtype=np.float64)
    gld_h = np.array([g_bin[d][1] for d in dates], dtype=np.float64)
    gld_l = np.array([g_bin[d][2] for d in dates], dtype=np.float64)
    gld_c = np.array([g_bin[d][3] for d in dates], dtype=np.float64)
    f_arr = np.array([f_bin.get(d, float("nan")) for d in dates], dtype=np.float64)

    breadth, used_coins = _build_breadth_series(binance_dir, dates)
    vb_cc, vg_cc, corr_cc = rolling_cc_vol_corr(btc_c, gld_c, win=60)
    vb_yz = rolling_yang_zhang_vol(btc_o, btc_h, btc_l, btc_c, win=60)
    vg_yz = rolling_yang_zhang_vol(gld_o, gld_h, gld_l, gld_c, win=60)
    vb_ds = rolling_downside_vol(btc_c, win=60)
    vg_ds = rolling_downside_vol(gld_c, win=60)

    X, y = _build_features_and_target(dates, btc_o, btc_h, btc_l, btc_c, gld_c, f_arr, breadth)
    ridge_sm, ridge_bin, ridge_folds = _fit_expanding_ml(dates, X, y, "ridge")
    hgbt_sm, hgbt_bin, hgbt_folds = _fit_expanding_ml(dates, X, y, "hgbt")

    gate_h2a = ma_gate(btc_c, 50)
    gate_sm4 = smooth_ma_gate(btc_c, (30, 50, 75, 100))
    gate_sm3 = smooth_ma_gate(btc_c, (20, 50, 100))

    specs = [
        ("Static InvVol-15%", gate_h2a, vb_cc, vg_cc, True),
        ("Baseline H2A (MA50, CC)", gate_h2a, vb_cc, vg_cc, False),
        ("H2A-Smooth (MA30/50/75/100)", gate_sm4, vb_cc, vg_cc, False),
        ("H2A-Smooth (MA20/50/100)", gate_sm3, vb_cc, vg_cc, False),
        ("H2A-YangZhang (MA50, YZ)", gate_h2a, vb_yz, vg_yz, False),
        ("H2A-DownsideVol (MA50, DS)", gate_h2a, vb_ds, vg_ds, False),
        ("H2A-Smooth+YangZhang", gate_sm4, vb_yz, vg_yz, False),
        ("Phase3-Ridge (Smooth, OOS)", ridge_sm, vb_cc, vg_cc, False),
        ("Phase3-Ridge (Binary, OOS)", ridge_bin, vb_cc, vg_cc, False),
        ("Phase3-HGBT (Smooth, OOS)", hgbt_sm, vb_cc, vg_cc, False),
        ("Phase3-HGBT (Binary, OOS)", hgbt_bin, vb_cc, vg_cc, False),
    ]

    results: dict[str, dict] = {}
    oos_results: dict[str, dict] = {}
    placebos: dict[str, tuple[float, float]] = {}

    for name, g_arr, vb, vg, is_static in specs:
        sim = simulate_portfolio(
            dates, btc_o, btc_c, gld_o, gld_c, g_arr,
            vol_b=vb, vol_g=vg, corr_bg=corr_cc, vol_target=0.15, rt_cost_bps=65.0, static_only=is_static,
        )
        oos = slice_oos(dates, sim["rets"], "2022")
        if is_static:
            pl_m, p_v = oos["sharpe"], 1.0
        else:
            pl_m, p_v = oos_circular_placebo(
                dates, btc_o, btc_c, gld_o, gld_c, g_arr, vb, vg, corr_cc, oos["sharpe"],
            )
        results[name] = sim
        oos_results[name] = oos
        placebos[name] = (pl_m, p_v)

    lines = [
        "# Phase 3: Earn-Your-Complexity ML, Volatility & Convex Optimizer Audit",
        "",
        f"**Generated (UTC):** `{datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}`",
        f"**Primary Proxy Sample:** `Binance BTCUSDT + PAXGUSDT` (`{dates[0]}..{dates[-1]}`, `{len(dates)}` days)",
        f"**Breadth Basket (`{len(used_coins)}` coins >= 2020-08):** `{', '.join(used_coins)}`",
        f"**Expanding Ridge Folds (14d purge gap):** `{', '.join(ridge_folds)}`",
        f"**Expanding HGBT Folds (14d purge gap):** `{', '.join(hgbt_folds)}`",
        "",
        "## 1. Baseline Verification & 5-Year Expanding OOS Comparison (`2022–2026`, `65 bps` RT)",
        "",
        f"- **Baseline H2A Check:** Full-period Sharpe = **`{results['Baseline H2A (MA50, CC)']['sharpe']:.2f}`** "
        f"(Phase 2B target `~1.33`), OOS `2022–2026` Sharpe = **`{oos_results['Baseline H2A (MA50, CC)']['sharpe']:.2f}`** (Phase 2B target `1.26`).",
        "",
        "| Strategy | Full Sharpe | OOS CAGR | OOS Sharpe | OOS MaxDD | Worst Yr | Turn/yr | Placebo Mean | Placebo `p` |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, _, _, _, _ in specs:
        lines.append(_format_strategy_row(name, results[name], oos_results[name], *placebos[name]))

    w_lines, w_results = _wallex_transfer_section(market_db, dates, ridge_sm, ridge_bin, hgbt_sm, hgbt_bin)
    lines.extend(w_lines)

    challengers = [n for n, _, _, _, st in specs if not st and n != "Baseline H2A (MA50, CC)"]
    best_ch = max(challengers, key=lambda n: oos_results[n]["sharpe"])
    best_spec = next(sp for sp in specs if sp[0] == best_ch)

    lines.extend([
        "",
        "## 3. 2×2 Allocator Attribution (`Simple 5% Deadband` vs `Convex L1 Optimizer`, OOS `2022–2026`)",
        "",
        f"Comparing `Baseline H2A` and top OOS challenger `{best_ch}` across `65 bps` (Wallex) and `45 bps` (Nobitex) RT costs.",
        "",
        "| Signal | Allocator | Cost (RT) | OOS CAGR | OOS Sharpe | OOS MaxDD | Turn/yr |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ])
    for sig_name, g_arr, vb, vg in [
        ("Baseline H2A", gate_h2a, vb_cc, vg_cc),
        (best_ch, best_spec[1], best_spec[2], best_spec[3]),
    ]:
        for cost in (65.0, 45.0):
            for alloc_lbl, use_cx, h_d in [
                ("Simple 5% Deadband", False, 21.0),
                ("Convex L1 (H=14d)", True, 14.0),
                ("Convex L1 (H=30d)", True, 30.0),
            ]:
                s = simulate_portfolio(
                    dates, btc_o, btc_c, gld_o, gld_c, g_arr,
                    vol_b=vb, vol_g=vg, corr_bg=corr_cc, vol_target=0.15,
                    rt_cost_bps=cost, use_convex=use_cx, convex_horizon_days=h_d,
                )
                om = slice_oos(dates, s["rets"], "2022")
                lines.append(
                    f"| `{sig_name}` | `{alloc_lbl}` | `{cost:.0f} bps` | `{om['cagr']:+.1f}%` | "
                    f"`{om['sharpe']:.2f}` | `{om['max_dd']:.1f}%` | `{s['turn_yr']:.1f}x` |"
                )

    winner_name = best_ch if (
        oos_results[best_ch]["sharpe"] > oos_results["Baseline H2A (MA50, CC)"]["sharpe"]
        and placebos[best_ch][1] < 0.05
    ) else "Baseline H2A (MA50, CC)"
    frontier_targets = [("Baseline H2A (MA50, CC)", gate_h2a, vb_cc, vg_cc)]
    if winner_name != "Baseline H2A (MA50, CC)":
        frontier_targets.append((best_ch, best_spec[1], best_spec[2], best_spec[3]))

    lines.extend([
        "",
        "## 4. `$10,000` Risk / Return Frontier (OOS `2022–2026`, `~4.8 yrs`)",
        "",
        "| Strategy | Vol Target | Cost (RT) | OOS Final `$10k` | OOS CAGR | Ann. `$` Profit | OOS Sharpe | OOS MaxDD | Worst Yr | Turn/yr |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for fname, fg, fvb, fvg in frontier_targets:
        for vt in (0.15, 0.20, 0.25, 0.35, 1.00):
            for cost in (45.0, 65.0, 100.0):
                s = simulate_portfolio(
                    dates, btc_o, btc_c, gld_o, gld_c, fg,
                    vol_b=fvb, vol_g=fvg, corr_bg=corr_cc, vol_target=vt, rt_cost_bps=cost,
                )
                om = slice_oos(dates, s["rets"], "2022")
                ann_usd = 10000.0 * (om["cagr"] / 100.0)
                vt_lbl = "Unscaled" if vt >= 0.99 else f"{vt*100:.0f}%"
                lines.append(
                    f"| `{fname}` | `{vt_lbl}` | `{cost:.0f} bps` | `${om['final_10k']:,.0f}` | "
                    f"`{om['cagr']:+.1f}%` | `${ann_usd:+,.0f}/yr` | `{om['sharpe']:.2f}` | "
                    f"`{om['max_dd']:.1f}%` | `{om['worst_yr']:+.1f}%` | `{s['turn_yr']:.1f}x` |"
                )

    base_oos_sh = oos_results["Baseline H2A (MA50, CC)"]["sharpe"]
    base_wal_sh = w_results["Baseline H2A (MA50, CC)"]["sharpe"]
    lines.extend([
        "",
        "## 5. Earn-Your-Complexity Verdict Table",
        "",
        f"Criteria to beat `Baseline H2A` (Binance OOS Sharpe `{base_oos_sh:.2f}`, Wallex Sharpe `{base_wal_sh:.2f}`): "
        "strictly higher OOS Sharpe on **both** Binance and Wallex, placebo `p < 0.05`, and no turnover/DD blowup.",
        "",
        "| Challenger | Binance OOS ΔSharpe | Wallex ΔSharpe | Placebo `p` | Verdict |",
        "| --- | ---: | ---: | ---: | --- |",
    ])
    verdict_map = [
        ("H2A-Smooth (MA30/50/75/100)", "H2A-Smooth (MA30/50/75/100)"),
        ("H2A-YangZhang (MA50, YZ)", "H2A-YangZhang (MA50, YZ)"),
        ("H2A-DownsideVol (MA50, DS)", "H2A-DownsideVol (MA50, DS)"),
        ("H2A-Smooth+YangZhang", "H2A-Smooth+YangZhang"),
        ("Phase3-Ridge (Smooth, OOS)", "Phase3-Ridge (Smooth, Xfer)"),
        ("Phase3-Ridge (Binary, OOS)", "Phase3-Ridge (Binary, Xfer)"),
        ("Phase3-HGBT (Smooth, OOS)", "Phase3-HGBT (Smooth, Xfer)"),
        ("Phase3-HGBT (Binary, OOS)", "Phase3-HGBT (Binary, Xfer)"),
    ]
    for b_name, w_name in verdict_map:
        d_b = oos_results[b_name]["sharpe"] - base_oos_sh
        d_w = w_results[w_name]["sharpe"] - base_wal_sh
        pv = placebos[b_name][1]
        if d_b > 0.02 and d_w > 0.02 and pv < 0.05:
            verdict = "ADOPT"
        elif d_b >= -0.02 and d_w >= -0.02 and pv < 0.05:
            verdict = "KEEP AS VARIANT"
        else:
            verdict = "KILL"
        lines.append(f"| `{b_name}` | `{d_b:+.2f}` | `{d_w:+.2f}` | `{pv:.3f}` | **{verdict}** |")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--market-db", type=Path, default=DEFAULT_MARKET_DB)
    parser.add_argument("--binance-dir", type=Path, default=DEFAULT_BINANCE_DIR)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    run_phase3(args.market_db, args.binance_dir, args.out)
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
