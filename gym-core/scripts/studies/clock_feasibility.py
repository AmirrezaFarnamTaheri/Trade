"""Two-curve clock-feasibility analysis across Wallex and Nobitex executable data.

Computes for each (venue, symbol, clock):
1. Curve 1 — 100% Perfect-Foresight DP Ceiling (long/flat, compulsory flat finish,
   exact received-asset fee convention) for both Taker (real bid/ask) and
   Optimistic Maker (mid fill at maker fee, zero adverse selection).
2. Curve 2 — Corrupted / Realistic-Skill Optimal-Hysteresis Oracle (25 MC seeds,
   s_t = IC * z_t + sqrt(1 - IC^2) * eps_t):
   - Zero-drift active timing excess (mu = 0, detrended returns) to prevent
     passive bull/FX drift from disguising holding as timing skill.
   - Raw total return at IC in {0.03, 0.05, 0.10, 0.20} (taker) and IC=0.10 (maker).

Reads data/live/market.db (via indexed book_top & venue_candles views) and
data/live/multi_venue_quotes.sqlite3 strictly read-only.
"""
from __future__ import annotations

import argparse
import math
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MARKET_DB = REPO_ROOT / "data" / "live" / "market.db"
DEFAULT_MULTI_DB = REPO_ROOT / "data" / "live" / "multi_venue_quotes.sqlite3"
DEFAULT_OUT = REPO_ROOT / "evidence" / "h2a-studies" / "clock-feasibility-bound.md"

CLOCKS_LIVE: tuple[tuple[str, int], ...] = (
    ("1min", 60),
    ("3min", 180),
    ("5min", 300),
    ("15min", 900),
    ("30min", 1800),
    ("1h", 3600),
    ("2h", 7200),
    ("4h", 14400),
    ("6h", 21600),
    ("12h", 43200),
    ("1d", 86400),
)

CLOCKS_MULTIYEAR: tuple[tuple[str, int], ...] = (
    ("1h", 3600),
    ("2h", 7200),
    ("4h", 14400),
    ("6h", 21600),
    ("12h", 43200),
    ("1d", 86400),
    ("3d", 259200),
    ("7d", 604800),
)

WALLEX_LIVE_SYMS: tuple[tuple[str, str, float, float], ...] = (
    ("BTCUSDT", "USDT", 0.0013, 0.0010),
    ("ETHUSDT", "USDT", 0.0013, 0.0010),
    ("SOLUSDT", "USDT", 0.0013, 0.0010),
    ("XAUTUSDT", "USDT", 0.0013, 0.0010),
    ("BTCTMN", "TMN", 0.0030, 0.0025),
    ("ETHTMN", "TMN", 0.0030, 0.0025),
    ("XAUTTMN", "TMN", 0.0030, 0.0025),
    ("USDTTMN", "TMN", 0.0030, 0.0025),
)

NOBITEX_LIVE_SYMS: tuple[tuple[str, str, float, float], ...] = (
    ("BTCUSDT", "USDT", 0.00091, 0.00070),
    ("ETHUSDT", "USDT", 0.00091, 0.00070),
    ("SOLUSDT", "USDT", 0.00091, 0.00070),
    ("XAUTUSDT", "USDT", 0.00091, 0.00070),
    ("USDTTMN", "TMN", 0.00175, 0.00140),
)

WALLEX_MULTIYEAR_SYMS: tuple[tuple[str, str, float, float], ...] = (
    ("BTCUSDT", "USDT", 0.0013, 0.0010),
    ("ETHUSDT", "USDT", 0.0013, 0.0010),
    ("SOLUSDT", "USDT", 0.0013, 0.0010),
    ("XAUTUSDT", "USDT", 0.0013, 0.0010),
    ("BTCTMN", "TMN", 0.0030, 0.0025),
    ("USDTTMN", "TMN", 0.0030, 0.0025),
)


def _parse_iso_epoch(ts: str) -> int:
    return int(datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp())


def _resample_last(
    ts_sec: np.ndarray, bids: np.ndarray, asks: np.ndarray, step_sec: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    buckets = ts_sec // step_sec
    change = np.empty(len(buckets), dtype=bool)
    change[:-1] = buckets[:-1] != buckets[1:]
    change[-1] = True
    idx = np.nonzero(change)[0]
    return buckets[idx] * step_sec, bids[idx], asks[idx]


def dp_oracle_long_flat(bids: np.ndarray, asks: np.ndarray, fee_rate: float) -> tuple[float, int]:
    """Exact O(N) DP max terminal return (%) for long/flat with compulsory flat finish."""
    cash = 1.0
    cash_tr = 0
    base = 0.0
    base_tr = 0
    one_m_f = 1.0 - fee_rate
    for b, a in zip(bids, asks, strict=True):
        cand_base, cand_btr = base, base_tr
        buy_base = (cash / a) * one_m_f
        if buy_base > cand_base:
            cand_base, cand_btr = buy_base, cash_tr + 1
        cand_cash, cand_ctr = cash, cash_tr
        sell_cash = base * b * one_m_f
        if sell_cash > cand_cash:
            cand_cash, cand_ctr = sell_cash, base_tr + 1
        cash, cash_tr = cand_cash, cand_ctr
        base, base_tr = cand_base, cand_btr
    return (cash - 1.0) * 100.0, cash_tr // 2


def _simulate_hysteresis_mc(
    bids: np.ndarray,
    asks: np.ndarray,
    fee_rate: float,
    ics: tuple[float, ...],
    *,
    detrend: bool,
    n_seeds: int = 25,
) -> dict[float, tuple[float, float]]:
    """Optimal-hysteresis noisy oracle returning {ic: (mean_return_pct, mean_round_trips)}."""
    mids = 0.5 * (bids + asks)
    n = len(mids)
    if n < 30:
        return {ic: (float("nan"), 0.0) for ic in ics}

    fwd_r = np.log(mids[1:] / mids[:-1])
    mu = float(np.mean(fwd_r))
    sd = float(np.std(fwd_r))
    if sd <= 1e-12:
        return {ic: (0.0, 0.0) for ic in ics}

    z = (fwd_r - mu) / sd
    if detrend:
        spread_ratios = (asks - bids) / mids
        d_mids = np.empty(n, dtype=np.float64)
        d_mids[0] = mids[0]
        d_mids[1:] = d_mids[0] * np.exp(np.cumsum(fwd_r - mu))
        exec_b = d_mids * (1.0 - 0.5 * spread_ratios)
        exec_a = d_mids * (1.0 + 0.5 * spread_ratios)
        mu_pred = 0.0
    else:
        exec_b, exec_a = bids, asks
        mu_pred = mu

    med_spread = float(np.median((exec_a - exec_b) / (0.5 * (exec_b + exec_a))))
    half_cost = 0.5 * (med_spread + 2.0 * fee_rate)
    one_m_f = 1.0 - fee_rate

    out: dict[float, tuple[float, float]] = {}
    for ic in ics:
        rng = np.random.default_rng(42 + int(ic * 1000))
        noise_scale = math.sqrt(max(0.0, 1.0 - ic * ic))
        rets, rts = [], []
        for _ in range(n_seeds):
            s = ic * z + noise_scale * rng.standard_normal(len(z))
            exp_r = mu_pred + ic * sd * s
            cash, base, holding, n_rt = 1.0, 0.0, False, 0
            for i in range(n - 1):
                if not holding and exp_r[i] > half_cost:
                    base = (cash / exec_a[i]) * one_m_f
                    cash, holding = 0.0, True
                elif holding and exp_r[i] < -half_cost:
                    cash = base * exec_b[i] * one_m_f
                    base, holding = 0.0, False
                    n_rt += 1
            if holding:
                cash = base * exec_b[-1] * one_m_f
                n_rt += 1
            rets.append((cash - 1.0) * 100.0)
            rts.append(n_rt)
        out[ic] = (float(np.mean(rets)), float(np.mean(rts)))
    return out


def _fmt_pct(val: float, *, annualize_yrs: float | None = None) -> str:
    if math.isnan(val):
        return "n/a"
    if annualize_yrs is not None:
        if val <= -99.9:
            return "-100.0%"
        ann = ((1.0 + val / 100.0) ** (1.0 / annualize_yrs) - 1.0) * 100.0
        return f"{ann:+.1f}%"
    return f"{val:+.2f}%"


def _analyze_live_series(
    label: str,
    sym: str,
    quote: str,
    taker_f: float,
    maker_f: float,
    ts_arr: np.ndarray,
    b_arr: np.ndarray,
    a_arr: np.ndarray,
) -> list[str]:
    mid_all = 0.5 * (b_arr + a_arr)
    med_sp = float(np.median((a_arr - b_arr) / mid_all) * 10000.0)
    rt_taker = med_sp + 20000.0 * taker_f
    days = (ts_arr[-1] - ts_arr[0]) / 86400.0
    bh = (b_arr[-1] / a_arr[0] - 1.0) * 100.0
    lines = [
        f"### {label} `{sym}` ({quote})",
        f"- Span: `{days:.1f}d` (`{len(ts_arr):,}` quotes) · Median spread: `{med_sp:.1f} bps` · "
        f"RT taker cost: `{rt_taker:.1f} bps` · Buy & Hold: `{bh:+.1f}%`",
        "",
        "| Clock | Bars | σ_bar (bps) | Cost/σ | DP Taker | DP Maker | Detrended IC=0.05 | Detrended IC=0.10 | Raw IC=0.05 | Raw IC=0.10 | Raw Maker IC=0.10 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for cname, step in CLOCKS_LIVE:
        _, rb, ra = _resample_last(ts_arr, b_arr, a_arr, step)
        if len(rb) < 20:
            continue
        rmid = 0.5 * (rb + ra)
        bar_sd = float(np.std(np.log(rmid[1:] / rmid[:-1])) * 10000.0)
        sp_clock = float(np.median((ra - rb) / rmid) * 10000.0)
        cost_sd = (sp_clock + 20000.0 * taker_f) / bar_sd if bar_sd > 0 else 999.0
        dp_tk, _ = dp_oracle_long_flat(rb, ra, taker_f)
        dp_mk, _ = dp_oracle_long_flat(rmid, rmid, maker_f)
        dt_tk = _simulate_hysteresis_mc(rb, ra, taker_f, (0.05, 0.10), detrend=True)
        raw_tk = _simulate_hysteresis_mc(rb, ra, taker_f, (0.05, 0.10), detrend=False)
        raw_mk = _simulate_hysteresis_mc(rmid, rmid, maker_f, (0.10,), detrend=False)
        lines.append(
            f"| `{cname}` | {len(rb)} | {bar_sd:.1f} | {cost_sd:.2f} | "
            f"{_fmt_pct(dp_tk)} | {_fmt_pct(dp_mk)} | "
            f"{_fmt_pct(dt_tk[0.05][0])} | {_fmt_pct(dt_tk[0.10][0])} | "
            f"{_fmt_pct(raw_tk[0.05][0])} | {_fmt_pct(raw_tk[0.10][0])} | {_fmt_pct(raw_mk[0.10][0])} |"
        )
    lines.append("")
    return lines


def _analyze_multiyear_symbol(
    con: sqlite3.Connection,
    sym: str,
    quote: str,
    taker_f: float,
    maker_f: float,
    med_sp_bps: float,
) -> list[str]:
    rows = con.execute(
        "SELECT t, c FROM venue_candles WHERE instrument_id=? AND resolution='1h' AND c IS NOT NULL ORDER BY t",
        ("wallex:" + sym,),
    ).fetchall()
    ts_list, c_list = [], []
    for t_str, c_val in rows:
        fc = float(c_val)
        if fc > 0:
            ts_list.append(_parse_iso_epoch(t_str))
            c_list.append(fc)
    ts_arr = np.array(ts_list, dtype=np.int64)
    c_arr = np.array(c_list, dtype=np.float64)
    half_sp = (med_sp_bps / 2.0) / 10000.0
    days = (ts_arr[-1] - ts_arr[0]) / 86400.0
    yrs = max(days / 365.25, 0.1)
    rt_taker = med_sp_bps + 20000.0 * taker_f

    lines = [
        f"### Wallex Multi-Year `{sym}` ({quote})",
        f"- Span: `{days:.0f}d` (`{len(c_arr):,}` 1h bars) · Empirical median spread: `{med_sp_bps:.1f} bps` · RT taker cost: `{rt_taker:.1f} bps`",
        "",
        "| Clock | Bars | σ_bar (bps) | Cost/σ | DP Taker (CAGR) | Detrended IC=0.03 (CAGR) | Detrended IC=0.05 (CAGR) | Detrended IC=0.10 (CAGR) | Raw IC=0.05 (CAGR) | Raw IC=0.10 (CAGR) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    b_all = c_arr * (1.0 - half_sp)
    a_all = c_arr * (1.0 + half_sp)
    for cname, step in CLOCKS_MULTIYEAR:
        _, rb, ra = _resample_last(ts_arr, b_all, a_all, step)
        if len(rb) < 40:
            continue
        rmid = 0.5 * (rb + ra)
        bar_sd = float(np.std(np.log(rmid[1:] / rmid[:-1])) * 10000.0)
        cost_sd = rt_taker / bar_sd if bar_sd > 0 else 999.0
        dp_tk, _ = dp_oracle_long_flat(rb, ra, taker_f)
        dt_tk = _simulate_hysteresis_mc(rb, ra, taker_f, (0.03, 0.05, 0.10), detrend=True)
        raw_tk = _simulate_hysteresis_mc(rb, ra, taker_f, (0.05, 0.10), detrend=False)
        lines.append(
            f"| `{cname}` | {len(rb)} | {bar_sd:.1f} | {cost_sd:.2f} | "
            f"{_fmt_pct(dp_tk, annualize_yrs=yrs)} | "
            f"{_fmt_pct(dt_tk[0.03][0], annualize_yrs=yrs)} | "
            f"{_fmt_pct(dt_tk[0.05][0], annualize_yrs=yrs)} | "
            f"{_fmt_pct(dt_tk[0.10][0], annualize_yrs=yrs)} | "
            f"{_fmt_pct(raw_tk[0.05][0], annualize_yrs=yrs)} | "
            f"{_fmt_pct(raw_tk[0.10][0], annualize_yrs=yrs)} |"
        )
    lines.append("")
    return lines


def run_study(market_db: Path, multi_db: Path, out_path: Path) -> None:
    lines: list[str] = [
        "# Clock-Feasibility Upper Bound & Retired-Clock Tombstone",
        "",
        f"**Generated (UTC):** `{datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}`",
        "",
        "## Decision & Retired-Clock Tombstone",
        "",
        "- **Trimmed feasible signal search space:** `4h`, `6h`, `12h`, `1day` (`FEASIBLE_SIGNAL_RESOLUTIONS`).",
        "- **Retired infeasible signal clocks (`< 4h`):** `1min`, `3min`, `5min`, `15min`, `30min`, `1h`, `2h` (`RETIRED_SIGNAL_RESOLUTIONS`).",
        "- **Why `< 4h` is ruled out:**",
        "  - While a `100%` perfect-foresight DP oracle (`IC = 1.0`) appears profitable down to `1min` by cherry-picking rare jumps, realistic signal skill (`IC <= 0.05`, or even `IC = 0.10` on Wallex taker and optimistic zero-spread maker `<= 30min`) loses or sits flat in cash once Wallex spreads (`18–33 bps`) + L1 fees (`20–26 bps` USDT / `50–60 bps` TMN) or Nobitex `-30%` fees (`18.2 bps` USDT / `35 bps` TMN) are paid.",
        "  - On **detrended returns** (`mu = 0`, separating active timing skill from passive BTC/Toman inflation drift), clocks below `4h` produce `<= 0%` active timing return across Wallex and Nobitex.",
        "  - **Primary realistic-IC (`0.03–0.05`) zone on Wallex:** `12h` and `1day+`; **4h** is retained as the conservative floor for multi-venue / maker / higher-IC studies.",
        "- **Preservation rule:** Raw `1m` candles and L1/L5 `book_top` quotes remain preserved in `market.db` and `raw/` because slow (`>= 4h`) strategies still require sub-minute quotes for realistic execution, markouts, and depth checks. `gym-core/docs/trial-log.md` remains untouched.",
        "",
        "---",
        "",
        "## 1. Wallex Live Executable Quotes (`book_top`)",
        "",
    ]

    con_m = sqlite3.connect(f"file:{market_db}?mode=ro", uri=True)
    wallex_spreads: dict[str, float] = {}
    try:
        for sym, quote, taker_f, maker_f in WALLEX_LIVE_SYMS:
            rows = con_m.execute(
                "SELECT ts_avail, bid, ask FROM book_top WHERE instrument_id=? AND bid IS NOT NULL AND ask IS NOT NULL ORDER BY ts_avail",
                ("wallex:" + sym,),
            ).fetchall()
            ts_l, b_l, a_l = [], [], []
            for ts_s, b_s, a_s in rows:
                fb, fa = float(b_s), float(a_s)
                if fb > 0 and fa >= fb:
                    ts_l.append(_parse_iso_epoch(ts_s))
                    b_l.append(fb)
                    a_l.append(fa)
            ts_arr = np.array(ts_l, dtype=np.int64)
            b_arr = np.array(b_l, dtype=np.float64)
            a_arr = np.array(a_l, dtype=np.float64)
            wallex_spreads[sym] = float(np.median((a_arr - b_arr) / (0.5 * (b_arr + a_arr))) * 10000.0)
            lines.extend(_analyze_live_series("Wallex Live", sym, quote, taker_f, maker_f, ts_arr, b_arr, a_arr))

        lines.extend(["---", "", "## 2. Nobitex Live Executable Quotes (`-30%` Fee Tier)", ""])
        if multi_db.exists():
            con_n = sqlite3.connect(f"file:{multi_db}?mode=ro", uri=True)
            try:
                for sym, quote, taker_f, maker_f in NOBITEX_LIVE_SYMS:
                    rows = con_n.execute(
                        "SELECT ts_avail, bid, ask FROM venue_quotes WHERE venue='nobitex' AND symbol=? AND bid>0 AND ask>=bid ORDER BY ts_avail",
                        (sym,),
                    ).fetchall()
                    if len(rows) < 100:
                        continue
                    ts_arr = np.array([_parse_iso_epoch(r[0]) for r in rows], dtype=np.int64)
                    b_arr = np.array([float(r[1]) for r in rows], dtype=np.float64)
                    a_arr = np.array([float(r[2]) for r in rows], dtype=np.float64)
                    lines.extend(_analyze_live_series("Nobitex Live", sym, quote, taker_f, maker_f, ts_arr, b_arr, a_arr))
            finally:
                con_n.close()

        lines.extend(["---", "", "## 3. Wallex Multi-Year Slow Clocks (`1h` Candles + Empirical Median Spread)", ""])
        for sym, quote, taker_f, maker_f in WALLEX_MULTIYEAR_SYMS:
            lines.extend(_analyze_multiyear_symbol(con_m, sym, quote, taker_f, maker_f, wallex_spreads.get(sym, 20.0)))
    finally:
        con_m.close()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--market-db", type=Path, default=DEFAULT_MARKET_DB)
    parser.add_argument("--multi-db", type=Path, default=DEFAULT_MULTI_DB)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    run_study(args.market_db, args.multi_db, args.out)
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
