"""Exploratory checkpoint diagnostics, with no qualification or execution authority.

The frozen document supplies the historical window and registered trial count.
It does not establish a fresh holdout, an empirical trial-Sharpe variance, venue
fee entitlement, elapsed prospective evidence, or installed executor state.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sqlite3
import urllib.request
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from statistics import mean, stdev

from gym.adapters.candle_reader import open_readonly_market_db
from gym.domain.async_covariance import (
    align_covariance_to_symbols,
    coarse_bar_shrunk_covariance,
)
from gym.domain.convex_optimizer import (
    OptimizationProblem,
    forecast_to_expected_return_bps,
    solve_convex_portfolio,
)
from gym.domain.forecast_graph import (
    CrossMarketBreadthRegimeNode,
    MultiHorizonEwmacNode,
)
from gym.domain.kalman_models import (
    DUAL_QUOTED_COINS,
    KalmanBasisFilter,
    leave_one_out_fx_interval,
)
from gym.domain.model import BookTop, TradeTick, dec, parse_ts
from gym.domain.passive_execution import PassiveOrderSpec, simulate_passive_orders
from gym.domain.signal_gatekeeper import (
    check_causality_perturbation,
    deflated_sharpe_probability,
    run_path_preserving_placebo,
)
from gym.domain.statistical_inference import pbo_rank_logit
from gym.domain.tca_markout import FillRecord, compute_fill_markouts
from gym.domain.venue_contracts import wallex_l1_fee_schedule
from gym.domain.volatility_models import OhlcBar, yang_zhang_volatility
from gym.services.governance.checkpoint_2027_02_08 import (
    HOLDOUT_END,
    HOLDOUT_START,
    REGISTERED_TRIALS,
)

HOLDOUT_CUTOFF = datetime.combine(HOLDOUT_START, datetime.min.time(), UTC)
HOLDOUT_STOP = datetime.combine(HOLDOUT_END + timedelta(days=1), datetime.min.time(), UTC)
CRYPTO_4YR = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT")


def _load_candles(con: sqlite3.Connection, symbol: str, resolution: str, *, limit: int = 25000) -> list[tuple[datetime, float, float, float, float]]:
    inst = con.execute("SELECT instrument_id FROM instruments WHERE symbol = ?", (symbol,)).fetchone()
    if inst is None:
        return []
    rows = con.execute(
        "SELECT t, o, h, l, c FROM venue_candles "
        "WHERE instrument_id = ? AND resolution = ? AND julianday(t) < julianday(?) "
        "ORDER BY julianday(t) DESC LIMIT ?",
        (inst[0], resolution, HOLDOUT_STOP.isoformat(), limit),
    ).fetchall()
    rows.reverse()
    out = []
    for ts_s, o, h, lo, c in rows:
        try:
            prices = tuple(float(v) for v in (o, h, lo, c))
            stamp = parse_ts(ts_s)
        except (ValueError, TypeError, OverflowError):
            continue
        if (all(math.isfinite(v) and v > 0 for v in prices)
                and prices[2] <= min(prices[0], prices[3])
                and prices[1] >= max(prices[0], prices[3]) and stamp < HOLDOUT_STOP):
            out.append((stamp, *prices))
    return out


def _metrics(returns: list[float], *, periods_per_year: float = 365.0,
             n_trials: int = REGISTERED_TRIALS,
             trial_sharpe_variance: float | None = None) -> dict:
    """Describe returns; DSR needs the actual trial census's empirical variance."""
    n = len(returns)
    unavailable = {"n": n, "ann_sharpe": None, "dsr": None, "ret_pct": None,
                   "max_dd_pct": None, "dsr_status": "UNAVAILABLE", "status": "INVALID_RETURNS"}
    if (not math.isfinite(periods_per_year) or periods_per_year <= 0
            or any(not math.isfinite(r) or r <= -1 for r in returns)):
        return unavailable
    if n < 5:
        return {**unavailable, "status": "INSUFFICIENT_OBSERVATIONS"}
    try:
        # statistics uses exact-ratio accumulation for floats. Repeated decimal
        # returns must have zero variance, without flooring real small variation.
        mean_r = mean(returns)
        std_r = stdev(returns)
    except ArithmeticError:
        return unavailable
    if not math.isfinite(mean_r) or not math.isfinite(std_r):
        return unavailable
    sr = mean_r / std_r if std_r > 0 else None
    if sr is not None and not math.isfinite(sr * math.sqrt(periods_per_year)):
        return unavailable
    dsr = None
    dsr_status = "UNAVAILABLE_TRIAL_SHARPE_VARIANCE"
    if sr is None:
        dsr_status = "UNDEFINED_ZERO_RETURN_VARIANCE"
    elif trial_sharpe_variance is not None:
        # The four local configurations are not a substitute for the 21-trial census.
        dsr = deflated_sharpe_probability(sr, n, n_trials, trial_sharpe_variance=trial_sharpe_variance)
        dsr_status = "EXPLORATORY_EMPIRICAL_VARIANCE_SUPPLIED"
    cum, peak, max_dd = 1.0, 1.0, 0.0
    for r in returns:
        cum *= (1.0 + r)
        if not math.isfinite(cum):
            return unavailable
        peak = max(peak, cum)
        max_dd = max(max_dd, (peak - cum) / peak)
    return {
        "n": n,
        "ann_sharpe": round(sr * math.sqrt(periods_per_year), 3) if sr is not None else None,
        "dsr": round(dsr, 4) if dsr is not None else None,
        "dsr_status": dsr_status,
        "status": "DESCRIPTIVE_ONLY",
        "ret_pct": round((cum - 1.0) * 100.0, 2),
        "max_dd_pct": round(max_dd * 100.0, 2),
    }


def _finite_number(value: object) -> bool:
    return type(value) in (float, int) and math.isfinite(value)


def _fresh_clock(event: str, available: str, as_of: datetime, max_age_s: float) -> bool:
    try:
        te, ta = parse_ts(event), parse_ts(available)
        return te <= ta <= as_of and 0 <= (as_of - te).total_seconds() <= max_age_s
    except (ValueError, TypeError, OverflowError, AttributeError):
        return False


def _depth5_valid(raw: str) -> bool:
    """Require five positive, ordered, noncrossed levels on both stored sides."""
    try:
        sides = json.loads(raw)
        if not isinstance(sides, list) or len(sides) != 2 or any(len(side) < 5 for side in sides):
            return False
        parsed = [[(Decimal(str(p)), Decimal(str(q))) for p, q in side[:5]] for side in sides]
        if any(not p.is_finite() or not q.is_finite() or p <= 0 or q <= 0 for side in parsed for p, q in side):
            return False
        bids, asks = parsed
        return (bids[0][0] < asks[0][0]
                and all(bids[i][0] > bids[i + 1][0] for i in range(4))
                and all(asks[i][0] < asks[i + 1][0] for i in range(4)))
    except (ValueError, TypeError, ArithmeticError, KeyError):
        return False


def check_g1_instant(wallex_db: Path, multi_venue_db: Path, *,
                     as_of: datetime | None = None, max_age_s: float = 120.0) -> dict:
    """Bounded snapshot diagnostic; historical non-null rows cannot prove freshness."""
    as_of = as_of or datetime.now(UTC)
    if as_of.tzinfo is None or not _finite_number(max_age_s) or max_age_s < 0:
        raise ValueError("a zoned cutoff and nonnegative finite maximum age are required")
    link_file = Path(os.environ.get("LOCALAPPDATA", "")) / "TradingGYM" / "workspace-link.txt"
    health_ok = False
    shards = 0
    markets = 0
    lag_s = None
    if link_file.exists():
        raw = link_file.read_text(encoding="utf-8").strip()
        m = re.match(r"^(https?://[^/?#]+)", raw)
        if m:
            try:
                h = json.loads(urllib.request.urlopen(f"{m.group(1)}/api/health", timeout=3).read().decode("utf-8"))
                health_ok = h.get("connected") is True
                shard_list = h.get("shards") or []
                shards = len(shard_list)
                markets = sum(int(s.get("markets", 0)) for s in shard_list)
                lag_s = h.get("last_frame_age_s")
            except Exception:
                pass

    depth5_rows = 0
    reasons = []
    if wallex_db.exists():
        con = open_readonly_market_db(wallex_db)
        try:
            rows = con.execute("SELECT ts_event, ts_avail, depth FROM book_top "
                               "WHERE depth IS NOT NULL ORDER BY rowid DESC LIMIT 512").fetchall()
            depth5_rows = sum(_fresh_clock(te, ta, as_of, max_age_s) and _depth5_valid(depth)
                              for te, ta, depth in rows)
        except sqlite3.Error:
            reasons.append("DEPTH_SCHEMA_OR_READ_UNAVAILABLE")
        finally:
            con.close()

    nbx_rows = 0
    if multi_venue_db.exists():
        mcon = open_readonly_market_db(multi_venue_db)
        try:
            rows = mcon.execute("SELECT ts_event, ts_avail, bid, ask, bid_qty, ask_qty FROM venue_quotes "
                                "WHERE venue='nobitex' ORDER BY rowid DESC LIMIT 512").fetchall()
            for te, ta, b, a, bq, aq in rows:
                try:
                    prices = [Decimal(str(v)) for v in (b, a, bq, aq)]
                    nbx_rows += int(_fresh_clock(te, ta, as_of, max_age_s)
                                    and all(v.is_finite() and v > 0 for v in prices)
                                    and prices[0] < prices[1])
                except (ValueError, TypeError, ArithmeticError):
                    continue
        except sqlite3.Error:
            reasons.append("NOBITEX_SCHEMA_OR_READ_UNAVAILABLE")
        finally:
            mcon.close()

    zero_lag = _finite_number(lag_s) and lag_s == 0
    passed = health_ok and zero_lag and markets >= 40 and shards >= 2 and depth5_rows > 0 and nbx_rows > 0
    return {
        "gate": "G1-Instant",
        "passed": passed,
        "collector_connected": health_ok,
        "shards": shards,
        "markets": markets,
        "lag_s": lag_s,
        "depth5_rows": depth5_rows,
        "nobitex_rows": nbx_rows,
        "as_of": as_of.isoformat(),
        "max_observation_age_s": max_age_s,
        "zero_lag_satisfied": zero_lag,
        "reasons": reasons,
        "evidence_status": "SNAPSHOT_DIAGNOSTIC_ONLY",
        "qualification": "NOT_ESTABLISHED",
    }


def eval_candidate_a_hourly_causal(con: sqlite3.Connection) -> dict:
    """Self-financing, next-open replay with explicit assumed costs and terminal inventory.

    Each fixed sleeve starts with 1/N cash. A prior close's decision trades at the
    next open. Holdings already owned earn the intervening price change. Fees
    change cash/units once; daily returns compound the resulting marked equity.
    The holdout begins at its opening mark before pending trades, and the final
    observed bar closes the valuation interval without fictional liquidation.
    """
    series: dict[str, dict[datetime, tuple[Decimal, Decimal]]] = {}
    for coin in DUAL_QUOTED_COINS:
        for quote in ("TMN", "USDT"):
            rows = _load_candles(con, f"{coin}{quote}", "1h", limit=20000)
            series[f"{coin}{quote}"] = {
                t: (Decimal(str(o)), Decimal(str(c))) for t, o, _, _, c in rows
                if t < HOLDOUT_STOP and all(math.isfinite(v) and v > 0 for v in (o, c))
            }
    active = [c for c in DUAL_QUOTED_COINS if series[f"{c}TMN"] and series[f"{c}USDT"]]
    if len(active) < 5:
        return {"status": "INSUFFICIENT_HOURLY_DATA", "aligned_hours": 0, "hourly_passes": False}
    aligned = sorted(set.intersection(*(set(series[f"{c}{q}"]) for c in active for q in ("TMN", "USDT"))))
    if len(aligned) < 200:
        return {"status": "INSUFFICIENT_HOURLY_DATA", "aligned_hours": len(aligned), "hourly_passes": False}

    initial = Decimal(1) / Decimal(len(DUAL_QUOTED_COINS))
    costs = {"wallex": Decimal("0.0015"), "nobitex": Decimal("0.0010")}
    sleeve_cash = dict.fromkeys(DUAL_QUOTED_COINS, initial)
    sleeve_cash[DUAL_QUOTED_COINS[-1]] = Decimal(1) - initial * (len(DUAL_QUOTED_COINS) - 1)
    states = {venue: {c: {"cash": sleeve_cash[c], "units": Decimal(0), "entry_cost": Decimal(0)}
                       for c in DUAL_QUOTED_COINS} for venue in costs}
    signals = {c: KalmanBasisFilter(z_entry=2.5, round_trip_usdt_maker_bps=45.0) for c in active}
    pending = dict.fromkeys(active, "")
    held_bars = dict.fromkeys(active, 0)
    factors: dict[str, dict[str, Decimal]] = {venue: {} for venue in costs}
    previous_equity = dict.fromkeys(costs, Decimal(1))
    fees_paid = dict.fromkeys(costs, Decimal(0))
    realized_pnl = dict.fromkeys(costs, Decimal(0))
    ledger: list[dict] = []
    btc_pos: list[float] = []
    btc_ret: list[float] = []
    dev_trades = hold_trades = 0
    opening_holdout = None
    prior_t = None

    for t in aligned:
        quotes: dict[str, BookTop] = {}
        for coin in active:
            for quote in ("TMN", "USDT"):
                close = series[f"{coin}{quote}"][t][1]
                sym = f"{coin}{quote}"
                quotes[sym] = BookTop(sym, t, close * Decimal("0.9995"), close * Decimal("1.0005"),
                                      Decimal("10"), Decimal("10"), frozenset())
        if opening_holdout is None and t >= HOLDOUT_CUTOFF:
            opening_equity = {
                venue: sum((state["cash"] + state["units"] * series[f"{coin}USDT"][t][0]
                            if state["units"] else state["cash"]
                            for coin, state in states[venue].items()), Decimal(0))
                for venue in costs
            }
            opening_holdout = {
                "at": t.isoformat(), "prior_marked_equity": str(previous_equity["wallex"]),
                "prior_mark_at": prior_t.isoformat() if prior_t else None,
                "marked_equity_before_trades_by_venue": {v: str(e) for v, e in opening_equity.items()},
                "basis": "current open before pending trades; pre-cutoff interval excluded",
                "inventory": {c: str(v["units"]) for c, v in states["wallex"].items() if v["units"]},
                "state_carried_from_development": bool(prior_t and prior_t < HOLDOUT_CUTOFF),
            }
            for venue in costs:
                if prior_t is not None and prior_t < HOLDOUT_CUTOFF and t == HOLDOUT_CUTOFF:
                    day = prior_t.date().isoformat()
                    factors[venue][day] *= opening_equity[venue] / previous_equity[venue]
                previous_equity[venue] = opening_equity[venue]
        for coin in active:
            price, close = series[f"{coin}USDT"][t]
            was_holding = states["wallex"][coin]["units"] > 0
            if coin == "BTC" and prior_t is not None and HOLDOUT_CUTOFF <= prior_t < t < HOLDOUT_STOP:
                btc_pos.append(float(was_holding))
                btc_ret.append(float(price / series[f"{coin}USDT"][prior_t][0] - 1))
            action = pending[coin]
            if action == "SELL" and was_holding:
                if t >= HOLDOUT_CUTOFF:
                    hold_trades += 1
                else:
                    dev_trades += 1
            for venue, fee_rate in costs.items():
                state = states[venue][coin]
                if action == "BUY" and not state["units"]:
                    spent = state["cash"]
                    units = spent / (price * (1 + fee_rate))
                    fee = units * price * fee_rate
                    state.update(cash=Decimal(0), units=units, entry_cost=spent)
                    delta = -spent
                elif action == "SELL" and state["units"]:
                    units = state["units"]
                    fee = units * price * fee_rate
                    delta = units * price - fee
                    realized_pnl[venue] += delta - state["entry_cost"]
                    state.update(cash=state["cash"] + delta, units=Decimal(0), entry_cost=Decimal(0))
                else:
                    continue
                fees_paid[venue] += fee
                ledger.append({"venue": venue, "coin": coin, "at": t.isoformat(), "side": action,
                               "units": str(units), "price": str(price), "fee": str(fee), "cash_delta": str(delta)})
            if action == "BUY" and not was_holding:
                held_bars[coin] = 0
            pending[coin] = ""
            estimate = leave_one_out_fx_interval(coin, quotes, t, max_skew_seconds=5.0, min_peers=4)
            if estimate.fx_center is None:
                continue
            out = signals[coin].update(as_of=t, coin_tmn_mid=series[f"{coin}TMN"][t][1],
                                       coin_usdt_mid=close, peer_fx_center=estimate.fx_center)
            if not states["wallex"][coin]["units"] and out.forecast_usdt_leg > 0:
                pending[coin] = "BUY"
            elif states["wallex"][coin]["units"]:
                held_bars[coin] += 1
                if out.z_score <= 0 or held_bars[coin] >= 48:
                    pending[coin] = "SELL"
        for venue in costs:
            equity = sum((state["cash"] + state["units"] * series[f"{coin}USDT"][t][0]
                          if state["units"] else state["cash"] for coin, state in states[venue].items()), Decimal(0))
            day = t.date().isoformat()
            factors[venue][day] = factors[venue].get(day, Decimal(1)) * equity / previous_equity[venue]
            previous_equity[venue] = equity
        prior_t = t

    # Value the final owned interval at its close, including any terminal stock.
    # The final close's pending signal cannot trade outside the observed window.
    last_t = aligned[-1]
    if "BTC" in active and HOLDOUT_CUTOFF <= last_t < HOLDOUT_STOP:
        last_open, last_close = series["BTCUSDT"][last_t]
        btc_pos.append(float(states["wallex"]["BTC"]["units"] > 0))
        btc_ret.append(float(last_close / last_open - 1))
    for venue in costs:
        close_equity = sum((state["cash"] + state["units"] * series[f"{coin}USDT"][last_t][1]
                            if state["units"] else state["cash"]
                            for coin, state in states[venue].items()), Decimal(0))
        factors[venue][last_t.date().isoformat()] *= close_equity / previous_equity[venue]
        previous_equity[venue] = close_equity

    def split_returns(venue: str, holdout: bool) -> list[float]:
        return [float(factor - 1) for day, factor in sorted(factors[venue].items())
                if (day >= HOLDOUT_START.isoformat()) == holdout]

    dev_returns, hold_returns = split_returns("wallex", False), split_returns("wallex", True)
    dev_m, hold_m = _metrics(dev_returns), _metrics(hold_returns)
    placebo_p = (run_path_preserving_placebo(btc_ret, btc_pos, replications=500).p_value
                 if len(btc_ret) >= 20 else None)
    hold_times = [t for t in aligned if HOLDOUT_CUTOFF <= t < HOLDOUT_STOP]
    expected_hours = int((HOLDOUT_STOP - HOLDOUT_CUTOFF).total_seconds() // 3600)
    complete = (len(hold_times) == expected_hours and hold_times[0] == HOLDOUT_CUTOFF
                and hold_times[-1] == HOLDOUT_STOP - timedelta(hours=1)
                and all(b - a == timedelta(hours=1) for a, b in zip(hold_times, hold_times[1:])))
    terminal = {}
    for venue in costs:
        terminal[venue] = {
            "cash": str(sum((s["cash"] for s in states[venue].values()), Decimal(0))),
            "marked_equity": str(previous_equity[venue]), "fees_paid": str(fees_paid[venue]),
            "realized_pnl": str(realized_pnl[venue]),
            "inventory": {c: {"units": str(s["units"]), "mark": str(series[f"{c}USDT"][last_t][1]),
                              "entry_cash": str(s["entry_cost"])} for c, s in states[venue].items() if s["units"]},
            "marked_at": (last_t + timedelta(hours=1)).isoformat(), "mark_basis": "final observed bar close",
            "liquidation_performed": False,
        }
    hold_net = math.prod(1 + r for r in hold_returns) - 1
    return {
        "schema": "instant-hourly-diagnostic/2", "status": "OK", "qualification": "NOT_ESTABLISHED",
        "aligned_hours": len(aligned), "active_coins": active,
        "holdout_start": HOLDOUT_CUTOFF.isoformat(), "holdout_stop_exclusive": HOLDOUT_STOP.isoformat(),
        "holdout_clock_complete": complete, "opening_holdout": opening_holdout,
        "dev_trades": dev_trades, "holdout_trades": hold_trades,
        "dev_wlx_net_bps": 10000 * (math.prod(1 + r for r in dev_returns) - 1),
        "holdout_wlx_net_bps": 10000 * hold_net,
        "holdout_nbx_net_bps": 10000 * (math.prod(1 + r for r in split_returns("nobitex", True)) - 1),
        "net_bps_definition": "compounded portfolio equity return from opening mark before trades to final bar close; includes marked open inventory",
        "dev_metrics": dev_m, "holdout_metrics": hold_m, "holdout_placebo_p": placebo_p,
        "cost_assumptions": {"scope": "scenario, not verified account fees or executable depth",
                             "per_side_cash_fee_rate": {v: str(r) for v, r in costs.items()}},
        "terminal": terminal, "cashflow_ledger": ledger,
        "hourly_passes": bool(complete and _finite_number(hold_m.get("dsr")) and hold_m["dsr"] >= 0.95
                              and hold_net > 0 and _finite_number(placebo_p) and 0 <= placebo_p < 0.05),
    }


def eval_candidate_a_orderbook_adversarial(con: sqlite3.Connection, *, lookback_hours: int = 72) -> dict:
    """Real tick-level book_top + trades replay under duplicate_print_mode='adversarial_lower_bound'."""
    latest_row = con.execute("SELECT MAX(ts_avail) FROM book_top").fetchone()
    if not latest_row or not latest_row[0]:
        return {"status": "NO_BOOK_TOP"}
    latest_ts = parse_ts(latest_row[0])
    since_iso = (latest_ts - timedelta(hours=lookback_hours)).isoformat().replace("+00:00", "Z")

    books_by_sym: dict[str, list[BookTop]] = {}
    trades_by_sym: dict[str, list[TradeTick]] = {}
    for coin in DUAL_QUOTED_COINS:
        for q in ("TMN", "USDT"):
            sym = f"{coin}{q}"
            row = con.execute("SELECT instrument_id FROM instruments WHERE symbol = ?", (sym,)).fetchone()
            if not row:
                continue
            iid = row[0]
            b_rows = con.execute(
                "SELECT ts_avail, bid, ask, bid_qty, ask_qty FROM book_top "
                "WHERE instrument_id = ? AND ts_avail >= ? AND bid IS NOT NULL AND ask IS NOT NULL "
                "ORDER BY ts_avail DESC LIMIT 5000",
                (iid, since_iso),
            ).fetchall()
            b_rows.reverse()
            books_by_sym[sym] = [BookTop(sym, parse_ts(t), dec(b), dec(a), dec(bq or "0"), dec(aq or "0"), frozenset()) for t, b, a, bq, aq in b_rows]
            if q == "USDT":
                t_rows = con.execute(
                    "SELECT ts_event, ts_avail, price, qty, aggressor FROM trades "
                    "WHERE instrument_id = ? AND ts_avail >= ? ORDER BY ts_avail DESC LIMIT 10000",
                    (iid, since_iso),
                ).fetchall()
                t_rows.reverse()
                trades_by_sym[sym] = [TradeTick(sym, parse_ts(te), parse_ts(ta), dec(p), dec(qty), str(agg)) for te, ta, p, qty, agg in t_rows if p and qty]

    # Resample to 1-minute grid over the real book_top span using latest real bid/ask at or before t
    all_mins = sorted({b.ts_avail.replace(second=0, microsecond=0) for rows in books_by_sym.values() for b in rows})
    sched = wallex_l1_fee_schedule("USDT")
    total_signals = 0
    total_filled_entries = 0
    total_net_usdt = Decimal(0)
    fill_recs: list[FillRecord] = []

    for coin in DUAL_QUOTED_COINS:
        usdt_sym = f"{coin}USDT"
        tmn_sym = f"{coin}TMN"
        u_books = books_by_sym.get(usdt_sym, [])
        u_trades = trades_by_sym.get(usdt_sym, [])
        t_books = books_by_sym.get(tmn_sym, [])
        if len(u_books) < 50 or len(t_books) < 50:
            continue

        kf = KalmanBasisFilter(z_entry=2.5, round_trip_usdt_maker_bps=45.0)
        specs: list[PassiveOrderSpec] = []
        entry_mids: dict[str, Decimal] = {}
        last_sig_at: datetime | None = None

        # Pointers into each symbol's book_top list
        ptrs = {s: 0 for s in books_by_sym}
        for t in all_mins:
            quotes: dict[str, BookTop] = {}
            for s, rows in books_by_sym.items():
                if not rows:
                    continue
                p = ptrs[s]
                while p + 1 < len(rows) and rows[p + 1].ts_avail <= t:
                    p += 1
                ptrs[s] = p
                if rows[p].ts_avail <= t:
                    quotes[s] = rows[p]
            if usdt_sym not in quotes or tmn_sym not in quotes:
                continue
            est = leave_one_out_fx_interval(coin, quotes, t, max_skew_seconds=30.0, min_peers=4)
            if est.fx_center is None:
                continue
            qu, qt = quotes[usdt_sym], quotes[tmn_sym]
            assert qu.bid and qu.ask and qt.bid and qt.ask
            u_mid = (qu.bid + qu.ask) / Decimal(2)
            t_mid = (qt.bid + qt.ask) / Decimal(2)
            out = kf.update(as_of=t, coin_tmn_mid=t_mid, coin_usdt_mid=u_mid, peer_fx_center=est.fx_center)
            if out.forecast_usdt_leg > 0 and (last_sig_at is None or (t - last_sig_at).total_seconds() >= 900):
                qty = (Decimal("100") / u_mid).quantize(Decimal("0.000001"))
                oid = f"{usdt_sym}-{len(specs)}"
                specs.append(PassiveOrderSpec(oid, usdt_sym, "BUY", qty, qu.bid, t, post_only=True, max_wait_s=600.0))
                entry_mids[oid] = u_mid
                last_sig_at = t

        total_signals += len(specs)
        if not specs:
            continue
        results = simulate_passive_orders(specs, u_books, u_trades, sched, duplicate_print_mode="adversarial_lower_bound")
        for spec, res in zip(specs, results, strict=True):
            if res.filled_qty <= 0 or res.avg_fill_price is None:
                continue
            total_filled_entries += 1
            # Exit: rest passive SELL at ask for up to 30m, else compulsory taker unwind at bid
            exit_start = res.completed_at + timedelta(seconds=60)
            exit_top = next((b for b in u_books if b.ts_avail >= exit_start), u_books[-1])
            assert exit_top.ask and exit_top.bid
            net_base = res.filled_qty - res.total_fee_base
            sell_spec = PassiveOrderSpec(f"x-{spec.order_id}", usdt_sym, "SELL", net_base, exit_top.ask, exit_start, post_only=True, max_wait_s=1800.0)
            sell_res = simulate_passive_orders([sell_spec], u_books, u_trades, sched, duplicate_print_mode="adversarial_lower_bound")[0]
            proceeds = Decimal(0)
            if sell_res.filled_qty > 0 and sell_res.avg_fill_price is not None:
                proceeds += sell_res.filled_qty * sell_res.avg_fill_price - sell_res.total_fee_quote
            rem = net_base - sell_res.filled_qty
            if rem > 0:
                end_top = next((b for b in reversed(u_books) if b.ts_avail <= exit_start + timedelta(seconds=1800)), u_books[-1])
                assert end_top.bid
                _, taker_rate = sched.effective_rates(end_top.ts_avail)
                proceeds += rem * end_top.bid * (Decimal(1) - taker_rate)
            cost_basis = res.filled_qty * res.avg_fill_price
            total_net_usdt += proceeds - cost_basis
            for fl in res.fills:
                fill_recs.append(FillRecord(usdt_sym, "BUY", fl.ts_fill, fl.price, fl.qty, entry_mids[spec.order_id], entry_mids[spec.order_id], fl.fee_amount * fl.price))

    mk_cov = compute_fill_markouts(fill_recs, books_by_sym, horizons_s=(300,)).coverage_by_horizon.get(300, 0.0) if fill_recs else 0.0
    return {
        "status": "OK",
        "lookback_hours": lookback_hours,
        "signals": total_signals,
        "filled_entries": total_filled_entries,
        "net_usdt_adversarial": round(float(total_net_usdt), 4),
        "markout_5m_coverage": round(mk_cov, 4),
        "profitable_l1_replay_diagnostic": total_filled_entries >= 3 and total_net_usdt > 0,
        "orderbook_passes": False,
        "qualification": "NOT_ESTABLISHED",
        "limitations": ["L1 exit prices do not establish executable depth for full liquidation",
                        "independent overlapping order probes do not establish shared cash feasibility",
                        "historical replay does not establish a fresh prospective cohort"],
    }


def eval_candidate_b_sealed_holdout(con: sqlite3.Connection) -> dict:
    """Historical allocation diagnostic restricted to the frozen end date."""
    candles_by_sym: dict[str, dict[datetime, tuple[float, float, float, float]]] = {}
    for sym in CRYPTO_4YR:
        rows = _load_candles(con, sym, "1d", limit=3000)
        candles_by_sym[sym] = {t: (o, h, lo, c) for t, o, h, lo, c in rows if t < HOLDOUT_STOP}
    common = sorted(set.intersection(*(set(d.keys()) for d in candles_by_sym.values())))
    if len(common) < 200:
        return {"status": "INSUFFICIENT_DATA"}

    ra_grid = (1.0, 1.5, 2.0, 2.5)
    returns_by_cfg: dict[str, list[float]] = {f"ra_{ra}": [] for ra in ra_grid}
    dates_eval: list[datetime] = []
    pos_primary: list[float] = []
    mkt_primary: list[float] = []

    for ra in ra_grid:
        ewmacs = {s: MultiHorizonEwmacNode(pairs=((8, 32), (16, 64), (32, 128))) for s in CRYPTO_4YR}
        reg_node = CrossMarketBreadthRegimeNode()
        w = [0.0] * len(CRYPTO_4YR)
        ret_hist: dict[str, list[float]] = {s: [] for s in CRYPTO_4YR}
        ohlc_hist: dict[str, list[OhlcBar]] = {s: [] for s in CRYPTO_4YR}
        h_days = 25.0
        sqrt_h = math.sqrt(h_days)

        for idx in range(1, len(common)):
            t_prev, t_curr = common[idx - 1], common[idx]
            day_r = []
            for sym in CRYPTO_4YR:
                o, h, lo, c = candles_by_sym[sym][t_curr]
                c_prev = candles_by_sym[sym][t_prev][3]
                r = (c - c_prev) / c_prev
                day_r.append(r)
                ret_hist[sym].append(r)
                ohlc_hist[sym].append(OhlcBar(o, h, lo, c))

            port_r = sum(wi * ri for wi, ri in zip(w, day_r, strict=True))
            raw_f = [ewmacs[s].update(candles_by_sym[s][t_curr][3]) for s in CRYPTO_4YR]
            reg_m = reg_node.evaluate(sum(1 for f in raw_f if f > 0) / len(CRYPTO_4YR), floor=0.25)

            if idx >= 65:
                cov_syms, cov_d_raw = coarse_bar_shrunk_covariance({s: ret_hist[s][-60:] for s in CRYPTO_4YR}, shrinkage=0.25)
                cov_d = align_covariance_to_symbols(CRYPTO_4YR, cov_syms, cov_d_raw)
                cov_h = tuple(tuple(v * h_days for v in row) for row in cov_d)
                vols = [yang_zhang_volatility(ohlc_hist[s][-20:]) * sqrt_h * 10000.0 for s in CRYPTO_4YR]
                mu_h = tuple(forecast_to_expected_return_bps(f * reg_m, 0.08, vb) / 10000.0 for f, vb in zip(raw_f, vols, strict=True))
                prob = OptimizationProblem(CRYPTO_4YR, mu_h, tuple(w), cov_h, (0.0013,) * 4, (0.0020,) * 4, risk_aversion=ra, max_weight=0.35, cash_buffer=0.05)
                new_w = list(solve_convex_portfolio(prob).weights)
                tc = sum(abs(a - b) for a, b in zip(new_w, w, strict=True)) * 0.0013
                returns_by_cfg[f"ra_{ra}"].append(port_r - tc)
                if ra == 1.5:
                    dates_eval.append(t_curr)
                    pos_primary.append(w[0])
                    mkt_primary.append(day_r[0])
                w = new_w

    primary = returns_by_cfg["ra_1.5"]
    dev_rets = [r for d, r in zip(dates_eval, primary, strict=True) if d < HOLDOUT_CUTOFF]
    hold_rets = [r for d, r in zip(dates_eval, primary, strict=True) if HOLDOUT_CUTOFF <= d < HOLDOUT_STOP]
    dev_m, hold_m, full_m = _metrics(dev_rets), _metrics(hold_rets), _metrics(primary)
    pbo_val = pbo_rank_logit(returns_by_cfg, n_groups=6, n_test_groups=2, embargo=5).get("pbo")
    hold_market = [r for d, r in zip(dates_eval, mkt_primary, strict=True) if HOLDOUT_CUTOFF <= d < HOLDOUT_STOP]
    hold_positions = [p for d, p in zip(dates_eval, pos_primary, strict=True) if HOLDOUT_CUTOFF <= d < HOLDOUT_STOP]
    placebo_p = (run_path_preserving_placebo(hold_market, hold_positions, replications=500).p_value
                 if len(hold_market) >= 20 else None)
    hold_times = [d for d in dates_eval if HOLDOUT_CUTOFF <= d < HOLDOUT_STOP]
    expected_days = (HOLDOUT_STOP - HOLDOUT_CUTOFF).days
    complete = (len(hold_times) == expected_days and hold_times[0] == HOLDOUT_CUTOFF
                and hold_times[-1] == HOLDOUT_STOP - timedelta(days=1)
                and all(b - a == timedelta(days=1) for a, b in zip(hold_times, hold_times[1:])))
    btc_closes = [candles_by_sym["BTCUSDT"][d][3] for d in common[:150]]

    def _stateful_ewmac(ps: list[float]) -> list[float]:
        node = MultiHorizonEwmacNode(pairs=((8, 32), (16, 64)))
        return [node.update(p) for p in ps]

    causal_ok = check_causality_perturbation(_stateful_ewmac, btc_closes, cutoff_index=100)

    return {
        "status": "OK",
        "dev_metrics": dev_m,
        "holdout_365d_metrics": hold_m,
        "full_metrics": full_m,
        "cpcv_pbo": round(float(pbo_val), 4) if pbo_val is not None else None,
        "placebo_p": round(placebo_p, 4) if placebo_p is not None else None,
        "causality_ok": causal_ok,
        "holdout_start": HOLDOUT_CUTOFF.isoformat(),
        "holdout_stop_exclusive": HOLDOUT_STOP.isoformat(),
        "holdout_clock_complete": complete,
        "qualification": "NOT_ESTABLISHED",
        "pbo_scope": "exploratory grid comparison including the historical evaluation window",
        "passes_g2_instant": bool(complete and _finite_number(hold_m.get("dsr")) and hold_m["dsr"] >= 0.95
                                  and _finite_number(hold_m.get("ann_sharpe")) and hold_m["ann_sharpe"] > 0
                                  and causal_ok is True and _finite_number(pbo_val) and 0 <= pbo_val < 0.50
                                  and _finite_number(placebo_p) and 0 <= placebo_p < 0.05),
    }


def write_instant_report(
    path: Path,
    g1: dict,
    cand_a_h: dict,
    cand_a_ob: dict,
    cand_b: dict,
    *,
    g3: dict | None = None,
) -> None:
    a_pass = cand_a_h.get("hourly_passes") is True and cand_a_ob.get("orderbook_passes") is True
    b_pass = cand_b.get("passes_g2_instant") is True
    g3_status = "UNVERIFIED_RECEIPT" if isinstance(g3, dict) else "UNKNOWN"
    lines = [
        "# Exploratory checkpoint diagnostics", "",
        "**Qualification: NOT_ESTABLISHED. Funded authority: none.**", "",
        f"Evaluated UTC: `{datetime.now(UTC).isoformat()}`.",
        "This packet describes replay and snapshot checks. It is not a ratified checkpoint decision, "
        "a fresh holdout receipt, or evidence of installed executor state.", "",
        f"Historical evaluation window: `{HOLDOUT_START}` through `{HOLDOUT_END}` inclusive. "
        f"Registered trial count: `{REGISTERED_TRIALS}`. DSR is unavailable without the actual census's "
        "empirical per-period Sharpe variance; no substitute variance is assumed.", "",
        "## Diagnostic summary", "",
        "| Diagnostic | Result | Interpretation |", "|---|---|---|",
        f"| Feed snapshot | {'CHECKS_MET' if g1.get('passed') is True else 'NOT_MET'} | "
        f"Connected={g1.get('collector_connected')}; markets={g1.get('markets')}; shards={g1.get('shards')}; "
        f"lag={g1.get('lag_s')}s; fresh valid depth5 rows={g1.get('depth5_rows')}; "
        f"fresh valid Nobitex rows={g1.get('nobitex_rows')} |",
        f"| Candidate A | {'CHECKS_MET' if a_pass else 'NOT_MET'} | Hourly={cand_a_h.get('hourly_passes')}; "
        f"book replay={cand_a_ob.get('orderbook_passes')}; scenario costs are explicit assumptions |",
        f"| Candidate B | {'CHECKS_MET' if b_pass else 'NOT_MET'} | Requires complete fixed window, "
        "holdout DSR, positive holdout Sharpe, placebo, causality and bounded PBO |",
        f"| Safety-suite receipt | **{g3_status}** | A supplied status does not establish freshness, "
        "source binding, or installed-host qualification |",
        "| Owner checkpoint decision | OPEN | The dated decision and policy reconciliation remain separate |", "",
        "## Candidate A — self-financing next-open scenario", "",
        "Prior holdings earn the interval price change. Pending decisions then trade at the current open. "
        "Cash and units pay each assumed fee once; daily equity returns compound. Portfolio net basis points "
        "are distinct from a sum of unweighted trade returns.", "",
        f"- Aligned hours: {cand_a_h.get('aligned_hours')}; complete fixed holdout clock: "
        f"{cand_a_h.get('holdout_clock_complete')}.",
        f"- Development closed trades: {cand_a_h.get('dev_trades')}; holdout closed trades: "
        f"{cand_a_h.get('holdout_trades')}; holdout placebo p: {cand_a_h.get('holdout_placebo_p')}.",
        f"- Wallex scenario holdout portfolio net: {cand_a_h.get('holdout_wlx_net_bps')} bps; "
        f"Nobitex scenario: {cand_a_h.get('holdout_nbx_net_bps')} bps.",
        f"- Cost assumptions: `{json.dumps(cand_a_h.get('cost_assumptions', {}), sort_keys=True)}`.",
        f"- Opening holdout state: `{json.dumps(cand_a_h.get('opening_holdout'), sort_keys=True)}`.",
        f"- Terminal cash, marked holdings and realized P&L: `{json.dumps(cand_a_h.get('terminal', {}), sort_keys=True)}`.",
        "Open holdings remain explicit. Marked inventory is not assumed to be liquidated at executable depth.", "",
        "## Candidate A — order-book diagnostic limitations", "",
        f"L1 modeled net: {cand_a_ob.get('net_usdt_adversarial')} USDT; filled entries: "
        f"{cand_a_ob.get('filled_entries')}; five-minute markout coverage: {cand_a_ob.get('markout_5m_coverage')}.",
        "L1 prices and independent order probes do not prove full-quantity closeout or shared cash feasibility. "
        "This path cannot pass qualification.", "",
        "## Candidate B — fixed-window historical allocation replay", "",
    ]
    for label, metrics in (("Development", cand_b.get("dev_metrics", {})),
                           ("Historical holdout", cand_b.get("holdout_365d_metrics", {})),
                           ("Full descriptive window", cand_b.get("full_metrics", {}))):
        lines.append(f"- {label}: `{json.dumps(metrics, sort_keys=True)}`.")
    lines += [f"- Holdout clock complete: {cand_b.get('holdout_clock_complete')}; "
              f"holdout placebo p: {cand_b.get('placebo_p')}; exploratory PBO: {cand_b.get('cpcv_pbo')}.",
              "", "No fresh sealed evaluation, elapsed prospective result, account fee entitlement, "
              "owner ratification, or installed execution state is inferred from this report."]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _run_g3_safety_suite() -> dict:
    """Execute the safety-boundary pytest suite and return a typed G3 receipt."""
    import subprocess
    import sys

    gym_core = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_regressions_safety_boundaries.py", "-q"],
        cwd=str(gym_core),
        capture_output=True,
        text=True,
        check=False,
    )
    summary = (proc.stdout or proc.stderr or "").strip().splitlines()[-1] if (proc.stdout or proc.stderr) else "no output"
    return {
        "status": "PASS" if proc.returncode == 0 else "FAIL",
        "detail": f"Live pytest safety suite: `{summary}`",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run strict instant zero-wait G1/G2/G3 gate verification")
    parser.add_argument("--wallex-db", type=Path, default=Path("../data/live/market.db"))
    parser.add_argument("--multi-venue-db", type=Path, default=Path("../data/live/multi_venue_quotes.sqlite3"))
    parser.add_argument("--report", type=Path, default=Path("../evidence/archive/audits/instant-gate-report.md"))
    parser.add_argument("--g3-receipt", type=Path, default=None, help="Optional typed JSON receipt for G3")
    parser.add_argument("--run-g3", action="store_true", help="Run live G3 safety-boundary pytest suite")
    args = parser.parse_args()

    g3: dict | None = None
    if args.run_g3:
        g3 = _run_g3_safety_suite()
    elif args.g3_receipt is not None and args.g3_receipt.is_file():
        g3 = json.loads(args.g3_receipt.read_text(encoding="utf-8"))

    g1 = check_g1_instant(args.wallex_db, args.multi_venue_db)
    con = open_readonly_market_db(args.wallex_db)
    try:
        cand_a_h = eval_candidate_a_hourly_causal(con)
        cand_a_ob = eval_candidate_a_orderbook_adversarial(con, lookback_hours=72)
        cand_b = eval_candidate_b_sealed_holdout(con)
    finally:
        con.close()
    write_instant_report(args.report, g1, cand_a_h, cand_a_ob, cand_b, g3=g3)
    print(f"Wrote {args.report} | G1={g1['passed']} | G3={g3['status'] if g3 else 'UNKNOWN'} | A_hourly={cand_a_h.get('hourly_passes')} | A_orderbook={cand_a_ob.get('orderbook_passes')} | B={cand_b.get('passes_g2_instant')}")


if __name__ == "__main__":
    main()
