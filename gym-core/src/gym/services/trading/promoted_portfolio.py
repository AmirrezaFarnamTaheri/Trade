"""Canonical paper-only runner for the promoted Slow S1+S5 Reference Portfolio.

Unifies the promoted research winners (Slow S1+S5 + Cost-Aware No-Trade Band + matched
CASH and 40%-Slow+Cash controls) on one snapshot-consistent SelfFinancingLedger path.
Each comparison arm owns its own account (`arm_account_id`); every strategy inside an arm shares
that one account's cash and inventory, and no arm can draw on another's.
Strictly read-only against market.db; TradingGYMExecutor remains DISARMED ($0 funded budget).
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from statistics import mean, stdev

from ...adapters.candle_reader import (
    load_keyed_candles,
    lot_rules_by_date,
    open_readonly_market_db,
    opening_candle_volumes,
    readonly_snapshot,
)
from ...domain.execution_schedule import execute_daily_schedule, resolve_bar_prices
from ...domain.model import iso, parse_ts
from ...domain.opening_price_gap import OpeningPriceGap
from ...domain.portfolio_diagnostics import portfolio_metrics
from ...domain.portfolio_policy import (
    build_frozen_slow_targets,
    build_target_provider,
    conditional_gold_targets,
    reference_allocation,
)
from ...domain.promoted_strategies import (
    PROMOTED_STRATEGY_MANIFEST,
    SlowCorePolicy,
    apply_cost_aware_band,
    cap_portfolio_metals,
    enforce_spot_only_strategy,
)
from ...domain.quant_v3_gates import (
    assert_irr_tmn_denomination_sane,
    bayesian_fractional_kelly_size,
    compute_leave_k_out_fragility,
    compute_ofi_toxicity,
    consensus_kalman_fx_rate,
    decompose_dual_factor_fx_return,
    pre_trade_implementation_shortfall_gate,
)
from ...domain.strategies.forward_signals import BASE_13_SYMBOLS
from ..governance.records import EXPLORATORY_UNQUALIFIED
from .portfolio_engine import HistoricalPortfolioLedger

#: Every comparison arm owns exactly one account. The identity is derived from the arm name so a
#: reader can name the account that produced an arm's cash, inventory and NAV without a new field.
ACCOUNT_PREFIX = "reference-arm"


def arm_account_id(arm_name: str) -> str:
    """Return the one account identity an arm owns; every strategy inside the arm shares it."""
    if not isinstance(arm_name, str) or not arm_name.strip():
        raise ValueError("arm_name must be a non-empty string")
    return f"{ACCOUNT_PREFIX}:{arm_name.strip()}"


def _claim_account(ledger, arm_name: str, account_id: str, starting_cash: Decimal) -> None:
    """Refuse an account another arm already opened or traded: arms never share cash or inventory."""
    owner = getattr(ledger, "account_id", None)
    if owner != account_id:
        raise ValueError(
            f"arm {arm_name!r} must run in its own account {account_id!r}, got {owner!r}"
        )
    if ledger.fills or Decimal(ledger.cash) != Decimal(starting_cash):
        raise ValueError(
            f"account {account_id!r} is already funded or has traded; "
            "an arm may not inherit another arm's cash or inventory"
        )


def compute_dual_factor_fx_attribution(
    *,
    local_tmn_ret: float,
    global_usdt_ret: float,
    usdt_tmn_ret: float,
    venue_usdt_quotes: list[tuple[float, float]] | None = None,
) -> dict:
    """Separate local TMN return into global crypto alpha, FX depreciation, and local venue basis."""
    g_ret, fx_ret, basis_ret = decompose_dual_factor_fx_return(local_tmn_ret, usdt_tmn_ret, global_usdt_ret)
    kalman_fx = consensus_kalman_fx_rate(venue_usdt_quotes or [])
    return {
        "global_crypto_ret": g_ret,
        "fx_ret": fx_ret,
        "venue_basis_ret": basis_ret,
        "consensus_usdt_tmn": kalman_fx,
    }


def _apply_v3_admission_gates(
    raw_targets: dict[str, float],
    cur_w: dict[str, float],
    bar_map: dict,
    *,
    leg_fee_rate: float,
    spread_bps: float,
    expected_edge_bps: float,
    max_ofi_toxicity: float,
    kelly_scale: float,
    observed_trades: dict[str, list[tuple[str, float]]] | None = None,
) -> tuple[dict[str, float], int, int]:
    """Filter non-exit entries via Pre-Trade IS Gate, observed OFI (or labeled bar-imbalance proxy), and Kelly scaling."""
    gated: dict[str, float] = {}
    is_blocked = 0
    imbalance_vetoed = 0
    admitted, _, _ = pre_trade_implementation_shortfall_gate(
        expected_edge_bps,
        spread_bps=spread_bps,
        fee_bps=leg_fee_rate * 10_000.0,
        margin_multiple=1.5,
    )
    for sym, tgt_w in raw_targets.items():
        scaled_w = tgt_w * kelly_scale
        cur = cur_w.get(sym, 0.0)
        if scaled_w <= cur + 1e-6:
            # Always allow exits and reductions unconditionally
            gated[sym] = scaled_w
            continue
        if not admitted:
            gated[sym] = cur
            is_blocked += 1
            continue
        trades = (observed_trades or {}).get(sym)
        if trades:
            ofi, toxicity = compute_ofi_toxicity(trades)
            if toxicity >= max_ofi_toxicity and ofi < 0.0:
                gated[sym] = cur
                imbalance_vetoed += 1
                continue
        else:
            bar = bar_map.get(sym)
            if bar is not None and bar.high > bar.low and bar.volume > 0:
                # Bar-range volume-imbalance proxy (used only when tick-level aggressor trades are unavailable)
                buy_frac = max(0.0, min(1.0, (bar.close - bar.low) / (bar.high - bar.low)))
                proxy_ofi, proxy_tox = compute_ofi_toxicity([("BUY", bar.volume * buy_frac), ("SELL", bar.volume * (1.0 - buy_frac))])
                if proxy_tox >= max_ofi_toxicity and proxy_ofi < 0.0:
                    gated[sym] = cur
                    imbalance_vetoed += 1
                    continue
        gated[sym] = scaled_w
    return gated, is_blocked, imbalance_vetoed


def _filter_bar_denomination(ef: dict[str, float], prev_snapshot: dict[str, float], tradable: set[str]) -> int:
    rejects = 0
    for sym in list(tradable):
        if sym in prev_snapshot and sym in ef:
            try:
                assert_irr_tmn_denomination_sane(ef[sym], prev_snapshot[sym], max_ratio=2.5)
            except ValueError:
                tradable.discard(sym)
                ef[sym] = prev_snapshot[sym]
                rejects += 1
    return rejects


def _kelly_exposure_scale(daily_rets: list[float], drawdown: float) -> float:
    if len(daily_rets) < 20:
        return 1.0
    window = daily_rets[-60:]
    mu = mean(window)
    sd = stdev(window)
    if mu <= 0.0:
        return max(0.25, 1.0 - drawdown / 0.15)
    var = max(1e-6, sd * sd)
    mu_se = sd / (len(window) ** 0.5)
    k_frac = bayesian_fractional_kelly_size(
        mu, var, mu_se, kappa=0.5, max_fraction=1.0, drawdown=drawdown, max_drawdown=0.15,
    )
    return max(0.25, min(1.0, k_frac / 0.30))


def _capped_fill_targets(targets, current, policy, ledger, tradable, prices, nav, limits):
    sellable = {
        s: current[s] if limits is None else float(limits.get(s, 0) * prices[s]) / nav
        for s in tradable
    }
    return cap_portfolio_metals(targets, current, policy.leg_fee_rate,
                            float(ledger.min_trade_notional) / nav, sellable)


def _simulate_reference_arm(
    panel_1d: dict,
    slow_targets: dict[datetime, dict[str, float]],
    win_ts: list[datetime],
    *,
    arm_name: str,
    policy: SlowCorePolicy,
    exposure_scale: float = 1.0,
    use_cost_aware_band: bool = True,
    starting_cash: Decimal = Decimal("1000"),
    enable_v3_gates: bool = False,
    estimated_spread_bps: float = 12.0,
    expected_edge_bps: float = 65.0,
    max_ofi_toxicity: float = 0.85,
    target_provider=None,
    include_nav=False,
    enforce_holdings_caps=False,
    pilot_constraints=None,
    fill_limits=None,
    hourly=None,
    slots=(0, 6, 12, 18),
    ledger_factory=None,
    opening_price_gap: OpeningPriceGap | None = None,
) -> dict:
    enforce_spot_only_strategy(arm_name, leverage=1.0, short_allowed=False)
    by_start = {s: {b.ts_start: b for b in panel_1d.get(s, [])} for s in BASE_13_SYMBOLS}
    by_avail = {s: {b.ts_avail: b for b in panel_1d.get(s, [])} for s in BASE_13_SYMBOLS}
    account_id = arm_account_id(arm_name)
    ledger = (ledger_factory or HistoricalPortfolioLedger)(
        starting_cash,
        fee_rate=Decimal(str(policy.leg_fee_rate)),
        fee_in_received_asset=True,
        account_id=account_id,
    )
    _claim_account(ledger, arm_name, account_id, starting_cash)
    ledger.pilot_constraints = pilot_constraints
    ledger.max_gross_weight = Decimal(str(policy.max_gross_weight))
    nav_by_date: dict[str, float] = {}
    last_px: dict[str, float] = {}
    daily_rets: list[float] = []
    peak_nav = float(starting_cash)
    prev_nav = float(starting_cash)
    is_blocked_total = 0
    ofi_vetoed_total = 0
    denom_rejects = 0
    order_counts = {}

    for ts in win_ts:
        prev_snapshot = dict(last_px)
        if hourly is None:
            ef, tradable = resolve_bar_prices(BASE_13_SYMBOLS, by_start, by_avail, ts, last_px)
        else:
            previous = {s: bars[ts] for s, bars in by_avail.items() if ts in bars}
            last_px.update({s: b.close for s, b in previous.items()})
            ef = last_px.copy()
            tradable = {s for s, b in previous.items() if b.entry_eligible}
        if enable_v3_gates:
            denom_rejects += _filter_bar_denomination(ef, prev_snapshot, tradable)
        ep = {s: Decimal(str(p)) for s, p in ef.items()}
        if opening_price_gap is not None and opening_price_gap.applies(ts):
            ep = opening_price_gap.prices(ep)
            ef = {symbol: float(price) for symbol, price in ep.items()}
        nav_now = float(ledger.mark_nav(ep))
        peak_nav = max(peak_nav, nav_now)
        drawdown = max(0.0, (peak_nav - nav_now) / max(1e-9, peak_nav))
        cur_w = {
            s: float(ledger.units.get(s, Decimal("0"))) * ef.get(s, 0.0) / max(1e-9, nav_now)
            for s in BASE_13_SYMBOLS
        }
        proposal = target_provider(ts, cur_w) if target_provider is not None else slow_targets[ts]
        raw_t = {s: w * exposure_scale for s, w in proposal.items()}
        if enable_v3_gates:
            bar_map = {s: by_avail[s].get(ts) for s in BASE_13_SYMBOLS}
            raw_t, b_cnt, o_cnt = _apply_v3_admission_gates(
                raw_t,
                cur_w,
                bar_map,
                leg_fee_rate=policy.leg_fee_rate,
                spread_bps=estimated_spread_bps,
                expected_edge_bps=expected_edge_bps,
                max_ofi_toxicity=max_ofi_toxicity,
                kelly_scale=_kelly_exposure_scale(daily_rets, drawdown),
            )
            is_blocked_total += b_cnt
            ofi_vetoed_total += o_cnt
        if enforce_holdings_caps:
            targets = reference_allocation(
                lambda _cutoff, _current, proposal=raw_t: proposal, ts, cur_w, policy,
                float(ledger.min_trade_notional) / nav_now,
            )
        elif use_cost_aware_band:
            targets = apply_cost_aware_band(
                raw_t,
                cur_w,
                leg_fee_rate=policy.leg_fee_rate,
                min_band=policy.min_no_trade_band,
                fee_multiplier=policy.fee_band_multiplier,
                max_gross=policy.max_gross_weight,
            )
        else:
            targets = {s: w for s, w in raw_t.items() if w > 1e-6}
        if hourly is None:
            limits = fill_limits.get(ts, {}) if fill_limits is not None else None
            if enforce_holdings_caps:
                targets = _capped_fill_targets(targets, cur_w, policy, ledger, tradable, ep, nav_now, limits)
            kwargs = {"max_fill_units": limits}
            ledger.rebalance_to_targets(ts, targets, ep, tradable_symbols=tradable, **kwargs)
        else:
            ep, counts = execute_daily_schedule(ledger, ts, targets, ep, tradable, hourly, slots, policy.max_gross_weight)
            for key, count in counts.items():
                order_counts[key] = order_counts.get(key, 0) + count
            ep.update({s: Decimal(str(bars[ts].close)) for s, bars in by_start.items() if ts in bars})
            last_px.update({s: float(px) for s, px in ep.items()})
        nav_after = float(ledger.mark_nav(ep))
        nav_by_date[ts.date().isoformat()] = nav_after
        if prev_nav > 0.0:
            daily_rets.append((nav_after - prev_nav) / prev_nav)
        prev_nav = nav_after

    metrics = portfolio_metrics(nav_by_date, starting_nav=float(starting_cash))
    out = {
        "arm": arm_name,
        "ending_nav": metrics["ending_nav"],
        "ret_pct": metrics["ret_pct"],
        "ann_sharpe": metrics["ann_sharpe"],
        "max_dd_pct": metrics["max_dd_pct"],
        "fills": len(ledger.fills),
        "fees_usdt": round(float(ledger.total_fees_quote_equiv), 2),
        "days": len(nav_by_date),
        "deflated_sharpe_ratio": None,
        "multiplicity_status": EXPLORATORY_UNQUALIFIED,
        "leave_k_out": compute_leave_k_out_fragility([r * 10_000.0 for r in daily_rets], max_k=3),
    }
    if hourly is not None:
        out["daily_order_counts"] = order_counts
    if include_nav:
        out["daily_nav"] = nav_by_date
    if enable_v3_gates:
        out["v3_gates"] = {
            "is_blocked_entries": is_blocked_total,
            "bar_imbalance_proxy_vetoes": ofi_vetoed_total,
            "imbalance_source": "bar_range_proxy",
            "denomination_rejects": denom_rejects,
            "spot_only_enforced": True,
        }
    return out


def run_reference_portfolio_arm(panel, slow_targets, timestamps, policy, starting_cash, *, daily=False, fill_limits=None, hourly=None, slots=(0, 6, 12, 18), pilot_constraints=None, ledger_factory=None, opening_price_gap=None):
    propose = build_target_provider(panel, timestamps, policy)
    return _simulate_reference_arm(
        panel, slow_targets, timestamps, arm_name="REFERENCE_SPOT_V1", enforce_holdings_caps=True,
        policy=policy, starting_cash=starting_cash,
        target_provider=propose, include_nav=daily, pilot_constraints=pilot_constraints, fill_limits=fill_limits, hourly=hourly, slots=slots,
        ledger_factory=ledger_factory, opening_price_gap=opening_price_gap,
    )


def _load_opening_capacity(con, as_of, *, knowledge_as_of=None):
    """Ex-post fill capacity only. Keep realized hourly volume outside target formation."""
    limits = {}
    for symbol in BASE_13_SYMBOLS:
        rows = opening_candle_volumes(con, symbol, knowledge_as_of=knowledge_as_of)
        for timestamp, volume in rows:
            ts = parse_ts(timestamp)
            if as_of is not None and ts + timedelta(hours=1) > as_of:
                continue
            qty = Decimal(str(volume)) if volume is not None else Decimal("NaN")
            if qty.is_finite() and qty >= 0:
                limits.setdefault(ts, {})[symbol] = qty / 10
    return limits


def _reference_input_history(con, as_of, *, pilot_policy, opening_capacity, retry_challenger, venue_quanta_audit):
    knowledge_as_of = as_of if venue_quanta_audit else None
    venue_history = None
    if venue_quanta_audit:
        from .reference_v2 import rules_history

        venue_history = rules_history(con, BASE_13_SYMBOLS)
    hourly = None
    if retry_challenger:
        hourly = {s: {b.ts_start: b for b in load_keyed_candles(con, s, "1h", limit=100000, as_of=as_of)}
                  for s in BASE_13_SYMBOLS}
    rule_history = lot_rules_by_date(con, BASE_13_SYMBOLS) if pilot_policy else {}
    limits = _load_opening_capacity(con, as_of, knowledge_as_of=knowledge_as_of) if opening_capacity else None
    panel = {s: load_keyed_candles(con, s, "1d", as_of=as_of, knowledge_as_of=knowledge_as_of) for s in BASE_13_SYMBOLS}
    return panel, hourly, rule_history, limits, venue_history


def _pilot_reference_comparison(panel, targets, timestamps, policy, starting_cash, *, pilot_policy, limits, rule_history):
    symbols = pilot_policy["symbols"]
    ceiling = Decimal(str(pilot_policy["max_order_quote"]))
    if not isinstance(symbols, list) or not all(isinstance(symbol, str) for symbol in symbols):
        raise ValueError("invalid pilot symbols")
    if pilot_policy.get("quote_asset") != "USDT" or not ceiling.is_finite() or ceiling <= 0:
        raise ValueError("invalid USDT pilot order limit")
    if limits is None:
        raise ValueError("pilot comparison requires opening capacity")
    pilot_limits = {}
    for symbol in set(symbols).intersection(panel):
        for bar in panel[symbol]:
            capacity = limits.get(bar.ts_start, {}).get(symbol)
            if capacity and bar.open > 0:
                pilot_limits.setdefault(bar.ts_start, {})[symbol] = min(capacity, ceiling / Decimal(str(bar.open)))
    return {
        "scope": "HISTORICAL_SYMBOL_TICKET_AND_POINT_IN_TIME_LOTS", "funded_authority": False,
        "symbols": symbols, "max_order_quote": str(ceiling),
        "result": run_reference_portfolio_arm(
            panel, targets, timestamps, policy, starting_cash, fill_limits=pilot_limits,
            pilot_constraints=(pilot_policy, rule_history),
        ),
    }


def _include_venue_reference(venue_quanta_audit, schedule):
    from .reference_target_inputs import ReferenceTargetInputs
    from .reference_target_schedule import ReferenceTargetSchedule

    if schedule is not None and not isinstance(schedule, (ReferenceTargetSchedule, ReferenceTargetInputs)):
        raise ValueError("a typed reference target schedule or research and market inputs are required")
    return venue_quanta_audit or schedule is not None


def _attach_normalized_reference(extra, args, *, schedule, history, limits, as_of):
    if schedule is None:
        return
    from .reference_v2 import run_reference_v2

    replay = run_reference_v2(run_reference_portfolio_arm, *args, history=history, fill_limits=limits,
                              target_schedule=schedule)
    if as_of is not None:
        replay["input_knowledge_cutoff"] = iso(as_of)
    extra["normalized_target_replay"] = replay


def run_promoted_reference_portfolio(
    db_path: Path,
    *,
    policy: SlowCorePolicy | None = None,
    lookback_days: int | None = None,
    as_of: datetime | None = None,
    include_conditional_gold: bool = False,
    include_closed_loop_risk: bool = False,
    starting_cash: Decimal = Decimal("1000"),
    opening_capacity: bool = True,
    retry_challenger: bool = False,
    pilot_policy: dict | None = None,
    ledger_audit: bool = False,
    venue_quanta_audit: bool = False,
    opening_liquidity_bps: int | None = None,
    opening_price_gap: OpeningPriceGap | None = None,
    normalized_target_schedule=None,
) -> dict:
    """Evaluate the promoted Slow S1+S5 Reference Portfolio plus matched Cash & 40%-Slow controls."""
    venue_quanta_audit = _include_venue_reference(venue_quanta_audit, normalized_target_schedule)
    if venue_quanta_audit and not opening_capacity:
        raise ValueError("venue-quanta audit requires archived opening participation")
    if opening_liquidity_bps is not None:
        from .reference_scenarios import validate_opening_liquidity_bps

        validate_opening_liquidity_bps(opening_liquidity_bps)
    if opening_price_gap is not None and not isinstance(opening_price_gap, OpeningPriceGap):
        raise ValueError("opening price gap requires a typed scenario")
    if (opening_price_gap is not None or opening_liquidity_bps is not None) and not venue_quanta_audit:
        raise ValueError("opening scenarios require a venue-quanta reference audit")
    policy = policy or SlowCorePolicy()
    con = open_readonly_market_db(db_path)
    try:
        with readonly_snapshot(con):
            panel_1d, hourly, rule_history, limits, venue_history = _reference_input_history(
                con, as_of, pilot_policy=pilot_policy, opening_capacity=opening_capacity,
                retry_challenger=retry_challenger, venue_quanta_audit=venue_quanta_audit,
            )
    finally:
        con.close()

    slow_targets, _, _ = build_frozen_slow_targets(panel_1d)
    all_ts = sorted(slow_targets)
    if not all_ts:
        return {
            "status": "INSUFFICIENT_CANDLES",
            "mode": "PAPER_ONLY",
            "executor_state": "DISARMED",
            "arms": [],
        }
    if lookback_days is not None and lookback_days > 0:
        cutoff = all_ts[-1] - timedelta(days=lookback_days)
        win_ts = [t for t in all_ts if t >= cutoff]
    else:
        win_ts = all_ts
    if opening_price_gap is not None and opening_price_gap.at not in win_ts:
        raise ValueError("opening price gap must start at a decision in the selected window")

    ref_band = _simulate_reference_arm(
        panel_1d, slow_targets, win_ts,
        arm_name="PROMOTED_SLOW_S1_S5_COST_AWARE", policy=policy,
        exposure_scale=1.0, use_cost_aware_band=True, starting_cash=starting_cash,
    )
    ref_raw = _simulate_reference_arm(
        panel_1d, slow_targets, win_ts,
        arm_name="SLOW_S1_S5_IMMEDIATE_CONTROL", policy=policy,
        exposure_scale=1.0, use_cost_aware_band=False, starting_cash=starting_cash,
    )
    slow_40 = _simulate_reference_arm(
        panel_1d, slow_targets, win_ts,
        arm_name="SLOW_40PCT_PLUS_CASH_CONTROL", policy=policy,
        exposure_scale=0.40, use_cost_aware_band=True, starting_cash=starting_cash,
    )
    ref_v3_gated = _simulate_reference_arm(
        panel_1d, slow_targets, win_ts,
        arm_name="PROMOTED_SLOW_S1_S5_V3_GATED", policy=policy,
        exposure_scale=1.0, use_cost_aware_band=True, starting_cash=starting_cash,
        enable_v3_gates=True,
    )
    cash_ctrl = {
        "arm": "CASH_100PCT_CONTROL",
        "ending_nav": round(float(starting_cash), 2),
        "ret_pct": 0.0,
        "ann_sharpe": 0.0,
        "max_dd_pct": 0.0,
        "fills": 0,
        "fees_usdt": 0.0,
        "days": len(win_ts),
    }
    extra = {"paper_engine": run_reference_portfolio_arm(panel_1d, slow_targets, win_ts, policy, starting_cash, fill_limits=limits)}
    if ledger_audit:
        from .reference_audit import run_paired_reference_audit

        extra["ledger_audit"] = run_paired_reference_audit(
            run_reference_portfolio_arm, panel_1d, slow_targets, win_ts, policy, starting_cash, fill_limits=limits,
        )
    if venue_history is not None:
        from .reference_v2 import run_reference_v2

        extra["venue_quanta_audit"] = run_reference_v2(
            run_reference_portfolio_arm, panel_1d, slow_targets, win_ts, policy, starting_cash,
            history=venue_history, fill_limits=limits,
        )
        if as_of is not None:
            extra["venue_quanta_audit"]["input_knowledge_cutoff"] = iso(as_of)
        _attach_normalized_reference(extra, (panel_1d, slow_targets, win_ts, policy, starting_cash),
                                     schedule=normalized_target_schedule, history=venue_history, limits=limits, as_of=as_of)
        if opening_liquidity_bps is not None or opening_price_gap is not None:
            from .reference_scenarios import run_opening_scenario

            extra["liquidity_scenario"] = run_opening_scenario(
                run_reference_portfolio_arm, (panel_1d, slow_targets, win_ts, policy, starting_cash),
                baseline=extra["venue_quanta_audit"], history=venue_history, fill_limits=limits,
                opening_liquidity_bps=opening_liquidity_bps, opening_price_gap=opening_price_gap,
            )
    if opening_capacity:
        states = [limits.get(t, {}).get(s) for t in win_ts for s in BASE_13_SYMBOLS]
        extra["paper_engine"]["opening_hour_archive"] = {
            "missing_symbol_hours": states.count(None), "zero_volume_symbol_hours": states.count(Decimal(0)),
            "positive_volume_symbol_hours": sum(v is not None and v > 0 for v in states),
        }
        extra["paper_engine"]["fill_model"] = "FIRST_HOUR_10PCT_REPORTED_VOLUME"
        extra["paper_engine"]["unrestricted_control"] = run_reference_portfolio_arm(panel_1d, slow_targets, win_ts, policy, starting_cash)
    if pilot_policy is not None:
        extra["pilot_comparison"] = _pilot_reference_comparison(
            panel_1d, slow_targets, win_ts, policy, starting_cash,
            pilot_policy=pilot_policy, limits=limits, rule_history=rule_history,
        )
    if retry_challenger:
        # Compare only completed daily sessions with their terminal marks.
        cutoff = (as_of or datetime.now(UTC)).date()
        completed = [t for t in win_ts if t.date() < cutoff]
        if completed:
            extra["execution_study"] = {
                "mode": "PAPER_CHALLENGER", "decision_clock": "PRIOR_CLOSE", "days": len(completed),
                "opening_only": run_reference_portfolio_arm(panel_1d, slow_targets, completed, policy, starting_cash,
                                                   hourly=hourly, slots=(0,)),
                "six_hourly": run_reference_portfolio_arm(panel_1d, slow_targets, completed, policy, starting_cash,
                                                  hourly=hourly),
            }
    if include_closed_loop_risk:
        from ...domain.covariance_models import (
            build_dated_returns_index,
            build_pairwise_horizon_cov,
            solve_s1_s5_admm_weights,
        )
        from ...domain.strategy_sleeves import compute_slow_sleeves
        signals = compute_slow_sleeves(panel_1d, BASE_13_SYMBOLS)
        returns = build_dated_returns_index(panel_1d, BASE_13_SYMBOLS)

        def closed_loop(ts, weights):
            symbols = tuple(s for s in BASE_13_SYMBOLS if s in signals[ts])
            cov = build_pairwise_horizon_cov(returns, symbols, ts)
            solution = solve_s1_s5_admm_weights(
                symbols, signals[ts], tuple(weights[s] for s in symbols), cov,
                fee_rate=policy.leg_fee_rate, cash_buffer=1 - policy.max_gross_weight,
            )
            return dict(zip(symbols, solution, strict=True))

        extra["closed_loop_risk_challenger"] = _simulate_reference_arm(
            panel_1d, slow_targets, win_ts, arm_name="CLOSED_LOOP_PAIRWISE_RISK",
            policy=policy, starting_cash=starting_cash, target_provider=closed_loop,
        )
    if include_conditional_gold:
        challenger, active = conditional_gold_targets(panel_1d, slow_targets, policy.max_gross_weight)
        result = _simulate_reference_arm(
            panel_1d, challenger, win_ts, arm_name="CONDITIONAL_GOLD_CHALLENGER",
            policy=policy, starting_cash=starting_cash,
        )
        result["signal_active_days"] = len(active.intersection(win_ts))
        extra["conditional_gold_challenger"] = result
    return {
        **extra,
        "status": "OK",
        "generated_at_utc": (as_of or datetime.now(UTC)).isoformat(),
        "mode": "PAPER_ONLY",
        "executor_state": "DISARMED",
        "window_start": win_ts[0].date().isoformat(),
        "window_end": win_ts[-1].date().isoformat(),
        "policy": {
            "leg_fee_rate": policy.leg_fee_rate,
            "min_no_trade_band": policy.min_no_trade_band,
            "fee_band_multiplier": policy.fee_band_multiplier,
            "max_gross_weight": policy.max_gross_weight,
        },
        "manifest_tiers": {k: v["tier"] for k, v in PROMOTED_STRATEGY_MANIFEST.items()},
        "arms": [ref_band, ref_raw, slow_40, cash_ctrl],
        "v3_gated_arm": ref_v3_gated,
    }
