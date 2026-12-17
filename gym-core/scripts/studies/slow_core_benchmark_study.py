"""Roadmap E1 & E6: Slow-Core Quarterly/Monthly Passive Benchmarks & Commodity Tokens (SLVON/USOON)."""
from __future__ import annotations

import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

if __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from gym.research.studies.backtest import (
    ma_gate,
    metrics_from_rets,
    rolling_cc_vol_corr,
    simulate_portfolio,
)
from gym.research.studies.loaders import load_binance_ohlcv, load_wallex_ohlcv
from scripts.studies.two_sleeve_blend import _block_p

REPO_ROOT = Path(__file__).resolve().parents[3]
BINANCE_DIR = REPO_ROOT / "data" / "binance-public"
MARKET_DB = REPO_ROOT / "data" / "live" / "market.db"
REPORT_PATH = REPO_ROOT / "evidence" / "h2a-studies" / "slow-core-benchmark-study.md"


def _sim_fixed_basket(
    closes: np.ndarray,
    weights: np.ndarray,
    rt_bps: np.ndarray,
    rebal_days: int,
) -> tuple[np.ndarray, float]:
    n, k = closes.shape[0] - 1, closes.shape[1]
    rets = np.zeros(n)
    cur_w = np.zeros(k)
    tot_turn = 0.0
    for i in range(n):
        if i % rebal_days == 0:
            dw = np.abs(weights - cur_w)
            tot_turn += float(np.sum(dw))
            t_cost = float(np.sum(dw * (rt_bps / 20000.0)))
            cur_w = weights.copy()
        else:
            t_cost = 0.0
        r_step = closes[i + 1] / closes[i] - 1.0
        r_port = float(np.sum(cur_w * r_step)) - t_cost
        rets[i] = r_port
        cur_w = cur_w * (1.0 + r_step) / max(1.0 + r_port, 0.1)
    return rets, tot_turn * (365.25 / max(n, 1))


def _row(label: str, rets: np.ndarray, yrs: list[np.ndarray], turn: float) -> str:
    m = metrics_from_rets(rets)
    worst = min((float(np.prod(1.0 + rets[mk]) - 1.0) * 100.0) for mk in yrs if mk.any()) if yrs else 0.0
    p = _block_p(rets, m["sharpe"])
    return f"| `{label}` | `{m['cagr']:+.1f}%` | `{m['sharpe']:.2f}` | `{m['max_dd']:.1f}%` | `{worst:+.1f}%` | `{turn:.2f}x` | `{p:.3f}` |"


def main() -> None:
    btc = load_binance_ohlcv(BINANCE_DIR, "BTCUSDT")
    gld = load_binance_ohlcv(BINANCE_DIR, "PAXGUSDT")
    dates = sorted(set(btc) & set(gld))
    bo = np.array([btc[d][0] for d in dates])
    bc = np.array([btc[d][3] for d in dates])
    go = np.array([gld[d][0] for d in dates])
    gc = np.array([gld[d][3] for d in dates])
    oos_idx = np.array(["2022-01-01" <= d <= "2026-10-31" for d in dates[1:]])
    oos_dates = [d for d in dates[1:] if "2022-01-01" <= d <= "2026-10-31"]
    yrs = [np.array([d.startswith(y) for d in oos_dates]) for y in ("2022", "2023", "2024", "2025", "2026")]

    vb, vg, corr = rolling_cc_vol_corr(bc, gc, 60)
    gate = ma_gate(bc, 50)
    h2a = simulate_portfolio(dates, bo, bc, go, gc, gate, vol_b=vb, vol_g=vg, corr_bg=corr, vol_target=0.15, rt_cost_bps=65.0)
    r_h2a = h2a["rets"][oos_idx]

    cl_2 = np.column_stack([bc, gc])
    costs_2 = np.array([65.0, 55.0])
    lines = [
        "# Roadmap E1 & E6: Slow-Core Passive Benchmarks & Commodity Tokens (`SLVON` / `USOON`)",
        "",
        f"**Generated (UTC):** `{datetime.now(UTC).isoformat(timespec='seconds').replace('+00:00', 'Z')}`",
        "",
        f"## 1. 5-Year OOS Slow-Core Passive vs `Baseline H2A` (`{oos_dates[0]}..{oos_dates[-1]}`, `{len(oos_dates)}` days)",
        "",
        "| Portfolio | OOS CAGR | OOS Sharpe | OOS MaxDD | Worst Yr | Turnover/yr | Placebo `p` |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        _row("Baseline H2A (1.0x Spot, 65 bps)", r_h2a, yrs, h2a["turn_yr"]),
    ]
    for label, w, reb in [
        ("100% BTC Buy & Hold", np.array([1.0, 0.0]), 9999),
        ("100% Gold (PAXG) Buy & Hold", np.array([0.0, 1.0]), 9999),
        ("50/50 BTC/Gold Quarterly (90d)", np.array([0.50, 0.50]), 90),
        ("30/50/20 BTC/Gold/Cash Quarterly", np.array([0.30, 0.50]), 90),
        ("20/60/20 BTC/Gold/Cash Quarterly", np.array([0.20, 0.60]), 90),
        ("30/50/20 BTC/Gold/Cash Monthly (30d)", np.array([0.30, 0.50]), 30),
    ]:
        r_p, turn = _sim_fixed_basket(cl_2, w, costs_2, reb)
        lines.append(_row(label, r_p[oos_idx], yrs, turn))

    # Window 2: Real Wallex BTC + XAUT + SLVON + USOON
    with closing(sqlite3.connect(f"file:{MARKET_DB}?mode=ro", uri=True)) as con:
        wb = load_wallex_ohlcv(con, "BTCUSDT")
        wx = load_wallex_ohlcv(con, "XAUTUSDT")
        ws = load_wallex_ohlcv(con, "SLVONUSDT")
        wu = load_wallex_ohlcv(con, "USOONUSDT")
    c_dates = sorted(set(wb) & set(wx) & set(ws) & set(wu))
    lines.extend(["", f"## 2. Real Wallex Commodity Basket (`SLVON` `167 bps` RT, `USOON` `159 bps` RT, `{len(c_dates)}` common days)"])
    if len(c_dates) >= 30:
        cl_4 = np.column_stack([
            [wb[d][3] for d in c_dates],
            [wx[d][3] for d in c_dates],
            [ws[d][3] for d in c_dates],
            [wu[d][3] for d in c_dates],
        ])
        costs_4 = np.array([65.0, 55.0, 167.0, 159.0])
        lines.extend([
            f"_Aligned span: `{c_dates[0]}..{c_dates[-1]}`_",
            "",
            "| Basket (Quarterly 90d Rebalance) | CAGR | Sharpe | MaxDD | Turnover/yr |",
            "| --- | ---: | ---: | ---: | ---: |",
        ])
        for label, w in [
            ("50/50 BTC/XAUT", np.array([0.50, 0.50, 0.0, 0.0])),
            ("30/50/20 BTC/XAUT/Cash", np.array([0.30, 0.50, 0.0, 0.0])),
            ("30/35/15/20 BTC/XAUT/SLVON/Cash", np.array([0.30, 0.35, 0.15, 0.0])),
            ("30/35/10/10/15 BTC/XAUT/SLVON/USOON/Cash", np.array([0.30, 0.35, 0.10, 0.10])),
        ]:
            rc, tc = _sim_fixed_basket(cl_4, w, costs_4, 90)
            mc = metrics_from_rets(rc)
            lines.append(f"| `{label}` | `{mc['cagr']:+.1f}%` | `{mc['sharpe']:.2f}` | `{mc['max_dd']:.1f}%` | `{tc:.2f}x` |")
    else:
        lines.append(f"_Insufficient common Wallex daily candles (`{len(c_dates)}` days) to evaluate quarterly commodity rebalance._")

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
