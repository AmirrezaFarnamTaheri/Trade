"""Roadmap E2: XAUT Local-Discount Tactical Overlay Inside H2A on Real Wallex Prices."""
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
MARKET_DB = REPO_ROOT / "data" / "live" / "market.db"
BINANCE_DIR = REPO_ROOT / "data" / "binance-public"
REPORT_PATH = REPO_ROOT / "evidence" / "h2a-studies" / "xaut-overlay-study.md"


def _sim_overlay(
    btc_c: np.ndarray,
    gld_c: np.ndarray,
    spread: np.ndarray,
    vb: np.ndarray,
    vg: np.ndarray,
    gate: np.ndarray,
    *,
    vol_target: float = 0.15,
    thr: float = 0.0,
    tilt: float = 0.0,
    mm_cap1: bool = False,
) -> tuple[np.ndarray, float]:
    n = len(btc_c) - 1
    rets = np.zeros(n)
    wb_cur = wg_cur = 0.0
    tot_turn = 0.0
    for i in range(n):
        if mm_cap1:
            sb = max((vb[i] ** 2) / vol_target, 1e-4)
            sg = max((vg[i] ** 2) / vol_target, 1e-4)
        else:
            sb, sg = max(vb[i], 1e-4), max(vg[i], 1e-4)
        wb = (vol_target / sb) if gate[i] else 0.0
        wg = vol_target / sg
        if tilt > 0.0:
            if spread[i] <= -thr:
                wg += tilt
            elif spread[i] >= thr:
                wg = max(0.0, wg - tilt)
        tot = wb + wg
        if tot > 1.0:
            wb, wg = wb / tot, wg / tot
        dw_b, dw_g = abs(wb - wb_cur), abs(wg - wg_cur)
        tot_turn += dw_b + dw_g
        cost = dw_b * (65.0 / 20000.0) + dw_g * (55.0 / 20000.0)
        rb = btc_c[i + 1] / btc_c[i] - 1.0
        rg = gld_c[i + 1] / gld_c[i] - 1.0
        rets[i] = wb * rb + wg * rg - cost
        wb_cur = wb * (1.0 + rb) / max(1.0 + rets[i], 0.1)
        wg_cur = wg * (1.0 + rg) / max(1.0 + rets[i], 0.1)
    return rets, tot_turn * (365.25 / max(n, 1))


def main() -> None:
    with closing(sqlite3.connect(f"file:{MARKET_DB}?mode=ro", uri=True)) as con:
        w_btc = load_wallex_ohlcv(con, "BTCUSDT")
        w_xaut = load_wallex_ohlcv(con, "XAUTUSDT")
    b_paxg = load_binance_ohlcv(BINANCE_DIR, "PAXGUSDT")
    dates = sorted(set(w_btc) & set(w_xaut) & set(b_paxg))

    bo = np.array([w_btc[d][0] for d in dates])
    bc = np.array([w_btc[d][3] for d in dates])
    xo = np.array([w_xaut[d][0] for d in dates])
    xc = np.array([w_xaut[d][3] for d in dates])
    pc = np.array([b_paxg[d][3] for d in dates])
    spread = np.log(xc / pc)

    vb60, vg60, corr60 = rolling_cc_vol_corr(bc, xc, 60)
    vb20, vg20, _ = rolling_cc_vol_corr(bc, xc, 20)
    gate = ma_gate(bc, 50)
    sim_ref = simulate_portfolio(dates, bo, bc, xo, xc, gate, vol_b=vb60, vol_g=vg60, corr_bg=corr60, vol_target=0.15, rt_cost_bps=65.0)
    m_ref = metrics_from_rets(sim_ref["rets"])

    lines = [
        "# Roadmap E2: XAUT Local-Discount Overlay Inside H2A (Real Wallex Prices)",
        "",
        f"**Generated (UTC):** `{datetime.now(UTC).isoformat(timespec='seconds').replace('+00:00', 'Z')}`",
        f"**Aligned Sample:** `{dates[0]}..{dates[-1]}` (`{len(dates)}` days; Wallex BTC `65 bps` RT, Wallex XAUT `55 bps` RT)",
        f"**Reference `simulate_portfolio` H2A (65 bps):** CAGR `{m_ref['cagr']:+.1f}%`, Sharpe `{m_ref['sharpe']:.2f}`, MaxDD `{m_ref['max_dd']:.1f}%`",
        "",
        "| Variant | CAGR | Sharpe | Sharpe Delta | MaxDD | Turnover/yr | Placebo `p` |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    r_base, t_base = _sim_overlay(bc, xc, spread, vb60, vg60, gate)
    sr_base = metrics_from_rets(r_base)["sharpe"]
    for label, vb, vg, mm, thr, tilt in [
        ("H2A Base (0% tilt)", vb60, vg60, False, 0.0, 0.0),
        ("H2A + XAUT Tilt (+-10% @ 1.0%)", vb60, vg60, False, 0.010, 0.10),
        ("H2A + XAUT Tilt (+-10% @ 1.5%)", vb60, vg60, False, 0.015, 0.10),
        ("H2A + XAUT Tilt (+-20% @ 1.5%)", vb60, vg60, False, 0.015, 0.20),
        ("H2A + XAUT Tilt (+-20% @ 2.0%)", vb60, vg60, False, 0.020, 0.20),
        ("H2A-MM-Cap1 Base (0% tilt)", vb20, vg20, True, 0.0, 0.0),
        ("H2A-MM-Cap1 + Tilt (+-10% @ 1.5%)", vb20, vg20, True, 0.015, 0.10),
        ("H2A-MM-Cap1 + Tilt (+-20% @ 2.0%)", vb20, vg20, True, 0.020, 0.20),
    ]:
        rets, turn = _sim_overlay(bc, xc, spread, vb, vg, gate, thr=thr, tilt=tilt, mm_cap1=mm)
        m = metrics_from_rets(rets)
        p = _block_p(rets, m["sharpe"])
        lines.append(
            f"| `{label}` | `{m['cagr']:+.1f}%` | `{m['sharpe']:.2f}` | "
            f"`{m['sharpe']-sr_base:+.2f}` | `{m['max_dd']:.1f}%` | `{turn:.1f}x` | `{p:.3f}` |",
        )
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
