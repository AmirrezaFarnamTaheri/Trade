"""Pure domain signal helpers, universe definitions, and cluster maps for live forward strategies."""
from __future__ import annotations

import math
from datetime import datetime
from statistics import median
from typing import Any

from ..strategy_sleeves import SleeveSignal
from ..timeframe_panel import BarPoint

BASE_13_SYMBOLS: tuple[str, ...] = (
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

DEFENSIVE_METALS_CAPS: dict[str, float] = {
    "XAUTUSDT": 0.25,
    "PAXGUSDT": 0.15,
    "SLVONUSDT": 0.10,
}

SECTOR_CLUSTERS: dict[str, tuple[str, ...]] = {
    "BTC_MAJOR": ("BTCUSDT",),
    "ETH_DEFI": ("ETHUSDT", "AAVEUSDT", "LINKUSDT", "UNIUSDT"),
    "ALT_L1": ("SOLUSDT", "AVAXUSDT", "NEARUSDT", "ADAUSDT", "ATOMUSDT", "DOTUSDT", "TRXUSDT"),
    "PAYMENTS_MEME": ("XRPUSDT", "LTCUSDT", "BCHUSDT", "DOGEUSDT", "BNBUSDT", "FILUSDT"),
    "GOLD": ("XAUTUSDT", "PAXGUSDT"),
}

NOBITEX_MARGIN_ELIGIBLE_USDT: frozenset[str] = frozenset({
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
    "AVAXUSDT",
    "NEARUSDT",
    "UNIUSDT",
    "ATOMUSDT",
    "DOTUSDT",
    "FILUSDT",
    "XLMUSDT",
})


def build_cluster_groups(active_syms: tuple[str, ...]) -> dict[str, tuple[int, ...]]:
    """Map active portfolio symbol indices into multi-member sector clusters."""
    idx_map = {s: i for i, s in enumerate(active_syms)}
    groups: dict[str, tuple[int, ...]] = {}
    for cname, members in SECTOR_CLUSTERS.items():
        idxs = tuple(idx_map[m] for m in members if m in idx_map)
        if len(idxs) >= 2:
            groups[cname] = idxs
    return groups


def compute_defensive_metals_reserve(
    day_sigs_metals: dict[str, SleeveSignal],
    crypto_breadth: float | None,
    *,
    breadth_trigger: float = 0.35,
    min_metal_s1: float = 0.15,
    max_total_reserve: float = 0.50,
) -> dict[str, float]:
    """Allocate idle defensive bear-market cash into multi-issuer uptrending metals."""
    out = {sym: 0.0 for sym in DEFENSIVE_METALS_CAPS}
    if crypto_breadth is None or crypto_breadth >= breadth_trigger:
        return out
    intensity = min(1.0, (breadth_trigger - crypto_breadth) / max(breadth_trigger, 1e-6) + 0.25)
    for sym, cap in DEFENSIVE_METALS_CAPS.items():
        sig = day_sigs_metals.get(sym)
        if sig is None or not sig.eligible_for_entry or sig.s1_trend is None:
            continue
        if sig.s1_trend >= min_metal_s1:
            trend_mult = min(1.0, sig.s1_trend / 0.50)
            out[sym] = cap * intensity * trend_mult
    tot = sum(out.values())
    if tot > max_total_reserve and tot > 0:
        sc = max_total_reserve / tot
        out = {k: v * sc for k, v in out.items()}
    return out


def compute_second_order_trend_map(
    sigs_1d: dict[datetime, dict[str, SleeveSignal]],
    symbols: tuple[str, ...],
    *,
    fast_span: int = 5,
    slow_span: int = 20,
    scale: float = 0.25,
) -> dict[datetime, dict[str, float]]:
    """Compute causal 2nd-order trend acceleration: clamp((EMA_fast(S1) - EMA_slow(S1)) / scale, -1, 1)."""
    a_fast = 2.0 / (fast_span + 1.0)
    a_slow = 2.0 / (slow_span + 1.0)
    ema_f: dict[str, float] = {}
    ema_s: dict[str, float] = {}
    out: dict[datetime, dict[str, float]] = {}

    for ts in sorted(sigs_1d):
        day_s = sigs_1d[ts]
        day_acc: dict[str, float] = {}
        for sym in symbols:
            sig = day_s.get(sym)
            if sig is None or sig.s1_trend is None:
                continue
            v = sig.s1_trend
            ema_f[sym] = v if sym not in ema_f else (1.0 - a_fast) * ema_f[sym] + a_fast * v
            ema_s[sym] = v if sym not in ema_s else (1.0 - a_slow) * ema_s[sym] + a_slow * v
            day_acc[sym] = max(-1.0, min(1.0, (ema_f[sym] - ema_s[sym]) / max(scale, 1e-6)))
        out[ts] = day_acc
    return out


def select_leverage_and_collateral(
    score: float | None,
    *,
    score_is_return: bool,
    base_prob: float,
    use_score_rank: bool | None = None,
    use_conformal: bool | None = None,
    recent_scores: list[float],
    in_dd_throttle: bool,
) -> tuple[float, float]:
    """Map score to an advisory scenario using empirical score ranks and drawdown.

    Raw forecast percentiles are not conformal residual calibration and imply no
    coverage guarantee. ``use_conformal`` is a legacy keyword alias only.
    """
    if use_score_rank is not None and use_conformal is not None and use_score_rank != use_conformal:
        raise ValueError("conflicting score-rank and legacy flag values")
    use_rank = use_score_rank if use_score_rank is not None else bool(use_conformal)
    if score is None:
        return 1.0, 0.30
    if use_rank and len(recent_scores) >= 30:
        s_sorted = sorted(recent_scores[-100:])
        q67 = s_sorted[int(0.67 * (len(s_sorted) - 1))]
        q33 = s_sorted[int(0.33 * (len(s_sorted) - 1))]
        min_pos = 0.002 if score_is_return else 0.50
        lev, col_f = (1.5, 0.30) if score >= max(q67, min_pos) else ((1.0, 0.30) if score >= q33 else (1.0, 0.15))
    else:
        hi, mid = (0.008, 0.0) if score_is_return else (base_prob + 0.05, base_prob - 0.05)
        lev, col_f = (1.5, 0.30) if score >= hi else ((1.0, 0.30) if score >= mid else (1.0, 0.15))
    if in_dd_throttle and lev > 1.0:
        lev = 1.0
    return lev, col_f


def simulate_episode_path_pnl(
    bars: list[BarPoint],
    entry_idx: int,
    b_vol: float,
    *,
    leg_cost: float = 0.0016,
    max_hold_bars: int = 24,
) -> float:
    """Compute exact path-dependent net return of a 1x long trade starting at bars[entry_idx + 1].open."""
    if entry_idx + 2 >= len(bars):
        return 0.0
    entry_px = bars[entry_idx + 1].open
    if entry_px <= 0:
        return 0.0
    qty = 1.0 / entry_px
    trail_mult = 2.5 * max(b_vol, 0.005)
    extreme = entry_px

    for age, k in enumerate(range(entry_idx + 1, min(len(bars) - 1, entry_idx + 1 + max_hold_bars)), start=1):
        cur, nxt = bars[k], bars[k + 1]
        if cur.close <= 0:
            if age >= max_hold_bars:
                return float(max(-0.06, min(0.14, -leg_cost)))
            continue
        extreme = max(extreme, cur.close)
        hit_stop = cur.close < extreme * (1.0 - trail_mult) or cur.close < entry_px * 0.96
        if age >= max_hold_bars or hit_stop:
            raw_exit = nxt.open if nxt.open > 0 else cur.close
            fee = qty * raw_exit * leg_cost
            pnl = qty * (raw_exit - entry_px) - fee - leg_cost
            return float(max(-0.06, min(0.14, pnl)))

    last_px = bars[min(len(bars) - 1, entry_idx + max_hold_bars)].close
    raw = (last_px - entry_px) / entry_px - 2.0 * leg_cost
    return float(max(-0.06, min(0.14, raw)))


def _is_2h_impulse_wave(ret_hist: list[float], vol_hist: list[float], ret_now: float, vol_now: float) -> bool:
    if len(ret_hist) < 36 or len(vol_hist) < 36:
        return False
    pr = ret_hist[-36:]
    mr = sum(pr) / 36.0
    sr = math.sqrt(sum((x - mr) ** 2 for x in pr) / 35.0)
    mv = median(vol_hist[-36:])
    return sr > 1e-4 and mv > 0 and (ret_now - mr) / sr >= 1.5 and vol_now >= 1.5 * mv


def compute_cross_sectional_2h_context(
    panel_2h: dict[str, list[BarPoint]],
    symbols: tuple[str, ...],
) -> tuple[dict[datetime, float], dict[tuple[datetime, str], float]]:
    """Compute strictly causal cross-sectional ignition wave fraction and 72h strength rank per (ts, sym)."""
    by_avail = {s: {b.ts_avail: b for b in panel_2h.get(s, [])} for s in symbols}
    all_ts = sorted({t for d in by_avail.values() for t in d})
    state: dict[str, dict[str, Any]] = {s: {"r": [], "v": [], "c": [], "prev": None} for s in symbols}
    wave_by_ts: dict[datetime, float] = {}
    rank_by_ts_sym: dict[tuple[datetime, str], float] = {}

    for ts in all_ts:
        active_n, wave_n = 0, 0
        r72_list: list[tuple[float, str]] = []
        for sym in symbols:
            cur = by_avail[sym].get(ts)
            if cur is None or cur.close <= 0:
                continue
            st = state[sym]
            prev = st["prev"]
            r = ((cur.close - prev) / prev) if (prev is not None and prev > 0) else 0.0
            if len(st["r"]) >= 36 and len(st["v"]) >= 36:
                active_n += 1
                wave_n += int(_is_2h_impulse_wave(st["r"], st["v"], r, cur.volume))
            if len(st["c"]) >= 36 and st["c"][-36] > 0:
                r72_list.append(((cur.close - st["c"][-36]) / st["c"][-36], sym))
            if prev is not None and prev > 0:
                st["r"].append(r)
            st["prev"] = cur.close
            st["v"].append(cur.volume)
            st["c"].append(cur.close)

        wave_by_ts[ts] = (wave_n / active_n) if active_n > 0 else 0.0
        if len(r72_list) >= 2:
            r72_list.sort(key=lambda x: (x[0], x[1]))
            denom = float(len(r72_list) - 1)
            for idx, (_, sym) in enumerate(r72_list):
                rank_by_ts_sym[(ts, sym)] = idx / denom
    return wave_by_ts, rank_by_ts_sym
