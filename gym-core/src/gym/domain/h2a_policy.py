"""Frozen H2A policy & dual-venue smart-routing domain logic (zero I/O, stdlib only)."""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass

AUTHORITY_SHADOW_ONLY = "SHADOW_PAPER_ONLY_ZERO_EXECUTION"
MIN_DUST_USDT = 10.0


@dataclass(frozen=True)
class H2AConfig:
    ma_window: int = 50
    vol_window: int = 60
    vol_floor: float = 0.05
    vol_target: float = 0.15
    deadband: float = 0.05
    child_slice_usdt: float = 250.0
    initial_capital_usdt: float = 10000.0
    nobitex_taker_bps: float = 13.0
    wallex_taker_bps: float = 13.0
    vol_mode: str = "h2a_60d"
    authority: str = AUTHORITY_SHADOW_ONLY


@dataclass(frozen=True)
class H2AArmSpec:
    arm_id: str
    config: H2AConfig
    static_only: bool
    xaut_tilt_thr: float = 0.0
    xaut_tilt_delta: float = 0.0
    xaut_maker_bps: float | None = None


FROZEN_ARMS: tuple[H2AArmSpec, ...] = (
    H2AArmSpec("H2A_15", H2AConfig(vol_target=0.15), static_only=False),
    H2AArmSpec("H2A_20", H2AConfig(vol_target=0.20), static_only=False),
    H2AArmSpec("STATIC_15", H2AConfig(vol_target=0.15), static_only=True),
    H2AArmSpec("H2A_MM_CAP1_15", H2AConfig(vol_target=0.15, vol_mode="moreira_muir_cap1"), static_only=False),
    H2AArmSpec(
        "H2A_XAUT_TILT_15",
        H2AConfig(vol_target=0.15),
        static_only=False,
        xaut_tilt_thr=0.015,
        xaut_tilt_delta=0.20,
        xaut_maker_bps=10.0,
    ),
)


@dataclass(frozen=True)
class H2ASignal:
    btc_close: float
    gld_close: float
    btc_ma: float
    btc_above_ma: bool
    vol_btc: float
    vol_gld: float
    corr_bg: float
    port_vol: float
    gross_scale: float
    wb_base: float
    wg_base: float


@dataclass(frozen=True)
class VenueBook:
    venue: str
    symbol: str
    bids: tuple[tuple[float, float], ...]  # sorted descending by price
    asks: tuple[tuple[float, float], ...]  # sorted ascending by price
    taker_bps: float
    observed_at_utc: str


@dataclass(frozen=True)
class BookWalkResult:
    vwap: float
    top_price: float
    filled_usdt: float
    filled_qty: float
    slippage_bps: float
    levels_consumed: int
    full_fill: bool


@dataclass(frozen=True)
class RouteQuote:
    side: str
    venue: str
    order_usdt: float
    raw_vwap: float
    eff_price: float
    taker_bps: float
    slippage_bps: float
    filled_qty: float
    full_fill: bool
    slice_250_eff_price: float
    alt_venue: str | None
    alt_eff_price: float | None
    saving_bps_vs_alt: float


@dataclass(frozen=True)
class ShadowPortfolioState:
    cash_usdt: float
    btc_qty: float
    gld_qty: float
    prev_wb: float
    prev_wg: float


@dataclass(frozen=True)
class ShadowFill:
    symbol: str
    side: str
    venue: str
    notional_usdt: float
    qty: float
    raw_vwap: float
    eff_price: float
    mid_ref: float
    taker_bps: float
    slippage_bps: float
    slice_250_eff_price: float
    alt_venue: str | None
    alt_eff_price: float | None
    saving_bps_vs_alt: float
    full_fill: bool


def config_hash(cfg: H2AConfig) -> str:
    payload = json.dumps(asdict(cfg), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _pop_std(vals: list[float]) -> float:
    n = len(vals)
    if n == 0:
        return 0.0
    mean = sum(vals) / n
    var = sum((x - mean) ** 2 for x in vals) / n
    return math.sqrt(max(var, 0.0))


def _pearson_corr(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    vx = sum((x - mx) ** 2 for x in xs)
    vy = sum((y - my) ** 2 for y in ys)
    denom = math.sqrt(max(vx * vy, 0.0))
    if denom <= 1e-12:
        return 0.0
    return max(-0.95, min(0.95, cov / denom))


def compute_h2a_signal(
    btc_closes: list[float] | tuple[float, ...],
    gld_closes: list[float] | tuple[float, ...],
    cfg: H2AConfig,
) -> H2ASignal:
    need = max(cfg.ma_window, cfg.vol_window) + 1
    if len(btc_closes) != len(gld_closes) or len(btc_closes) < need:
        raise ValueError(f"need aligned close series of length >= {need}")
    if any((not math.isfinite(x) or x <= 0.0) for x in btc_closes):
        raise ValueError("btc_closes must be finite and positive")
    if any((not math.isfinite(x) or x <= 0.0) for x in gld_closes):
        raise ValueError("gld_closes must be finite and positive")

    btc_ma = sum(btc_closes[-cfg.ma_window :]) / cfg.ma_window
    btc_above_ma = btc_closes[-1] > btc_ma

    rb = [
        math.log(btc_closes[i] / btc_closes[i - 1])
        for i in range(len(btc_closes) - cfg.vol_window, len(btc_closes))
    ]
    rg = [
        math.log(gld_closes[i] / gld_closes[i - 1])
        for i in range(len(gld_closes) - cfg.vol_window, len(gld_closes))
    ]
    scale_ann = math.sqrt(365.25)
    vb = max(_pop_std(rb) * scale_ann, cfg.vol_floor)
    vg = max(_pop_std(rg) * scale_ann, cfg.vol_floor)
    corr_bg = _pearson_corr(rb, rg)

    ib, ig = 1.0 / vb, 1.0 / vg
    raw_wb = ib / (ib + ig)
    raw_wg = 1.0 - raw_wb
    pv_sq = max(raw_wb**2 * vb**2 + raw_wg**2 * vg**2 + 2.0 * raw_wb * raw_wg * corr_bg * vb * vg, cfg.vol_floor**2)
    pv = math.sqrt(pv_sq)
    if cfg.vol_mode == "moreira_muir_cap1":
        # Fast 20d realized variance inverse scaling capped <= 1.0 (Moreira & Muir 2017, Cederburg-safe)
        rb20 = rb[-20:] if len(rb) >= 20 else rb
        rg20 = rg[-20:] if len(rg) >= 20 else rg
        vb20 = max(_pop_std(rb20) * scale_ann, cfg.vol_floor)
        vg20 = max(_pop_std(rg20) * scale_ann, cfg.vol_floor)
        pv20 = math.sqrt(max(raw_wb**2 * vb20**2 + raw_wg**2 * vg20**2 + 2.0 * raw_wb * raw_wg * corr_bg * vb20 * vg20, cfg.vol_floor**2))
        gross = min(1.0, (cfg.vol_target ** 2) / (pv20 ** 2))
    else:
        gross = min(1.0, cfg.vol_target / pv)
    return H2ASignal(
        btc_close=float(btc_closes[-1]),
        gld_close=float(gld_closes[-1]),
        btc_ma=btc_ma,
        btc_above_ma=btc_above_ma,
        vol_btc=vb,
        vol_gld=vg,
        corr_bg=corr_bg,
        port_vol=pv,
        gross_scale=gross,
        wb_base=raw_wb * gross,
        wg_base=raw_wg * gross,
    )


def decide_rebalance_weights(
    signal: H2ASignal,
    cur_wb: float,
    cur_wg: float,
    prev_wb: float,
    prev_wg: float,
    *,
    is_month_start: bool,
    static_only: bool,
    deadband: float,
    xaut_spread: float | None = None,
    xaut_tilt_thr: float = 0.0,
    xaut_tilt_delta: float = 0.0,
) -> tuple[float, float]:
    if static_only:
        is_first = prev_wb == 0.0 and prev_wg == 0.0
        if is_month_start and (
            is_first or abs(signal.wb_base - cur_wb) > deadband or abs(signal.wg_base - cur_wg) > deadband
        ):
            return signal.wb_base, signal.wg_base
        return prev_wb, prev_wg

    wb = signal.wb_base if signal.btc_above_ma else 0.0
    wg = signal.wg_base if is_month_start else prev_wg
    if xaut_spread is not None and xaut_tilt_delta > 0.0 and xaut_tilt_thr > 0.0:
        if xaut_spread <= -xaut_tilt_thr:
            wg = min(max(0.0, 1.0 - wb), signal.wg_base + xaut_tilt_delta)
        elif xaut_spread >= xaut_tilt_thr:
            wg = max(0.0, signal.wg_base - xaut_tilt_delta)
    if abs(wb - cur_wb) <= deadband and (wb > 0.0 or cur_wb == 0.0):
        wb = prev_wb
    if abs(wg - cur_wg) <= deadband and (wg > 0.0 or cur_wg == 0.0):
        wg = prev_wg
    return wb, wg


def walk_book_vwap(levels: tuple[tuple[float, float], ...], target_usdt: float) -> BookWalkResult:
    if target_usdt <= 0.0:
        raise ValueError("target_usdt must be positive")
    rem = target_usdt
    qty_sum = 0.0
    usdt_sum = 0.0
    top_price = 0.0
    consumed = 0
    for px, qty in levels:
        if px <= 0.0 or qty <= 0.0:
            continue
        if top_price == 0.0:
            top_price = px
        lvl_usdt = px * qty
        consumed += 1
        if lvl_usdt >= rem:
            qty_sum += rem / px
            usdt_sum += rem
            rem = 0.0
            break
        qty_sum += qty
        usdt_sum += lvl_usdt
        rem -= lvl_usdt
    if qty_sum <= 0.0 or top_price <= 0.0:
        return BookWalkResult(0.0, 0.0, 0.0, 0.0, 0.0, 0, False)
    vwap = usdt_sum / qty_sum
    slip = abs(vwap - top_price) / top_price * 10000.0
    return BookWalkResult(vwap, top_price, usdt_sum, qty_sum, slip, consumed, rem <= 1e-6)


def _effective_price(side: str, raw_vwap: float, taker_bps: float) -> float:
    fee = taker_bps / 10000.0
    return raw_vwap * (1.0 + fee) if side == "BUY" else raw_vwap * (1.0 - fee)


def _walk_split_books(side: str, order_usdt: float, books: tuple[VenueBook, ...]) -> tuple[float, float, float, bool]:
    merged: list[tuple[float, float, float, float]] = []
    for bk in books:
        lvls = bk.asks if side == "BUY" else bk.bids
        for px, qty in lvls:
            if px > 0.0 and qty > 0.0:
                merged.append((_effective_price(side, px, bk.taker_bps), px, qty, bk.taker_bps))
    merged.sort(key=lambda row: row[0], reverse=(side == "SELL"))
    rem = order_usdt
    qty_sum = 0.0
    raw_usdt = 0.0
    eff_usdt = 0.0
    for eff_px, raw_px, qty, _ in merged:
        lvl_usdt = raw_px * qty
        if lvl_usdt >= rem:
            dq = rem / raw_px
            qty_sum += dq
            raw_usdt += rem
            eff_usdt += dq * eff_px
            rem = 0.0
            break
        qty_sum += qty
        raw_usdt += lvl_usdt
        eff_usdt += qty * eff_px
        rem -= lvl_usdt
    if qty_sum <= 0.0:
        raise ValueError("combined orderbook depth is empty")
    raw_vwap = raw_usdt / qty_sum
    eff_px = eff_usdt / qty_sum
    avg_fee_bps = abs(eff_px - raw_vwap) / raw_vwap * 10000.0
    return raw_vwap, eff_px, avg_fee_bps, rem <= 1e-6


def select_dual_venue_route(
    side: str,
    order_usdt: float,
    books: tuple[VenueBook, ...],
    *,
    child_slice_usdt: float = 250.0,
) -> RouteQuote:
    side_u = side.upper()
    if side_u not in ("BUY", "SELL"):
        raise ValueError(f"invalid side: {side!r}")
    if order_usdt <= 0.0:
        raise ValueError("order_usdt must be positive")
    if not books:
        raise ValueError("at least one VenueBook is required")

    candidates: list[tuple[VenueBook, BookWalkResult, float, float]] = []
    for bk in books:
        lvls = bk.asks if side_u == "BUY" else bk.bids
        full = walk_book_vwap(lvls, order_usdt)
        sl = walk_book_vwap(lvls, min(order_usdt, child_slice_usdt))
        if full.full_fill:
            eff_full = _effective_price(side_u, full.vwap, bk.taker_bps)
            eff_sl = _effective_price(side_u, sl.vwap, bk.taker_bps) if sl.filled_qty > 0 else eff_full
            candidates.append((bk, full, eff_full, eff_sl))

    if candidates:
        candidates.sort(key=lambda c: c[2], reverse=(side_u == "SELL"))
        best_bk, best_w, best_eff, best_sl = candidates[0]
        alt_venue = candidates[1][0].venue if len(candidates) > 1 else None
        alt_eff = candidates[1][2] if len(candidates) > 1 else None
        saving_bps = 0.0
        if alt_eff is not None and alt_eff > 0.0:
            diff = (alt_eff - best_eff) if side_u == "BUY" else (best_eff - alt_eff)
            saving_bps = (diff / alt_eff) * 10000.0
        return RouteQuote(
            side=side_u,
            venue=best_bk.venue,
            order_usdt=order_usdt,
            raw_vwap=best_w.vwap,
            eff_price=best_eff,
            taker_bps=best_bk.taker_bps,
            slippage_bps=best_w.slippage_bps,
            filled_qty=best_w.filled_qty,
            full_fill=True,
            slice_250_eff_price=best_sl,
            alt_venue=alt_venue,
            alt_eff_price=alt_eff,
            saving_bps_vs_alt=saving_bps,
        )

    raw_vwap, eff_px, avg_fee_bps, full_fill = _walk_split_books(side_u, order_usdt, books)
    filled_qty = order_usdt / raw_vwap if full_fill else sum(
        q for bk in books for _, q in (bk.asks if side_u == "BUY" else bk.bids)
    )
    return RouteQuote(
        side=side_u,
        venue="split",
        order_usdt=order_usdt,
        raw_vwap=raw_vwap,
        eff_price=eff_px,
        taker_bps=avg_fee_bps,
        slippage_bps=0.0,
        filled_qty=filled_qty,
        full_fill=full_fill,
        slice_250_eff_price=eff_px,
        alt_venue=None,
        alt_eff_price=None,
        saving_bps_vs_alt=0.0,
    )


def select_maker_route(
    side: str,
    order_usdt: float,
    books: tuple[VenueBook, ...],
    *,
    maker_bps: float = 10.0,
) -> RouteQuote:
    """Post passively at best bid_0 (BUY) / ask_0 (SELL) on the cheapest dual-venue quote."""
    side_u = side.upper()
    if side_u not in ("BUY", "SELL"):
        raise ValueError(f"invalid side: {side!r}")
    if order_usdt <= 0.0:
        raise ValueError("order_usdt must be positive")
    cands: list[tuple[VenueBook, float, float]] = []
    for bk in books:
        lvls = bk.bids if side_u == "BUY" else bk.asks
        if not lvls or lvls[0][0] <= 0.0:
            continue
        px = lvls[0][0]
        eff = _effective_price(side_u, px, maker_bps)
        cands.append((bk, px, eff))
    if not cands:
        return select_dual_venue_route(side_u, order_usdt, books)
    cands.sort(key=lambda c: c[2], reverse=(side_u == "SELL"))
    best_bk, best_px, best_eff = cands[0]
    alt_venue = cands[1][0].venue if len(cands) > 1 else None
    alt_eff = cands[1][2] if len(cands) > 1 else None
    saving_bps = 0.0
    if alt_eff is not None and alt_eff > 0.0:
        diff = (alt_eff - best_eff) if side_u == "BUY" else (best_eff - alt_eff)
        saving_bps = (diff / alt_eff) * 10000.0
    return RouteQuote(
        side=side_u,
        venue=f"{best_bk.venue}:maker",
        order_usdt=order_usdt,
        raw_vwap=best_px,
        eff_price=best_eff,
        taker_bps=maker_bps,
        slippage_bps=0.0,
        filled_qty=order_usdt / best_px,
        full_fill=True,
        slice_250_eff_price=best_eff,
        alt_venue=alt_venue,
        alt_eff_price=alt_eff,
        saving_bps_vs_alt=saving_bps,
    )


def reference_mid_price(books: tuple[VenueBook, ...]) -> float:
    mids = [
        0.5 * (bk.bids[0][0] + bk.asks[0][0])
        for bk in books
        if bk.bids and bk.asks and bk.bids[0][0] > 0 and bk.asks[0][0] > 0
    ]
    if not mids:
        raise ValueError("cannot compute reference mid from empty books")
    return sum(mids) / len(mids)


def _fill_from_quote(symbol: str, quote: RouteQuote, mid_ref: float, qty: float, notional: float) -> ShadowFill:
    return ShadowFill(
        symbol=symbol,
        side=quote.side,
        venue=quote.venue,
        notional_usdt=notional,
        qty=qty,
        raw_vwap=quote.raw_vwap,
        eff_price=quote.eff_price,
        mid_ref=mid_ref,
        taker_bps=quote.taker_bps,
        slippage_bps=quote.slippage_bps,
        slice_250_eff_price=quote.slice_250_eff_price,
        alt_venue=quote.alt_venue,
        alt_eff_price=quote.alt_eff_price,
        saving_bps_vs_alt=quote.saving_bps_vs_alt,
        full_fill=quote.full_fill,
    )


def _route_asset(
    side: str,
    order_usdt: float,
    books: tuple[VenueBook, ...],
    *,
    child_slice_usdt: float,
    maker_bps: float | None,
) -> RouteQuote:
    if maker_bps is not None:
        return select_maker_route(side, order_usdt, books, maker_bps=maker_bps)
    return select_dual_venue_route(side, order_usdt, books, child_slice_usdt=child_slice_usdt)


def apply_shadow_rebalance(
    state: ShadowPortfolioState,
    target_wb: float,
    target_wg: float,
    btc_books: tuple[VenueBook, ...],
    gld_books: tuple[VenueBook, ...],
    cfg: H2AConfig,
    *,
    xaut_maker_bps: float | None = None,
) -> tuple[ShadowPortfolioState, tuple[ShadowFill, ...]]:
    btc_mid = reference_mid_price(btc_books)
    gld_mid = reference_mid_price(gld_books)
    nav = state.cash_usdt + state.btc_qty * btc_mid + state.gld_qty * gld_mid

    cash = state.cash_usdt
    btc_qty = state.btc_qty
    gld_qty = state.gld_qty
    fills: list[ShadowFill] = []

    tgt_btc_usdt = max(0.0, target_wb * nav)
    tgt_gld_usdt = max(0.0, target_wg * nav)
    cur_btc_usdt = btc_qty * btc_mid
    cur_gld_usdt = gld_qty * gld_mid

    # 1. Execute SELL legs first
    if cur_btc_usdt - tgt_btc_usdt >= MIN_DUST_USDT:
        sell_usdt = cur_btc_usdt - tgt_btc_usdt
        q = _route_asset("SELL", sell_usdt, btc_books, child_slice_usdt=cfg.child_slice_usdt, maker_bps=None)
        dq = min(btc_qty, sell_usdt / q.raw_vwap)
        cash += dq * q.eff_price
        btc_qty -= dq
        fills.append(_fill_from_quote("BTCUSDT", q, btc_mid, dq, dq * q.raw_vwap))

    if cur_gld_usdt - tgt_gld_usdt >= MIN_DUST_USDT:
        sell_usdt = cur_gld_usdt - tgt_gld_usdt
        q = _route_asset("SELL", sell_usdt, gld_books, child_slice_usdt=cfg.child_slice_usdt, maker_bps=xaut_maker_bps)
        dq = min(gld_qty, sell_usdt / q.raw_vwap)
        cash += dq * q.eff_price
        gld_qty -= dq
        fills.append(_fill_from_quote("XAUTUSDT", q, gld_mid, dq, dq * q.raw_vwap))

    # 2. Execute BUY legs capped by available cash
    if tgt_btc_usdt - cur_btc_usdt >= MIN_DUST_USDT and cash >= MIN_DUST_USDT:
        want_usdt = tgt_btc_usdt - cur_btc_usdt
        q = _route_asset("BUY", want_usdt, btc_books, child_slice_usdt=cfg.child_slice_usdt, maker_bps=None)
        max_qty = cash / q.eff_price
        dq = min(max_qty, want_usdt / q.raw_vwap)
        if dq * q.raw_vwap >= MIN_DUST_USDT:
            cash = max(0.0, cash - dq * q.eff_price)
            btc_qty += dq
            fills.append(_fill_from_quote("BTCUSDT", q, btc_mid, dq, dq * q.raw_vwap))

    if tgt_gld_usdt - cur_gld_usdt >= MIN_DUST_USDT and cash >= MIN_DUST_USDT:
        want_usdt = tgt_gld_usdt - cur_gld_usdt
        q = _route_asset("BUY", want_usdt, gld_books, child_slice_usdt=cfg.child_slice_usdt, maker_bps=xaut_maker_bps)
        max_qty = cash / q.eff_price
        dq = min(max_qty, want_usdt / q.raw_vwap)
        if dq * q.raw_vwap >= MIN_DUST_USDT:
            cash = max(0.0, cash - dq * q.eff_price)
            gld_qty += dq
            fills.append(_fill_from_quote("XAUTUSDT", q, gld_mid, dq, dq * q.raw_vwap))

    new_state = ShadowPortfolioState(
        cash_usdt=cash,
        btc_qty=btc_qty,
        gld_qty=gld_qty,
        prev_wb=target_wb,
        prev_wg=target_wg,
    )
    return new_state, tuple(fills)
