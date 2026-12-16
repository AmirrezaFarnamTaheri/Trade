"""Shared volatility estimators, self-financing portfolio simulator, and placebo checks."""
from __future__ import annotations

import math

import numpy as np

from ...domain.convex_optimizer import OptimizationProblem, solve_convex_portfolio


def rolling_cc_vol_corr(
    btc_c: np.ndarray, gld_c: np.ndarray, win: int = 60,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    n = len(btc_c)
    rb = np.diff(np.log(btc_c), prepend=np.log(btc_c[0]))
    rg = np.diff(np.log(gld_c), prepend=np.log(gld_c[0]))
    vb, vg, corr = np.full(n, 0.05), np.full(n, 0.05), np.zeros(n)
    scale = math.sqrt(365.25)
    for t in range(win - 1, n):
        sb = rb[t - win + 1 : t + 1]
        sg = rg[t - win + 1 : t + 1]
        vb[t] = max(float(np.std(sb) * scale), 0.05)
        vg[t] = max(float(np.std(sg) * scale), 0.05)
        if np.std(sb) > 1e-12 and np.std(sg) > 1e-12:
            c = float(np.corrcoef(sb, sg)[0, 1])
            corr[t] = max(-0.95, min(0.95, c)) if math.isfinite(c) else 0.0
    return vb, vg, corr


def rolling_yang_zhang_vol(
    op: np.ndarray, hi: np.ndarray, lo: np.ndarray, cl: np.ndarray, win: int = 60,
) -> np.ndarray:
    n = len(cl)
    out = np.full(n, 0.05)
    k = 0.34 / (1.34 + (win + 1.0) / max(win - 1.0, 1.0))
    ov = np.zeros(n)
    oc = np.log(np.maximum(cl, 1e-12) / np.maximum(op, 1e-12))
    u = np.log(np.maximum(hi, 1e-12) / np.maximum(op, 1e-12))
    d = np.log(np.maximum(lo, 1e-12) / np.maximum(op, 1e-12))
    rs = u * (u - oc) + d * (d - oc)
    ov[1:] = np.log(np.maximum(op[1:], 1e-12) / np.maximum(cl[:-1], 1e-12))
    for t in range(win, n):
        vo = float(np.var(ov[t - win + 1 : t + 1], ddof=1))
        vc = float(np.var(oc[t - win + 1 : t + 1], ddof=1))
        vrs = float(np.mean(rs[t - win + 1 : t + 1]))
        vyz = max(vo + k * vc + (1.0 - k) * vrs, 0.0)
        out[t] = max(math.sqrt(vyz * 365.25), 0.05)
    return out


def rolling_downside_vol(c: np.ndarray, win: int = 60) -> np.ndarray:
    n = len(c)
    r = np.diff(np.log(c), prepend=np.log(c[0]))
    neg = np.minimum(r, 0.0)
    out = np.full(n, 0.05)
    for t in range(win - 1, n):
        ds = float(np.sqrt(np.mean(neg[t - win + 1 : t + 1] ** 2)) * math.sqrt(365.25))
        out[t] = max(ds, 0.05)
    return out


def ma_array(arr: np.ndarray, win: int) -> np.ndarray:
    out = np.full(len(arr), np.nan)
    for t in range(win - 1, len(arr)):
        out[t] = float(np.mean(arr[t - win + 1 : t + 1]))
    return out


def ma_gate(btc_c: np.ndarray, win: int) -> np.ndarray:
    ma = ma_array(btc_c, win)
    gate = np.zeros(len(btc_c), dtype=np.float64)
    for t in range(win - 1, len(btc_c)):
        gate[t] = 1.0 if btc_c[t] > ma[t] else 0.0
    return gate


def smooth_ma_gate(btc_c: np.ndarray, windows: tuple[int, ...]) -> np.ndarray:
    return np.mean([ma_gate(btc_c, w) for w in windows], axis=0)


def _solve_convex_weights(
    wb_tgt: float, wg_tgt: float, cur_wb: float, cur_wg: float,
    vb: float, vg: float, corr: float, fee_side: float,
    horizon_days: float, risk_aversion: float,
) -> tuple[float, float]:
    h_yr = horizon_days / 365.25
    c00, c11, c01 = (vb * vb) * h_yr, (vg * vg) * h_yr, (corr * vb * vg) * h_yr
    mu_b = risk_aversion * (c00 * wb_tgt + c01 * wg_tgt)
    mu_g = risk_aversion * (c01 * wb_tgt + c11 * wg_tgt)
    prob = OptimizationProblem(
        symbols=("BTC", "GLD"),
        expected_returns=(mu_b, mu_g),
        current_weights=(cur_wb, cur_wg),
        covariance=((c00, c01), (c01, c11)),
        l1_fee_costs=(fee_side, fee_side),
        l2_impact_costs=(0.0, 0.0),
        risk_aversion=risk_aversion,
        max_weight=1.0,
        cash_buffer=0.0,
    )
    res = solve_convex_portfolio(prob)
    return float(res.weights[0]), float(res.weights[1])


def _exec_rebalance(
    cash: float, u_b: float, u_g: float, wb: float, wg: float,
    bo: float, go: float, fee_side: float,
) -> tuple[float, float, float, float]:
    eq_o = cash + u_b * bo + u_g * go
    tgt_ub = (wb * eq_o) / bo if bo > 0 else 0.0
    tgt_ug = (wg * eq_o) / go if go > 0 else 0.0
    turn = 0.0
    if tgt_ub < u_b - 1e-12:
        g_s = (u_b - tgt_ub) * bo
        cash += g_s * (1.0 - fee_side)
        turn += g_s
        u_b = tgt_ub
    if tgt_ug < u_g - 1e-12:
        g_s = (u_g - tgt_ug) * go
        cash += g_s * (1.0 - fee_side)
        turn += g_s
        u_g = tgt_ug
    if tgt_ub > u_b + 1e-12:
        g_b = min((tgt_ub - u_b) * bo, max(0.0, cash / (1.0 + fee_side)))
        cash -= g_b * (1.0 + fee_side)
        turn += g_b
        u_b += g_b / bo
    if tgt_ug > u_g + 1e-12:
        g_b = min((tgt_ug - u_g) * go, max(0.0, cash / (1.0 + fee_side)))
        cash -= g_b * (1.0 + fee_side)
        turn += g_b
        u_g += g_b / go
    return cash, u_b, u_g, turn


def metrics_from_rets(rets: np.ndarray, n_days: int | None = None) -> dict[str, float]:
    if len(rets) == 0:
        return {"cagr": 0.0, "sharpe": 0.0, "max_dd": 0.0, "total_ret": 0.0, "final_10k": 10000.0}
    eq = np.concatenate([[1.0], np.cumprod(1.0 + rets)])
    yrs = max((n_days if n_days is not None else len(rets)) / 365.25, 0.1)
    sd = float(np.std(rets))
    sharpe = (float(np.mean(rets)) / sd) * math.sqrt(365.25) if sd > 1e-12 else 0.0
    peak = np.maximum.accumulate(eq)
    max_dd = float(np.max((peak - eq) / np.maximum(peak, 1e-12)) * 100.0)
    cagr = ((eq[-1]) ** (1.0 / yrs) - 1.0) * 100.0
    return {
        "cagr": cagr,
        "sharpe": sharpe,
        "max_dd": max_dd,
        "total_ret": (eq[-1] - 1.0) * 100.0,
        "final_10k": 10000.0 * eq[-1],
    }


def simulate_portfolio(
    dates: list[str],
    btc_o: np.ndarray,
    btc_c: np.ndarray,
    gld_o: np.ndarray,
    gld_c: np.ndarray,
    btc_gate: np.ndarray,
    *,
    vol_b: np.ndarray,
    vol_g: np.ndarray,
    corr_bg: np.ndarray,
    vol_target: float = 0.15,
    rt_cost_bps: float = 65.0,
    deadband: float = 0.05,
    static_only: bool = False,
    use_convex: bool = False,
    convex_horizon_days: float = 21.0,
    convex_risk_aversion: float = 2.0,
    warmup: int = 65,
) -> dict:
    n = len(dates)
    fee_side = (rt_cost_bps / 2.0) / 10000.0
    cash, u_b, u_g, turn, prev_wb, prev_wg = 10000.0, 0.0, 0.0, 0.0, 0.0, 0.0
    eq = np.empty(n, dtype=np.float64)
    eq[0] = 10000.0
    gross_hist = [0.0]

    for t in range(n - 1):
        if t < warmup:
            wb, wg = 0.0, 0.0
        else:
            vb, vg, rho = float(vol_b[t]), float(vol_g[t]), float(corr_bg[t])
            ib, ig = 1.0 / vb, 1.0 / vg
            raw_wb, raw_wg = ib / (ib + ig), ig / (ib + ig)
            pv_sq = max(raw_wb**2 * vb**2 + raw_wg**2 * vg**2 + 2.0 * raw_wb * raw_wg * rho * vb * vg, 0.05**2)
            gross = min(1.0, vol_target / math.sqrt(pv_sq))
            wb_base, wg_base = raw_wb * gross, raw_wg * gross
            is_month = (t == warmup) or (dates[t][:7] != dates[t - 1][:7])
            eq_c = cash + u_b * btc_c[t] + u_g * gld_c[t]
            cur_wb = (u_b * btc_c[t]) / eq_c if eq_c > 0 else 0.0
            cur_wg = (u_g * gld_c[t]) / eq_c if eq_c > 0 else 0.0

            if static_only:
                if is_month and (t == warmup or abs(wb_base - cur_wb) > deadband or abs(wg_base - cur_wg) > deadband):
                    wb, wg = wb_base, wg_base
                else:
                    wb, wg = prev_wb, prev_wg
            elif use_convex:
                wb_tgt = wb_base * float(btc_gate[t])
                wg_tgt = wg_base if is_month else cur_wg
                wb, wg = _solve_convex_weights(
                    wb_tgt, wg_tgt, cur_wb, cur_wg, vb, vg, rho,
                    fee_side, convex_horizon_days, convex_risk_aversion,
                )
            else:
                wb = wb_base * float(btc_gate[t])
                wg = wg_base if is_month else prev_wg
                if abs(wb - cur_wb) <= deadband and (wb > 0 or cur_wb == 0):
                    wb = prev_wb
                if abs(wg - cur_wg) <= deadband and (wg > 0 or cur_wg == 0):
                    wg = prev_wg
        prev_wb, prev_wg = wb, wg
        cash, u_b, u_g, day_turn = _exec_rebalance(
            cash, u_b, u_g, wb, wg, btc_o[t + 1], gld_o[t + 1], fee_side,
        )
        turn += day_turn
        eq[t + 1] = cash + u_b * btc_c[t + 1] + u_g * gld_c[t + 1]
        gross_hist.append((u_b * btc_c[t + 1] + u_g * gld_c[t + 1]) / eq[t + 1] if eq[t + 1] > 0 else 0.0)

    rets = np.diff(eq) / np.maximum(eq[:-1], 1e-12)
    m = metrics_from_rets(rets, n - 1)
    yrs = max((n - 1) / 365.25, 0.1)
    m["eq"] = eq
    m["rets"] = rets
    m["avg_gross"] = float(np.mean(gross_hist) * 100.0)
    m["turn_yr"] = (turn / 10000.0) / yrs
    return m


def slice_oos(dates: list[str], rets: np.ndarray, start_yr: str = "2022") -> dict[str, float]:
    mask = np.array([d[:4] >= start_yr for d in dates[1:]])
    sub = rets[mask]
    m = metrics_from_rets(sub, len(sub))
    yearly: dict[str, float] = {}
    for yr in sorted({d[:4] for d in dates[1:] if d[:4] >= start_yr}):
        ym = np.array([d[:4] == yr for d in dates[1:]])
        yr_rets = rets[ym]
        yearly[yr] = float((np.prod(1.0 + yr_rets) - 1.0) * 100.0) if len(yr_rets) else 0.0
    m["worst_yr"] = min(yearly.values()) if yearly else 0.0
    m["yearly"] = yearly
    return m


def oos_circular_placebo(
    dates: list[str],
    btc_o: np.ndarray,
    btc_c: np.ndarray,
    gld_o: np.ndarray,
    gld_c: np.ndarray,
    gate: np.ndarray,
    vb: np.ndarray,
    vg: np.ndarray,
    corr: np.ndarray,
    obs_oos_sharpe: float,
    *,
    n_perm: int = 500,
    seed: int = 42,
    rt_cost_bps: float = 65.0,
) -> tuple[float, float]:
    oos_start = next(i for i, d in enumerate(dates) if d[:4] >= "2022")
    n_oos = len(dates) - oos_start
    rng = np.random.default_rng(seed)
    ge = 0
    pl_sharpes = []
    for sh in rng.integers(10, max(11, n_oos - 10), size=n_perm):
        g_sh = gate.copy()
        g_sh[oos_start:] = np.roll(gate[oos_start:], int(sh))
        sim = simulate_portfolio(
            dates, btc_o, btc_c, gld_o, gld_c, g_sh,
            vol_b=vb, vol_g=vg, corr_bg=corr, vol_target=0.15, rt_cost_bps=rt_cost_bps,
        )
        sh_oos = slice_oos(dates, sim["rets"], "2022")["sharpe"]
        pl_sharpes.append(sh_oos)
        if sh_oos >= obs_oos_sharpe:
            ge += 1
    return float(np.mean(pl_sharpes)), (ge + 1.0) / (n_perm + 1.0)


def circular_placebo_p(
    signal_mask: np.ndarray,
    bar_rets: np.ndarray,
    *,
    min_gap: int = 1,
    n_perm: int = 500,
    seed: int = 42,
) -> tuple[float, float, int]:
    """Non-overlapping mean return, circular-shift placebo p-value, and episode count."""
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
