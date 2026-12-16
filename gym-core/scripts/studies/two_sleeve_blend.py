"""Two-Sleeve Portfolio Blend: Sleeve A (H2A-MoreiraMuir-Cap1) + Sleeve B (14d Panel-Ridge Top-3)."""
from __future__ import annotations

import math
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

REPO_ROOT = Path(__file__).resolve().parents[3]
BINANCE_DIR = REPO_ROOT / "data" / "binance-public"
QUOTES_DB = REPO_ROOT / "data" / "live" / "multi_venue_quotes.sqlite3"
REPORT_PATH = REPO_ROOT / "evidence" / "h2a-studies" / "two-sleeve-blend.md"


def _daily_panel_ridge_returns(
    dates_panel: list[str],
    op: np.ndarray,
    cl: np.ndarray,
    x_panel: np.ndarray,
    cost_vec_bps: np.ndarray,
    horizon: int = 14,
) -> dict[str, float]:
    t_len, n_coins = op.shape
    fwd = np.full((t_len, n_coins), np.nan)
    fwd[:-horizon - 1] = op[horizon + 1 :] / np.maximum(op[1:-horizon], 1e-12) - 1.0
    y_rank = _cs_rank(fwd)
    fee_side = (cost_vec_bps / 2.0) / 10000.0

    daily_ret: dict[str, float] = {}
    prev_w = np.zeros(n_coins)
    for yr in OOS_YEARS:
        yr_days = [t for t, d in enumerate(dates_panel) if d[:4] == yr and t < t_len - 1]
        if not yr_days:
            continue
        tr_t = [t for t in range(65, yr_days[0] - horizon, horizon) if dates_panel[t][:4] < yr]
        if not tr_t:
            continue
        x_tr = np.vstack([x_panel[t] for t in tr_t])
        y_tr = np.concatenate([y_rank[t] for t in tr_t])
        mod = Ridge(alpha=300.0).fit(x_tr, y_tr)

        rebal_set = set(range(yr_days[0], yr_days[-1] + 1, horizon))
        cur_w = prev_w.copy()
        for t in yr_days:
            tc = 0.0
            if t in rebal_set:
                pr = mod.predict(x_panel[t])
                w_new = np.zeros(n_coins)
                w_new[np.argsort(pr)[-3:]] = 1.0 / 3.0
                tc = float(np.sum(np.abs(w_new - cur_w) * fee_side))
                cur_w = w_new
            r_step = cl[t + 1] / np.maximum(cl[t], 1e-12) - 1.0
            daily_ret[dates_panel[t + 1]] = float(np.sum(cur_w * r_step)) - tc
        prev_w = cur_w
    return daily_ret


def _block_p(rets: np.ndarray, obs_sr: float, n_boot: int = 400, block: int = 14) -> float:
    rng = np.random.default_rng(42)
    centered = rets - float(np.mean(rets))
    n = len(centered)
    beats = 0
    for _ in range(n_boot):
        starts = rng.integers(0, max(n - block, 1), size=(n // block) + 1)
        sample = np.concatenate([centered[s : s + block] for s in starts])[:n]
        sd = float(np.std(sample))
        sr_b = float(np.mean(sample)) / sd * math.sqrt(365.25) if sd > 1e-12 else 0.0
        if sr_b >= obs_sr:
            beats += 1
    return (beats + 1) / (n_boot + 1)


def _metrics_row(label: str, rets: np.ndarray, yrs_mask: list[np.ndarray]) -> str:
    m = metrics_from_rets(rets)
    worst = min((float(np.prod(1.0 + rets[msk]) - 1.0) * 100.0) for msk in yrs_mask if np.any(msk))
    p_val = _block_p(rets, m["sharpe"])
    return f"| `{label}` | `{m['cagr']:+.1f}%` | `{m['sharpe']:.2f}` | `{m['max_dd']:.1f}%` | `{worst:+.1f}%` | `{p_val:.3f}` |"


def main() -> None:
    btc_m = load_binance_ohlcv(BINANCE_DIR, "BTCUSDT")
    gld_m = load_binance_ohlcv(BINANCE_DIR, "PAXGUSDT")
    h_dates = sorted(set(btc_m) & set(gld_m))
    btc_o = np.array([btc_m[d][0] for d in h_dates])
    btc_c = np.array([btc_m[d][3] for d in h_dates])
    gld_o = np.array([gld_m[d][0] for d in h_dates])
    gld_c = np.array([gld_m[d][3] for d in h_dates])

    vb_cc, vg_cc, corr_cc = rolling_cc_vol_corr(btc_c, gld_c, 60)
    vb20, vg20, corr20 = rolling_cc_vol_corr(btc_c, gld_c, 20)
    gate = ma_gate(btc_c, 50)
    sim_base = simulate_portfolio(
        h_dates, btc_o, btc_c, gld_o, gld_c, gate,
        vol_b=vb_cc, vol_g=vg_cc, corr_bg=corr_cc, vol_target=0.15, rt_cost_bps=65.0,
    )
    sim_mm = simulate_portfolio(
        h_dates, btc_o, btc_c, gld_o, gld_c, gate,
        vol_b=(vb20 ** 2) / 0.15, vol_g=(vg20 ** 2) / 0.15, corr_bg=corr20, vol_target=0.15, rt_cost_bps=65.0,
    )
    s_base = {h_dates[i + 1]: float(sim_base["rets"][i]) for i in range(len(h_dates) - 1)}
    s_mm = {h_dates[i + 1]: float(sim_mm["rets"][i]) for i in range(len(h_dates) - 1)}

    p_dates, p_op, p_cl, p_dv = _build_panel_arrays(BINANCE_DIR)
    x_panel = _panel_features(p_cl, p_dv)
    costs = _load_nobitex_13coin_costs(QUOTES_DB)
    cost_vec = np.array([costs[s] for s in PANEL_COINS], dtype=float)
    s_panel = _daily_panel_ridge_returns(p_dates, p_op, p_cl, x_panel, cost_vec, horizon=14)

    oos_dates = sorted(d for d in (set(s_mm) & set(s_panel)) if "2022-01-01" <= d <= "2026-10-31")
    r_base = np.array([s_base[d] for d in oos_dates])
    r_mm = np.array([s_mm[d] for d in oos_dates])
    r_pan = np.array([s_panel[d] for d in oos_dates])
    yrs_mask = [np.array([d.startswith(y) for d in oos_dates]) for y in OOS_YEARS]

    r_rp = np.zeros(len(oos_dates))
    for i in range(len(oos_dates)):
        if i < 60:
            wa, wb = 0.70, 0.30
        else:
            sa = max(float(np.std(r_mm[i - 60 : i])), 1e-4)
            sb = max(float(np.std(r_pan[i - 60 : i])), 1e-4)
            wa = (1.0 / sa) / ((1.0 / sa) + (1.0 / sb))
            wb = 1.0 - wa
        r_rp[i] = wa * r_mm[i] + wb * r_pan[i]

    corr = float(np.corrcoef(r_mm, r_pan)[0, 1])
    lines = [
        "# Two-Sleeve Portfolio Blend: `H2A-MoreiraMuir-Cap1` + `14d Panel-Ridge Top-3`",
        "",
        f"**Generated (UTC):** `{datetime.now(UTC).isoformat(timespec='seconds').replace('+00:00', 'Z')}`",
        f"**OOS Evaluation Window:** `{oos_dates[0]}..{oos_dates[-1]}` (`{len(oos_dates)}` days, net of `65 bps` / live Nobitex L5 costs)",
        f"**Sleeve Daily Return Correlation:** `{corr:+.3f}`",
        "",
        "| Portfolio / Blend | OOS CAGR | OOS Sharpe | OOS MaxDD | Worst Yr | Placebo `p` |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
        _metrics_row("Baseline H2A (65 bps)", r_base, yrs_mask),
        _metrics_row("Sleeve A: H2A-MoreiraMuir-Cap1", r_mm, yrs_mask),
        _metrics_row("Sleeve B: Panel-Ridge 14d Top-3", r_pan, yrs_mask),
        _metrics_row("Blend 80% A / 20% B", 0.80 * r_mm + 0.20 * r_pan, yrs_mask),
        _metrics_row("Blend 70% A / 30% B", 0.70 * r_mm + 0.30 * r_pan, yrs_mask),
        _metrics_row("Blend 50% A / 50% B", 0.50 * r_mm + 0.50 * r_pan, yrs_mask),
        _metrics_row("Inverse-Vol Risk Parity (60d)", r_rp, yrs_mask),
    ]
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
