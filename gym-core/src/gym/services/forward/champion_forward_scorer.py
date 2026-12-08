"""Forward paper-journal event mark-to-market, sizing, rebalancing, and e-process scorer."""
from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from statistics import median

from ...domain.model import parse_ts
from .evidence_contract import event_contract_status, paper_fee_policy, valid_contract
from .io_utils import read_jsonl_records, semantic_engine_digest

DEFAULT_MAX_QUOTE_AGE_S = 1800.0
MAX_FILL_QUOTE_AGE_S = 30.0
iter_valid_jsonl_records = read_jsonl_records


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
    event_ts = q.get(f"{venue}_event_ts")
    if event_ts:
        try:
            if not 0 <= (ev_ts - parse_ts(event_ts)).total_seconds() <= max_quote_age_s:
                return None
        except (TypeError, ValueError):
            return None
    return mid


def _resolve_event_prices(
    rec: dict,
    bar_marks: dict[str, list[tuple[datetime, float]]],
    ev_ts: datetime,
    *,
    max_quote_age_s: float = DEFAULT_MAX_QUOTE_AGE_S,
) -> dict[str, float]:
    """Use recorded, causal, fresh quotes only.

    ``bar_marks`` is retained for caller compatibility but deliberately ignored:
    bare mutable candle values do not prove their availability at an old event.
    """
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
    cohort_id: str | None = None,
) -> tuple[list[tuple[datetime, dict]], dict]:
    kept = [(ts, r) for ts, r in events
            if (cohort_engine_digest is None or r.get("engine_digest") == cohort_engine_digest)
            and (cohort_id is None or r.get("cohort_id") == cohort_id)]
    incompat = len(events) - len(kept)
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


def _deduplicate_cohort_events(events):
    """Deduplicate only inside an already selected cohort and expose conflicts."""
    deduped, seen_slots, conflicting_slots = [], {}, False
    for event in events:
        _, record = event
        if record.get("slot_key") is not None:
            key = (record.get("cohort_id"), str(record["slot_key"]))
            if key in seen_slots:
                conflicting_slots |= record != seen_slots[key]
                continue
            seen_slots[key] = record
        deduped.append(event)
    return deduped, conflicting_slots


def _observation_evidence(events, cohort_meta, *, conflicting_slots, corrupt_lines, fee_override, max_quote_age_s):
    """Validate immutable contracts against the scorer and requested policies."""
    current_engine_digest = semantic_engine_digest()
    issues = sorted({event_contract_status(r) for _, r in events} - {"RECORDED_CONTRACT_BOUND"})
    if conflicting_slots:
        issues.append("CONFLICTING_SLOT_RECORDS")
    if corrupt_lines:
        issues.append("CORRUPT_JOURNAL_LINES")
    if cohort_meta["cohort_mixed"]:
        issues.append("MIXED_COHORTS")
    for _, record in events:
        contract = record.get("forward_contract")
        if valid_contract(contract):
            if contract["engine_digest"] != current_engine_digest:
                issues.append("SCORER_ENGINE_MISMATCH")
            if fee_override is not None and fee_override != float(contract["fee_policy"]["leg_fee_bps"]):
                issues.append("REGISTERED_FEE_OVERRIDE")
            if max_quote_age_s != float(contract["max_mark_age_s"]):
                issues.append("REGISTERED_MARK_POLICY_OVERRIDE")
    return {"evidence_status": "RECORDED_CONTRACT_BOUND" if not issues else "UNQUALIFIED_OBSERVATIONS",
            "evidence_issues": sorted(set(issues)), "scorer_engine_digest": current_engine_digest}


def _observed_spreads(events):
    """Summarize only finite nonnegative spread observations from the receipts."""
    nbx_spreads, wlx_spreads = [], []
    for _, record in events:
        for quote in (record.get("live_quotes") or {}).values():
            if not isinstance(quote, dict):
                continue
            for venue, spreads in (("nobitex", nbx_spreads), ("wallex", wlx_spreads)):
                try:
                    value = float(quote[f"{venue}_spread_bps"])
                except (KeyError, TypeError, ValueError):
                    continue
                if math.isfinite(value) and value >= 0:
                    spreads.append(value)
    return nbx_spreads, wlx_spreads


def score_champion_forward_journal(
    journal_path: Path,
    db_path: Path,
    *,
    leg_fee_bps: float | None = None,
    max_quote_age_s: float = DEFAULT_MAX_QUOTE_AGE_S,
    allow_mixed_cohorts: bool = True,
    cohort_engine_digest: str | None = None,
    cohort_id: str | None = None,
) -> dict:
    """Replay immutable journal observations under explicit paper assumptions.

    ``db_path`` is an API compatibility argument. It is never opened while scoring.
    Unknown legacy fees and stale held-position marks cannot produce a qualified
    net NAV. The retained e-process is a diagnostic calculation only.
    """
    if not math.isfinite(max_quote_age_s) or max_quote_age_s <= 0:
        raise ValueError("max_quote_age_s must be finite and positive")
    fee_override = float(paper_fee_policy(leg_fee_bps)["leg_fee_bps"]) if leg_fee_bps is not None else None
    base = {"qualified_for_inference": False, "funded_authority": False,
            "inference_status": "DIAGNOSTIC_ONLY_UNRATIFIED_SEQUENTIAL_PROTOCOL",
            "e_process_is_valid_e_value": False, "mark_source": "IMMUTABLE_RECORDED_QUOTES",
            "score_time_database_reads": False}
    if not journal_path.is_file():
        return {"status": "NO_JOURNAL", "observations": 0, "paper_nav": 1000.0, "e_process": 1.0,
                "evidence_status": "NO_EVIDENCE", **base}
    raw_rows, corrupt_lines = iter_valid_jsonl_records(journal_path)
    if not raw_rows:
        return {"status": "EMPTY_JOURNAL", "observations": 0, "corrupt_lines": corrupt_lines,
                "paper_nav": 1000.0, "e_process": 1.0, "evidence_status": "NO_EVIDENCE", **base}

    try:
        events = sorted(((parse_ts(r["as_of"]), r) for r in raw_rows), key=lambda x: x[0])
    except (KeyError, TypeError, ValueError):
        return {"status": "INVALID_EVENT_CLOCK", "paper_nav": None, "peak_nav": None, "e_process": None,
                "observations": len(raw_rows), "evidence_status": "INVALID_EVENT_CLOCK", **base}
    # Filter before deduplication: an old cohort's same signal slot must not hide a
    # new cohort, nor supply its optimizer or governor with prior state.
    events, cohort_meta = _collect_cohort_summary(events, cohort_engine_digest, cohort_id)
    events, conflicting_slots = _deduplicate_cohort_events(events)
    evidence = {**_observation_evidence(events, cohort_meta, conflicting_slots=conflicting_slots,
                                       corrupt_lines=corrupt_lines, fee_override=fee_override,
                                       max_quote_age_s=max_quote_age_s), **base}
    issues = evidence["evidence_issues"]
    if events and not allow_mixed_cohorts and cohort_meta["cohort_label"] != "CLEAN_SINGLE_COHORT":
        return {
            "status": "COHORT_MISMATCH",
            "observations": len(raw_rows),
            "corrupt_lines": corrupt_lines,
            "paper_nav": None, "peak_nav": None, "e_process": None,
            **cohort_meta, **evidence,
        }
    if not events:
        return {
            "status": "NO_COMPATIBLE_RECORDS",
            "observations": len(raw_rows),
            "corrupt_lines": corrupt_lines,
            "paper_nav": 1000.0,
            "e_process": 1.0,
            **cohort_meta, **evidence,
        }
    if not allow_mixed_cohorts and issues:
        return {"status": "EVIDENCE_UNQUALIFIED", "observations": len(raw_rows), "corrupt_lines": corrupt_lines,
                "paper_nav": None, "peak_nav": None, "e_process": None, **cohort_meta, **evidence}

    nbx_spreads, wlx_spreads = _observed_spreads(events)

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
    missing_mark_events = []
    unvalued_holdings: set[str] = set()
    fees_known = True
    fee_assumptions: set[float] = set()
    missing_fee_records = 0

    used_depth = {}
    for ev_ts, rec in events:
        px_map = _resolve_event_prices(rec, {}, ev_ts, max_quote_age_s=max_quote_age_s)
        last_known_px.update(px_map)
        nav = cash + sum(u * last_known_px[s] for s, u in units.items() if s in last_known_px)
        missing = {s for s, u in units.items() if u > 1e-12 and s not in px_map}
        if missing:
            unpriced.update(missing)
            unvalued_holdings.update(missing)
            missing_mark_events.append({"as_of": ev_ts.isoformat(), "slot_key": rec.get("slot_key"),
                                        "symbols": sorted(missing), "rebalance_skipped": True})
            continue
        peak_nav = max(peak_nav, nav)

        day_str = ev_ts.date().isoformat()
        if prev_day is not None and day_str != prev_day and prev_day_nav > 0:
            day_ret = (nav / prev_day_nav) - 1.0
            e_val *= max(0.0, 1.0 + 0.5 * max(-1.0, day_ret))
            prev_day_nav = nav
        elif prev_day is None:
            prev_day_nav = nav
        prev_day = day_str

        try:
            targets = {s: float(w) for s, w in (rec.get("blended_weights") or {}).items()}
            if any(not math.isfinite(w) or w < 0 for w in targets.values()):
                raise ValueError("invalid target")
        except (AttributeError, TypeError, ValueError):
            return {"status": "INVALID_TARGET_WEIGHTS", "paper_nav": None, "peak_nav": None, "e_process": None,
                    "observations": len(raw_rows), **cohort_meta, **evidence}
        contract = rec.get("forward_contract")
        registered_fee = float(contract["fee_policy"]["leg_fee_bps"]) if valid_contract(contract) else None
        event_fee = fee_override if fee_override is not None else registered_fee
        if event_fee is None:
            missing_fee_records += 1
        else:
            fee_assumptions.add(event_fee)
        cash, ev_fees, ev_fills = _rebalance_forward_event(cash, units, targets, px_map, nav,
            event_fee if event_fee is not None else 0.0, unpriced,
            execution_book=(rec.get("live_quotes") or {}, ev_ts, max_quote_age_s, used_depth),
        )
        if ev_fills and event_fee is None:
            fees_known = False
        total_fees += ev_fees
        fills += ev_fills
        # Re-mark post-rebalance NAV so terminal cash + inventory_value always reflects final rebalance fees.
        nav = cash + sum(u * last_known_px[s] for s, u in units.items() if s in last_known_px)
        peak_nav = max(peak_nav, nav)

    days = sorted({ts.date().isoformat() for ts, _ in events})
    latest_rec = events[-1][1]
    accounting_complete = not missing_mark_events and fees_known
    fee_status = ("MISSING_LEGACY_FEE_POLICY" if missing_fee_records else
                  "EXPLICIT_EXPLORATORY_ASSUMPTION" if fee_override is not None else "REGISTERED_PAPER_ASSUMPTION")
    return {
        "status": "TRACKING",
        "observations": len(raw_rows),
        "corrupt_lines": corrupt_lines,
        "unique_slots": len(events),
        "forward_days": len(days),
        "first_day": days[0],
        "latest_day": days[-1],
        "paper_nav": round(nav, 2) if accounting_complete else None,
        "peak_nav": round(peak_nav, 2) if accounting_complete else None,
        "cash_usdt": round(cash, 2) if fees_known else None,
        "cum_ret_pct": round((nav / 1000.0 - 1.0) * 100.0, 2) if accounting_complete else None,
        "e_process": round(e_val, 4) if accounting_complete else None,
        "last_marked_nav": round(nav, 2),
        "last_marked_nav_basis": "STALE_OR_INCOMPLETE_PATH_DIAGNOSTIC" if missing_mark_events else
                                 "GROSS_ZERO_FEE_DIAGNOSTIC" if not fees_known else "REGISTERED_OR_EXPLICIT_PAPER_ASSUMPTION",
        "valuation_status": "PROVISIONAL_STALE_MARKS" if missing_mark_events else "COMPLETE_RECORDED_MARKS",
        "accounting_status": "COMPLETE_PAPER_ACCOUNTING" if accounting_complete else "PROVISIONAL_ACCOUNTING",
        "unvalued_holdings": sorted(unvalued_holdings),
        "missing_mark_events": missing_mark_events,
        "fee_policy_status": fee_status,
        "fee_assumptions_bps": sorted(fee_assumptions),
        "missing_fee_policy_records": missing_fee_records,
        "actual_account_fees_verified": False,
        "fills": fills,
        "fill_model": "FRESH_SIDE_AND_DISPLAYED_SIZE",
        "total_fees_usdt": round(total_fees, 2) if fees_known else None,
        "unpriced_symbols": sorted(unpriced),
        "latest_cash_weight": latest_rec.get("cash_weight"),
        "latest_blended_weights": latest_rec.get("blended_weights", {}),
        "latest_ignition_triggers": latest_rec.get("ignition_triggers", []),
        "median_live_nobitex_spread_bps": round(median(nbx_spreads), 2) if nbx_spreads else None,
        "median_live_wallex_spread_bps": round(median(wlx_spreads), 2) if wlx_spreads else None,
        "backtest_assumption_nbx_allin_bps": 16.0,
        "backtest_assumption_wlx_allin_bps": 25.0,
        **cohort_meta, **evidence,
    }
