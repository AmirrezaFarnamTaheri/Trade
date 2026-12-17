"""Roadmap E4 & E8: Nobitex Taahodi (<=2x) Bear Hedge, Leverage Sensitivity, and Dollar-Neutral Cross-Section."""
from __future__ import annotations

import csv
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from sklearn.linear_model import Ridge

if __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from gym.research.studies.backtest import (
    ma_gate,
    metrics_from_rets,
    rolling_cc_vol_corr,
    simulate_portfolio,
)
from gym.research.studies.loaders import load_binance_ohlcv
from scripts.studies.literature_upgrades import (
    OOS_YEARS,
    PANEL_COINS,
    _build_panel_arrays,
    _cs_rank,
    _load_nobitex_13coin_costs,
    _panel_features,
)
from scripts.studies.two_sleeve_blend import _block_p

REPO_ROOT = Path(__file__).resolve().parents[3]
BINANCE_DIR = REPO_ROOT / "data" / "binance-public"
QUOTES_DB = REPO_ROOT / "data" / "live" / "multi_venue_quotes.sqlite3"
MARGIN_CSV = REPO_ROOT / "docs" / "research" / "2026-12-16-margin-comparison.csv"
REPORT_PATH = REPO_ROOT / "evidence" / "h2a-studies" / "margin-and-neutral-study.md"


def _row_md(name: str, r: np.ndarray, yrs: list[np.ndarray], extra: str) -> str:
    m = metrics_from_rets(r)
    worst = min((float(np.prod(1.0 + r[mk]) - 1.0) * 100.0) for mk in yrs if mk.any())
    p = _block_p(r, m["sharpe"])
    return (
        f"| `{name}` | `{m['cagr']:+.1f}%` | `{m['sharpe']:.2f}` | "
        f"`{m['max_dd']:.1f}%` | `{worst:+.1f}%` | `{p:.3f}` | {extra} |"
    )


def _sim_margin_h2a(
    btc_o: np.ndarray,
    btc_h: np.ndarray,
    btc_l: np.ndarray,
    btc_c: np.ndarray,
    gld_o: np.ndarray,
    gld_c: np.ndarray,
    wb_tgt: np.ndarray,
    wg_tgt: np.ndarray,
    *,
    spot_rt_bps: float = 65.0,
    margin_open_bps: float = 5.0,
    daily_fin_bps: float = 5.0,
    maint_ratio: float = 0.20,
) -> tuple[np.ndarray, int, float]:
    n = len(btc_c) - 1
    rets = np.zeros(n)
    wb_cur = wg_cur = 0.0
    liqs = 0
    total_fin = 0.0
    for i in range(n):
        rb = btc_c[i + 1] / btc_c[i] - 1.0
        rg = gld_c[i + 1] / gld_c[i] - 1.0
        gross = abs(wb_cur) + abs(wg_cur)
        if gross > 1.0 + 1e-9 or wb_cur < -1e-9:
            rb_worst = (btc_l[i + 1] / btc_c[i] - 1.0) if wb_cur >= 0 else (btc_h[i + 1] / btc_c[i] - 1.0)
            eq_worst = 1.0 + wb_cur * rb_worst + wg_cur * rg
            if gross > 0 and (eq_worst * 0.90) / gross < maint_ratio:
                liqs += 1
                wb_cur = wg_cur = 0.0
                rets[i] = max(-0.85, eq_worst - 1.0)
                continue
        wt_b, wt_g = float(wb_tgt[i]), float(wg_tgt[i])
        d_b, d_g = abs(wt_b - wb_cur), abs(wt_g - wg_cur)
        bps = margin_open_bps if (abs(wt_b) + abs(wt_g) > 1.0 + 1e-9 or wt_b < -1e-9) else spot_rt_bps / 2.0
        trade_cost = (d_b + d_g) * (bps / 10000.0)
        borrowed = max(0.0, abs(wt_b) + abs(wt_g) - 1.0) + max(0.0, -wt_b)
        fin_cost = min(borrowed, 2.0) * (daily_fin_bps / 10000.0)
        total_fin += fin_cost
        rets[i] = wt_b * rb + wt_g * rg - trade_cost - fin_cost
        wb_cur = wt_b * (1.0 + rb) / max(1.0 + rets[i], 0.1)
        wg_cur = wt_g * (1.0 + rg) / max(1.0 + rets[i], 0.1)
    return rets, liqs, total_fin * 100.0


def _aligned_h2a_arrays() -> tuple[list[str], dict[str, np.ndarray], np.ndarray, np.ndarray, np.ndarray]:
    btc = load_binance_ohlcv(BINANCE_DIR, "BTCUSDT")
    gld = load_binance_ohlcv(BINANCE_DIR, "PAXGUSDT")
    dates = sorted(set(btc) & set(gld))
    arr = {
        "bo": np.array([btc[d][0] for d in dates]),
        "bh": np.array([btc[d][1] for d in dates]),
        "bl": np.array([btc[d][2] for d in dates]),
        "bc": np.array([btc[d][3] for d in dates]),
        "go": np.array([gld[d][0] for d in dates]),
        "gc": np.array([gld[d][3] for d in dates]),
    }
    vb, vg, corr = rolling_cc_vol_corr(arr["bc"], arr["gc"], 60)
    gate = ma_gate(arr["bc"], 50)
    return dates, arr, vb, vg, np.column_stack([gate, corr])


def _target_weights(vb: np.ndarray, vg: np.ndarray, corr: np.ndarray, gate: np.ndarray, vol_tgt: float, cap: float) -> tuple[np.ndarray, np.ndarray]:
    n = len(vb)
    wb, wg = np.zeros(n), np.zeros(n)
    for i in range(n):
        sb = max(float(vb[i]), 1e-4)
        sg = max(float(vg[i]), 1e-4)
        w1 = (vol_tgt / sb) if gate[i] else 0.0
        w2 = vol_tgt / sg
        tot = w1 + w2
        if tot > cap:
            scale = cap / tot
            w1, w2 = w1 * scale, w2 * scale
        wb[i], wg[i] = w1, w2
    return wb, wg


def _fit_and_target_dn(fe_e: np.ndarray, y_rank: np.ndarray, t: int, horizon: int, n_c: int) -> np.ndarray:
    tr_end = t - horizon
    if tr_end < 252:
        return np.zeros(n_c)
    xs, ys = [], []
    for k in range(220, tr_end, horizon):
        ok = np.isfinite(y_rank[k]) & np.all(np.isfinite(fe_e[k]), axis=1)
        if ok.sum() >= 6:
            xs.append(fe_e[k, ok])
            ys.append(y_rank[k, ok])
    if not xs:
        return np.zeros(n_c)
    mdl = Ridge(alpha=500.0).fit(np.vstack(xs), np.concatenate(ys))
    ok_t = np.all(np.isfinite(fe_e[t]), axis=1)
    w_tgt = np.zeros(n_c)
    if ok_t.sum() < 6:
        return w_tgt
    preds = np.where(ok_t, mdl.predict(np.nan_to_num(fe_e[t])), np.nan)
    valid = [idx for idx in np.argsort(np.where(np.isfinite(preds), preds, 0.0)) if np.isfinite(preds[idx])]
    for idx in valid[-3:]:
        w_tgt[idx] = 0.50 / 3.0
    for idx in valid[:3]:
        w_tgt[idx] = -0.50 / 3.0
    return w_tgt


def _dollar_neutral_panel(
    dates: list[str],
    cl: np.ndarray,
    feats: np.ndarray,
    cost_vec: np.ndarray,
    eligible_idx: list[int],
    *,
    horizon: int,
    daily_fin_bps: float,
) -> tuple[dict[str, float], float]:
    cl_e = cl[:, eligible_idx]
    fe_e = feats[:, eligible_idx, :]
    cost_e = cost_vec[eligible_idx]
    n_t, n_c = cl_e.shape
    fwd = np.full((n_t, n_c), np.nan)
    fwd[:-horizon] = cl_e[horizon:] / cl_e[:-horizon] - 1.0
    y_rank = _cs_rank(fwd)

    w_cur = np.zeros(n_c)
    daily_rets: dict[str, float] = {}
    turns = []
    oos_start = next(i for i, d in enumerate(dates) if d >= "2022-01-01")
    for t in range(oos_start, n_t - 1):
        t_cost = 0.0
        if (t - oos_start) % horizon == 0:
            w_tgt = _fit_and_target_dn(fe_e, y_rank, t, horizon, n_c)
            dw = np.abs(w_tgt - w_cur)
            t_cost = float(np.sum(dw * (cost_e / 20000.0)))
            turns.append(float(np.sum(dw)))
            w_cur = w_tgt
        r_next = cl_e[t + 1] / cl_e[t] - 1.0
        fin = float(np.sum(np.maximum(0.0, -w_cur))) * (daily_fin_bps / 10000.0)
        daily_rets[dates[t + 1]] = float(np.sum(w_cur * r_next)) - t_cost - fin
    ann_turn = float(np.mean(turns) * (365.25 / horizon)) if turns else 0.0
    return daily_rets, ann_turn


def main() -> None:
    with MARGIN_CSV.open(encoding="utf-8") as fh:
        nbx_margin = {r["nobitex_symbol"] for r in csv.DictReader(fh) if r.get("nobitex_symbol") and r["quote"] == "USDT"}
    eligible_idx = [i for i, sym in enumerate(PANEL_COINS) if sym in nbx_margin]

    dates, arr, vb, vg, gc = _aligned_h2a_arrays()
    gate, corr = gc[:, 0], gc[:, 1]
    oos_idx = np.array(["2022-01-01" <= d <= "2026-10-31" for d in dates[1:]])
    oos_dates = [d for d in dates[1:] if "2022-01-01" <= d <= "2026-10-31"]
    yrs = [np.array([d.startswith(y) for d in oos_dates]) for y in OOS_YEARS]

    sim_base = simulate_portfolio(dates, arr["bo"], arr["bc"], arr["go"], arr["gc"], gate, vol_b=vb, vol_g=vg, corr_bg=corr, vol_target=0.15, rt_cost_bps=65.0)
    r_base = sim_base["rets"][oos_idx]

    lines = [
        "# Roadmap E4 & E8: Nobitex `تعهدی` Bear Hedge, Leverage Sensitivity, and Dollar-Neutral Factor",
        "",
        f"**Generated (UTC):** `{datetime.now(UTC).isoformat(timespec='seconds').replace('+00:00', 'Z')}`",
        f"**OOS Window:** `{oos_dates[0]}..{oos_dates[-1]}` (`{len(oos_dates)}` days) | **Nobitex Margin Pairs:** `{len(eligible_idx)}/13`",
        "",
        "## 1. Track A1 — Bear-Regime `تعهدی` Short BTC Hedge & Leverage Sensitivity (`E4` + `E8`)",
        "",
        "| Strategy / Arm | OOS CAGR | OOS Sharpe | OOS MaxDD | Worst Yr | Placebo `p` | Liqs / Financing |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
        _row_md("Baseline H2A (1.0x Spot, 65 bps)", r_base, yrs, "0 liq / 0.0% fin"),
    ]

    wb15, wg15 = _target_weights(vb, vg, corr, gate, 0.15, 1.0)
    for sc in (0.15, 0.25, 0.35, 0.50):
        wb_h = np.where(gate > 0.5, wb15, -sc)
        r_h, liqs, fin_pct = _sim_margin_h2a(arr["bo"], arr["bh"], arr["bl"], arr["bc"], arr["go"], arr["gc"], wb_h, wg15, daily_fin_bps=5.0)
        lines.append(_row_md(f"H2A + Bear Short BTC (-{sc:.2f}x, 5bps/d)", r_h[oos_idx], yrs, f"{liqs} liq / {fin_pct:.1f}% fin"))

    for cap, v_tgt in ((1.5, 0.225), (2.0, 0.30)):
        wb_l, wg_l = _target_weights(vb, vg, corr, gate, v_tgt, cap)
        r_l, liqs, fin_pct = _sim_margin_h2a(arr["bo"], arr["bh"], arr["bl"], arr["bc"], arr["go"], arr["gc"], wb_l, wg_l, daily_fin_bps=5.0)
        lines.append(_row_md(f"H2A Leveraged ({cap:.1f}x cap, 5bps/d)", r_l[oos_idx], yrs, f"{liqs} liq / {fin_pct:.1f}% fin"))

    lines.extend([
        "",
        "## 2. Track A2 — Dollar-Neutral `Panel-Ridge` (Long Top-3 / Short Bottom-3, `13` Nobitex `تعهدی` Coins)",
        "",
        "| Horizon / Blend | OOS CAGR | OOS Sharpe | OOS MaxDD | Worst Yr | Placebo `p` | Turnover / Fin |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ])
    p_dates, _, p_cl, p_dv = _build_panel_arrays(BINANCE_DIR)
    x_panel = _panel_features(p_cl, p_dv)
    costs = _load_nobitex_13coin_costs(QUOTES_DB)
    cost_vec = np.array([costs[s] for s in PANEL_COINS], dtype=float)

    best_dn: np.ndarray | None = None
    best_sr = -99.0
    best_h = 21
    for h in (14, 21, 30):
        for fin_bps in (5.0, 0.0):
            dn_map, ann_turn = _dollar_neutral_panel(p_dates, p_cl, x_panel, cost_vec, eligible_idx, horizon=h, daily_fin_bps=fin_bps)
            r_dn = np.array([dn_map.get(d, 0.0) for d in oos_dates])
            lines.append(_row_md(f"Dollar-Neutral {h}d (fin={fin_bps:.0f}bps/d)", r_dn, yrs, f"{ann_turn:.1f}x/yr"))
            if fin_bps == 5.0 and metrics_from_rets(r_dn)["sharpe"] > best_sr:
                best_sr = metrics_from_rets(r_dn)["sharpe"]
                best_dn = r_dn
                best_h = h

    if best_dn is not None:
        for w_dn in (0.20, 0.30):
            r_bl = (1.0 - w_dn) * r_base + w_dn * best_dn
            lines.append(_row_md(f"Blend {int((1-w_dn)*100)}% H2A / {int(w_dn*100)}% DN-{best_h}d", r_bl, yrs, f"corr={np.corrcoef(r_base, best_dn)[0,1]:+.3f}"))

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
