"""Phase 6: Literature-Backed ML/DL/Econometric Upgrades vs Confirmed Baseline H2A.

Strictly read-only against market.db, multi_venue_quotes.sqlite3, and binance-public/:
- Track 1: Direct Net-Utility Policy Optimization (Lim-Zohren-Roberts 2019 + Garleanu-Pedersen 2013)
- Track 2: Slow Cross-Sectional Panel ML (7d/14d/21d/30d) on 13 Liquid Iranian Coins (Liu-Tsyvinski-Wu + Fieberg-Zaremba)
- Track 3: Causal Online CUSUM Changepoint Detection (Wood-Roberts-Zohren) + Non-Overlapping Meta-Labeling (Lopez de Prado)
- Track 4: Cederburg-Safe HAR-RV / HAR-RS & Moreira-Muir Volatility Sizing inside H2A (Corsi 2009 + Cederburg 2020)
"""
from __future__ import annotations

import argparse
import math
import sqlite3
import statistics
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.stats import rankdata, spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler

SCRIPTS_DIR = Path(__file__).resolve().parent
SRC_DIR = SCRIPTS_DIR.parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

from gym.services.research_studies import (  # noqa: E402
    load_binance_ohlcv,
    load_wallex_ohlcv,
    ma_array,
    ma_gate,
    oos_circular_placebo,
    parse_depth_levels,
    rolling_cc_vol_corr,
    rolling_yang_zhang_vol,
    simulate_portfolio,
    slice_oos,
    walk_book_vwap,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MARKET_DB = REPO_ROOT / "data" / "live" / "market.db"
DEFAULT_MULTI_DB = REPO_ROOT / "data" / "live" / "multi_venue_quotes.sqlite3"
DEFAULT_BINANCE_DIR = REPO_ROOT / "data" / "binance-public"
DEFAULT_OUT = REPO_ROOT / "evidence" / "h2a-studies" / "literature-upgrades.md"

PANEL_COINS = (
    "ADAUSDT", "ATOMUSDT", "BCHUSDT", "BNBUSDT", "BTCUSDT", "DOGEUSDT", "DOTUSDT",
    "ETHUSDT", "LINKUSDT", "LTCUSDT", "SOLUSDT", "TRXUSDT", "XRPUSDT",
)
OOS_YEARS = ("2022", "2023", "2024", "2025", "2026")


def _sigmoid(x: np.ndarray | float) -> np.ndarray | float:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -12.0, 12.0)))


def _cs_rank(mat: np.ndarray) -> np.ndarray:
    out = np.full_like(mat, np.nan)
    for t in range(mat.shape[0]):
        row = mat[t]
        ok = ~np.isnan(row)
        if ok.sum() >= 6:
            r = rankdata(row[ok])
            out[t, ok] = 2.0 * (r - 1.0) / (len(r) - 1.0) - 1.0
    return out


def _cusum_cpd(btc_c: np.ndarray, vb_cc: np.ndarray) -> np.ndarray:
    n = len(btc_c)
    r1 = np.diff(np.log(btc_c), prepend=np.log(btc_c[0]))
    s_val = 0.0
    cpd = np.zeros(n, dtype=np.float64)
    for t in range(65, n):
        daily_sd = max(float(vb_cc[t - 1]) / math.sqrt(365.25), 0.005)
        z = float(r1[t]) / daily_sd
        s_val = max(0.0, 0.95 * s_val - z - 0.5)
        cpd[t] = min(1.0, s_val / 4.0)
    return cpd


def _build_4_regime_features(
    btc_c: np.ndarray,
    vb_cc: np.ndarray,
    cpd: np.ndarray,
    breadth13: np.ndarray,
) -> np.ndarray:
    n = len(btc_c)
    ma50 = ma_array(btc_c, 50)
    r1 = np.diff(np.log(btc_c), prepend=np.log(btc_c[0]))
    v14 = np.full(n, 0.05)
    for t in range(14, n):
        v14[t] = max(float(np.std(r1[t - 13 : t + 1]) * math.sqrt(365.25)), 0.05)

    feats = np.full((n, 4), np.nan)
    for t in range(65, n):
        feats[t, 0] = math.tanh((btc_c[t] / ma50[t] - 1.0) / 0.10)
        feats[t, 1] = cpd[t]
        feats[t, 2] = math.log(v14[t] / max(float(vb_cc[t]), 0.05))
        feats[t, 3] = breadth13[t] - 0.5
    return feats


def _base_weights(vb: np.ndarray, vg: np.ndarray, corr: np.ndarray, vol_target: float = 0.15) -> tuple[np.ndarray, np.ndarray]:
    n = len(vb)
    wb = np.zeros(n)
    wg = np.zeros(n)
    for t in range(65, n):
        ib, ig = 1.0 / float(vb[t]), 1.0 / float(vg[t])
        rb, rg = ib / (ib + ig), ig / (ib + ig)
        pv = math.sqrt(max(rb**2 * vb[t] ** 2 + rg**2 * vg[t] ** 2 + 2.0 * rb * rg * corr[t] * vb[t] * vg[t], 0.05**2))
        gross = min(1.0, vol_target / pv)
        wb[t], wg[t] = rb * gross, rg * gross
    return wb, wg


def _direct_utility_loss(
    theta: np.ndarray,
    z_tr: np.ndarray,
    wb_tr: np.ndarray,
    wg_tr: np.ndarray,
    rb_tr: np.ndarray,
    rg_tr: np.ndarray,
    fee_side: float,
    use_gp: bool,
) -> float:
    raw_g = _sigmoid(theta[0] + z_tr @ theta[1:5])
    if use_gp:
        phi = float(_sigmoid(theta[5])) * 0.95 + 0.05
        eff_g = np.empty_like(raw_g)
        cur = float(raw_g[0])
        for k in range(len(raw_g)):
            cur = (1.0 - phi) * cur + phi * float(raw_g[k])
            eff_g[k] = cur
    else:
        eff_g = raw_g
    w_b = wb_tr * eff_g
    dw_b = np.abs(np.diff(w_b, prepend=w_b[0]))
    dw_g = np.abs(np.diff(wg_tr, prepend=wg_tr[0]))
    r_net = w_b * rb_tr + wg_tr * rg_tr - fee_side * (dw_b + dw_g)
    sd = float(np.std(r_net))
    sharpe = (float(np.mean(r_net)) / max(sd, 1e-6)) * math.sqrt(365.25)
    reg = 0.05 * float(np.sum(theta[:5] ** 2))
    return -sharpe + reg


def _track1_direct_utility(
    dates: list[str],
    btc_o: np.ndarray,
    gld_o: np.ndarray,
    vb_cc: np.ndarray,
    vg_cc: np.ndarray,
    corr_cc: np.ndarray,
    feats4: np.ndarray,
    w_dates: list[str],
    w_feats4: np.ndarray,
) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray], list[str]]:
    """Direct Net-Sharpe optimization (Lim-Zohren-Roberts + Garleanu-Pedersen)."""
    wb_base, wg_base = _base_weights(vb_cc, vg_cc, corr_cc, vol_target=0.15)
    r_b_dec = np.zeros(len(dates))
    r_g_dec = np.zeros(len(dates))
    r_b_dec[:-2] = btc_o[2:] / np.maximum(btc_o[1:-1], 1e-12) - 1.0
    r_g_dec[:-2] = gld_o[2:] / np.maximum(gld_o[1:-1], 1e-12) - 1.0
    fee_side = 0.00325

    gates_bin: dict[str, np.ndarray] = {
        "P6-DirectUtility-Linear": np.zeros(len(dates)),
        "P6-DirectUtility-GP": np.zeros(len(dates)),
    }
    gates_wlx: dict[str, np.ndarray] = {
        "P6-DirectUtility-Linear": np.zeros(len(w_dates)),
        "P6-DirectUtility-GP": np.zeros(len(w_dates)),
    }
    logs: list[str] = []

    for use_gp, name in ((False, "P6-DirectUtility-Linear"), (True, "P6-DirectUtility-GP")):
        for yr in OOS_YEARS:
            yr_idx = [t for t, d in enumerate(dates) if d[:4] == yr]
            if not yr_idx:
                continue
            t_start = yr_idx[0]
            tr_idx = [t for t in range(70, t_start - 2) if not np.any(np.isnan(feats4[t]))]
            sc = StandardScaler()
            z_tr = sc.fit_transform(feats4[tr_idx])
            wb_tr, wg_tr = wb_base[tr_idx], wg_base[tr_idx]
            rb_tr, rg_tr = r_b_dec[tr_idx], r_g_dec[tr_idx]

            x0 = np.zeros(6 if use_gp else 5)
            x0[1] = 2.0
            res = minimize(
                _direct_utility_loss,
                x0,
                args=(z_tr, wb_tr, wg_tr, rb_tr, rg_tr, fee_side, use_gp),
                method="L-BFGS-B",
                options={"maxiter": 120},
            )
            th = res.x

            z_te = sc.transform(feats4[yr_idx])
            raw_te = _sigmoid(th[0] + z_te @ th[1:5])
            if use_gp:
                phi = float(_sigmoid(th[5])) * 0.95 + 0.05
                cur = float(gates_bin[name][yr_idx[0] - 1]) if yr_idx[0] > 0 else float(raw_te[0])
                for j, t in enumerate(yr_idx):
                    cur = (1.0 - phi) * cur + phi * float(raw_te[j])
                    gates_bin[name][t] = cur
            else:
                gates_bin[name][yr_idx] = raw_te

            w_yr = [i for i, d in enumerate(w_dates) if d[:4] == yr]
            if w_yr:
                zw = sc.transform(np.nan_to_num(w_feats4[w_yr], 0.0))
                rw = _sigmoid(th[0] + zw @ th[1:5])
                if use_gp:
                    phi = float(_sigmoid(th[5])) * 0.95 + 0.05
                    cur = float(gates_wlx[name][w_yr[0] - 1]) if w_yr[0] > 0 else float(rw[0])
                    for j, idx in enumerate(w_yr):
                        cur = (1.0 - phi) * cur + phi * float(rw[j])
                        gates_wlx[name][idx] = cur
                else:
                    gates_wlx[name][w_yr] = rw

            if yr in ("2022", "2026"):
                phi_s = f",phi={float(_sigmoid(th[5]))*0.95+0.05:.2f}" if use_gp else ""
                logs.append(f"- `{name} {yr}`: b=`{th[0]:+.2f}`, w=`[{','.join(f'{v:+.2f}' for v in th[1:5])}]`{phi_s}")

    return gates_bin, gates_wlx, logs


def _load_nobitex_13coin_costs(multi_db: Path) -> dict[str, float]:
    """Measure median $250 two-sided L5 RT cost (bps, incl. 26 bps L1 USDT fees) per coin."""
    con = sqlite3.connect(f"file:{multi_db}?mode=ro", uri=True)
    costs: dict[str, float] = {}
    try:
        for sym in PANEL_COINS:
            rows = con.execute(
                "SELECT bid, ask, bid_qty, ask_qty, depth_json FROM venue_quotes "
                "WHERE venue='nobitex' AND symbol=? ORDER BY id",
                (sym,),
            ).fetchall()
            if not rows:
                costs[sym] = 65.0
                continue
            step = max(1, len(rows) // 600)
            rt_vals = []
            for b_s, a_s, bq_s, aq_s, d_s in rows[::step]:
                fb, fa = float(b_s), float(a_s)
                if fb <= 0 or fa < fb:
                    continue
                bids, asks = parse_depth_levels(d_s, fb, fa, float(bq_s or 0), float(aq_s or 0), is_nobitex=True)
                b250 = walk_book_vwap(bids, 250.0)
                a250 = walk_book_vwap(asks, 250.0)
                if b250 is not None and a250 is not None and b250 > 0:
                    rt_vals.append(((a250 / b250) - 1.0) * 10000.0 + 26.0)
            costs[sym] = statistics.median(rt_vals) if rt_vals else 65.0
    finally:
        con.close()
    return costs


def _build_panel_arrays(binance_dir: Path) -> tuple[list[str], np.ndarray, np.ndarray, np.ndarray]:
    maps = {s: load_binance_ohlcv(binance_dir, s) for s in PANEL_COINS}
    dates = sorted(set.intersection(*(set(m) for m in maps.values())))
    t_len, n_coins = len(dates), len(PANEL_COINS)
    op = np.zeros((t_len, n_coins))
    cl = np.zeros((t_len, n_coins))
    dv = np.zeros((t_len, n_coins))
    for j, s in enumerate(PANEL_COINS):
        m = maps[s]
        for i, d in enumerate(dates):
            op[i, j], cl[i, j], dv[i, j] = m[d][0], m[d][3], m[d][4] * m[d][3]
    return dates, op, cl, dv


def _panel_features(cl: np.ndarray, dv: np.ndarray) -> np.ndarray:
    log_c = np.log(np.maximum(cl, 1e-12))
    r1 = np.diff(log_c, axis=0, prepend=np.nan)
    f_rev3 = log_c - np.roll(log_c, 3, axis=0)
    f_mom7 = log_c - np.roll(log_c, 7, axis=0)
    f_mom21 = log_c - np.roll(log_c, 21, axis=0)
    f_mom60 = log_c - np.roll(log_c, 60, axis=0)
    f_vol21 = np.full_like(cl, np.nan)
    f_dv21 = np.full_like(cl, np.nan)
    for t in range(65, cl.shape[0]):
        f_vol21[t] = np.nanstd(r1[t - 20 : t + 1], axis=0)
        f_dv21[t] = np.log(np.maximum(np.nanmean(dv[t - 20 : t + 1], axis=0), 1.0))
    return np.stack([_cs_rank(f) for f in (f_rev3, f_mom7, f_mom21, f_mom60, f_vol21, f_dv21)], axis=-1)


def _eval_panel_rotation(
    dates: list[str],
    op: np.ndarray,
    x_panel: np.ndarray,
    cost_vec_bps: np.ndarray,
    horizon: int,
    model_kind: str,
) -> dict[str, float]:
    t_len, n_coins = op.shape
    fwd = np.full((t_len, n_coins), np.nan)
    if t_len > horizon + 1:
        fwd[:-horizon - 1] = op[horizon + 1 :] / np.maximum(op[1:-horizon], 1e-12) - 1.0
    y_rank = _cs_rank(fwd)

    oos_rebal = [t for t in range(65, t_len - horizon - 1, horizon) if dates[t][:4] >= "2022"]
    ics, top3_net, ew_net, ls_net = [], [], [], []
    prev_top = np.zeros(n_coins)
    prev_bot = np.zeros(n_coins)
    prev_ew = np.full(n_coins, 1.0 / n_coins)
    fee_side = (cost_vec_bps / 2.0) / 10000.0
    carry_per_step = (0.12 + 0.001 * (365.25 / horizon)) * (horizon / 365.25)

    for yr in OOS_YEARS:
        te_t = [t for t in oos_rebal if dates[t][:4] == yr]
        if not te_t:
            continue
        tr_t = [t for t in range(65, te_t[0] - horizon, horizon) if dates[t][:4] < yr]
        if not tr_t:
            continue
        x_tr = np.vstack([x_panel[t] for t in tr_t])
        y_tr = np.concatenate([y_rank[t] for t in tr_t])
        if model_kind == "ridge":
            mod = Ridge(alpha=300.0).fit(x_tr, y_tr)
        else:
            mod = HistGradientBoostingRegressor(
                max_depth=2, max_iter=50, learning_rate=0.05,
                min_samples_leaf=30, l2_regularization=20.0, random_state=42,
            ).fit(x_tr, y_tr)

        for t in te_t:
            pr = mod.predict(x_panel[t])
            r_t = fwd[t]
            ics.append(float(spearmanr(pr, r_t)[0]))
            order = np.argsort(pr)
            w_top = np.zeros(n_coins)
            w_top[order[-3:]] = 1.0 / 3.0
            w_bot = np.zeros(n_coins)
            w_bot[order[:3]] = 1.0 / 3.0

            c_top = float(np.sum(np.abs(w_top - prev_top) * fee_side))
            c_bot = float(np.sum(np.abs(w_bot - prev_bot) * fee_side))
            c_ew = float(np.sum(np.abs(np.full(n_coins, 1.0 / n_coins) - prev_ew) * fee_side))

            top3_net.append(float(np.sum(w_top * r_t)) - c_top)
            ew_net.append(float(np.mean(r_t)) - c_ew)
            ls_net.append(float(np.sum(w_top * r_t) - np.sum(w_bot * r_t)) - c_top - c_bot - carry_per_step)
            prev_top, prev_bot = w_top, w_bot

    steps_yr = 365.25 / horizon
    ic_arr = np.array(ics)
    t_ic = float(np.mean(ic_arr) / max(np.std(ic_arr, ddof=1) / math.sqrt(len(ic_arr)), 1e-9))

    def _stats(arr: list[float]) -> tuple[float, float]:
        a = np.array(arr)
        eq = np.cumprod(1.0 + a)
        yrs = max(len(a) / steps_yr, 0.1)
        cagr = float((eq[-1] ** (1.0 / yrs) - 1.0) * 100.0)
        sh = float(np.mean(a) / max(np.std(a, ddof=1), 1e-9) * math.sqrt(steps_yr))
        return cagr, sh

    t_cagr, t_sh = _stats(top3_net)
    e_cagr, e_sh = _stats(ew_net)
    l_cagr, l_sh = _stats(ls_net)
    return {
        "ic": float(np.mean(ic_arr)),
        "t_ic": t_ic,
        "top3_cagr": t_cagr,
        "top3_sharpe": t_sh,
        "ew_cagr": e_cagr,
        "ew_sharpe": e_sh,
        "ls_cagr": l_cagr,
        "ls_sharpe": l_sh,
    }


def _track2_section(
    binance_dir: Path,
    multi_db: Path,
    market_db: Path,
) -> tuple[list[str], np.ndarray]:
    nbx_costs = _load_nobitex_13coin_costs(multi_db)
    dates, op, cl, dv = _build_panel_arrays(binance_dir)
    x_panel = _panel_features(cl, dv)
    cost_vec = np.array([nbx_costs[s] for s in PANEL_COINS], dtype=np.float64)

    b_gates = [ma_gate(cl[:, j], 50) for j in range(len(PANEL_COINS))]
    breadth13 = np.mean(b_gates, axis=0)

    lines = [
        "## Track 2: 13-Coin Liquid Cross-Sectional Panel ML (Net of Live Nobitex `$250` L5 Costs)",
        "",
        "### 2A. Measured Live Nobitex `$250` L5 Round-Trip Cost (`multi_venue_quotes.sqlite3`)",
        "",
        "| Coin | Median `$250` L5 RT Cost | Coin | Median `$250` L5 RT Cost |",
        "| --- | ---: | --- | ---: |",
    ]
    coins_l = list(PANEL_COINS)
    for i in range(0, len(coins_l), 2):
        c1 = coins_l[i]
        c2 = coins_l[i + 1] if i + 1 < len(coins_l) else ""
        v2 = f"`{nbx_costs[c2]:.1f} bps`" if c2 else ""
        lines.append(f"| `{c1}` | `{nbx_costs[c1]:.1f} bps` | `{c2}` | {v2} |")

    lines.extend([
        "",
        "### 2B. Purged Non-Overlapping OOS `2022–2026` Across Rebalance Horizons (`7d..30d`)",
        "",
        "| Model | Horizon | Mean CS-IC (`t`) | Top-3 Net CAGR | Top-3 Net Sharpe | EW-13 Net Sharpe | L/S `تعهدی` Net Sharpe |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for mk, mlbl in (("ridge", "Panel-Ridge"), ("hgbt", "Panel-HGBT")):
        for h in (7, 14, 21, 30):
            r = _eval_panel_rotation(dates, op, x_panel, cost_vec, h, mk)
            lines.append(
                f"| `{mlbl}` | `{h}d` | `{r['ic']:+.4f}` (`{r['t_ic']:+.2f}`) | "
                f"`{r['top3_cagr']:+.1f}%` | `{r['top3_sharpe']:.2f}` | `{r['ew_sharpe']:.2f}` | `{r['ls_sharpe']:.2f}` |"
            )

    con_m = sqlite3.connect(f"file:{market_db}?mode=ro", uri=True)
    try:
        w_maps = {s: load_wallex_ohlcv(con_m, s) for s in PANEL_COINS}
    finally:
        con_m.close()
    w_dates = sorted(set.intersection(*(set(m) for m in w_maps.values())))
    w_op = np.array([[w_maps[s][d][0] for s in PANEL_COINS] for d in w_dates], dtype=np.float64)
    w_cl = np.array([[w_maps[s][d][3] for s in PANEL_COINS] for d in w_dates], dtype=np.float64)
    w_dv = np.array([[w_maps[s][d][4] * w_maps[s][d][3] for s in PANEL_COINS] for d in w_dates], dtype=np.float64)
    wx_panel = _panel_features(w_cl, w_dv)
    w_res_r = _eval_panel_rotation(w_dates, w_op, wx_panel, cost_vec, 21, "ridge")
    w_res_h = _eval_panel_rotation(w_dates, w_op, wx_panel, cost_vec, 21, "hgbt")
    lines.extend([
        "",
        f"### 2C. Real Wallex 13-Coin Transfer (`{w_dates[0]}..{w_dates[-1]}`, `{len(w_dates)}` days, `21d` horizon)",
        "",
        f"- `Panel-Ridge (21d)`: CS-IC `{w_res_r['ic']:+.4f}` (`t={w_res_r['t_ic']:+.2f}`), Top-3 Net Sharpe **`{w_res_r['top3_sharpe']:.2f}`** vs EW-13 `{w_res_r['ew_sharpe']:.2f}`",
        f"- `Panel-HGBT (21d)`: CS-IC `{w_res_h['ic']:+.4f}` (`t={w_res_h['t_ic']:+.2f}`), Top-3 Net Sharpe **`{w_res_h['top3_sharpe']:.2f}`** vs EW-13 `{w_res_h['ew_sharpe']:.2f}`",
        "",
    ])
    return lines, breadth13


def _track3_cpd_and_metalabel(
    dates: list[str],
    btc_o: np.ndarray,
    btc_c: np.ndarray,
    vb_cc: np.ndarray,
    feats4: np.ndarray,
    w_dates: list[str],
    w_btc_c: np.ndarray,
    w_feats4: np.ndarray,
) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray], list[str]]:
    ma50_gate = ma_gate(btc_c, 50)
    cpd = _cusum_cpd(btc_c, vb_cc)
    w_ma50_gate = ma_gate(w_btc_c, 50)
    w_cpd = w_feats4[:, 1]

    gates_bin = {
        "H2A-CPD-Soft": ma50_gate * (1.0 - 0.7 * cpd),
        "H2A-CPD-Hard": np.where((ma50_gate > 0.5) & (cpd < 1.0), 1.0, 0.0),
        "H2A-MetaLabel-Size": np.zeros(len(dates)),
        "H2A-MetaLabel-Filter": np.zeros(len(dates)),
    }
    gates_wlx = {
        "H2A-CPD-Soft": w_ma50_gate * (1.0 - 0.7 * w_cpd),
        "H2A-CPD-Hard": np.where((w_ma50_gate > 0.5) & (w_cpd < 1.0), 1.0, 0.0),
        "H2A-MetaLabel-Size": np.zeros(len(w_dates)),
        "H2A-MetaLabel-Filter": np.zeros(len(w_dates)),
    }

    y_meta = np.full(len(dates), np.nan)
    for t in range(65, len(dates) - 15):
        if ma50_gate[t] > 0.5:
            y_meta[t] = 1.0 if (btc_o[t + 15] / btc_o[t + 1] - 1.0) > 0.0065 else 0.0

    aucs = []
    for yr in OOS_YEARS:
        yr_idx = [t for t, d in enumerate(dates) if d[:4] == yr]
        if not yr_idx:
            continue
        t0 = yr_idx[0]
        tr_idx = [
            t for t in range(65, t0 - 14, 14)
            if dates[t][:4] < yr and not math.isnan(y_meta[t]) and not np.any(np.isnan(feats4[t]))
        ]
        if len(tr_idx) < 10 or len({int(y_meta[t]) for t in tr_idx}) < 2:
            gates_bin["H2A-MetaLabel-Size"][yr_idx] = ma50_gate[yr_idx]
            gates_bin["H2A-MetaLabel-Filter"][yr_idx] = ma50_gate[yr_idx]
            continue
        sc = StandardScaler()
        clf = LogisticRegression(C=0.2, max_iter=500)
        clf.fit(sc.fit_transform(feats4[tr_idx]), [int(y_meta[t]) for t in tr_idx])

        p_te = clf.predict_proba(sc.transform(np.nan_to_num(feats4[yr_idx], 0.0)))[:, 1]
        ok_auc = [j for j, t in enumerate(yr_idx) if not math.isnan(y_meta[t])]
        if len(ok_auc) > 5 and len({int(y_meta[yr_idx[j]]) for j in ok_auc}) == 2:
            aucs.append(float(roc_auc_score([int(y_meta[yr_idx[j]]) for j in ok_auc], p_te[ok_auc])))

        for j, t in enumerate(yr_idx):
            if ma50_gate[t] > 0.5:
                gates_bin["H2A-MetaLabel-Size"][t] = max(0.0, min(1.0, (float(p_te[j]) - 0.35) / 0.30))
                gates_bin["H2A-MetaLabel-Filter"][t] = 1.0 if float(p_te[j]) >= 0.50 else 0.0

        w_yr = [i for i, d in enumerate(w_dates) if d[:4] == yr]
        if w_yr:
            pw = clf.predict_proba(sc.transform(np.nan_to_num(w_feats4[w_yr], 0.0)))[:, 1]
            for j, idx in enumerate(w_yr):
                if w_ma50_gate[idx] > 0.5:
                    gates_wlx["H2A-MetaLabel-Size"][idx] = max(0.0, min(1.0, (float(pw[j]) - 0.35) / 0.30))
                    gates_wlx["H2A-MetaLabel-Filter"][idx] = 1.0 if float(pw[j]) >= 0.50 else 0.0

    auc_mean = statistics.mean(aucs) if aucs else float("nan")
    notes = [f"- **Meta-Labeling Non-Overlapping OOS AUC (2022–2026):** `{auc_mean:.3f}`"]
    return gates_bin, gates_wlx, notes


def _fit_har_series(
    dates: list[str],
    op: np.ndarray,
    hi: np.ndarray,
    lo: np.ndarray,
    cl: np.ndarray,
    *,
    kind: str,
) -> tuple[np.ndarray, float, float]:
    n = len(dates)
    r1 = np.diff(np.log(cl), prepend=np.log(cl[0]))
    y_vol = np.full(n, np.nan)
    for t in range(65, n - 15):
        y_vol[t] = math.log(max(float(np.std(r1[t + 1 : t + 15]) * math.sqrt(365.25)), 0.05))

    if kind == "har_rv":
        yz20 = rolling_yang_zhang_vol(op, hi, lo, cl, win=20)
        x = np.full((n, 4), np.nan)
        for t in range(65, n):
            x[t, 0] = math.log(max(float(np.std(r1[t - 4 : t + 1]) * math.sqrt(365.25)), 0.05))
            x[t, 1] = math.log(max(float(np.std(r1[t - 19 : t + 1]) * math.sqrt(365.25)), 0.05))
            x[t, 2] = math.log(max(float(np.std(r1[t - 59 : t + 1]) * math.sqrt(365.25)), 0.05))
            x[t, 3] = math.log(max(float(yz20[t]), 0.05))
    else:
        x = np.full((n, 5), np.nan)
        neg = np.minimum(r1, 0.0)
        pos = np.maximum(r1, 0.0)
        sc = math.sqrt(365.25)
        for t in range(65, n):
            x[t, 0] = math.log(max(float(np.sqrt(np.mean(neg[t - 4 : t + 1] ** 2)) * sc), 0.05))
            x[t, 1] = math.log(max(float(np.sqrt(np.mean(pos[t - 4 : t + 1] ** 2)) * sc), 0.05))
            x[t, 2] = math.log(max(float(np.sqrt(np.mean(neg[t - 19 : t + 1] ** 2)) * sc), 0.05))
            x[t, 3] = math.log(max(float(np.sqrt(np.mean(pos[t - 19 : t + 1] ** 2)) * sc), 0.05))
            x[t, 4] = math.log(max(float(np.std(r1[t - 59 : t + 1]) * sc), 0.05))

    preds = np.full(n, np.nan)
    for yr in OOS_YEARS:
        yr_idx = [t for t, d in enumerate(dates) if d[:4] == yr]
        if not yr_idx:
            continue
        tr = [t for t in range(65, yr_idx[0] - 14) if dates[t][:4] < yr and not math.isnan(y_vol[t]) and not np.any(np.isnan(x[t]))]
        m = Ridge(alpha=20.0).fit(x[tr], y_vol[tr])
        preds[yr_idx] = m.predict(x[yr_idx])

    ok = np.array([d[:4] >= "2022" for d in dates]) & ~np.isnan(y_vol) & ~np.isnan(preds)
    yt, yp = y_vol[ok], preds[ok]
    r2 = float(1.0 - np.sum((yt - yp) ** 2) / np.sum((yt - np.mean(yt)) ** 2))
    ic = float(spearmanr(yp, yt)[0])
    vol_hat = np.where(np.isnan(preds), 0.25, np.clip(np.exp(preds), 0.05, 2.50))
    return vol_hat, r2, ic


def run_phase6(market_db: Path, multi_db: Path, binance_dir: Path, out_path: Path) -> None:
    b_full = load_binance_ohlcv(binance_dir, "BTCUSDT")
    g_full = load_binance_ohlcv(binance_dir, "PAXGUSDT")
    b_full_dates = sorted(b_full)
    dates = sorted(set(b_full) & set(g_full))

    btc_o = np.array([b_full[d][0] for d in dates], dtype=np.float64)
    btc_c = np.array([b_full[d][3] for d in dates], dtype=np.float64)
    gld_o = np.array([g_full[d][0] for d in dates], dtype=np.float64)
    gld_h = np.array([g_full[d][1] for d in dates], dtype=np.float64)
    gld_l = np.array([g_full[d][2] for d in dates], dtype=np.float64)
    gld_c = np.array([g_full[d][3] for d in dates], dtype=np.float64)
    vb_cc, vg_cc, corr_cc = rolling_cc_vol_corr(btc_c, gld_c, win=60)

    t2_lines, breadth13 = _track2_section(binance_dir, multi_db, market_db)

    con_m = sqlite3.connect(f"file:{market_db}?mode=ro", uri=True)
    try:
        wb_map = load_wallex_ohlcv(con_m, "BTCUSDT")
        wx_map = load_wallex_ohlcv(con_m, "XAUTUSDT")
        w_maps13 = {s: load_wallex_ohlcv(con_m, s) for s in PANEL_COINS}
    finally:
        con_m.close()

    w_dates = sorted(d for d in (set(wb_map) & set(wx_map)) if d in set(dates))
    wb_o = np.array([wb_map[d][0] for d in w_dates], dtype=np.float64)
    wb_c = np.array([wb_map[d][3] for d in w_dates], dtype=np.float64)
    wx_o = np.array([wx_map[d][0] for d in w_dates], dtype=np.float64)
    wx_c = np.array([wx_map[d][3] for d in w_dates], dtype=np.float64)
    w_vb_cc, w_vg_cc, w_corr = rolling_cc_vol_corr(wb_c, wx_c, win=60)

    w_breadth13 = np.mean([
        ma_gate(np.array([w_maps13[s][d][3] for d in w_dates], dtype=np.float64), 50)
        for s in PANEL_COINS
    ], axis=0)
    w_cpd = _cusum_cpd(wb_c, w_vb_cc)
    w_feats4 = _build_4_regime_features(wb_c, w_vb_cc, w_cpd, w_breadth13)

    cpd = _cusum_cpd(btc_c, vb_cc)
    feats4 = _build_4_regime_features(btc_c, vb_cc, cpd, breadth13)

    t1_bin, t1_wlx, t1_logs = _track1_direct_utility(
        dates, btc_o, gld_o, vb_cc, vg_cc, corr_cc, feats4, w_dates, w_feats4,
    )
    t3_bin, t3_wlx, t3_notes = _track3_cpd_and_metalabel(
        dates, btc_o, btc_c, vb_cc, feats4, w_dates, wb_c, w_feats4,
    )

    bf_o = np.array([b_full[d][0] for d in b_full_dates])
    bf_h = np.array([b_full[d][1] for d in b_full_dates])
    bf_l = np.array([b_full[d][2] for d in b_full_dates])
    bf_c = np.array([b_full[d][3] for d in b_full_dates])
    har_rv_b_full, rv_b_r2, rv_b_ic = _fit_har_series(b_full_dates, bf_o, bf_h, bf_l, bf_c, kind="har_rv")
    har_rs_b_full, rs_b_r2, rs_b_ic = _fit_har_series(b_full_dates, bf_o, bf_h, bf_l, bf_c, kind="har_rs")
    har_rv_g, rv_g_r2, rv_g_ic = _fit_har_series(dates, gld_o, gld_h, gld_l, gld_c, kind="har_rv")
    har_rs_g, rs_g_r2, rs_g_ic = _fit_har_series(dates, gld_o, gld_h, gld_l, gld_c, kind="har_rs")

    bf_idx = {d: i for i, d in enumerate(b_full_dates)}
    har_rv_b = np.array([har_rv_b_full[bf_idx[d]] for d in dates])
    har_rs_b = np.array([har_rs_b_full[bf_idx[d]] for d in dates])
    mm_vb = np.clip((vb_cc**2) / 0.50, 0.05, 3.0)
    mm_vg = np.clip((vg_cc**2) / 0.15, 0.05, 3.0)

    gate_h2a = ma_gate(btc_c, 50)
    w_gate_h2a = ma_gate(wb_c, 50)

    candidates = [
        ("Baseline H2A (MA50, CC)", gate_h2a, vb_cc, vg_cc, w_gate_h2a, w_vb_cc, w_vg_cc),
        ("P6-DirectUtility-Linear", t1_bin["P6-DirectUtility-Linear"], vb_cc, vg_cc, t1_wlx["P6-DirectUtility-Linear"], w_vb_cc, w_vg_cc),
        ("P6-DirectUtility-GP", t1_bin["P6-DirectUtility-GP"], vb_cc, vg_cc, t1_wlx["P6-DirectUtility-GP"], w_vb_cc, w_vg_cc),
        ("H2A-CPD-Soft", t3_bin["H2A-CPD-Soft"], vb_cc, vg_cc, t3_wlx["H2A-CPD-Soft"], w_vb_cc, w_vg_cc),
        ("H2A-CPD-Hard", t3_bin["H2A-CPD-Hard"], vb_cc, vg_cc, t3_wlx["H2A-CPD-Hard"], w_vb_cc, w_vg_cc),
        ("H2A-MetaLabel-Size", t3_bin["H2A-MetaLabel-Size"], vb_cc, vg_cc, t3_wlx["H2A-MetaLabel-Size"], w_vb_cc, w_vg_cc),
        ("H2A-MetaLabel-Filter", t3_bin["H2A-MetaLabel-Filter"], vb_cc, vg_cc, t3_wlx["H2A-MetaLabel-Filter"], w_vb_cc, w_vg_cc),
        ("H2A-HAR-RV", gate_h2a, har_rv_b, har_rv_g, w_gate_h2a, w_vb_cc, w_vg_cc),
        ("H2A-HAR-RS", gate_h2a, har_rs_b, har_rs_g, w_gate_h2a, w_vb_cc, w_vg_cc),
        ("H2A-MoreiraMuir-Cap1", gate_h2a, mm_vb, mm_vg, w_gate_h2a, w_vb_cc, w_vg_cc),
    ]

    lines = [
        "# Phase 6: Literature-Backed ML/DL/Econometric Upgrades vs `Baseline H2A`",
        "",
        f"**Generated (UTC):** `{datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}`",
        f"**Core Proxy Sample:** `Binance BTCUSDT + PAXGUSDT` (`{dates[0]}..{dates[-1]}`, `{len(dates)}` days; HAR BTC train from `{b_full_dates[0]}`)",
        f"**Real Wallex Transfer Sample:** `Wallex BTCUSDT + XAUTUSDT` (`{w_dates[0]}..{w_dates[-1]}`, `{len(w_dates)}` days)",
        "",
        "## 1. Unified OOS Leaderboard (`2022–2026`, `65 bps` RT, `15%` Vol Target)",
        "",
        "| Strategy | OOS CAGR | OOS Sharpe | OOS MaxDD | Worst Yr | Turn/yr | Placebo `p` | Wallex `817d` Sharpe | Verdict |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    base_oos, base_wlx = 0.0, 0.0
    for name, g_b, vb, vg, g_w, wvb, wvg in candidates:
        sim = simulate_portfolio(dates, btc_o, btc_c, gld_o, gld_c, g_b, vol_b=vb, vol_g=vg, corr_bg=corr_cc, vol_target=0.15, rt_cost_bps=65.0)
        oos = slice_oos(dates, sim["rets"], "2022")
        _, pv = oos_circular_placebo(dates, btc_o, btc_c, gld_o, gld_c, g_b, vb, vg, corr_cc, oos["sharpe"], n_perm=300)
        w_sim = simulate_portfolio(w_dates, wb_o, wb_c, wx_o, wx_c, g_w, vol_b=wvb, vol_g=wvg, corr_bg=w_corr, vol_target=0.15, rt_cost_bps=65.0)
        if name.startswith("Baseline"):
            base_oos, base_wlx = oos["sharpe"], w_sim["sharpe"]
            verdict = "**BASELINE**"
        elif oos["sharpe"] > base_oos + 0.02 and w_sim["sharpe"] > base_wlx + 0.02 and pv < 0.05:
            verdict = "**ADOPT**"
        elif oos["sharpe"] >= base_oos - 0.02 and w_sim["sharpe"] >= base_wlx - 0.02 and pv < 0.05:
            verdict = "VARIANT"
        else:
            verdict = "KILL"
        lines.append(
            f"| `{name}` | `{oos['cagr']:+.1f}%` | `{oos['sharpe']:.2f}` | `{oos['max_dd']:.1f}%` | "
            f"`{oos['worst_yr']:+.1f}%` | `{sim['turn_yr']:.1f}x` | `{pv:.3f}` | `{w_sim['sharpe']:.2f}` | {verdict} |"
        )

    lines.extend(["", "## Track 1 & Track 3 Diagnostics", ""] + t1_logs + t3_notes + [
        "",
        "## Track 4 Statistical Volatility Forecast Diagnostics (`2022–2026` OOS)",
        "",
        f"- `BTC HAR-RV` (Next-14d log-vol): OOS `R² = {rv_b_r2:+.4f}`, Spearman `IC = {rv_b_ic:+.4f}`",
        f"- `BTC HAR-RS` (Downside/Upside): OOS `R² = {rs_b_r2:+.4f}`, Spearman `IC = {rs_b_ic:+.4f}`",
        f"- `PAXG HAR-RV`: OOS `R² = {rv_g_r2:+.4f}`, Spearman `IC = {rv_g_ic:+.4f}`",
        f"- `PAXG HAR-RS`: OOS `R² = {rs_g_r2:+.4f}`, Spearman `IC = {rs_g_ic:+.4f}`",
        "",
    ] + t2_lines)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--market-db", type=Path, default=DEFAULT_MARKET_DB)
    parser.add_argument("--multi-db", type=Path, default=DEFAULT_MULTI_DB)
    parser.add_argument("--binance-dir", type=Path, default=DEFAULT_BINANCE_DIR)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    run_phase6(args.market_db, args.multi_db, args.binance_dir, args.out)
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
