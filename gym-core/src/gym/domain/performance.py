"""Paper-run performance: FIFO trade ledger, risk-adjusted returns and selection-aware Sharpe tests.

Money stays exact (Decimal). Distribution statistics (volatility, Sharpe, skew) use floats, as usual.
"""
from __future__ import annotations

import math
from collections import deque
from datetime import datetime
from decimal import Decimal, localcontext
from itertools import islice, pairwise
from operator import mul
from random import Random
from statistics import NormalDist, fmean, median

from .model import iso, parse_ts

YEAR_SECONDS = 365 * 86400  # crypto venues trade every day
EULER = 0.5772156649015329
_N = NormalDist()


def sampled_drawdown(out):
    """Exact peak-to-trough diagnostic on recorded marks, including initial cash."""
    result = out["result"]
    initial = result.get("start_equity", result.get("start_cash"))
    curve = result.get("curve", [])
    if initial is None or not curve:
        return {"status": "UNAVAILABLE", "basis": "RECORDED_MARK_TO_BID"}
    initial = Decimal(initial)
    if not initial.is_finite() or initial <= 0:
        raise ValueError("invalid starting equity")
    start, cutoff = parse_ts(out["inputs"]["from"]), parse_ts(out["inputs"]["to"])
    peak, peak_at, previous = initial, start, start
    worst, peak_time, trough_time = Decimal(0), start, start
    samples = list(curve)
    if result.get("end"):
        samples.append((iso(cutoff), result["end"]["equity"]))
    for timestamp, raw in samples:
        at, equity = parse_ts(timestamp), Decimal(raw)
        if not previous <= at <= cutoff or not equity.is_finite() or equity < 0:
            raise ValueError("invalid recorded equity path")
        previous = at
        if equity > peak:
            peak, peak_at = equity, at
        loss = (peak - equity) / peak
        if loss > worst:
            worst, peak_time, trough_time = loss, peak_at, at
    return {"status": "AVAILABLE", "basis": "RECORDED_MARK_TO_BID", "samples": len(samples),
            "maximum_percent": str((worst * 100).quantize(Decimal("0.00000001"))),
            "peak_at": iso(peak_time), "trough_at": iso(trough_time),
            "peak_to_trough_seconds": (trough_time - peak_time).total_seconds(),
            "continuous_path_verified": False}


def trade_ledger(orders: list[dict], base: str, *, quote: str | None = None, postings=None, opening_lot=None) -> dict:
    """Match filled sells to earlier buys first-in-first-out.

    Prefer the booked gross quote amount to reconstructing it from a rounded execution price.
    Fees and rebates affect either base inventory or quote cash according to their currency.
    Positions represented only by order receipts use the receipt quantity and price.
    """
    with localcontext() as context:
        context.prec = 28  # the simulator's posting precision; a caller's wider context must not split dust
        return _ledger(orders, base, quote, booked_notionals(orders, quote, postings), opening_lot)


def booked_notionals(orders, quote, postings):
    """Resolve gross amounts, requiring a unique, correctly signed posting for each modern fill."""
    fills = [order for order in orders if order.get("status") == "FILLED"]
    if postings is None:
        return {}
    booked = {}
    for row in postings:
        kind = row.get("kind")
        if not quote or row.get("ccy") != quote or kind not in ("buy", "sell"):
            continue
        ref, amount = row["ref"], Decimal(row["amount"])
        if ref in booked or not amount.is_finite() or (amount >= 0 if kind == "buy" else amount <= 0):
            raise ValueError("invalid or duplicate gross quote posting")
        booked[ref] = kind, amount.copy_abs()
    if any(booked.get(order.get("ref"), (None,))[0] != order["side"].lower() for order in fills):
        raise ValueError("filled order is missing its gross quote posting")
    return {ref: amount for ref, (_, amount) in booked.items()}


def _base_fee(order, base, quote, fee):
    currency = order.get("fee_ccy")
    if currency is None:
        return order["side"] == "BUY"  # older modeled receipts used fee-in-received-asset
    if currency == base:
        return True
    if quote and currency != quote and fee:
        raise ValueError("trade fee currency is outside the instrument pair")
    return False


def result_trade_ledger(result: dict) -> dict:
    return trade_ledger(result.get("orders", []), result.get("base") or "", quote=result.get("quote"),
                        postings=result.get("postings"))


def _opening_lots(opening_lot):
    if opening_lot is None:
        return deque(), Decimal(0), Decimal(0)
    from .market_models import decimal, fields, instant

    fields(opening_lot, "quantity cost opened_at")
    quantity = decimal(opening_lot["quantity"], "opening lot quantity", positive=True)
    cost = decimal(opening_lot["cost"], "opening lot cost", positive=True)
    return deque([[quantity, cost, instant(opening_lot["opened_at"])]]), quantity, cost


def _ledger(orders, base, quote, booked, opening_lot=None):
    lots, held, held_cost = _opening_lots(opening_lot)  # [quantity left, quote cost left, opened at]
    trades = []
    for order in orders:
        if order.get("status") != "FILLED":
            continue
        qty, price, fee = Decimal(order["qty"]), Decimal(order["price"]), Decimal(order["fee"])
        fee_in_base = _base_fee(order, base, quote, fee)
        gross = booked.get(order.get("ref"), qty * price)
        at = parse_ts(order["fill_time"])
        if order["side"] == "BUY":
            # Match the cash book's separate gross-credit and fee-debit postings.
            balance = held + qty
            if fee_in_base:
                balance -= fee
            cost = gross if fee_in_base else gross + fee
            received = balance - held
            if received > 0:
                lots.append([received, cost, at])
                held, held_cost = balance, held_cost + cost
            elif lots:
                lots[-1][1] += cost
                held_cost += cost
            continue
        consumed = qty + fee if fee_in_base else qty
        if qty > held or consumed > held or consumed <= 0:
            raise ValueError(f"sell {order.get('ref')} exceeds the quantity bought earlier")
        proceeds, left, cost, opened = gross if fee_in_base else gross - fee, consumed, Decimal(0), None
        if consumed == held:
            cost = sum((lot[1] for lot in lots), Decimal(0))
            opened = lots[0][2] if lots else None
            lots.clear()
            left = Decimal(0)
        while left > 0 and lots:
            lot = lots[0]
            take = min(lot[0], left)
            # A whole lot moves its exact remaining cost; only a split lot is divided.
            share = lot[1] if take == lot[0] else lot[1] * take / lot[0]
            cost += share
            lot[0] -= take
            lot[1] -= share
            left -= take
            opened = opened or lot[2]
            if lot[0] == 0:
                lots.popleft()
        if left > 0:
            raise ValueError(f"sell {order.get('ref')} exceeds the quantity bought earlier")
        average = held_cost if consumed == held else held_cost * consumed / held
        held, held_cost = held - consumed, held_cost - average
        trades.append({"ref": order.get("ref"), "opened_at": iso(opened), "closed_at": iso(at),
                       "holding_seconds": (at - opened).total_seconds(), "quantity": str(qty),
                       "cost": str(cost), "proceeds": str(proceeds), "pnl": str(proceeds - cost),
                       "return": str((proceeds - cost) / cost) if cost else None,
                       "average_cost_pnl": str(proceeds - average),
                       **({"base_debit": str(consumed)} if fee_in_base else {})})
    open_qty = sum((lot[0] for lot in lots), Decimal(0))
    open_cost = sum((lot[1] for lot in lots), Decimal(0))
    return {"trades": trades, "open": {"quantity": str(open_qty), "cost": str(open_cost),
                                       "opened_at": iso(lots[0][2]) if lots else None}}


def return_moments(returns: list[float]) -> tuple[float, float, float, float]:
    """Mean, sample standard deviation, skewness and (non-excess) kurtosis."""
    n = len(returns)
    # Summing then dividing identical binary floats can move the mean by one
    # ulp and fabricate variance. Identical observations have zero sample dispersion.
    if n and all(value == returns[0] for value in returns):
        return returns[0], 0.0, 0.0, 3.0
    mu = fmean(returns)
    deviations = [r - mu for r in returns]
    var = sum(d * d for d in deviations) / (n - 1)
    sd = math.sqrt(var)
    if sd == 0:
        return mu, 0.0, 0.0, 3.0
    m2 = sum(d * d for d in deviations) / n
    skew = sum(d ** 3 for d in deviations) / n / m2 ** 1.5
    kurt = sum(d ** 4 for d in deviations) / n / m2 ** 2
    return mu, sd, skew, kurt


# Historical research scripts import the original name.
_moments = return_moments


def probabilistic_sharpe(sharpe: float, observations: int, skew: float, kurtosis: float, benchmark: float = 0.0) -> float | None:
    """Probability the true per-period Sharpe exceeds `benchmark` (Bailey & Lopez de Prado, 2012)."""
    if observations < 3:
        return None
    spread = 1 - skew * sharpe + (kurtosis - 1) / 4 * sharpe ** 2
    if spread <= 0:
        return None
    return _N.cdf((sharpe - benchmark) * math.sqrt(observations - 1) / math.sqrt(spread))


def expected_max_sharpe(trials: int, sharpe_variance: float) -> float:
    """Sharpe the best of `trials` unskilled strategies reaches by luck alone (per period)."""
    if trials < 2 or sharpe_variance <= 0:
        return 0.0
    return math.sqrt(sharpe_variance) * ((1 - EULER) * _N.inv_cdf(1 - 1 / trials)
                                         + EULER * _N.inv_cdf(1 - 1 / (trials * math.e)))


def deflated_sharpe(sharpe: float, observations: int, skew: float, kurtosis: float,
                    trials: int, sharpe_variance: float) -> float | None:
    """Probabilistic Sharpe against the luck threshold of picking the best of `trials` candidates."""
    return probabilistic_sharpe(sharpe, observations, skew, kurtosis, expected_max_sharpe(trials, sharpe_variance))


def _exposure(orders: list[dict], start: datetime, end: datetime, base: str, quote: str | None) -> float | None:
    """Share of the window with a nonzero position, from fills alone."""
    with localcontext() as context:
        context.prec = 28
        return _position_time(orders, start, end, base, quote)


def _position_time(orders, start, end, base, quote):
    span = (end - start).total_seconds()
    if span <= 0:
        return None
    held, since, total = Decimal(0), None, 0.0
    for order in orders:
        if order.get("status") != "FILLED":
            continue
        at = parse_ts(order["fill_time"])
        qty, fee = Decimal(order["qty"]), Decimal(order["fee"])
        fee_in_base = _base_fee(order, base, quote, fee)
        if order["side"] == "BUY":
            balance = held + qty
            if fee_in_base:
                balance -= fee
        else:
            balance = held - (qty + fee if fee_in_base else qty)
        if held <= 0 < balance:
            since = at
        elif held > 0 >= balance and since is not None:
            total += (at - since).total_seconds()
            since = None
        held = balance
    if held > 0 and since is not None:
        total += (end - since).total_seconds()
    return min(1.0, total / span)


def _constant_aware_mean(values):
    """Preserve an exactly constant observed level despite summation roundoff."""
    return values[0] if all(value == values[0] for value in values) else fmean(values)


def _bootstrap(returns: list[float], seed: int = 0) -> dict:
    """90% stationary-block bootstrap ranges for per-period Sharpe and compounded return.

    Fixed seed, so a run always shows the same range. Blocks keep short-range dependence; the mean
    block length is the cube root of the sample size.
    """
    n = len(returns)
    sims = max(100, min(500, 400_000 // n))
    block = max(1, round(n ** (1 / 3)))
    rng, sharpes, totals = Random(seed), [], []
    restart = 1 / block
    random, randrange = rng.random, rng.randrange
    for _ in range(sims):
        sample, index = [], randrange(n)
        for _ in range(n):
            sample.append(returns[index])
            if random() < restart:
                index = randrange(n)
            else:
                index += 1
                if index == n:
                    index = 0
        mu = _constant_aware_mean(sample)
        sd = math.sqrt(sum((r - mu) ** 2 for r in sample) / (n - 1))
        if sd and math.isfinite(mu / sd):
            sharpes.append(mu / sd)
        totals.append(math.prod(1 + r for r in sample) - 1)
    sharpes.sort()
    totals.sort()
    low, high = int(0.05 * (sims - 1)), int(0.95 * (sims - 1))
    # Undefined draws cannot become zero Sharpe or an unconditional probability.
    # Return intervals still use every draw; a Sharpe interval requires all draws.
    complete = len(sharpes) == sims
    return {"simulations": sims, "mean_block": block,
            "sharpe_status": "AVAILABLE" if complete else "UNAVAILABLE_DEGENERATE_RESAMPLES",
            "defined_sharpe_draws": len(sharpes), "undefined_sharpe_draws": sims - len(sharpes),
            "sharpe_per_period": [sharpes[low], sharpes[high]] if complete else None,
            "total_return": [totals[low], totals[high]],
            "probability_sharpe_positive": sum(x > 0 for x in sharpes) / sims if complete else None}


def _benchmark(record: dict, periods_per_year: float | None) -> dict | None:
    """Strategy against holding the base asset over the same equity marks (bid at each decision)."""
    bids = {d["t"]: float(d["bid"]) for d in record["result"].get("decisions", []) if d.get("bid")}
    marks = [(t, float(v), bids[t]) for t, v in record["result"].get("curve", []) if t in bids]
    pairs = [(e1 / e0 - 1, b1 / b0 - 1) for (_, e0, b0), (_, e1, b1) in pairwise(marks) if e0 > 0 and b0 > 0]
    if len(pairs) < 3:
        return None
    strat, bench = [p[0] for p in pairs], [p[1] for p in pairs]
    ms, mb = _constant_aware_mean(strat), _constant_aware_mean(bench)
    var_b = sum((b - mb) ** 2 for b in bench) / (len(bench) - 1)
    cov = sum((s - ms) * (b - mb) for s, b in pairs) / (len(pairs) - 1)
    active = [s - b for s, b in pairs]
    active_mean = _constant_aware_mean(active)
    tracking = math.sqrt(sum((a - active_mean) ** 2 for a in active) / (len(active) - 1))
    sd_s = math.sqrt(sum((s - ms) ** 2 for s in strat) / (len(strat) - 1))
    beta = cov / var_b if var_b else None
    alpha = ms - beta * mb if beta is not None else None
    return {"name": f"hold {record['result'].get('base', 'base asset')}", "periods": len(pairs), "beta": beta,
            "alpha_per_period": alpha,
            "alpha_annualized": alpha * periods_per_year if alpha is not None and periods_per_year else None,
            "correlation": cov / (sd_s * math.sqrt(var_b)) if sd_s and var_b else None,
            "tracking_error_per_period": tracking,
            "information_ratio_per_period": active_mean / tracking if tracking else None}


def market_open_annualization(start: datetime, end: datetime, step_seconds: float, skipped: list[dict]) -> dict:
    """Use recorded effective venue closure gaps, never missing-data gaps, for annualization."""
    from .model import parse_ts

    span = (end - start).total_seconds()
    if span <= 0 or step_seconds <= 0 or not math.isfinite(step_seconds):
        return {"status": "UNAVAILABLE"}
    cuts = []
    for row in skipped:
        if row.get("reason") != "VENUE_CLOSED":
            continue
        a, b = parse_ts(row["from"]), parse_ts(row["to"])
        if not a < b:
            raise ValueError("invalid recorded trading closure")
        left, right = max(a, start), min(b, end)
        if left < right:
            cuts.append((left, right))
    cuts.sort()
    merged = []
    for left, right in cuts:
        if merged and left <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(right, merged[-1][1]))
        else:
            merged.append((left, right))
    closed = sum((right - left).total_seconds() for left, right in merged)
    opened = span - closed
    if opened <= 0:
        return {"status": "NOT_ENOUGH_DATA", "calendar_span_seconds": span,
                "closed_seconds": closed}
    open_share = opened / span
    return {"status": "AVAILABLE", "calendar_span_seconds": span,
            "closed_seconds": closed, "open_seconds": opened,
            "open_share": open_share, "observed_closure_intervals": len(merged),
            "periods_per_year": YEAR_SECONDS * open_share / step_seconds,
            "closure_basis": "Only causally recorded VENUE_CLOSED intervals; missing quote buckets are not closure."}


def minimum_track_record_length(sharpe: float, skew: float, kurtosis: float, *,
                                benchmark: float = 0.0, confidence: float = 0.95) -> float | None:
    """Bailey/Lopez de Prado minimum observations for a one-sided Sharpe claim."""
    if not math.isfinite(sharpe) or sharpe <= benchmark or not 0.5 < confidence < 1:
        return None
    spread = 1 - skew * sharpe + (kurtosis - 1) * sharpe ** 2 / 4
    if not math.isfinite(spread) or spread <= 0:
        return None
    return 1 + spread * (_N.inv_cdf(confidence) / (sharpe - benchmark)) ** 2


def _lo_factor(returns: list[float], periods_per_year: float, max_lags: int = 20) -> tuple[float | None, int]:
    """Lo annualization with a Bartlett taper when the lag window is truncated."""
    if len(returns) < 3 or periods_per_year <= 0 or max_lags < 1:
        return None, 0
    if all(value == returns[0] for value in returns):
        return None, 0
    avg = fmean(returns)
    centered = [r - avg for r in returns]
    total = sum(r * r for r in centered)
    if total <= 0:
        return None, 0
    horizon_lags = math.ceil(periods_per_year) - 1
    lags = min(max_lags, len(returns) - 1, horizon_lags)
    taper = 1 / (lags + 1) if lags < horizon_lags else 0
    factor = periods_per_year + 2 * sum(
        (periods_per_year - k) * (1 - k * taper)
        * sum(map(mul, islice(centered, k, None), centered)) / total
        for k in range(1, lags + 1)
    )
    return (factor if factor > 0 else None), lags


def lo_annualized_sharpe(returns: list[float], periods_per_year: float, max_lags: int = 20) -> float | None:
    """Autocorrelation-adjusted Sharpe; lag truncation is disclosed in enhanced reports."""
    if len(returns) < 3:
        return None
    mu, sd, _, _ = return_moments(returns)
    factor, _ = _lo_factor(returns, periods_per_year, max_lags)
    return mu / sd * periods_per_year / math.sqrt(factor) if sd and factor else None


def _sharpe_block(returns: list[float], periods_per_year: float | None, *, enhanced: bool = False) -> dict:
    mu, sd, skew, kurt = return_moments(returns)
    downside = math.sqrt(sum(min(r, 0.0) ** 2 for r in returns) / len(returns))
    sharpe = mu / sd if sd else None
    scale = math.sqrt(periods_per_year) if periods_per_year else None
    result = {
        "periods": len(returns), "mean_return": mu, "volatility": sd, "skew": skew, "kurtosis": kurt,
        "sharpe_per_period": sharpe,
        "sharpe_annualized": sharpe * scale if sharpe is not None and scale else None,
        "sortino_annualized": mu / downside * scale if downside and scale else None,
        "volatility_annualized": sd * scale if scale else None,
        "probabilistic_sharpe": probabilistic_sharpe(sharpe, len(returns), skew, kurt) if sharpe is not None else None,
    }
    if enhanced:
        minimum = minimum_track_record_length(sharpe, skew, kurt) if sharpe is not None else None
        factor, used = _lo_factor(returns, periods_per_year) if periods_per_year else (None, 0)
        truncated = bool(periods_per_year and used < math.ceil(periods_per_year) - 1)
        method = "bartlett-autocorrelation/20-lag-cap" if truncated else "autocorrelation/full-horizon"
        result.update(minimum_track_record=minimum,
                      track_record_status="SUFFICIENT" if minimum is not None and len(returns) >= minimum
                      else "NOT_ENOUGH_DATA",
                      sharpe_annualized_lo=lo_annualized_sharpe(returns, periods_per_year) if periods_per_year else None,
                      lo_lags_used=used, lo_lags_truncated=truncated,
                      lo_method=method if factor else "UNAVAILABLE")
    return result


def signal_attribution(result: dict, *, ledger=None) -> list[dict]:
    """Closed trades grouped by the reasons of the decision that opened them and of the one that closed them."""
    def at(text):
        try:
            return iso(parse_ts(text)) if text else None
        except ValueError:
            return text

    reasons = {at(d.get("t")): d.get("reasons") or [] for d in result.get("decisions", [])}
    fills = {(o.get("side"), at(o.get("fill_time"))): o for o in result.get("orders", []) if o.get("status") == "FILLED"}

    def tag(order):
        if order is None:
            return "unknown"
        return "; ".join(reasons.get(at(order.get("decision_time")), [])) or "untagged"

    groups: dict[tuple[str, str], list[dict]] = {}
    for trade in (result_trade_ledger(result) if ledger is None else ledger)["trades"]:
        key = (tag(fills.get(("BUY", at(trade["opened_at"])))), tag(fills.get(("SELL", at(trade["closed_at"])))))
        groups.setdefault(key, []).append(trade)
    rows = []
    for (entry, exit_), trades in groups.items():
        pnls = [Decimal(t["pnl"]) for t in trades]
        rows.append({"entry": entry, "exit": exit_, "trades": len(trades), "wins": sum(p > 0 for p in pnls),
                     "pnl": str(sum(pnls, Decimal(0))),
                     "average_return": round(fmean(float(t["return"]) for t in trades), 6)})
    return sorted(rows, key=lambda r: (-r["trades"], r["entry"], r["exit"]))


def performance(record: dict, drawdown: dict | None = None, *, enhanced: bool = False, bootstrap: bool = True) -> dict:
    """Risk, return and trade statistics for one saved paper run."""
    result, inputs = record["result"], record["inputs"]
    if result.get("start_cash") is None:
        return {"status": "UNAVAILABLE", "ledger": []}
    if (inputs.get("trade_accounting") == "booked-notional/1" or
            (inputs.get("kind") != "portfolio" and inputs.get("engine") in ("paper-session/16", "paper-session/17"))):
        if result.get("postings") is None:
            raise ValueError("modern paper result is missing its posting ledger")
    start, end = parse_ts(inputs["from"]), parse_ts(inputs["to"])
    cash = Decimal(result.get("start_equity", result["start_cash"]))
    final = result.get("end") if (result.get("end") or {}).get("equity") is not None else None
    if "cash_by_currency" in inputs:
        return {"status": "MARKED_RETURN_ONLY" if final else "UNAVAILABLE", "currency": result["quote"],
                "valuation_status": final.get("valuation_status") if final else None,
                "total_return_pct": str((Decimal(final["equity"]) / cash - 1) * 100) if final else None}
    status = "PROVISIONAL" if final and final.get("valuation_status") == "STALE_VALUATION" else "AVAILABLE"
    out: dict = {"status": status, "currency": result["quote"], "starting_cash": str(cash), "window_days": (end - start).total_seconds() / 86400}

    # Equity path: starting cash, each recorded mark, then the end mark.
    points = [(start, cash)] + [(parse_ts(t), Decimal(v)) for t, v in result.get("curve", [])]
    if final:
        # Terminal equity belongs to the cutoff; mark_time records the age of its price source.
        terminal = (end, Decimal(final["equity"]))
        if points[-1][0] == end:
            points[-1] = terminal
        else:
            points.append(terminal)
    returns = [float(b / a - 1) for (_, a), (_, b) in pairwise(points) if a > 0]
    gaps = sorted((tb - ta).total_seconds() for (ta, _), (tb, _) in pairwise(points) if tb > ta)
    if enhanced:
        out["mark_spacing"] = {
            "positive_intervals": len(gaps), "nonpositive_intervals": len(points) - 1 - len(gaps),
            "median_seconds": median(gaps) if gaps else None,
            "max_seconds": gaps[-1] if gaps else None,
        }
    periods_per_year = YEAR_SECONDS / median(gaps) if gaps else None
    open_calendar = (market_open_annualization(start, end, median(gaps),
                     result.get("session", {}).get("skipped", []))
                     if enhanced and gaps else None)
    if enhanced and open_calendar and open_calendar["status"] == "AVAILABLE":
        periods_per_year = open_calendar["periods_per_year"]
        out["market_open_annualization"] = open_calendar
    if final:
        total = Decimal(final["equity"]) / cash - 1
        out["total_return_pct"] = str((total * 100).quantize(Decimal("0.0001")))
        years = (end - start).total_seconds() / YEAR_SECONDS
        # Compounding a few days to a year exaggerates; report it only for windows of 30+ days.
        out["annualized_return_pct"] = str(round(((1 + float(total)) ** (1 / years) - 1) * 100, 4)) if years >= 30 / 365 and total > -1 else None
    # Annualizing a few days of marks turns noise into extreme ratios; per-period Sharpe and P(Sharpe>0) stay honest.
    long_enough = (end - start).total_seconds() >= 30 * 86400
    out["returns"] = _sharpe_block(returns, periods_per_year if long_enough else None, enhanced=enhanced) if len(returns) >= 3 else None
    if bootstrap and len(returns) >= 20:
        out["returns"]["bootstrap_90"] = _bootstrap(returns)
    out["benchmark"] = _benchmark(record, periods_per_year if long_enough else None)
    if drawdown and drawdown.get("status") == "AVAILABLE":
        out["max_drawdown_pct"] = drawdown["maximum_percent"]
        if out.get("annualized_return_pct") is not None and Decimal(drawdown["maximum_percent"]) > 0:
            out["calmar"] = round(float(out["annualized_return_pct"]) / float(drawdown["maximum_percent"]), 4)

    ledger = result_trade_ledger(result)
    trades = ledger["trades"]
    pnls = [Decimal(t["pnl"]) for t in trades]
    wins, losses = [p for p in pnls if p > 0], [p for p in pnls if p < 0]
    gross_win, gross_loss = sum(wins, Decimal(0)), -sum(losses, Decimal(0))
    streak = longest = 0
    for p in pnls:
        streak = streak + 1 if p < 0 else 0
        longest = max(longest, streak)
    filled = [o for o in result.get("orders", []) if o.get("status") == "FILLED"]
    markets = result.get("markets") if inputs.get("kind") == "portfolio" else None
    turnover_fills = (o for market in markets.values() for o in market["orders"]
                      if o.get("status") == "FILLED") if markets is not None else filled
    turnover_fills = list(turnover_fills)
    booked = booked_notionals(turnover_fills, result.get("quote"), result.get("postings"))
    turnover = sum((booked.get(o.get("ref"), Decimal(o["qty"]) * Decimal(o["price"]))
                    for o in turnover_fills), Decimal(0))
    stats = {
        "closed_trades": len(trades), "winning": len(wins), "losing": len(losses),
        "win_rate": round(len(wins) / len(trades), 4) if trades else None,
        "average_win": str(gross_win / len(wins)) if wins else None,
        "average_loss": str(-gross_loss / len(losses)) if losses else None,
        "profit_factor": round(float(gross_win / gross_loss), 4) if gross_loss else None,
        "expectancy": str(sum(pnls, Decimal(0)) / len(pnls)) if pnls else None,
        "realized_pnl": str(sum(pnls, Decimal(0))),
        "average_cost_realized_pnl": str(sum((Decimal(t["average_cost_pnl"]) for t in trades), Decimal(0))),
        "average_holding_hours": round(fmean(t["holding_seconds"] for t in trades) / 3600, 3) if trades else None,
        "longest_losing_streak": longest,
        "turnover": str((turnover / cash).quantize(Decimal("0.0001"))),
        "exposure": _exposure(filled, start, end, result.get("base") or "", result.get("quote")) if markets is None else None,
        "open_position": ledger["open"],
    }
    nonflat = len(wins) + len(losses)
    if wins and losses and nonflat >= 20:
        win_rate = len(wins) / nonflat
        payoff = float((gross_win / len(wins)) / (gross_loss / len(losses)))
        stats["kelly_fraction"] = round(max(0.0, win_rate - (1 - win_rate) / payoff), 4)
        stats["kelly_trades"] = nonflat
    out["trades"] = stats
    out["activity"] = _activity(out, result, stats)
    if markets is not None:
        out["trade_statistics_status"] = "NOT_APPLICABLE"
        out.pop("trades")
        if out["activity"] is not None:
            out["activity"]["turnover"] = stats["turnover"]
        if inputs.get("kind") == "portfolio" and inputs.get("trade_accounting") == "booked-notional/1":
            from .portfolio_diagnostics import economic_portfolio_attribution

            out["economic_attribution"] = economic_portfolio_attribution(record)
    out["abstentions"] = _abstentions(result)
    out["attribution"] = signal_attribution(result, ledger=ledger)
    out["ledger"] = trades
    return out


def _abstentions(result: dict) -> dict:
    """How often the run could not act, by reason: withheld decisions, skipped periods and orders that did not fill."""
    counts: dict[str, int] = {}
    for decision in result.get("decisions", []):
        if str(decision.get("action", "")).startswith("ABSTAIN"):
            counts[decision["action"]] = counts.get(decision["action"], 0) + 1
    for gap in result.get("session", {}).get("skipped", []):
        key = "SKIPPED_" + gap.get("reason", "UNKNOWN")
        counts[key] = counts.get(key, 0) + 1
    for reason, n in (result.get("nonfills") or {}).items():
        counts["NONFILL_" + reason] = counts.get("NONFILL_" + reason, 0) + int(n)
    return dict(sorted(counts.items()))


def _activity(out: dict, result: dict, stats: dict) -> dict | None:
    """Return per unit of trading, and holding the base asset scaled to the same time in market.

    The matched benchmark is exposure x the asset's move over the window: a strategy in the market half the time is
    compared with half a holding, not a full one. It ignores when the exposure happened, so it is a yardstick only.
    """
    if out.get("total_return_pct") is None:
        return None
    total = float(out["total_return_pct"]) / 100
    bids = [float(d["bid"]) for d in result.get("decisions", []) if d.get("bid")]
    move = bids[-1] / bids[0] - 1 if len(bids) > 1 and bids[0] > 0 else None
    exposure, turnover = stats["exposure"], float(stats["turnover"])
    return {"return_per_turnover": round(total / turnover, 6) if turnover else None,
            "hold_return_pct": round(move * 100, 4) if move is not None else None,
            "exposure_matched_hold_pct": round(exposure * move * 100, 4) if move is not None and exposure is not None else None}


def selection_check(candidates: dict[str, dict], trials: int | None = None) -> dict | None:
    """Deflated Sharpe for the best of several candidates evaluated on the same data.

    `trials` counts every configuration tried before on this market, not only these candidates; the
    Sharpe dispersion still comes from the candidates measured here.
    """
    usable = {name: p["returns"] for name, p in candidates.items()
              if p.get("returns") and p["returns"]["sharpe_per_period"] is not None}
    if len(usable) < 2:
        return None
    trials = max(len(usable), trials or 0)
    sharpes = [r["sharpe_per_period"] for r in usable.values()]
    mean_sharpe = fmean(sharpes)
    variance = sum((s - mean_sharpe) ** 2 for s in sharpes) / (len(sharpes) - 1)
    best_name = max(usable, key=lambda name: usable[name]["sharpe_per_period"])
    best = usable[best_name]
    minimum = minimum_track_record_length(best["sharpe_per_period"], best["skew"], best["kurtosis"])
    return {"trials": trials, "compared": len(usable), "best": best_name,
            # Dispersion comes only from these candidates; with two or three it is a rough estimate.
            "dispersion_basis": "ROUGH_FEW_CANDIDATES" if len(usable) < 4 else "COMPARED_CANDIDATES", "best_sharpe_per_period": best["sharpe_per_period"],
            "luck_threshold_per_period": expected_max_sharpe(trials, variance),
            "minimum_track_record": minimum,
            "track_record_status": "SUFFICIENT" if minimum is not None and best["periods"] >= minimum else "NOT_ENOUGH_DATA",
            "deflated_sharpe": deflated_sharpe(best["sharpe_per_period"], best["periods"], best["skew"],
                                               best["kurtosis"], trials, variance)}
