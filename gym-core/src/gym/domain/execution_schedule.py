"""Turnover-saving execution-timing overlay on already-required parent trades (spec §4.4)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from math import isfinite

from .model import BookTop, TradeTick
from .passive_execution import PassiveOrderSpec, simulate_passive_orders
from .promoted_strategies import cap_portfolio_metals
from .timeframe_panel import BarPoint
from .venue_contracts import FeeSchedule


@dataclass(frozen=True)
class ExecutionArmSummary:
    arm: str                                # "IMMEDIATE" | "FIXED_PASSIVE" | "OPPORTUNISTIC_RECOVERY"
    filled_qty: Decimal
    avg_exec_price: Decimal
    decision_mid: Decimal
    shortfall_bps: Decimal                  # positive = cost vs decision_mid
    fee_quote_equiv: Decimal
    total_cost_bps: Decimal                 # shortfall_bps + fee_bps
    delay_exposure_s: float
    forced_completion_qty: Decimal
    unfilled_qty: Decimal = Decimal(0)


@dataclass(frozen=True)
class ExecutionOverlayComparison:
    symbol: str
    side: str
    parent_qty: Decimal
    decided_at: datetime
    deadline_at: datetime
    immediate: ExecutionArmSummary
    fixed_passive: ExecutionArmSummary
    opportunistic_recovery: ExecutionArmSummary


def _mid(top: BookTop) -> Decimal:
    assert top.bid is not None and top.ask is not None
    return (top.bid + top.ask) / Decimal(2)


def _signed_shortfall_bps(side: str, decision_mid: Decimal, exec_price: Decimal) -> Decimal:
    raw = (exec_price - decision_mid) / decision_mid * Decimal(10000)
    return raw if side == "BUY" else -raw


def _complete_at_touch(
    side: str,
    qty: Decimal,
    top: BookTop,
    taker_rate: Decimal,
    *,
    enforce_displayed_size: bool = False,
) -> tuple[Decimal, Decimal, Decimal]:
    px = top.ask if side == "BUY" else top.bid
    assert px is not None
    exec_qty = qty
    if enforce_displayed_size:
        disp = top.ask_qty if side == "BUY" else top.bid_qty
        avail = disp if (disp is not None and disp > 0) else Decimal(0)
        exec_qty = min(qty, avail)
    return px, px * exec_qty * taker_rate, exec_qty


def causal_spread_quantile_bps(
    books: list[BookTop],
    as_of: datetime,
    *,
    quantile: float = 0.35,
    min_samples: int = 20,
    default_bps: Decimal = Decimal("15"),
) -> Decimal:
    """Compute spread quantile strictly from quotes with ts_avail < as_of (zero lookahead)."""
    prior = sorted(
        b.spread_bps
        for b in books
        if b.ts_avail < as_of and b.spread_bps is not None and b.spread_bps >= 0
    )
    if len(prior) < min_samples:
        return default_bps
    idx = max(0, min(len(prior) - 1, int(quantile * (len(prior) - 1))))
    return prior[idx]


def _arm_summary(
    arm: str,
    side: str,
    parent_qty: Decimal,
    decision_mid: Decimal,
    passive_filled_qty: Decimal,
    passive_avg_px: Decimal | None,
    passive_fee_quote: Decimal,
    forced_qty: Decimal,
    forced_px: Decimal | None,
    forced_fee_quote: Decimal,
    delay_s: float,
) -> ExecutionArmSummary:
    total_notional = Decimal(0)
    if passive_filled_qty > 0 and passive_avg_px is not None:
        total_notional += passive_filled_qty * passive_avg_px
    if forced_qty > 0 and forced_px is not None:
        total_notional += forced_qty * forced_px
    filled = passive_filled_qty + forced_qty
    avg_px = total_notional / filled if filled > 0 else decision_mid
    sf_bps = _signed_shortfall_bps(side, decision_mid, avg_px)
    fee_q = passive_fee_quote + forced_fee_quote
    fee_bps = (fee_q / (filled * decision_mid) * Decimal(10000)) if filled > 0 else Decimal(0)
    unfilled = max(Decimal(0), parent_qty - filled)
    return ExecutionArmSummary(
        arm=arm,
        filled_qty=filled,
        avg_exec_price=avg_px,
        decision_mid=decision_mid,
        shortfall_bps=sf_bps,
        fee_quote_equiv=fee_q,
        total_cost_bps=sf_bps + fee_bps,
        delay_exposure_s=delay_s,
        forced_completion_qty=forced_qty,
        unfilled_qty=unfilled,
    )


def _find_opportunistic_trigger(
    books: list[BookTop],
    side: str,
    decision_mid: Decimal,
    t0: datetime,
    deadline: datetime,
    p35_spread_bps: Decimal,
    adverse_drift_limit_bps: Decimal,
    min_distinct_refs: int = 2,
) -> BookTop | None:
    """Wait inside [t0, deadline] until spread <= p35 or depth recovers across distinct snapshots, with stop-chase guard."""
    seen_keys: set[tuple] = set()
    for b in books:
        if b.ts_avail < t0 or b.ts_avail > deadline:
            continue
        if b.bid is None or b.ask is None or b.bid <= 0 or b.ask <= 0:
            continue
        seen_keys.add(b.key())
        drift = _signed_shortfall_bps(side, decision_mid, _mid(b))
        if drift >= adverse_drift_limit_bps:
            return b
        sp = b.spread_bps
        if sp is not None and sp <= p35_spread_bps and len(seen_keys) >= min_distinct_refs:
            return b
    return None


def compare_execution_timing_arms(
    symbol: str,
    side: str,
    parent_qty: Decimal,
    decided_at: datetime,
    max_wait_s: float,
    books: list[BookTop],
    trades: list[TradeTick],
    fee_schedule: FeeSchedule,
    *,
    p35_spread_bps: Decimal | None = Decimal("15"),
    adverse_drift_limit_bps: Decimal = Decimal("25"),
    duplicate_print_mode: str = "adversarial_lower_bound",
    enforce_displayed_size: bool = False,
) -> ExecutionOverlayComparison:
    """Compare IMMEDIATE, FIXED_PASSIVE, and OPPORTUNISTIC_RECOVERY with causal spread gating."""
    sorted_books = sorted((b for b in books if b.symbol == symbol), key=lambda b: b.ts_avail)
    deadline = decided_at + timedelta(seconds=max_wait_s)
    # Child waits are measured from arrival, whereas the parent clock starts
    # at decision. Exclude prints after the parent deadline, including during
    # send latency. Later books remain available for the offline markout bound.
    trades = [t for t in trades if t.symbol == symbol and t.ts_avail <= deadline]
    t0_top = next((b for b in reversed(sorted_books) if b.ts_avail <= decided_at and b.bid and b.ask), None)
    if t0_top is None:
        raise ValueError("no qualified quote at or before decided_at")
    end_top = next((b for b in reversed(sorted_books) if b.ts_avail <= deadline and b.bid and b.ask), t0_top)
    decision_mid = _mid(t0_top)
    _, taker_rate = fee_schedule.effective_rates(decided_at)
    _, deadline_taker_rate = fee_schedule.effective_rates(deadline)
    p35 = causal_spread_quantile_bps(sorted_books, decided_at) if p35_spread_bps is None else p35_spread_bps

    # Arm 1: IMMEDIATE
    imm_px, imm_fee, imm_qty = _complete_at_touch(
        side, parent_qty, t0_top, taker_rate, enforce_displayed_size=enforce_displayed_size
    )
    imm = _arm_summary("IMMEDIATE", side, parent_qty, decision_mid, Decimal(0), None, Decimal(0), imm_qty, imm_px, imm_fee, 0.0)

    # Arm 2: FIXED_PASSIVE resting at t0 touch for max_wait_s, then forced completion
    limit_px = t0_top.bid if side == "BUY" else t0_top.ask
    assert limit_px is not None
    spec = PassiveOrderSpec("fixed-passive", symbol, side, parent_qty, limit_px, decided_at, post_only=True, max_wait_s=max_wait_s)
    res_fp = simulate_passive_orders([spec], sorted_books, trades, fee_schedule, duplicate_print_mode=duplicate_print_mode)[0]
    fp_fee_q = res_fp.total_fee_quote + (res_fp.total_fee_base * (res_fp.avg_fill_price or decision_mid))
    fp_rem = parent_qty - res_fp.filled_qty
    if fp_rem > 0:
        fp_forced_px, fp_forced_fee, fp_forced_qty = _complete_at_touch(
            side, fp_rem, end_top, deadline_taker_rate, enforce_displayed_size=enforce_displayed_size
        )
    else:
        fp_forced_px, fp_forced_fee, fp_forced_qty = None, Decimal(0), Decimal(0)
    fp_delay = (res_fp.completed_at - decided_at).total_seconds() if fp_rem == 0 else max_wait_s
    fp = _arm_summary("FIXED_PASSIVE", side, parent_qty, decision_mid, res_fp.filled_qty, res_fp.avg_fill_price, fp_fee_q, fp_forced_qty, fp_forced_px, fp_forced_fee, fp_delay)

    # Arm 3: OPPORTUNISTIC_RECOVERY
    trig_top = _find_opportunistic_trigger(sorted_books, side, decision_mid, decided_at, deadline, p35, adverse_drift_limit_bps)
    if trig_top is None:
        opp_px, opp_fee, opp_qty = _complete_at_touch(
            side, parent_qty, end_top, deadline_taker_rate, enforce_displayed_size=enforce_displayed_size
        )
        opp = _arm_summary("OPPORTUNISTIC_RECOVERY", side, parent_qty, decision_mid, Decimal(0), None, Decimal(0), opp_qty, opp_px, opp_fee, max_wait_s)
    else:
        rem_wait = max(0.0, (deadline - trig_top.ts_avail).total_seconds())
        drift = _signed_shortfall_bps(side, decision_mid, _mid(trig_top))
        if drift >= adverse_drift_limit_bps or rem_wait <= 0:
            _, trigger_taker_rate = fee_schedule.effective_rates(trig_top.ts_avail)
            opp_px, opp_fee, opp_qty = _complete_at_touch(
                side, parent_qty, trig_top, trigger_taker_rate, enforce_displayed_size=enforce_displayed_size
            )
            opp = _arm_summary("OPPORTUNISTIC_RECOVERY", side, parent_qty, decision_mid, Decimal(0), None, Decimal(0), opp_qty, opp_px, opp_fee, (trig_top.ts_avail - decided_at).total_seconds())
        else:
            trig_lim = trig_top.bid if side == "BUY" else trig_top.ask
            assert trig_lim is not None
            opp_spec = PassiveOrderSpec("opp-passive", symbol, side, parent_qty, trig_lim, trig_top.ts_avail, post_only=True, max_wait_s=rem_wait)
            res_opp = simulate_passive_orders([opp_spec], sorted_books, trades, fee_schedule, duplicate_print_mode=duplicate_print_mode)[0]
            opp_fee_q = res_opp.total_fee_quote + (res_opp.total_fee_base * (res_opp.avg_fill_price or decision_mid))
            opp_rem = parent_qty - res_opp.filled_qty
            if opp_rem > 0:
                opp_fpx, opp_ffee, opp_fqty = _complete_at_touch(
                    side, opp_rem, end_top, deadline_taker_rate, enforce_displayed_size=enforce_displayed_size
                )
            else:
                opp_fpx, opp_ffee, opp_fqty = None, Decimal(0), Decimal(0)
            opp_delay = (res_opp.completed_at - decided_at).total_seconds() if opp_rem == 0 else max_wait_s
            opp = _arm_summary("OPPORTUNISTIC_RECOVERY", side, parent_qty, decision_mid, res_opp.filled_qty, res_opp.avg_fill_price, opp_fee_q, opp_fqty, opp_fpx, opp_ffee, opp_delay)

    return ExecutionOverlayComparison(symbol, side, parent_qty, decided_at, deadline, imm, fp, opp)

ZERO = Decimal(0)


def _slot_prices(start, remaining, ledger, hourly, marks):
    capacity = {}
    for symbol in set(remaining) | set(ledger.units):
        bar = hourly.get(symbol, {}).get(start)
        if bar is None or not isfinite(bar.close) or bar.close <= 0:
            continue
        marks[symbol] = Decimal(str(bar.close))
        if symbol not in remaining or not isfinite(bar.volume) or bar.volume <= 0:
            continue
        extreme = bar.high if remaining[symbol] > 0 else bar.low
        price = bar.close + 0.25 * (extreme - bar.close)
        if isfinite(price) and price > 0:
            marks[symbol] = Decimal(str(price))
            capacity[symbol] = Decimal(str(bar.volume)) / 10
    return capacity


def _slot_fills(ledger, at, marks, capacity, remaining, gross_limit):
    """Sell first. Reserve cash against actual sale proceeds before funding purchases."""
    nav = ledger.mark_nav(marks)
    desired = {s: max(ZERO, ledger.units.get(s, ZERO) + remaining[s]) for s in capacity}
    locked = sum(q * marks[s] for s, q in ledger.units.items() if q and s not in capacity)
    desired_value = sum(q * marks[s] for s, q in desired.items())
    factor = min(Decimal(1), max(ZERO, gross_limit * nav - locked) / desired_value) if desired_value else ZERO
    weights = {s: float(q * factor * marks[s] / nav) for s, q in desired.items()}
    current = dict(zip(marks, ledger.current_weights(tuple(marks), marks), strict=True))
    sellable = {s: float(q * marks[s] / nav) for s, q in capacity.items()}
    weights = cap_portfolio_metals(weights, current, float(ledger.fee_rate),
                              float(ledger.min_trade_notional / nav), sellable)
    desired = {s: Decimal(str(weights[s])) * nav / marks[s] for s in capacity}
    sells = {s for s, q in desired.items() if q < ledger.units.get(s, ZERO)}
    fills = ledger.rebalance_to_targets(at, weights, marks, tradable_symbols=sells, max_fill_units=capacity)
    nav = ledger.mark_nav(marks)
    spendable = max(ZERO, ledger.cash - (1 - gross_limit) * nav)
    buy_caps = {s: min(capacity[s], max(ZERO, desired[s] - ledger.units.get(s, ZERO)))
                for s in capacity.keys() - sells}
    fee_factor = Decimal(1) if ledger.fee_in_received_asset else 1 + ledger.fee_rate
    cost = sum(q * marks[s] * fee_factor for s, q in buy_caps.items())
    scale = min(Decimal(1), spendable / cost) if cost else ZERO
    buy_caps = {s: q * scale for s, q in buy_caps.items()}
    fills.extend(ledger.rebalance_to_targets(at, weights, marks, tradable_symbols=set(buy_caps),
                                             max_fill_units=buy_caps))
    return fills


def execute_daily_schedule(ledger, ts, targets, opening_marks, tradable, hourly, slots, max_gross_weight=0.95):
    """Use each hourly candle once after it closes. Unfilled daily instructions expire."""
    nav = ledger.mark_nav(opening_marks)
    remaining = {
        s: nav * Decimal(str(targets.get(s, 0))) / opening_marks[s] - ledger.units.get(s, ZERO)
        for s in tradable if s in opening_marks
    }
    initial = remaining.copy()
    filled_units = {s: ZERO for s in initial}
    marks = opening_marks.copy()
    for hour in slots:
        start = ts + timedelta(hours=hour)
        capacity = _slot_prices(start, remaining, ledger, hourly, marks)
        before = ledger.units.copy()
        fills = _slot_fills(ledger, start + timedelta(hours=1), marks, capacity, remaining,
                            Decimal(str(max_gross_weight)))
        for fill in fills:
            s = fill.symbol
            delta = ledger.units[s] - before.get(s, ZERO)
            remaining[s] -= delta
            filled_units[s] = max(ZERO, abs(initial[s]) - abs(remaining[s]))
    counts = {}
    for side in ("BUY", "SELL"):
        requests = [s for s, q in initial.items() if (q > 0) == (side == "BUY")
                    and (abs(q) * opening_marks[s] >= ledger.min_trade_notional or filled_units[s] > 0)]
        counts[f"{side}_requested"] = len(requests)
        counts[f"{side}_unfilled"] = sum(filled_units[s] == 0 for s in requests)
        counts[f"{side}_partial"] = sum(0 < filled_units[s] < abs(initial[s]) - Decimal("1e-9") for s in requests)
    return marks, counts


def resolve_bar_prices(
    symbols: tuple[str, ...],
    by_start: dict[str, dict[datetime, BarPoint]],
    by_avail: dict[str, dict[datetime, BarPoint]],
    ts: datetime,
    last_px: dict[str, float],
) -> tuple[dict[str, float], set[str]]:
    """Resolve strictly causal next-bar execution prices and tradable symbol set at timestamp ts."""
    exec_px: dict[str, float] = {}
    tradable: set[str] = set()
    for sym in symbols:
        nxt, cur = by_start[sym].get(ts), by_avail[sym].get(ts)
        if nxt is not None and nxt.open > 0:
            exec_px[sym], last_px[sym] = nxt.open, nxt.open
            if cur is not None and cur.entry_eligible:
                tradable.add(sym)
        elif cur is not None and cur.close > 0:
            exec_px[sym], last_px[sym] = cur.close, cur.close
        elif sym in last_px:
            exec_px[sym] = last_px[sym]
    return exec_px, tradable
