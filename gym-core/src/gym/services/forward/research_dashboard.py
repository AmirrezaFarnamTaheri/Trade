"""Offline interactive HTML research dashboard generator with daily-return histograms and 5-panel evidence."""
from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from decimal import Decimal, DecimalException
from pathlib import Path
from statistics import median

from ...adapters.candle_reader import load_keyed_candles, open_readonly_market_db
from ...domain.strategy_sleeves import compute_slow_sleeves
from .dashboard_html import render_dashboard_html
from .forward_helpers import (
    COHORT_SYMBOLS,
    _daily_returns_map,
    _run_self_financing_arm,
)


def compute_return_histogram(
    returns: list[float],
    *,
    bin_min_pct: float = -6.0,
    bin_max_pct: float = 6.0,
    bin_step_pct: float = 0.5,
) -> dict:
    """Bin daily decimal returns into fixed percentage buckets with overflow tails and summary stats."""
    n_mid = int(round((bin_max_pct - bin_min_pct) / bin_step_pct))
    labels = [f"<{bin_min_pct:.1f}%"]
    for i in range(n_mid):
        lo = bin_min_pct + i * bin_step_pct
        hi = lo + bin_step_pct
        labels.append(f"{lo:+.1f}% to {hi:+.1f}%")
    labels.append(f">{bin_max_pct:.1f}%")

    counts = [0] * len(labels)
    pcts = [r * 100.0 for r in returns]
    for p in pcts:
        if p < bin_min_pct:
            counts[0] += 1
        elif p >= bin_max_pct:
            counts[-1] += 1
        else:
            idx = int((p - bin_min_pct) / bin_step_pct)
            idx = max(0, min(n_mid - 1, idx))
            counts[idx + 1] += 1

    n = len(pcts)
    if n == 0:
        return {"labels": labels, "counts": counts, "stats": {"n": 0}}
    mean_p = sum(pcts) / n
    var_p = sum((x - mean_p) ** 2 for x in pcts) / max(1, n - 1)
    std_p = math.sqrt(var_p)
    skew = (
        sum(((x - mean_p) / std_p) ** 3 for x in pcts) / n
        if std_p > 1e-12
        else 0.0
    )
    return {
        "labels": labels,
        "counts": counts,
        "stats": {
            "n": n,
            "mean_bps": round(mean_p * 100.0, 2),
            "median_bps": round(median(pcts) * 100.0, 2),
            "std_pct": round(std_p, 3),
            "skew": round(skew, 3),
            "pos_days_pct": round(sum(1 for x in pcts if x > 0) / n * 100.0, 1),
            "flat_days_pct": round(sum(1 for x in pcts if abs(x) < 1e-6) / n * 100.0, 1),
            "worst_day_pct": round(min(pcts), 2),
            "best_day_pct": round(max(pcts), 2),
        },
    }


def _compute_live_histograms(db_path: Path) -> dict:
    con = open_readonly_market_db(db_path)
    try:
        panel_1d = {sym: load_keyed_candles(con, sym, "1d", limit=2500) for sym in COHORT_SYMBOLS}
    finally:
        con.close()
    signals = compute_slow_sleeves(panel_1d, COHORT_SYMBOLS)
    eval_dates = [d for d in sorted(signals) if d >= datetime(2022, 6, 1, tzinfo=UTC)]
    leader = _run_self_financing_arm("DROP_S2", panel_1d, signals, eval_dates)
    buyhold = _run_self_financing_arm("STATIC_GOLD_AND_CRYPTO", panel_1d, signals, eval_dates)
    leader_rets = list(_daily_returns_map(leader["nav_by_date"]).values())
    bh_rets = list(_daily_returns_map(buyhold["nav_by_date"]).values())
    return {
        "leader": compute_return_histogram(leader_rets),
        "buyhold": compute_return_histogram(bh_rets),
    }


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _load_evidence(evidence_dir: Path, *rel_paths: str) -> dict:
    for rel in rel_paths:
        p = evidence_dir / rel
        if p.is_file():
            return json.loads(p.read_text(encoding="utf-8"))
    return {}


# Display policy for the recorder's default 30-second polling cadence. This is
# receipt comparability, not execution eligibility or a calibrated market rule.
QUOTE_DISPLAY_MAX_AGE_SECONDS = 120.0
QUOTE_DISPLAY_MAX_SKEW_SECONDS = 30.0


def _quote_time(raw) -> datetime | None:
    try:
        value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return value.astimezone(UTC) if value.tzinfo is not None else None
    except (AttributeError, TypeError, ValueError):
        return None


def _quote_observation(bid, ask, available, event, as_of, max_age) -> dict:
    at, event_at = _quote_time(available), _quote_time(event)
    age = (as_of - at).total_seconds() if at is not None else None
    status = "FRESH_RECEIPT" if age is not None and 0 <= age <= max_age else (
        "UNKNOWN_TIME" if age is None else "FUTURE_RECEIPT" if age < 0 else "STALE_RECEIPT")
    if status == "FRESH_RECEIPT" and event is not None:
        if event_at is None:
            status = "UNKNOWN_EVENT_TIME"
        elif event_at > at:
            status = "FUTURE_EVENT"
        elif (as_of - event_at).total_seconds() > max_age:
            status = "STALE_EVENT"
    mid, spread = None, None
    try:
        low, high = Decimal(str(bid)), Decimal(str(ask))
        if not low.is_finite() or not high.is_finite() or not 0 < low <= high:
            raise ValueError("invalid quote")
        mid = (low + high) / 2
        spread = ((high - low) / mid * 10000).quantize(Decimal("0.01"))
    except (DecimalException, ValueError, OverflowError):
        status = "INVALID_QUOTE"
    return {"mid": mid, "spread": spread, "status": status,
            "available_at": available, "event_at": event, "age_seconds": age,
            "time": at}


def _query_latest_venue_spreads(
    con, *, as_of: datetime | None = None,
    max_age_seconds: float = QUOTE_DISPLAY_MAX_AGE_SECONDS,
    max_skew_seconds: float = QUOTE_DISPLAY_MAX_SKEW_SECONDS,
) -> list[dict]:
    as_of = datetime.now(UTC) if as_of is None else as_of
    if as_of.tzinfo is None or any(not math.isfinite(x) or x < 0 for x in (max_age_seconds, max_skew_seconds)):
        raise ValueError("venue comparison requires a zoned clock and nonnegative finite limits")
    columns = {row[1] for row in con.execute("PRAGMA table_info(venue_quotes)")}
    event_column = "q.ts_event" if "ts_event" in columns else "NULL"
    rows = con.execute(
        f"SELECT q.venue, q.symbol, q.bid, q.ask, q.ts_avail, {event_column} "
        "FROM venue_quotes q "
        "JOIN (SELECT venue, symbol, MAX(id) AS mid FROM venue_quotes GROUP BY venue, symbol) m "
        "ON q.id = m.mid WHERE q.symbol LIKE '%USDT'"
    ).fetchall()
    by_sym: dict[str, dict[str, dict]] = {}
    for venue, sym, bid, ask, ts_avail, ts_event in rows:
        by_sym.setdefault(sym, {})[venue] = _quote_observation(
            bid, ask, ts_avail, ts_event, as_of, max_age_seconds)
    out = []
    for sym in sorted(by_sym):
        nbx = by_sym[sym].get("nobitex")
        wlx = by_sym[sym].get("wallex")
        if not nbx and not wlx:
            continue
        basis, skew = None, None
        status = "MISSING_VENUE"
        if nbx and wlx:
            status = "UNUSABLE_QUOTE"
            if nbx["status"] == wlx["status"] == "FRESH_RECEIPT":
                skew = abs((nbx["time"] - wlx["time"]).total_seconds())
                status = "EXCESSIVE_SKEW"
                if skew <= max_skew_seconds:
                    try:
                        basis = ((nbx["mid"] - wlx["mid"]) / wlx["mid"] * 10000).quantize(Decimal("0.01"))
                        if not math.isfinite(float(basis)):
                            raise ValueError("unrepresentable basis")
                        status = "COMPARABLE_RECEIPT_TIMES"
                    except (DecimalException, ValueError, OverflowError):
                        basis, status = None, "UNUSABLE_QUOTE"
        out.append({
            "symbol": sym,
            "nbx_spread_bps": float(nbx["spread"]) if nbx and nbx["status"] == "FRESH_RECEIPT" else None,
            "wlx_spread_bps": float(wlx["spread"]) if wlx and wlx["status"] == "FRESH_RECEIPT" else None,
            "nbx_vs_wlx_basis_bps": float(basis) if basis is not None else None,
            "nbx_vs_wlx_basis_bps_exact": str(basis) if basis is not None else None,
            "comparison_status": status, "comparison_as_of": as_of.isoformat(),
            "receipt_skew_seconds": skew,
            "nbx_observation": {k: v for k, v in nbx.items() if k not in {"mid", "spread", "time"}} if nbx else None,
            "wlx_observation": {k: v for k, v in wlx.items() if k not in {"mid", "spread", "time"}} if wlx else None,
            "max_age_seconds": max_age_seconds, "max_skew_seconds": max_skew_seconds,
            "scope": "RECEIPT_TIME_COMPARISON_ONLY_NOT_EXECUTABLE_ARBITRAGE",
        })
    return out


def _query_aux_venue_tables(con) -> dict:
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    pools: list[dict] = []
    if "venue_liquidity_pools" in tables:
        prows = con.execute(
            "SELECT p.currency, p.apr_pct, p.capacity, p.filled_capacity, p.ts_avail "
            "FROM venue_liquidity_pools p "
            "JOIN (SELECT currency, MAX(id) AS mid FROM venue_liquidity_pools WHERE venue='nobitex' GROUP BY currency) m "
            "ON p.id = m.mid ORDER BY CAST(p.apr_pct AS REAL) DESC"
        ).fetchall()
        for cur, apr, cap, filled, ts_avail in prows:
            cap_f = float(cap) if cap else 0.0
            fill_f = float(filled) if filled else 0.0
            fill_pct = round(fill_f / cap_f * 100.0, 1) if cap_f > 0 else 0.0
            pools.append({
                "currency": cur,
                "apr_pct": round(float(apr or 0.0), 2),
                "fill_pct": fill_pct,
                "ts_avail": ts_avail,
            })
    ratios: list[dict] = []
    if "venue_margin_ratios" in tables:
        rrows = con.execute(
            "SELECT r.symbol, r.long_pct, r.short_pct, r.ts_avail "
            "FROM venue_margin_ratios r "
            "JOIN (SELECT symbol, MAX(id) AS mid FROM venue_margin_ratios GROUP BY symbol) m ON r.id = m.mid "
            "ORDER BY r.symbol"
        ).fetchall()
        for sym, lp, sp, ts_avail in rrows:
            ratios.append({
                "symbol": sym,
                "long_pct": round(float(lp or 0.0), 2),
                "short_pct": round(float(sp or 0.0), 2),
                "ts_avail": ts_avail,
            })
    fair_prices: list[dict] = []
    if "venue_fair_prices" in tables:
        frows = con.execute(
            "SELECT f.symbol, f.fair_price, f.ts_avail "
            "FROM venue_fair_prices f "
            "JOIN (SELECT symbol, MAX(id) AS mid FROM venue_fair_prices GROUP BY symbol) m ON f.id = m.mid "
            "ORDER BY f.symbol"
        ).fetchall()
        for sym, fp, ts_avail in frows:
            fair_prices.append({"symbol": sym, "fair_price": float(fp or 0.0), "ts_avail": ts_avail})
    return {"pools": pools, "margin_ratios": ratios, "fair_prices": fair_prices}


def _read_latest_v2_shadow(v2_journal_path: Path | None) -> dict:
    if v2_journal_path is None or not v2_journal_path.is_file():
        return {}
    lines = [ln for ln in v2_journal_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        return {}
    last = json.loads(lines[-1])
    return {
        "as_of": last.get("as_of"),
        "nobitex_margin_2x_eligible_triggers": last.get("nobitex_margin_2x_eligible_triggers", []),
        "live_idle_usdt_pool_apr_pct": last.get("live_idle_usdt_pool_apr_pct"),
    }


def _load_live_venue_telemetry(mv_db: Path | None, v2_journal_path: Path | None, *, as_of: datetime | None = None) -> dict:
    """Read live Nobitex/Wallex spreads, pools, margin ratios, fair prices, and v2 shadow hooks."""
    as_of = datetime.now(UTC) if as_of is None else as_of
    out: dict = {
        "as_of": as_of.isoformat(),
        "comparison_policy": {"max_age_seconds": QUOTE_DISPLAY_MAX_AGE_SECONDS,
                              "max_skew_seconds": QUOTE_DISPLAY_MAX_SKEW_SECONDS,
                              "clock": "ts_avail", "event_time_when_available": True},
        "spreads": [],
        "pools": [],
        "margin_ratios": [],
        "fair_prices": [],
        "v2_shadow": _read_latest_v2_shadow(v2_journal_path),
    }
    if mv_db is None or not mv_db.is_file():
        return out
    con = open_readonly_market_db(mv_db)
    try:
        out["spreads"] = _query_latest_venue_spreads(con, as_of=as_of)
        out.update(_query_aux_venue_tables(con))
    finally:
        con.close()
    return out


def build_dashboard_payload(
    evidence_dir: Path,
    db_path: Path | None = None,
    *,
    multi_venue_db: Path | None = None,
    v2_journal_path: Path | None = None,
) -> dict:
    """Assemble all research panels from evidence JSON receipts and optional market.db histograms."""
    built_at = datetime.now(UTC)
    first = _load_evidence(
        evidence_dir,
        "studies/core-ensemble/first-ensemble-decision-receipt.json",
        "2026-11-24-first-ensemble-decision-receipt.json",
    )
    deep = _load_evidence(
        evidence_dir,
        "studies/core-ensemble/leader-deep-dive.json",
        "2026-11-24-leader-deep-dive.json",
    )
    fast = _load_evidence(
        evidence_dir,
        "studies/core-ensemble/fast-sleeve-attribution.json",
        "2026-11-24-fast-sleeve-attribution.json",
    )
    venue = _load_evidence(
        evidence_dir,
        "studies/execution-and-venues/venue-execution-cost.json",
        "2026-11-24-venue-execution-cost.json",
    )
    exp_abc = _load_evidence(
        evidence_dir,
        "studies/core-ensemble/expansion-and-margin.json",
        "2026-11-24-expansion-and-margin.json",
    )
    gru = _load_evidence(
        evidence_dir,
        "studies/ignition-and-ml/gru-prototypes.json",
        "2026-11-24-gru-prototypes.json",
    )
    orth = _load_evidence(
        evidence_dir,
        "studies/core-ensemble/orthogonal-alpha.json",
        "2026-11-25-orthogonal-alpha.json",
    )
    smart_exec = _load_evidence(
        evidence_dir,
        "studies/execution-and-venues/smart-execution.json",
        "2026-11-25-smart-execution.json",
    )
    fwd_score = _load_evidence(
        evidence_dir,
        "forward/champion-v1-forward-score.json",
        "2026-11-25-champion-forward-score.json",
    )
    health = _load_evidence(
        evidence_dir,
        "forward/operational-health.json",
        "2026-11-25-operational-health.json",
    )
    higher_order = _load_evidence(
        evidence_dir,
        "studies/core-ensemble/higher-order-and-sparse.json",
        "2026-11-25-higher-order-and-sparse.json",
    )
    v2_verify = _load_evidence(
        evidence_dir,
        "studies/ignition-and-ml/v2-champion-verification.json",
        "2026-11-25-v2-champion-verification.json",
    )
    v2_fwd_score = _load_evidence(
        evidence_dir,
        "forward/champion-v2-forward-score.json",
        "2026-11-25-champion-v2-forward-score.json",
    )
    venue_lev = _load_evidence(
        evidence_dir,
        "studies/execution-and-venues/nobitex-margin-vs-wallex-credit.json",
    )
    live_venue = _load_live_venue_telemetry(multi_venue_db, v2_journal_path, as_of=built_at)

    histograms = _compute_live_histograms(db_path) if (db_path is not None and db_path.is_file()) else {
        "leader": compute_return_histogram([]),
        "buyhold": compute_return_histogram([]),
    }

    # Panel 2: Unified strategy comparison table combining first receipt + deep-dive leader & hysteresis
    arms_first = first.get("arms", {})
    hyst = deep.get("study_a_s2_hysteresis", {})
    strategy_rows = []
    if "DROP_S2_LEADER" in hyst:
        d = hyst["DROP_S2_LEADER"]
        strategy_rows.append({
            "name": "S1 + S5 Leader (DROP_S2)",
            "status": "LEADER",
            "ending_nav": d["metrics_full"]["ending_nav"],
            "ret_pct": d["metrics_full"]["ret_pct"],
            "ann_sharpe": d["metrics_full"]["ann_sharpe"],
            "max_dd_pct": d["metrics_full"]["max_dd_pct"],
            "stress_ret_pct": d["metrics_stress"]["ret_pct"],
            "fees_usdt": d["total_fees_usdt"],
        })
    for key, label, status in (
        ("FIXED_S1", "S1 Trend Alone", "BASELINE"),
        ("FIXED_ENSEMBLE_S1_S2_S5", "Raw S1 + S2 + S5", "RETIRED"),
        ("ADAPTIVE_VOTE", "Adaptive Vote", "RETIRED"),
        ("LOGISTIC_VETO", "ML Logistic Veto", "RETIRED"),
        ("STATIC_GOLD_AND_CRYPTO", "Buy & Hold (13 Coins)", "BENCHMARK"),
        ("CASH_USDT", "Cash (USDT)", "CONTROL"),
    ):
        if key in arms_first:
            a = arms_first[key]
            strategy_rows.append({
                "name": label,
                "status": status,
                "ending_nav": a["full"]["ending_nav"],
                "ret_pct": a["full"]["ret_pct"],
                "ann_sharpe": a["full"]["ann_sharpe"],
                "max_dd_pct": a["full"]["max_dd_pct"],
                "stress_ret_pct": a["stress_seen"]["ret_pct"],
                "fees_usdt": a["fees_usdt"],
            })
    if "S2_HYSTERESIS_25_55" in hyst:
        h = hyst["S2_HYSTERESIS_25_55"]
        strategy_rows.insert(2, {
            "name": "S1 + S5 + S2 Hysteresis (25/55)",
            "status": "RETIRED",
            "ending_nav": h["metrics_full"]["ending_nav"],
            "ret_pct": h["metrics_full"]["ret_pct"],
            "ann_sharpe": h["metrics_full"]["ann_sharpe"],
            "max_dd_pct": h["metrics_full"]["max_dd_pct"],
            "stress_ret_pct": h["metrics_stress"]["ret_pct"],
            "fees_usdt": h["total_fees_usdt"],
        })

    # Panel 3: Factor attribution & 2x2 entry/exit
    ex2 = deep.get("study_b_entry_exit_2x2", {})
    entry_exit_rows = []
    if "DROP_S2_LEADER" in hyst:
        m = hyst["DROP_S2_LEADER"]["metrics_full"]
        ms = hyst["DROP_S2_LEADER"]["metrics_stress"]
        entry_exit_rows.append({
            "label": "S1+S5 + ADMM Optimizer (Leader)",
            "ret_pct": m["ret_pct"],
            "ann_sharpe": m["ann_sharpe"],
            "max_dd_pct": m["max_dd_pct"],
            "stress_ret_pct": ms["ret_pct"],
        })
    for key, label in (
        ("REAL_ENTRY_SLEEVE_EXIT", "Real Entry + Sleeve Exit (EqWt)"),
        ("REAL_ENTRY_FIXED_20D_EXIT", "Real Entry + 20d Fixed Exit"),
        ("RANDOM_ENTRY_SLEEVE_EXIT_5SEED_AVG", "Random Entry + Sleeve Exit (5-Seed)"),
        ("RANDOM_ENTRY_FIXED_20D_EXIT_5SEED_AVG", "Random Entry + 20d Fixed Exit (5-Seed)"),
    ):
        if key in ex2:
            c = ex2[key]
            mf = c.get("metrics_full", c)
            ms_ret = c["metrics_stress"]["ret_pct"] if "metrics_stress" in c else c.get("stress_ret_pct", 0.0)
            entry_exit_rows.append({
                "label": label,
                "ret_pct": mf["ret_pct"],
                "ann_sharpe": mf["ann_sharpe"],
                "max_dd_pct": mf["max_dd_pct"],
                "stress_ret_pct": ms_ret,
            })

    # Panel 4: Fast sleeves S3/S4 +1h clock-shift
    fast_rows = []
    for key, label in (
        ("s3_wallex_offset_0h", "S3 Panic Reversion (0h UTC)"),
        ("s3_wallex_offset_1h", "S3 Panic Reversion (+1h Shift)"),
        ("s3_nobitex_cf_offset_0h", "S3 Nobitex Counterfactual (0h)"),
        ("s4_wallex_offset_0h", "S4 Vol Breakout (0h UTC)"),
        ("s4_wallex_offset_1h", "S4 Vol Breakout (+1h Shift)"),
        ("s4_nobitex_cf_offset_0h", "S4 Nobitex Counterfactual (0h)"),
    ):
        if key in fast:
            f = fast[key]
            fast_rows.append({
                "label": label,
                "ret_pct": f["ret_pct"],
                "ann_sharpe": f["ann_sharpe"],
                "max_dd_pct": f["max_dd_pct"],
            })

    return {
        "generated_at": built_at.isoformat(),
        "histograms": histograms,
        "strategies": strategy_rows,
        "factor_attribution": deep.get("study_b_factor_attribution", {}),
        "entry_exit_2x2": entry_exit_rows,
        "fast_sleeves": fast_rows,
        "venue_execution": venue.get("symbols", []),
        "causal_execution": deep.get("study_c_causal_execution", []),
        "exp_abc_spot": exp_abc.get("spot_and_overlay_arms", []),
        "exp_abc_margin": exp_abc.get("margin_standalone_arms", []),
        "gru_ignition": gru.get("prototype_2_gru_ignition", {}),
        "orthogonal_alpha": orth,
        "smart_execution": smart_exec.get("rows", []),
        "forward_score": fwd_score,
        "operational_health": health,
        "higher_order": higher_order,
        "v2_verify": v2_verify,
        "v2_forward_score": v2_fwd_score,
        "venue_leverage_study": venue_lev,
        "live_venue_telemetry": live_venue,
    }



def generate_research_dashboard(
    evidence_dir: Path,
    output_html: Path,
    *,
    db_path: Path | None = None,
    multi_venue_db: Path | None = None,
    v2_journal_path: Path | None = None,
) -> dict:
    """Build payload from evidence receipts + market.db histograms + live venue feeds and write offline HTML."""
    payload = build_dashboard_payload(
        evidence_dir,
        db_path=db_path,
        multi_venue_db=multi_venue_db,
        v2_journal_path=v2_journal_path,
    )
    html = render_dashboard_html(payload)
    output_html.parent.mkdir(parents=True, exist_ok=True)
    output_html.write_text(html, encoding="utf-8")
    lv = payload.get("live_venue_telemetry", {})
    return {
        "output_html": str(output_html),
        "bytes": len(html.encode("utf-8")),
        "leader_hist_days": payload["histograms"]["leader"]["stats"].get("n", 0),
        "strategies_count": len(payload["strategies"]),
        "venue_symbols": len(payload["venue_execution"]),
        "live_venue_spreads": len(lv.get("spreads", [])),
        "live_pools": len(lv.get("pools", [])),
        "live_margin_ratios": len(lv.get("margin_ratios", [])),
        "live_fair_prices": len(lv.get("fair_prices", [])),
    }
