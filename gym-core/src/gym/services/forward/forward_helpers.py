"""Shared helpers for live prospective forward journals and the research dashboard."""
from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from decimal import Decimal
from statistics import median

import numpy as np

from ...adapters.candle_reader import candle_instrument
from ...adapters.market_history import CATALOG
from ...domain.async_covariance import coarse_bar_shrunk_covariance_aligned
from ...domain.convex_optimizer import (
    OptimizationProblem,
    solve_convex_portfolio,
)
from ...domain.forecasts.expected_return import score_to_gross_return
from ...domain.meta_gateway import (
    AdaptiveVoteGateway,
    LogisticVetoGateway,
    evaluate_shadow_veto,
    extract_gateway_features,
)
from ...domain.model import dec, iso
from ...domain.paper_ledger import SelfFinancingLedger
from ...domain.portfolio_diagnostics import portfolio_metrics
from ...domain.strategies.forward_signals import (
    compute_cross_sectional_2h_context,
    simulate_episode_path_pnl,
)
from ...domain.strategy_sleeves import SleeveSignal
from ...domain.timeframe_panel import BarPoint

COHORT_SYMBOLS = (
    "BTCUSDT",
    "ETHUSDT",
    "SOLUSDT",
    "XRPUSDT",
    "BNBUSDT",
    "DOGEUSDT",
    "LTCUSDT",
    "BCHUSDT",
    "TRXUSDT",
    "ADAUSDT",
    "LINKUSDT",
    "AAVEUSDT",
    "XAUTUSDT",
)
STRESS_REPLAY_START = datetime(2025, 11, 24, 0, 0, tzinfo=UTC)


def displayed_depth_usdt(connection, symbol: str, *, as_of: datetime) -> Decimal:
    """Read the latest qualifying Wallex top as of the journal's decision time."""
    key = candle_instrument(connection, symbol)
    if key is None or not connection.execute(
        "SELECT 1 FROM sqlite_schema WHERE name='book_top' AND type IN ('table','view')",
    ).fetchone():
        return Decimal("0")
    instrument = key[0]
    clause = ("WHERE instrument_id=? AND ts_avail<=? AND bid IS NOT NULL AND ask IS NOT NULL "
              "ORDER BY ts_avail DESC,rowid DESC LIMIT 1")
    columns = "ts_avail,bid,ask,bid_qty,ask_qty,depth"
    parameters = (instrument, iso(as_of))
    row = connection.execute(f"SELECT {columns} FROM main.book_top {clause}", parameters).fetchone()
    if connection.execute(
        "SELECT 1 FROM sqlite_schema WHERE name=? AND type='table'", (CATALOG,),
    ).fetchone():
        archived_until, = connection.execute(
            f"SELECT max(ends_at) FROM {CATALOG} WHERE table_name='book_top' AND instrument_id=?",
            (instrument,),
        ).fetchone()
        if archived_until and (row is None or row[0] < archived_until):
            row = connection.execute(f"SELECT {columns} FROM book_top {clause}", parameters).fetchone()
    if not row:
        return Decimal("0")
    _, bid, ask, bq, aq, depth_raw = row
    if depth_raw:
        try:
            depth = json.loads(depth_raw)
            if isinstance(depth, list) and len(depth) == 2 and depth[0] and depth[1]:
                values = [sum((dec(price) * dec(qty) for price, qty in side), Decimal(0)) for side in depth]
                return min(values).quantize(Decimal("0.01"))
        except (ValueError, TypeError, ArithmeticError):
            pass
    mid = (dec(bid) + dec(ask)) / Decimal(2)
    return (mid * min(dec(bq or "0"), dec(aq or "0"))).quantize(Decimal("0.01"))


def _daily_returns_map(nav_by_date: dict[str, float]) -> dict[str, float]:
    dates = sorted(nav_by_date)
    return {
        dates[i]: (nav_by_date[dates[i]] / nav_by_date[dates[i - 1]] - 1.0)
        for i in range(1, len(dates))
        if nav_by_date[dates[i - 1]] > 0
    }


daily_returns_map = _daily_returns_map


def _sleeve_score(sig: SleeveSignal, mode: str, vote_gw: AdaptiveVoteGateway | None = None) -> float:
    if mode == "FIXED_S1":
        return float(sig.s1_trend or 0.0)
    if mode == "DROP_S1":
        parts = [v for v in (sig.s2_residual_mom, sig.s5_defensive_gold) if v is not None]
        return sum(parts) / len(parts) if parts else 0.0
    if mode == "DROP_S2":
        parts = [v for v in (sig.s1_trend, sig.s5_defensive_gold) if v is not None]
        return sum(parts) / len(parts) if parts else 0.0
    if mode == "DROP_S5":
        parts = [v for v in (sig.s1_trend, sig.s2_residual_mom) if v is not None]
        return sum(parts) / len(parts) if parts else 0.0
    if mode == "ADAPTIVE_VOTE" and vote_gw is not None:
        return vote_gw.combine_signal(sig)
    parts = [v for v in (sig.s1_trend, sig.s2_residual_mom, sig.s5_defensive_gold) if v is not None]
    return sum(parts) / len(parts) if parts else 0.0


def _dated_returns(panel: dict[str, list[BarPoint]]) -> dict[str, dict[datetime, float]]:
    out: dict[str, dict[datetime, float]] = {s: {} for s in COHORT_SYMBOLS}
    for s in COHORT_SYMBOLS:
        bars = panel.get(s, [])
        for i in range(1, len(bars)):
            if bars[i - 1].close > 0:
                out[s][bars[i].ts_avail] = (bars[i].close - bars[i - 1].close) / bars[i - 1].close
    return out


def _exec_prices_and_tradable(
    by_sym_start: dict[str, dict[datetime, BarPoint]],
    by_sym_avail: dict[str, dict[datetime, BarPoint]],
    t_avail: datetime,
) -> tuple[dict[str, Decimal], set[str]]:
    prices: dict[str, Decimal] = {}
    tradable: set[str] = set()
    for sym in COHORT_SYMBOLS:
        nxt = by_sym_start[sym].get(t_avail)
        cur = by_sym_avail[sym].get(t_avail)
        if nxt is not None and nxt.open > 0:
            prices[sym] = Decimal(str(nxt.open))
            if cur is not None and cur.entry_eligible:
                tradable.add(sym)
        elif cur is not None and cur.close > 0:
            prices[sym] = Decimal(str(cur.close))
    return prices, tradable


def _solve_arm_targets(
    arm_name: str,
    day_sigs: dict[str, SleeveSignal],
    ledger: SelfFinancingLedger,
    exec_prices: dict[str, Decimal],
    dated_rets: dict[str, dict[datetime, float]],
    t_avail: datetime,
    *,
    fee_rate: Decimal,
    holding_horizon_days: float,
    vote_gw: AdaptiveVoteGateway | None,
    logistic_gw: LogisticVetoGateway | None,
    by_sym_start: dict[str, dict[datetime, BarPoint]],
    eval_dates: list[datetime],
    idx: int,
    shadow_outcomes: list[tuple[bool, float]],
) -> dict[str, float]:
    active_syms = tuple(s for s in COHORT_SYMBOLS if s in day_sigs and s in exec_prices)
    if len(active_syms) < 2:
        return {}
    cur_w = ledger.current_weights(active_syms, exec_prices)
    win_trimmed = {
        s: dict(sorted((dt, r) for dt, r in dated_rets[s].items() if dt <= t_avail)[-60:])
        for s in active_syms
    }
    cov_d = coarse_bar_shrunk_covariance_aligned(win_trimmed, active_syms, shrinkage=0.25)
    cov_h = tuple(tuple(v * holding_horizon_days for v in row) for row in cov_d)
    sqrt_h = math.sqrt(holding_horizon_days)

    mu_gross: list[float] = []
    for sym, cw in zip(active_syms, cur_w, strict=True):
        sig = day_sigs[sym]
        raw_score = _sleeve_score(sig, arm_name, vote_gw)
        if (
            arm_name == "LOGISTIC_VETO"
            and logistic_gw is not None
            and t_avail >= STRESS_REPLAY_START
            and raw_score > 0.05
            and cw < 0.01
        ):
            feats = extract_gateway_features(sig, consensus_score=raw_score)
            accept, _, _ = logistic_gw.should_accept(feats, incremental_cost_bps=0.0)
            if idx + 5 < len(eval_dates):
                f_bar = by_sym_start[sym].get(eval_dates[idx + 5])
                n_bar = by_sym_start[sym].get(t_avail)
                if f_bar and n_bar and n_bar.open > 0:
                    sh_net = ((f_bar.open - n_bar.open) / n_bar.open - float(fee_rate) * 2.0) * 10000.0
                    shadow_outcomes.append((accept, sh_net))
            if not accept:
                raw_score = 0.0
        mu_gross.append(score_to_gross_return(raw_score, horizon_vol_bps=sig.yang_zhang_vol * sqrt_h * 10000.0))

    prob = OptimizationProblem(
        symbols=active_syms,
        expected_returns=tuple(mu_gross),
        current_weights=cur_w,
        covariance=cov_h,
        l1_fee_costs=(float(fee_rate),) * len(active_syms),
        l2_impact_costs=(0.0020,) * len(active_syms),
        risk_aversion=2.0,
        max_weight=0.30,
        cash_buffer=0.05,
    )
    solved = solve_convex_portfolio(prob).weights
    return {s: w for s, w in zip(active_syms, solved, strict=True)}


def _update_adaptive_vote(
    vote_gw: AdaptiveVoteGateway,
    day_sigs: dict[str, SleeveSignal],
    dated_rets: dict[str, dict[datetime, float]],
    next_avail: datetime,
) -> None:
    for sym in COHORT_SYMBOLS:
        sig = day_sigs.get(sym)
        r_nxt = dated_rets[sym].get(next_avail)
        if sig is None or r_nxt is None:
            continue
        if sig.s1_trend is not None and sig.s1_trend > 0.1:
            vote_gw.update_realized_outcome("s1", r_nxt)
        if sig.s2_residual_mom is not None and sig.s2_residual_mom > 0.1:
            vote_gw.update_realized_outcome("s2", r_nxt)
        if sig.s5_defensive_gold is not None and sig.s5_defensive_gold > 0.1:
            vote_gw.update_realized_outcome("s5", r_nxt)


def _run_self_financing_arm(
    arm_name: str,
    panel: dict[str, list[BarPoint]],
    signals: dict[datetime, dict[str, SleeveSignal]],
    eval_dates: list[datetime],
    *,
    fee_rate: Decimal = Decimal("0.0013"),
    logistic_gw: LogisticVetoGateway | None = None,
    holding_horizon_days: float = 20.0,
) -> dict:
    by_sym_start = {s: {b.ts_start: b for b in panel.get(s, [])} for s in COHORT_SYMBOLS}
    by_sym_avail = {s: {b.ts_avail: b for b in panel.get(s, [])} for s in COHORT_SYMBOLS}
    dated_rets = _dated_returns(panel)

    ledger = SelfFinancingLedger(Decimal("1000"), fee_rate=fee_rate, fee_in_received_asset=True)
    vote_gw = AdaptiveVoteGateway() if arm_name == "ADAPTIVE_VOTE" else None
    nav_by_date: dict[str, float] = {}
    shadow_outcomes: list[tuple[bool, float]] = []

    for idx in range(len(eval_dates) - 1):
        t_avail = eval_dates[idx]
        day_sigs = signals.get(t_avail, {})
        exec_prices, tradable = _exec_prices_and_tradable(by_sym_start, by_sym_avail, t_avail)

        if arm_name == "CASH_USDT":
            targets = {s: 0.0 for s in COHORT_SYMBOLS}
            ledger.rebalance_to_targets(t_avail, targets, exec_prices, tradable_symbols=tradable)
        elif arm_name == "STATIC_GOLD_AND_CRYPTO":
            if not any(u > 0 for u in ledger.units.values()):
                elig = [s for s in COHORT_SYMBOLS if s in tradable]
                if elig:
                    w_eq = 0.95 / len(elig)
                    targets = {s: (w_eq if s in elig else 0.0) for s in COHORT_SYMBOLS}
                    ledger.rebalance_to_targets(t_avail, targets, exec_prices, tradable_symbols=tradable)
        else:
            targets = _solve_arm_targets(
                arm_name, day_sigs, ledger, exec_prices, dated_rets, t_avail,
                fee_rate=fee_rate, holding_horizon_days=holding_horizon_days,
                vote_gw=vote_gw, logistic_gw=logistic_gw,
                by_sym_start=by_sym_start, eval_dates=eval_dates, idx=idx, shadow_outcomes=shadow_outcomes,
            )
            ledger.rebalance_to_targets(t_avail, targets, exec_prices, tradable_symbols=tradable)

        nav_by_date[t_avail.date().isoformat()] = float(ledger.mark_nav(exec_prices))
        if vote_gw is not None and idx + 1 < len(eval_dates):
            _update_adaptive_vote(vote_gw, day_sigs, dated_rets, eval_dates[idx + 1])

    stress_iso = STRESS_REPLAY_START.date().isoformat()
    return {
        "arm": arm_name,
        "nav_by_date": nav_by_date,
        "metrics_full": portfolio_metrics(nav_by_date),
        "metrics_dev": portfolio_metrics({k: v for k, v in nav_by_date.items() if k < stress_iso}),
        "metrics_stress": portfolio_metrics({k: v for k, v in nav_by_date.items() if k >= stress_iso}),
        "fills": len(ledger.fills),
        "total_fees_usdt": round(float(ledger.total_fees_quote_equiv), 2),
        "turnover_multiple": round(float(ledger.cumulative_turnover_quote / ledger.starting_cash), 2),
        "shadow_veto": evaluate_shadow_veto(shadow_outcomes) if shadow_outcomes else None,
    }


def _extract_2h_breakout_sequences(
    panel_2h: dict[str, list[BarPoint]],
    symbols: tuple[str, ...],
    daily_breadth: dict[str, float],
    *,
    seq_len: int = 36,
    train_z: float = 2.0,
    train_vol: float = 1.8,
) -> tuple[list[datetime], list[str], np.ndarray, np.ndarray]:
    """Extract 36-bar (3-day) 2h pre-breakout sequences and forward 24h binary winner labels."""
    btc_map = {b.ts_avail: b for b in panel_2h.get("BTCUSDT", [])}
    btc_ts = sorted(btc_map)
    btc_ret = {}
    for i in range(1, len(btc_ts)):
        c0, c1 = btc_map[btc_ts[i - 1]].close, btc_map[btc_ts[i]].close
        if c0 > 0:
            btc_ret[btc_ts[i]] = (c1 - c0) / c0

    dts, syms, xs, ys = [], [], [], []
    for sym in symbols:
        bars = panel_2h.get(sym, [])
        if len(bars) < 100:
            continue
        rets = [0.0] + [
            (bars[i].close - bars[i - 1].close) / bars[i - 1].close if bars[i - 1].close > 0 else 0.0
            for i in range(1, len(bars))
        ]
        vols = [b.volume for b in bars]
        highs = [b.high for b in bars]

        for i in range(max(72, seq_len), len(bars) - 13):
            b = bars[i]
            if not b.entry_eligible or bars[i + 1].open <= 0:
                continue
            pr = rets[i - 36 : i]
            pv = vols[i - 36 : i]
            ph = highs[i - 72 : i]
            mr = sum(pr) / len(pr)
            sr = math.sqrt(sum((r - mr) ** 2 for r in pr) / max(1, len(pr) - 1))
            mv = median(pv)
            z = (rets[i] - mr) / max(sr, 1e-4)
            if z < train_z or mv <= 0 or b.volume < train_vol * mv or b.close <= max(ph):
                continue
            seq = []
            for j in range(i - seq_len + 1, i + 1):
                bj = bars[j]
                rj = rets[j]
                hl = (bj.high - bj.low) / max(bj.close, 1e-9)
                vr = math.log1p(bj.volume / max(mv, 1e-9))
                rel_btc = rj - btc_ret.get(bj.ts_avail, 0.0)
                br_d = daily_breadth.get(bj.ts_avail.date().isoformat(), 0.5)
                seq.append([rj / max(sr, 1e-4), hl, vr, rel_btc, br_d, 1.0 if bj.close > bj.open else -1.0])
            ret_24h = (bars[i + 13].open - bars[i + 1].open) / bars[i + 1].open
            dts.append(b.ts_avail)
            syms.append(sym)
            xs.append(seq)
            ys.append(1.0 if ret_24h > 0.0032 else 0.0)
    return dts, syms, np.asarray(xs, dtype=np.float64), np.asarray(ys, dtype=np.float64)


def _extract_11feat_coiled_spring_dataset(
    panel_2h: dict[str, list[BarPoint]],
    symbols: tuple[str, ...],
    daily_breadth: dict[str, float],
    *,
    seq_len: int = 36,
) -> tuple[list[datetime], list[str], np.ndarray, np.ndarray, np.ndarray]:
    """Extract 11-channel pre-breakout sequences with binary 24h labels and exact path-dependent net trade P&L."""
    wave_by_ts, rank_by_ts_sym = compute_cross_sectional_2h_context(panel_2h, symbols)
    btc_bars = panel_2h.get("BTCUSDT", [])
    btc_ret = {
        btc_bars[i].ts_avail: (btc_bars[i].close - btc_bars[i - 1].close) / btc_bars[i - 1].close
        for i in range(1, len(btc_bars))
        if btc_bars[i - 1].close > 0
    }

    dts, syms, xs, y_bin, y_path = [], [], [], [], []
    af, as_ = 2.0 / 5.0, 2.0 / 13.0

    for sym in symbols:
        bars = panel_2h.get(sym, [])
        if len(bars) < 105:
            continue
        rets = [0.0] + [
            (bars[i].close - bars[i - 1].close) / bars[i - 1].close if bars[i - 1].close > 0 else 0.0
            for i in range(1, len(bars))
        ]
        vols = [b.volume for b in bars]
        highs = [b.high for b in bars]
        hls = [(b.high - b.low) / max(b.close, 1e-9) for b in bars]

        for i in range(max(72, seq_len), len(bars) - 26):
            b = bars[i]
            if not b.entry_eligible or bars[i + 1].open <= 0:
                continue
            pr, pv, ph = rets[i - 36 : i], vols[i - 36 : i], highs[i - 72 : i]
            mr = sum(pr) / 36.0
            sr = math.sqrt(sum((r - mr) ** 2 for r in pr) / 35.0)
            mv = median(pv)
            z = (rets[i] - mr) / max(sr, 1e-4)
            if z < 2.0 or mv <= 0 or b.volume < 1.8 * mv or b.close <= max(ph):
                continue

            seq = []
            ef_r, es_r, ef_v, es_v = 0.0, 0.0, 0.0, 0.0
            for idx_j, j in enumerate(range(i - seq_len + 1, i + 1)):
                bj = bars[j]
                rj = rets[j]
                zr = rj / max(sr, 1e-4)
                vr = math.log1p(bj.volume / max(mv, 1e-9))
                if idx_j == 0:
                    ef_r, es_r, ef_v, es_v = zr, zr, vr, vr
                else:
                    ef_r, es_r = (1.0 - af) * ef_r + af * zr, (1.0 - as_) * es_r + as_ * zr
                    ef_v, es_v = (1.0 - af) * ef_v + af * vr, (1.0 - as_) * es_v + as_ * vr
                rel_btc = rj - btc_ret.get(bj.ts_avail, 0.0)
                br_d = daily_breadth.get(bj.ts_avail.date().isoformat(), 0.5)
                hl_12 = sum(hls[max(0, j - 5) : j + 1]) / max(1, min(6, j + 1))
                hl_72 = sum(hls[max(0, j - 35) : j + 1]) / max(1, min(36, j + 1))
                vol_comp = min(3.0, hl_12 / max(hl_72, 1e-4))
                wave = wave_by_ts.get(bj.ts_avail, 0.0)
                cs_rk = rank_by_ts_sym.get((bj.ts_avail, sym), 0.5)
                seq.append([
                    zr, hls[j], vr, rel_btc, br_d, 1.0 if bj.close > bj.open else -1.0,
                    ef_r - es_r, ef_v - es_v, vol_comp, wave, cs_rk,
                ])

            ret_24h = (bars[i + 13].open - bars[i + 1].open) / bars[i + 1].open
            path_pnl = simulate_episode_path_pnl(bars, i, sr, leg_cost=0.0016, max_hold_bars=24)
            dts.append(b.ts_avail)
            syms.append(sym)
            xs.append(seq)
            y_bin.append(1.0 if ret_24h > 0.0032 else 0.0)
            y_path.append(path_pnl)

    return (
        dts, syms,
        np.asarray(xs, dtype=np.float64),
        np.asarray(y_bin, dtype=np.float64),
        np.asarray(y_path, dtype=np.float64),
    )
