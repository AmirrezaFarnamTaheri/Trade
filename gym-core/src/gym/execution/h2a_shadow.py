"""Isolated prospective dual-venue H2A shadow paper ledger & public REST runner."""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import ssl
import time
import urllib.request
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from ..domain.h2a_policy import (
    AUTHORITY_SHADOW_ONLY,
    FROZEN_ARMS,
    H2AArmSpec,
    H2AConfig,
    ShadowFill,
    ShadowPortfolioState,
    VenueBook,
    apply_shadow_rebalance,
    compute_h2a_signal,
    config_hash,
    decide_rebalance_weights,
    reference_mid_price,
)

USER_AGENT = "TraderBot/TradingGYM-1.0"
WALLEX_UDF_URL = "https://api.wallex.ir/v1/udf/history?symbol={symbol}&resolution=1D&from={frm}&to={to}"
WALLEX_DEPTH_URL = "https://api.wallex.ir/v1/depth?symbol={symbol}"
NOBITEX_OB_URL = "https://apiv2.nobitex.ir/v3/orderbook/{symbol}"


@dataclass(frozen=True)
class ShadowFeedBundle:
    fetched_at_utc: str
    btc_bars: tuple[tuple[str, float], ...]
    gld_bars: tuple[tuple[str, float], ...]
    btc_books: tuple[VenueBook, ...]
    gld_books: tuple[VenueBook, ...]
    global_paxg_price: float | None = None


@dataclass(frozen=True)
class ShadowTickSummary:
    bar_date_utc: str
    already_recorded: bool
    dry_run: bool
    btc_close: float
    gld_close: float
    btc_ma50: float
    btc_above_ma50: bool
    arm_navs: dict[str, float]
    report_path: Path


def _tls_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    return ctx


def _http_get_json(
    url: str,
    *,
    timeout: float = 15.0,
    backoff_s: tuple[float, ...] = (2.0, 5.0),
) -> dict:
    last_err: Exception | None = None
    for attempt in range(len(backoff_s) + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, context=_tls_context(), timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (OSError, TimeoutError) as exc:
            last_err = exc
            if attempt < len(backoff_s) and backoff_s[attempt] > 0.0:
                time.sleep(backoff_s[attempt])
    assert last_err is not None
    raise last_err


def filter_completed_utc_bars(
    bars: list[tuple[str, float]],
    *,
    now_utc: datetime | None = None,
) -> list[tuple[str, float]]:
    """Keep only strictly completed UTC dates (bar_date < today_utc), deduped & sorted."""
    today = (now_utc or datetime.now(UTC)).strftime("%Y-%m-%d")
    by_date: dict[str, float] = {}
    for d, px in bars:
        if d < today and px > 0.0:
            by_date[d] = float(px)
    return sorted(by_date.items())


def fetch_wallex_daily_candles(
    symbol: str,
    *,
    days: int = 120,
    now_utc: datetime | None = None,
) -> list[tuple[str, float]]:
    now_dt = now_utc or datetime.now(UTC)
    to_ts = int(now_dt.timestamp())
    frm_ts = to_ts - days * 86400
    payload = _http_get_json(WALLEX_UDF_URL.format(symbol=symbol, frm=frm_ts, to=to_ts))
    if payload.get("s") != "ok":
        raise ValueError(f"wallex UDF {symbol} status={payload.get('s')!r}")
    raw_bars = [
        (datetime.fromtimestamp(int(ts), UTC).strftime("%Y-%m-%d"), float(px))
        for ts, px in zip(payload.get("t") or [], payload.get("c") or [])
    ]
    return filter_completed_utc_bars(raw_bars, now_utc=now_dt)


def _parse_wallex_levels(items: list[dict], *, reverse: bool) -> tuple[tuple[float, float], ...]:
    lvls = []
    for row in items:
        px = float(row.get("price") or 0.0)
        qty = float(row.get("quantity") or 0.0)
        if px > 0.0 and qty > 0.0:
            lvls.append((px, qty))
    lvls.sort(key=lambda x: x[0], reverse=reverse)
    return tuple(lvls)


def _parse_nobitex_levels(items: list[list], *, reverse: bool) -> tuple[tuple[float, float], ...]:
    lvls = []
    for row in items:
        if len(row) < 2:
            continue
        px, qty = float(row[0]), float(row[1])
        if px > 0.0 and qty > 0.0:
            lvls.append((px, qty))
    lvls.sort(key=lambda x: x[0], reverse=reverse)
    return tuple(lvls)


def fetch_wallex_orderbook(symbol: str, *, taker_bps: float = 13.0) -> VenueBook:
    now_s = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = _http_get_json(WALLEX_DEPTH_URL.format(symbol=symbol))
    res = payload.get("result") or {}
    bids = _parse_wallex_levels(res.get("bid") or [], reverse=True)
    asks = _parse_wallex_levels(res.get("ask") or [], reverse=False)
    if not bids or not asks:
        raise ValueError(f"empty Wallex orderbook for {symbol}")
    return VenueBook("wallex", symbol, bids, asks, taker_bps, now_s)


def fetch_nobitex_orderbook(symbol: str, *, taker_bps: float = 13.0) -> VenueBook:
    now_s = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = _http_get_json(NOBITEX_OB_URL.format(symbol=symbol))
    bids = _parse_nobitex_levels(payload.get("bids") or [], reverse=True)
    asks = _parse_nobitex_levels(payload.get("asks") or [], reverse=False)
    if not bids or not asks:
        raise ValueError(f"empty Nobitex orderbook for {symbol}")
    return VenueBook("nobitex", symbol, bids, asks, taker_bps, now_s)


def fetch_global_paxg_price() -> float | None:
    """Best-effort global PAXGUSDT reference price for XAUT discount/premium tilt."""
    for url, getter in (
        ("https://api.binance.com/api/v3/ticker/price?symbol=PAXGUSDT", lambda p: float(p["price"])),
        ("https://api.bybit.com/v5/market/tickers?category=spot&symbol=PAXGUSDT", lambda p: float(p["result"]["list"][0]["lastPrice"])),
    ):
        try:
            px = getter(_http_get_json(url, timeout=8.0))
            if math.isfinite(px) and px > 0.0:
                return px
        except Exception:
            continue
    return None


def fetch_live_feed_bundle(cfg: H2AConfig) -> ShadowFeedBundle:
    now_dt = datetime.now(UTC)
    btc_bars = tuple(fetch_wallex_daily_candles("BTCUSDT", days=120, now_utc=now_dt))
    gld_bars = tuple(fetch_wallex_daily_candles("XAUTUSDT", days=120, now_utc=now_dt))
    btc_books = (
        fetch_nobitex_orderbook("BTCUSDT", taker_bps=cfg.nobitex_taker_bps),
        fetch_wallex_orderbook("BTCUSDT", taker_bps=cfg.wallex_taker_bps),
    )
    gld_books = (
        fetch_nobitex_orderbook("XAUTUSDT", taker_bps=cfg.nobitex_taker_bps),
        fetch_wallex_orderbook("XAUTUSDT", taker_bps=cfg.wallex_taker_bps),
    )
    return ShadowFeedBundle(
        fetched_at_utc=now_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        btc_bars=btc_bars,
        gld_bars=gld_bars,
        btc_books=btc_books,
        gld_books=gld_books,
        global_paxg_price=fetch_global_paxg_price(),
    )


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS shadow_cohort_meta (
    cohort_id TEXT PRIMARY KEY,
    config_hash TEXT NOT NULL,
    config_json TEXT NOT NULL,
    created_at_utc TEXT NOT NULL,
    authority TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS shadow_observations (
    bar_date_utc TEXT PRIMARY KEY,
    fetched_at_utc TEXT NOT NULL,
    btc_close REAL NOT NULL,
    gld_close REAL NOT NULL,
    btc_ma50 REAL NOT NULL,
    btc_above_ma50 INTEGER NOT NULL,
    vol_btc REAL NOT NULL,
    vol_gld REAL NOT NULL,
    corr_bg REAL NOT NULL,
    books_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS shadow_decisions (
    bar_date_utc TEXT NOT NULL,
    arm_id TEXT NOT NULL,
    vol_target REAL NOT NULL,
    static_only INTEGER NOT NULL,
    target_wb REAL NOT NULL,
    target_wg REAL NOT NULL,
    realized_wb REAL NOT NULL,
    realized_wg REAL NOT NULL,
    pre_nav_usdt REAL NOT NULL,
    post_nav_usdt REAL NOT NULL,
    cash_usdt REAL NOT NULL,
    btc_qty REAL NOT NULL,
    gld_qty REAL NOT NULL,
    btc_mid REAL NOT NULL,
    gld_mid REAL NOT NULL,
    n_fills INTEGER NOT NULL,
    total_cost_usdt REAL NOT NULL,
    routed_saving_usdt REAL NOT NULL,
    decision_hash TEXT NOT NULL,
    PRIMARY KEY (bar_date_utc, arm_id)
);
CREATE TABLE IF NOT EXISTS shadow_fills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bar_date_utc TEXT NOT NULL,
    arm_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    venue TEXT NOT NULL,
    notional_usdt REAL NOT NULL,
    qty REAL NOT NULL,
    raw_vwap REAL NOT NULL,
    eff_price REAL NOT NULL,
    mid_ref REAL NOT NULL,
    taker_bps REAL NOT NULL,
    slippage_bps REAL NOT NULL,
    slice_250_eff_price REAL NOT NULL,
    alt_venue TEXT,
    alt_eff_price REAL,
    saving_bps_vs_alt REAL NOT NULL,
    full_fill INTEGER NOT NULL
);
"""

_IMMUTABLE_TABLES = ("shadow_observations", "shadow_decisions", "shadow_fills")


def _init_shadow_db(con: sqlite3.Connection, cfg: H2AConfig) -> None:
    con.executescript(_SCHEMA_SQL)
    for tbl in _IMMUTABLE_TABLES:
        for op in ("UPDATE", "DELETE"):
            con.execute(
                f"CREATE TRIGGER IF NOT EXISTS trg_no_{op.lower()}_{tbl} "
                f"BEFORE {op} ON {tbl} BEGIN "
                f"SELECT RAISE(ABORT, 'immutable shadow ledger'); END;"
            )
    c_hash = config_hash(cfg)
    c_json = json.dumps(asdict(cfg), sort_keys=True)
    con.execute(
        "INSERT OR IGNORE INTO shadow_cohort_meta (cohort_id, config_hash, config_json, created_at_utc, authority) "
        "VALUES (?, ?, ?, ?, ?)",
        ("H2A_FROZEN_2026_12_16", c_hash, c_json, datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), AUTHORITY_SHADOW_ONLY),
    )


def _latest_arm_state(
    con: sqlite3.Connection,
    arm: H2AArmSpec,
) -> tuple[ShadowPortfolioState, str | None]:
    row = con.execute(
        "SELECT bar_date_utc, cash_usdt, btc_qty, gld_qty, target_wb, target_wg "
        "FROM shadow_decisions WHERE arm_id=? ORDER BY bar_date_utc DESC LIMIT 1",
        (arm.arm_id,),
    ).fetchone()
    if row is None:
        return ShadowPortfolioState(arm.config.initial_capital_usdt, 0.0, 0.0, 0.0, 0.0), None
    return ShadowPortfolioState(float(row[1]), float(row[2]), float(row[3]), float(row[4]), float(row[5])), str(row[0])


def _fill_cost_and_saving(fills: tuple[ShadowFill, ...]) -> tuple[float, float]:
    cost = 0.0
    saving = 0.0
    for f in fills:
        cost += f.notional_usdt * (f.taker_bps + f.slippage_bps) / 10000.0
        saving += f.notional_usdt * max(0.0, f.saving_bps_vs_alt) / 10000.0
    return cost, saving


def _decision_hash(bar_date: str, arm_id: str, post_nav: float, cash: float, btc_q: float, gld_q: float) -> str:
    msg = f"{bar_date}|{arm_id}|{post_nav:.6f}|{cash:.6f}|{btc_q:.8f}|{gld_q:.8f}"
    return hashlib.sha256(msg.encode("utf-8")).hexdigest()


def _align_closes(
    btc_bars: tuple[tuple[str, float], ...],
    gld_bars: tuple[tuple[str, float], ...],
) -> tuple[list[str], list[float], list[float]]:
    b_map = dict(btc_bars)
    g_map = dict(gld_bars)
    dates = sorted(set(b_map) & set(g_map))
    if not dates:
        raise ValueError("no overlapping completed dates between BTCUSDT and XAUTUSDT")
    return dates, [b_map[d] for d in dates], [g_map[d] for d in dates]


def _compute_arm_scorecards(con: sqlite3.Connection) -> list[dict]:
    rows = con.execute(
        "SELECT arm_id, bar_date_utc, post_nav_usdt, n_fills, total_cost_usdt, routed_saving_usdt "
        "FROM shadow_decisions ORDER BY bar_date_utc ASC, arm_id ASC"
    ).fetchall()
    by_arm: dict[str, list[tuple[str, float, int, float, float]]] = {}
    for arm_id, bar_d, nav, nf, cost, sav in rows:
        by_arm.setdefault(str(arm_id), []).append((str(bar_d), float(nav), int(nf), float(cost), float(sav)))

    init_cap = FROZEN_ARMS[0].config.initial_capital_usdt
    static_rows = by_arm.get("STATIC_15") or []
    static_ret_pct = ((static_rows[-1][1] / init_cap) - 1.0) * 100.0 if static_rows else 0.0

    cards: list[dict] = []
    for arm_id in sorted(by_arm):
        items = by_arm[arm_id]
        peak = init_cap
        max_dd = 0.0
        for _, nav, _, _, _ in items:
            if nav > peak:
                peak = nav
            dd = ((peak - nav) / peak) * 100.0 if peak > 0.0 else 0.0
            if dd > max_dd:
                max_dd = dd
        cum_ret_pct = ((items[-1][1] / init_cap) - 1.0) * 100.0
        alpha_bps = (cum_ret_pct - static_ret_pct) * 100.0
        cards.append({
            "arm_id": arm_id,
            "days": len(items),
            "cum_ret_pct": cum_ret_pct,
            "alpha_bps": alpha_bps,
            "max_dd_pct": max_dd,
            "total_fills": sum(x[2] for x in items),
            "cum_cost": sum(x[3] for x in items),
            "cum_saving": sum(x[4] for x in items),
            "status": f"COLLECTING ({len(items)}/90 days) — ZERO LIVE AUTHORITY",
        })
    return cards


def _render_status_markdown(con: sqlite3.Connection, db_path: Path) -> str:
    meta = con.execute(
        "SELECT cohort_id, config_hash, authority, created_at_utc FROM shadow_cohort_meta LIMIT 1"
    ).fetchone()
    obs_rows = con.execute(
        "SELECT bar_date_utc, fetched_at_utc, btc_close, gld_close, btc_ma50, btc_above_ma50, vol_btc, vol_gld, corr_bg "
        "FROM shadow_observations ORDER BY bar_date_utc DESC LIMIT 10"
    ).fetchall()
    scorecards = _compute_arm_scorecards(con)
    latest_date = obs_rows[0][0] if obs_rows else "n/a"
    arm_rows = con.execute(
        "SELECT arm_id, vol_target, target_wb, target_wg, realized_wb, realized_wg, "
        "post_nav_usdt, cash_usdt, btc_qty, gld_qty, n_fills, total_cost_usdt, routed_saving_usdt "
        "FROM shadow_decisions WHERE bar_date_utc=? ORDER BY arm_id",
        (latest_date,),
    ).fetchall()
    fill_rows = con.execute(
        "SELECT bar_date_utc, arm_id, symbol, side, venue, notional_usdt, raw_vwap, eff_price, "
        "taker_bps, slippage_bps, slice_250_eff_price, alt_venue, saving_bps_vs_alt "
        "FROM shadow_fills ORDER BY id DESC LIMIT 15"
    ).fetchall()

    lines = [
        "# H2A Prospective Dual-Venue Shadow Status",
        "",
        f"- **Updated (UTC):** `{datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}`",
        f"- **Cohort:** `{meta[0]}` (`config_hash={meta[1][:12]}...`, `{meta[2]}`)",
        f"- **Ledger DB:** `{db_path}`",
        f"- **Latest Completed Bar:** `{latest_date}` (`{len(obs_rows)}` days recorded)",
        "",
        "## 0. Prospective Qualification Scorecard",
        "",
        "| Arm | Days | Cum Return | Alpha vs STATIC_15 | MaxDD | Total Fills | Cum Cost | Cum Route Saving | Gate Status |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for c in scorecards:
        lines.append(
            f"| `{c['arm_id']}` | `{c['days']}/90` | `{c['cum_ret_pct']:+.2f}%` | "
            f"`{c['alpha_bps']:+.1f} bps` | `{c['max_dd_pct']:.2f}%` | {c['total_fills']} | "
            f"`${c['cum_cost']:.2f}` | `${c['cum_saving']:.2f}` | `{c['status']}` |"
        )
    lines.extend([
        "",
        "## 1. Latest Arm Positions (`$10,000` Shadow Capital)",
        "",
        "| Arm | Vol Target | Target BTC / Gold | Realized BTC / Gold | Post NAV | Cash | BTC Qty | XAUT Qty | Fills | Est. Cost | Route Saving |",
        "| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for r in arm_rows:
        lines.append(
            f"| `{r[0]}` | `{r[1]*100:.0f}%` | `{r[2]*100:.1f}% / {r[3]*100:.1f}%` | "
            f"`{r[4]*100:.1f}% / {r[5]*100:.1f}%` | `${r[6]:,.2f}` | `${r[7]:,.2f}` | "
            f"`{r[8]:.6f}` | `{r[9]:.4f}` | {r[10]} | `${r[11]:.2f}` | `${r[12]:.2f}` |"
        )

    lines.extend([
        "",
        "## 2. Recent Completed Observations",
        "",
        "| Bar Date (UTC) | BTC Close | BTC 50d MA | BTC > MA50 | XAUT Close | Vol BTC | Vol XAUT | Corr |",
        "| --- | ---: | ---: | :---: | ---: | ---: | ---: | ---: |",
    ])
    for o in obs_rows:
        lines.append(
            f"| `{o[0]}` | `${o[2]:,.2f}` | `${o[4]:,.2f}` | `{'YES' if o[5] else 'NO'}` | "
            f"`${o[3]:,.2f}` | `{o[6]*100:.1f}%` | `{o[7]*100:.1f}%` | `{o[8]:+.2f}` |"
        )

    lines.extend([
        "",
        "## 3. Recent Smart-Routed Shadow Fills",
        "",
        "| Date | Arm | Symbol | Side | Venue | Notional | Raw VWAP | Eff Price | `$250` Slice Eff | Alt Venue | Saving |",
        "| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | --- | ---: |",
    ])
    for f in fill_rows:
        alt_v = f[11] or "-"
        lines.append(
            f"| `{f[0]}` | `{f[1]}` | `{f[2]}` | `{f[3]}` | `{f[4]}` | `${f[5]:,.2f}` | "
            f"`${f[6]:,.2f}` | `${f[7]:,.2f}` | `${f[10]:,.2f}` | `{alt_v}` | `{f[12]:+.1f} bps` |"
        )
    return "\n".join(lines) + "\n"


def run_shadow_tick(
    db_path: Path,
    report_path: Path,
    *,
    dry_run: bool = False,
    feed_bundle: ShadowFeedBundle | None = None,
) -> ShadowTickSummary:
    t0 = time.monotonic()
    bundle = feed_bundle or fetch_live_feed_bundle(FROZEN_ARMS[0].config)
    dates, btc_closes, gld_closes = _align_closes(bundle.btc_bars, bundle.gld_bars)
    bar_date = dates[-1]
    btc_mid = reference_mid_price(bundle.btc_books)
    gld_mid = reference_mid_price(bundle.gld_books)

    db_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path))
    try:
        _init_shadow_db(con, FROZEN_ARMS[0].config)
        con.commit()
        existing = con.execute(
            "SELECT arm_id, post_nav_usdt FROM shadow_decisions WHERE bar_date_utc=?",
            (bar_date,),
        ).fetchall()
        sig0 = compute_h2a_signal(btc_closes, gld_closes, FROZEN_ARMS[0].config)

        existing_map = {str(a): float(n) for a, n in existing}
        if not dry_run and len(existing_map) >= len(FROZEN_ARMS):
            report_path.write_text(_render_status_markdown(con, db_path), encoding="utf-8")
            return ShadowTickSummary(
                bar_date, True, False, sig0.btc_close, sig0.gld_close, sig0.btc_ma,
                sig0.btc_above_ma, existing_map, report_path,
            )

        arm_navs: dict[str, float] = dict(existing_map) if not dry_run else {}
        xaut_spread = (
            math.log(gld_mid / bundle.global_paxg_price)
            if bundle.global_paxg_price is not None and bundle.global_paxg_price > 0.0
            else None
        )
        books_blob = json.dumps(
            {
                "btc": [{"venue": b.venue, "bid": b.bids[0][0], "ask": b.asks[0][0]} for b in bundle.btc_books],
                "xaut": [{"venue": b.venue, "bid": b.bids[0][0], "ask": b.asks[0][0]} for b in bundle.gld_books],
                "elapsed_s": round(time.monotonic() - t0, 3),
            },
            sort_keys=True,
        )

        with con:
            if not dry_run:
                con.execute(
                    "INSERT OR IGNORE INTO shadow_observations "
                    "(bar_date_utc, fetched_at_utc, btc_close, gld_close, btc_ma50, btc_above_ma50, vol_btc, vol_gld, corr_bg, books_json) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        bar_date, bundle.fetched_at_utc, sig0.btc_close, sig0.gld_close,
                        sig0.btc_ma, int(sig0.btc_above_ma), sig0.vol_btc, sig0.vol_gld, sig0.corr_bg, books_blob,
                    ),
                )

            for arm in FROZEN_ARMS:
                if not dry_run and arm.arm_id in existing_map:
                    continue
                sig = compute_h2a_signal(btc_closes, gld_closes, arm.config)
                prior, prev_date = _latest_arm_state(con, arm)
                pre_nav = prior.cash_usdt + prior.btc_qty * btc_mid + prior.gld_qty * gld_mid
                cur_wb = (prior.btc_qty * btc_mid) / pre_nav if pre_nav > 0 else 0.0
                cur_wg = (prior.gld_qty * gld_mid) / pre_nav if pre_nav > 0 else 0.0
                is_month = (prev_date is None) or (bar_date[:7] != prev_date[:7])
                tgt_wb, tgt_wg = decide_rebalance_weights(
                    sig, cur_wb, cur_wg, prior.prev_wb, prior.prev_wg,
                    is_month_start=is_month, static_only=arm.static_only, deadband=arm.config.deadband,
                    xaut_spread=xaut_spread, xaut_tilt_thr=arm.xaut_tilt_thr, xaut_tilt_delta=arm.xaut_tilt_delta,
                )
                nxt, fills = apply_shadow_rebalance(
                    prior, tgt_wb, tgt_wg, bundle.btc_books, bundle.gld_books, arm.config,
                    xaut_maker_bps=arm.xaut_maker_bps,
                )
                post_nav = nxt.cash_usdt + nxt.btc_qty * btc_mid + nxt.gld_qty * gld_mid
                real_wb = (nxt.btc_qty * btc_mid) / post_nav if post_nav > 0 else 0.0
                real_wg = (nxt.gld_qty * gld_mid) / post_nav if post_nav > 0 else 0.0
                cost_u, save_u = _fill_cost_and_saving(fills)
                arm_navs[arm.arm_id] = post_nav

                if not dry_run:
                    con.execute(
                        "INSERT INTO shadow_decisions "
                        "(bar_date_utc, arm_id, vol_target, static_only, target_wb, target_wg, realized_wb, realized_wg, "
                        "pre_nav_usdt, post_nav_usdt, cash_usdt, btc_qty, gld_qty, btc_mid, gld_mid, n_fills, "
                        "total_cost_usdt, routed_saving_usdt, decision_hash) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            bar_date, arm.arm_id, arm.config.vol_target, int(arm.static_only),
                            tgt_wb, tgt_wg, real_wb, real_wg, pre_nav, post_nav,
                            nxt.cash_usdt, nxt.btc_qty, nxt.gld_qty, btc_mid, gld_mid,
                            len(fills), cost_u, save_u,
                            _decision_hash(bar_date, arm.arm_id, post_nav, nxt.cash_usdt, nxt.btc_qty, nxt.gld_qty),
                        ),
                    )
                    for fl in fills:
                        con.execute(
                            "INSERT INTO shadow_fills "
                            "(bar_date_utc, arm_id, symbol, side, venue, notional_usdt, qty, raw_vwap, eff_price, "
                            "mid_ref, taker_bps, slippage_bps, slice_250_eff_price, alt_venue, alt_eff_price, saving_bps_vs_alt, full_fill) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (
                                bar_date, arm.arm_id, fl.symbol, fl.side, fl.venue, fl.notional_usdt,
                                fl.qty, fl.raw_vwap, fl.eff_price, fl.mid_ref, fl.taker_bps,
                                fl.slippage_bps, fl.slice_250_eff_price, fl.alt_venue, fl.alt_eff_price,
                                fl.saving_bps_vs_alt, int(fl.full_fill),
                            ),
                        )

        if not dry_run:
            report_path.write_text(_render_status_markdown(con, db_path), encoding="utf-8")
        return ShadowTickSummary(
            bar_date, False, dry_run, sig0.btc_close, sig0.gld_close, sig0.btc_ma,
            sig0.btc_above_ma, arm_navs, report_path,
        )
    finally:
        con.close()
