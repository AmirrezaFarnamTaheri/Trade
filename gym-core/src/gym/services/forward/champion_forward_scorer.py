"""Forward paper-journal event mark-to-market, sizing, rebalancing, and e-process scorer."""
from __future__ import annotations

import math
import sys
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median

from ...adapters.candle_reader import open_readonly_market_db
from ...domain.model import parse_ts
from .io_utils import read_jsonl_records, readonly_snapshot

DEFAULT_MAX_QUOTE_AGE_S = 1800.0
MAX_FILL_QUOTE_AGE_S = 30.0
iter_valid_jsonl_records = read_jsonl_records


def _cfj():
    return sys.modules[__package__ + ".champion_forward_journal"]


def _extract_fresh_venue_mid(
    q: dict,
    venue: str,
    ev_ts: datetime,
    max_quote_age_s: float,
) -> float | None:
    raw_mid = q.get(f"{venue}_mid")
    if raw_mid is None:
        return None
    try:
        mid = float(raw_mid)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(mid) or mid <= 0.0:
        return None
    ts_str = q.get(f"{venue}_ts")
    if not ts_str:
        return None
    try:
        age_s = (ev_ts - parse_ts(ts_str)).total_seconds()
    except Exception:
        return None
    if age_s > max_quote_age_s or age_s < 0:
        return None
    return mid


def _resolve_event_prices(
    rec: dict,
    bar_marks: dict[str, list[tuple[datetime, float]]],
    ev_ts: datetime,
    *,
    max_quote_age_s: float = DEFAULT_MAX_QUOTE_AGE_S,
) -> dict[str, float]:
    """Resolve strictly causal, route-consistent, non-stale prices at ev_ts."""
    from bisect import bisect_right

    px: dict[str, float] = {}
    for sym, q in (rec.get("live_quotes") or {}).items():
        if not isinstance(q, dict):
            continue
        rec_venue = q.get("recommended_venue")
        order = ("wallex", "nobitex") if rec_venue == "wallex" else ("nobitex", "wallex")
        for venue in order:
            mid = _extract_fresh_venue_mid(q, venue, ev_ts, max_quote_age_s)
            if mid is not None:
                px[sym] = mid
                break
    for sym, series in bar_marks.items():
        if sym in px or not series:
            continue
        ts_only = [t for t, _ in series]
        pos = bisect_right(ts_only, ev_ts) - 1
        if pos >= 0:
            px[sym] = series[pos][1]
    return px


def _sized_order(symbol, delta_units, quotes, ev_ts, max_age, used):
    """Return the preferred fresh side and its remaining displayed quantity."""
    q = quotes.get(symbol) or {}
    venues = ("wallex", "nobitex") if q.get("recommended_venue") == "wallex" else ("nobitex", "wallex")
    side = "ask" if delta_units > 0 else "bid"
    max_age = min(MAX_FILL_QUOTE_AGE_S, max_age)
    for venue in venues:
        if _extract_fresh_venue_mid(q, venue, ev_ts, max_age) is None:
            continue
        try:
            event = q.get(f"{venue}_event_ts")
            if event and not 0 <= (ev_ts - parse_ts(event)).total_seconds() <= max_age:
                continue
            bid, ask, qty = (float(q[f"{venue}_{field}"]) for field in ("bid", "ask", f"{side}_qty"))
        except (KeyError, TypeError, ValueError):
            continue
        if not all(math.isfinite(v) and v > 0 for v in (bid, ask, qty)) or ask <= bid:
            continue
        key = (symbol, venue, event or q[f"{venue}_ts"], side)
        available = qty - used.get(key, 0.0)
        if available > 0:
            return (ask if side == "ask" else bid), min(abs(delta_units), available), key
    return None


def _rebalance_forward_event(
    cash: float,
    units: dict[str, float],
    targets: dict[str, float],
    px_map: dict[str, float],
    nav: float,
    leg_fee_bps: float,
    unpriced: set[str],
    *, execution_book=None,
) -> tuple[float, float, int]:
    """Order-invariant two-pass event rebalance: sells release cash first, then buys allocate from available cash."""
    used = execution_book[-1] if execution_book is not None else {}
    fees_paid = 0.0
    fills = 0
    fee_r = leg_fee_bps / 10_000.0
    buy_requests = []

    # Pass 1: execute all sells/reductions first so ticker spelling never blocks cash availability.
    for sym in sorted(set(units) | set(targets)):
        tgt_val = max(0.0, targets.get(sym, 0.0)) * nav
        cur_u = units.get(sym, 0.0)
        px = px_map.get(sym)
        if px is None or px <= 0:
            if tgt_val > 0 or cur_u > 0:
                unpriced.add(sym)
            continue
        delta = tgt_val - (cur_u * px)
        if abs(delta) < 1e-6:
            continue
        key = None
        if execution_book is not None:
            order = _sized_order(sym, delta / px, *execution_book)
            if order is None:
                unpriced.add(sym)
                continue
            px, qty, key = order
            delta = math.copysign(qty * px, delta)
        if delta < 0:
            sell_val = min(cur_u * px, -delta)
            if key is not None:
                used[key] = used.get(key, 0.0) + sell_val / px
            fee = sell_val * fee_r
            cash += max(0.0, sell_val - fee)
            rem_u = max(0.0, cur_u - (sell_val / px))
            if rem_u <= 1e-12:
                units.pop(sym, None)
            else:
                units[sym] = rem_u
            fees_paid += fee
            fills += 1
        else:
            buy_requests.append((sym, delta, px, key))

    # Pass 2: execute all buys proportionally to available cash (completely invariant to symbol order).
    if buy_requests and cash > 1e-6:
        total_req_with_fee = sum(d * (1.0 + fee_r) for _, d, _, _ in buy_requests)
        scale = min(1.0, cash / total_req_with_fee) if total_req_with_fee > 0 else 0.0
        for sym, delta, px, key in buy_requests:
            gross_spend = delta * (1.0 + fee_r) * scale
            if gross_spend <= 1e-6 or gross_spend > cash + 1e-9:
                continue
            actual_spend = min(gross_spend, cash)
            bought_val = actual_spend / (1.0 + fee_r)
            fee = actual_spend - bought_val
            if key is not None:
                used[key] = used.get(key, 0.0) + bought_val / px
            cash -= actual_spend
            units[sym] = units.get(sym, 0.0) + (bought_val / px)
            fees_paid += fee
            fills += 1

    return cash, fees_paid, fills


def _collect_cohort_summary(
    events: list[tuple[datetime, dict]],
    cohort_engine_digest: str | None,
) -> tuple[list[tuple[datetime, dict]], dict]:
    if cohort_engine_digest is not None:
        kept = [(ts, r) for ts, r in events if r.get("engine_digest") == cohort_engine_digest]
        incompat = len(events) - len(kept)
    else:
        kept = events
        incompat = 0
    digests = sorted({str(r["engine_digest"]) for _, r in kept if r.get("engine_digest")})
    models = sorted({str(r["gru_model_sha256"]) for _, r in kept if r.get("gru_model_sha256")})
    cohorts = sorted({str(r["cohort_id"]) for _, r in kept if r.get("cohort_id")})
    missing_cohort = any(not r.get("cohort_id") for _, r in kept)
    identified = bool(kept) and all(r.get("engine_digest") and r.get("cohort_id") for _, r in kept)
    mixed = len(digests) > 1 or len(models) > 1 or len(cohorts) > 1 or (bool(cohorts) and missing_cohort)
    meta = {
        "cohort_mixed": mixed,
        "cohort_label": ("EXPLORATORY_MIXED_COHORT" if mixed else
                         "CLEAN_SINGLE_COHORT" if identified else "UNIDENTIFIED_COHORT"),
        "cohort_ids": cohorts,
        "engine_digests": digests,
        "model_sha256s": models,
        "compatible_records": len(kept),
        "incompatible_records": incompat,
    }
    return kept, meta


def score_champion_forward_journal(
    journal_path: Path,
    db_path: Path,
    *,
    leg_fee_bps: float = 0.0,
    max_quote_age_s: float = DEFAULT_MAX_QUOTE_AGE_S,
    allow_mixed_cohorts: bool = True,
    cohort_engine_digest: str | None = None,
) -> dict:
    """Event-by-event forward shadow account: deduplicates slots, never credits pre-entry moves, tracks cohorts & post-rebalance NAV."""
    if not journal_path.is_file():
        return {"status": "NO_JOURNAL", "observations": 0, "paper_nav": 1000.0, "e_process": 1.0}
    raw_rows, corrupt_lines = iter_valid_jsonl_records(journal_path)
    if not raw_rows:
        return {"status": "EMPTY_JOURNAL", "observations": 0, "corrupt_lines": corrupt_lines, "paper_nav": 1000.0, "e_process": 1.0}

    seen_slots: set[str] = set()
    events: list[tuple[datetime, dict]] = []
    for r in sorted(raw_rows, key=lambda x: parse_ts(x["as_of"])):
        sk = r.get("slot_key")
        if sk is not None:
            if sk in seen_slots:
                continue
            seen_slots.add(str(sk))
        events.append((parse_ts(r["as_of"]), r))

    events, cohort_meta = _collect_cohort_summary(events, cohort_engine_digest)
    if events and not allow_mixed_cohorts and cohort_meta["cohort_label"] != "CLEAN_SINGLE_COHORT":
        return {
            "status": "COHORT_MISMATCH",
            "observations": len(raw_rows),
            "corrupt_lines": corrupt_lines,
            "paper_nav": 1000.0,
            "e_process": 1.0,
            **cohort_meta,
        }
    if not events:
        return {
            "status": "NO_COMPATIBLE_RECORDS",
            "observations": len(raw_rows),
            "corrupt_lines": corrupt_lines,
            "paper_nav": 1000.0,
            "e_process": 1.0,
            **cohort_meta,
        }

    nbx_spreads, wlx_spreads = [], []
    for _, r in events:
        for q in (r.get("live_quotes") or {}).values():
            if "nobitex_spread_bps" in q:
                nbx_spreads.append(float(q["nobitex_spread_bps"]))
            if "wallex_spread_bps" in q:
                wlx_spreads.append(float(q["wallex_spread_bps"]))

    all_syms = sorted({s for _, r in events for s in (r.get("blended_weights") or {})})
    bar_marks: dict[str, list[tuple[datetime, float]]] = {}
    if len(events) >= 2 and all_syms and db_path.is_file():
        con = open_readonly_market_db(db_path)
        try:
            with readonly_snapshot(con):
                since_iso = (events[0][0] - timedelta(days=2)).isoformat()
                for sym in all_syms:
                    bars = _cfj().load_keyed_candles(con, sym, "1d", limit=5000, since_iso=since_iso)
                    bar_marks[sym] = [(b.ts_avail, b.close) for b in bars if b.close > 0]
        finally:
            con.close()

    cash = 1000.0
    units: dict[str, float] = {}
    last_known_px: dict[str, float] = {}
    unpriced: set[str] = set()
    fills = 0
    total_fees = 0.0
    nav = 1000.0
    peak_nav = 1000.0
    e_val = 1.0
    prev_day: str | None = None
    prev_day_nav = 1000.0

    used_depth = {}
    for ev_ts, rec in events:
        px_map = _resolve_event_prices(rec, bar_marks, ev_ts, max_quote_age_s=max_quote_age_s)
        last_known_px.update(px_map)
        nav = cash + sum(u * last_known_px[s] for s, u in units.items() if s in last_known_px)
        unpriced.update(s for s, u in units.items() if u > 0 and s not in last_known_px)
        peak_nav = max(peak_nav, nav)

        day_str = ev_ts.date().isoformat()
        if prev_day is not None and day_str != prev_day and prev_day_nav > 0:
            day_ret = (nav / prev_day_nav) - 1.0
            e_val *= max(0.0, 1.0 + 0.5 * max(-1.0, day_ret))
            prev_day_nav = nav
        elif prev_day is None:
            prev_day_nav = nav
        prev_day = day_str

        targets = {s: float(w) for s, w in (rec.get("blended_weights") or {}).items()}
        executable = _resolve_event_prices(rec, {}, ev_ts, max_quote_age_s=max_quote_age_s)
        cash, ev_fees, ev_fills = _rebalance_forward_event(cash, units, targets, executable, nav, leg_fee_bps, unpriced,
            execution_book=(rec.get("live_quotes") or {}, ev_ts, max_quote_age_s, used_depth),
        )
        total_fees += ev_fees
        fills += ev_fills
        # Re-mark post-rebalance NAV so terminal cash + inventory_value always reflects final rebalance fees.
        nav = cash + sum(u * last_known_px[s] for s, u in units.items() if s in last_known_px)
        peak_nav = max(peak_nav, nav)

    days = sorted({ts.date().isoformat() for ts, _ in events})
    latest_rec = events[-1][1]
    return {
        "status": "TRACKING",
        "observations": len(raw_rows),
        "corrupt_lines": corrupt_lines,
        "unique_slots": len(events),
        "forward_days": len(days),
        "first_day": days[0],
        "latest_day": days[-1],
        "paper_nav": round(nav, 2),
        "peak_nav": round(peak_nav, 2),
        "cash_usdt": round(cash, 2),
        "cum_ret_pct": round((nav / 1000.0 - 1.0) * 100.0, 2),
        "e_process": round(e_val, 4),
        "fills": fills,
        "fill_model": "FRESH_SIDE_AND_DISPLAYED_SIZE",
        "total_fees_usdt": round(total_fees, 2),
        "unpriced_symbols": sorted(unpriced),
        "latest_cash_weight": latest_rec.get("cash_weight", 1.0),
        "latest_blended_weights": latest_rec.get("blended_weights", {}),
        "latest_ignition_triggers": latest_rec.get("ignition_triggers", []),
        "median_live_nobitex_spread_bps": round(median(nbx_spreads), 2) if nbx_spreads else None,
        "median_live_wallex_spread_bps": round(median(wlx_spreads), 2) if wlx_spreads else None,
        "backtest_assumption_nbx_allin_bps": 16.0,
        "backtest_assumption_wlx_allin_bps": 25.0,
        "fee_assumption": {
            "leg_fee_bps": leg_fee_bps,
            "source": "CALLER_DECLARED" if leg_fee_bps > 0 else "ZERO_DEFAULT_NOT_OBSERVED",
        },
        "mark_freshness": {
            "model": "LATEST_DAILY_BAR_CLOSE",
            "max_quote_age_s": max_quote_age_s,
            "unpriced_symbols": sorted(unpriced),
            "unpriced_value_unknown": bool(unpriced),
        },
        "qualification_source": {
            "cohort_label": cohort_meta.get("cohort_label"),
            "engine_digest_bound": cohort_engine_digest is not None,
            "authority": "EXPLORATORY_UNQUALIFIED",
            "funded_authority": False,
        },
        **cohort_meta,
    }
