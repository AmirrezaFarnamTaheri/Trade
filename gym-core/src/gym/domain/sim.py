"""Simulated market orders against observed quote sides, with a dual-asset CashBook (spec §5.3, §8.1)."""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from decimal import ROUND_DOWN, Decimal, localcontext

from .bars import qualified
from .execution_costs import (
    check_causal_costs,
    modeled_execution_cost,
    validate_hourly_costs,
    validate_impact_models,
    validate_postfill_costs,
)
from .market_models import decimal
from .model import BookTop, InstrumentId, iso
from .rules import Rule, evaluate, tehran_day
from .volatility import parkinson_ewma


@dataclass(frozen=True)
class CostModel:
    fee_rate: Decimal = Decimal("0.001")  # operator account fee observed 2026-11-01 via /v1/account/fee (all 373 markets)
    latency: timedelta = timedelta(milliseconds=500)
    max_wait: timedelta = timedelta(seconds=60)
    # Named assumption, not a venue fact: fees are charged in the asset received.
    fee_assumption: str = "fee-in-received-asset"
    # Optional share of the displayed best-level size one fill may take; larger orders are resized down.
    max_participation: Decimal | None = None
    # Fill across the stored order-book levels at their volume-weighted price instead of only the best level.
    walk_depth: bool = False
    # Keep working a resized order on later quotes until it fills or max_wait passes.
    carry_remainder: bool = False
    # Sizing applied to every entry, whatever the strategy asked for: a hard cap on the cash fraction
    # (for example a fractional-Kelly figure), and volatility targeting from recent decision closes.
    max_fraction: Decimal | None = None
    vol_target: Decimal | None = None  # target standard deviation of per-bar returns of the position
    vol_lookback: int = 20
    volatility_model: str = "close-std"  # opt-in Parkinson high-low bars
    # "limit": rest at the near touch after latency and fill when the queue ahead trades away or the
    # market trades through; unfilled at max_wait means no fill. Maker fee defaults to the taker fee.
    order_type: str = "market"
    maker_fee_rate: Decimal | None = None
    calibration: dict | None = None  # optional immutable provenance, absent for legacy run identities
    impact_models: dict | None = None  # dated public-print proxy, explicitly chosen per market
    hourly_costs: dict | None = None  # dated quote/fee observations, explicitly chosen per market
    postfill_costs: dict | None = None  # prior paper markout penalty, never independently verified fills
    market_fees: dict | None = None  # causal account receipt: symbol -> {maker, taker}, exact rate strings
    zero_fee: bool = False  # public catalogue flag at the replay start; never inferred from a missing fee

    def __post_init__(self):
        """Reject invalid fee, sizing, limit and opt-in cost-model parameters."""
        if not self.fee_rate.is_finite() or not 0 <= self.fee_rate < 1:
            raise ValueError("fee must be finite and in [0,1)")
        if self.latency < timedelta(0) or self.max_wait < self.latency:
            raise ValueError("need 0 <= latency <= max_wait")
        if self.max_participation is not None and (not self.max_participation.is_finite() or not 0 < self.max_participation <= 1):
            raise ValueError("max participation must be in (0, 1]")
        for name in ("max_fraction", "vol_target"):
            value = getattr(self, name)
            if value is not None and (not value.is_finite() or not 0 < value <= 1):
                raise ValueError(f"{name.replace('_', ' ')} must be in (0, 1]")
        if type(self.vol_lookback) is not int or not 5 <= self.vol_lookback <= 500:
            raise ValueError("vol lookback must be 5..500 bars")
        if self.volatility_model not in ("close-std", "parkinson-ewma"):
            raise ValueError("unsupported volatility model")
        if self.order_type not in ("market", "limit"):
            raise ValueError("order type must be market or limit")
        if self.maker_fee_rate is not None and (not self.maker_fee_rate.is_finite() or not 0 <= self.maker_fee_rate < 1):
            raise ValueError("maker fee must be finite and in [0,1)")
        if self.calibration is not None and (type(self.calibration) is not dict or
                len(str(self.calibration)) > 1024 or not all(type(v) in (str, bool) for v in self.calibration.values())):
            raise ValueError("invalid paper calibration provenance")
        validate_impact_models(self.impact_models)
        validate_hourly_costs(self.hourly_costs)
        validate_postfill_costs(self.postfill_costs)
        if type(self.zero_fee) is not bool:
            raise ValueError("zero fee flag must be boolean")
        if self.market_fees is not None:
            if type(self.market_fees) is not dict or len(self.market_fees) > 1000:
                raise ValueError("invalid account fee schedule")
            for symbol, rates in self.market_fees.items():
                if (type(symbol) is not str or not symbol.isascii() or not symbol.isalnum()
                        or not 2 <= len(symbol) <= 32 or type(rates) is not dict or set(rates) != {"maker", "taker"}):
                    raise ValueError("invalid account fee row")
                for value in rates.values():
                    if type(value) is not str or not 1 <= len(value) <= 80:
                        raise ValueError("invalid exact account fee")
                    rate = decimal(value, "account fee")
                    if not 0 <= rate < 1:
                        raise ValueError("account fee must be in [0,1)")

    def for_market(self, symbol, *, zero_fee=False):
        """Freeze known per-market fees at the replay start; explicit fee scenarios remain supported."""
        if zero_fee:
            return replace(self, fee_rate=Decimal(0), maker_fee_rate=Decimal(0), zero_fee=True)
        if self.market_fees and symbol in self.market_fees:
            row = self.market_fees[symbol]
            return replace(self, fee_rate=Decimal(row["taker"]), maker_fee_rate=Decimal(row["maker"]))
        return self

    def describe(self) -> dict:
        """Serialize enabled paper cost assumptions without changing legacy identities."""
        out = {"fee_rate": str(self.fee_rate), "latency_ms": self.latency // timedelta(milliseconds=1),
               "max_wait_s": self.max_wait.total_seconds(), "fee_assumption": self.fee_assumption}
        if self.max_participation is not None:  # absent by default so earlier run identities are unchanged
            out["max_participation"] = str(self.max_participation)
        if self.walk_depth:
            out["walk_depth"] = True
        if self.carry_remainder:
            out["carry_remainder"] = True
        if self.max_fraction is not None:
            out["max_fraction"] = str(self.max_fraction)
        if self.vol_target is not None:
            out["vol_target"], out["vol_lookback"] = str(self.vol_target), self.vol_lookback
            if self.volatility_model != "close-std":
                out["volatility_model"] = self.volatility_model
        if self.order_type != "market":
            out["order_type"] = self.order_type
            out["maker_fee_rate"] = str(self.maker_fee)
            out["limit_fill_model"] = "queue-capacity/2"
        if self.calibration is not None:
            out["calibration"] = dict(self.calibration)
        if self.impact_models is not None:
            out["impact_models"] = self.impact_models
        if self.hourly_costs is not None:
            out["hourly_costs"] = self.hourly_costs
        if self.postfill_costs is not None:
            out["postfill_costs"] = self.postfill_costs
        if self.market_fees is not None:
            out["market_fees"] = self.market_fees
        if self.zero_fee:
            out["zero_fee"] = True
        return out

    def assert_causal(self, start: datetime):
        """Disallow fitting paper pricing with receipts later than its replay start."""
        check_causal_costs(self.impact_models, self.hourly_costs, start, self.postfill_costs)

    @property
    def maker_fee(self) -> Decimal:
        return self.fee_rate if self.maker_fee_rate is None else self.maker_fee_rate

    def size(self, fraction: Decimal, closes: list[Decimal], *, ranges=None) -> Decimal:
        """Cap paper entries by one selected causal volatility model at known closes."""
        if self.vol_target is not None:
            if self.volatility_model == "parkinson-ewma":
                recent = [] if ranges is None else ranges[-self.vol_lookback:]
                if len(recent) < self.vol_lookback:
                    return Decimal(0)
                vol = parkinson_ewma(recent)
                if vol <= 0:
                    # A flat range is an unidentifiable risk scale, not a safe
                    # zero-risk position; abstain only for this opt-in model.
                    return Decimal(0)
            else:
                recent = closes[-(self.vol_lookback + 1):]
                if len(recent) <= self.vol_lookback:
                    return Decimal(0)
                returns = [b / a - 1 for a, b in itertools.pairwise(recent)]
                mean = sum(returns, Decimal(0)) / len(returns)
                vol = (sum(((r - mean) ** 2 for r in returns), Decimal(0)) / (len(returns) - 1)).sqrt()
            if vol > 0:
                fraction = min(fraction, (self.vol_target / vol).quantize(Decimal("0.000001"), ROUND_DOWN))
        return fraction if self.max_fraction is None else min(fraction, self.max_fraction)

    @classmethod
    def from_description(cls, d: dict) -> CostModel:
        """Reconstruct a validated cost model from an immutable run description."""
        if d.get("limit_fill_model", "queue-capacity/2") != "queue-capacity/2":
            raise ValueError("unsupported limit fill model")
        return cls(Decimal(d["fee_rate"]), timedelta(milliseconds=d["latency_ms"]), timedelta(seconds=d["max_wait_s"]),
                   max_participation=Decimal(d["max_participation"]) if "max_participation" in d else None,
                   walk_depth=d.get("walk_depth", False), carry_remainder=d.get("carry_remainder", False),
                   max_fraction=Decimal(d["max_fraction"]) if "max_fraction" in d else None,
                   vol_target=Decimal(d["vol_target"]) if "vol_target" in d else None, vol_lookback=d.get("vol_lookback", 20),
                   volatility_model=d.get("volatility_model", "close-std"),
                   order_type=d.get("order_type", "market"),
                   maker_fee_rate=Decimal(d["maker_fee_rate"]) if "maker_fee_rate" in d else None,
                   calibration=d.get("calibration"), impact_models=d.get("impact_models"),
                   market_fees=d.get("market_fees"), zero_fee=d.get("zero_fee", False),
                   hourly_costs=d.get("hourly_costs"), postfill_costs=d.get("postfill_costs"))


@dataclass(frozen=True)
class Spec:
    """Order constraints known at the decision; None means unknown and is not enforced."""
    qty_decimals: int | None = None
    min_qty: Decimal | None = None
    min_notional: Decimal | None = None


@dataclass
class CashBook:
    """Balances per actual currency. IRT and USDT are never netted; every change is a posting."""
    balances: dict[str, Decimal]
    postings: list[dict] = field(default_factory=list)

    def post(self, t: datetime, ccy: str, amount: Decimal, kind: str, ref: str):
        balance = self.balances.get(ccy, Decimal(0)) + amount
        if not balance.is_finite():
            raise ArithmeticError(f"{ccy} balance would go nonfinite ({kind} {ref})")
        if balance < 0:
            raise ArithmeticError(f"{ccy} balance would go negative ({kind} {ref})")
        posting = {"t": iso(t), "ccy": ccy, "amount": str(amount), "kind": kind, "ref": ref}
        self.balances[ccy] = balance
        self.postings.append(posting)

    def get(self, ccy: str) -> Decimal:
        return self.balances.get(ccy, Decimal(0))

    def equity(self, inst: InstrumentId, bid: Decimal) -> Decimal:
        """Mark-to-venue-bid in the quote currency."""
        return self.get(inst.quote) + self.get(inst.base) * bid


def _floor(x: Decimal, decimals: int | None) -> Decimal:
    return x if decimals is None else x.quantize(Decimal(1).scaleb(-decimals), ROUND_DOWN)


MARKET_PRICE_GUARD = Decimal("0.02")


def _walk(levels, qty: Decimal) -> Decimal:
    """Quote notional of taking `qty` best-first from observed levels; qty never exceeds their total."""
    if _KERNEL is not None:
        notional = _exact(_KERNEL.walk, [(_plain(p), _plain(z)) for p, z in levels], _plain(qty))
        if notional is not None:
            return Decimal(notional)
    notional, left = Decimal(0), qty
    for price, size in levels:
        take = min(size, left)
        notional += take * price
        left -= take
        if left <= 0:
            break
    return notional


def _budget_qty(levels, budget: Decimal) -> Decimal:
    """Base quantity whose walked notional is at most `budget` (rounded down)."""
    qty, left = Decimal(0), budget
    for price, size in levels:
        if left <= 0:
            break
        take = min(size, left / price)
        qty += take
        left -= take * price
    return qty


# ADR 0005 stage 3: the package root injects the exec-core Rust kernel (exec_kernel) when GYM_RUST_KERNEL=1; the
# domain itself reads no environment. Off by default.
_KERNEL = None


def use_kernel(module) -> None:
    """Route exact money rules through the optional Rust kernel (None restores Python)."""
    global _KERNEL
    _KERNEL = module


def _exact(call, *args):
    """The kernel refuses to round; past its 38-digit exact range (unknown venue precision) use the Python path."""
    try:
        return call(*args)
    except ValueError:
        return None


def _plain(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def sellable_quantity(quantity: Decimal, bid: Decimal, spec: Spec) -> Decimal:
    """Executable lot under known venue precision/minimums; never discards the actual balance."""
    if _KERNEL is not None:
        lot = _exact(_KERNEL.sellable, _plain(quantity), spec.qty_decimals, _plain(spec.min_qty),
                     _plain(spec.min_notional), _plain(bid))
        if lot is not None:
            return Decimal(lot)
    quantity = _floor(quantity,spec.qty_decimals)
    return quantity if quantity>0 and (spec.min_qty is None or quantity>=spec.min_qty) and (spec.min_notional is None or quantity*bid>=spec.min_notional) else Decimal(0)


def _fixed_size_funded(amount, book, inst, side, cost):
    if amount is None:
        return True
    if (not amount.is_finite() or amount <= 0 or cost.impact_models is not None
            or cost.hourly_costs is not None or cost.postfill_costs is not None):
        raise ValueError("fixed size requires a positive finite amount and unmodeled execution costs")
    return amount <= book.get(inst.quote if side == "BUY" else inst.base)


def market_order(book: CashBook, inst: InstrumentId, side: str, fraction: Decimal, decision_time: datetime,
                 decision_quote: Decimal, tops: list[BookTop], start: int, cost: CostModel, spec: Spec,
                 rules: list[Rule], quota_used: dict, ref: str, day_open: Decimal | None = None,
                 *, execution_limits=None, max_qty: Decimal | None = None, limit_price: Decimal | None = None,
                 fixed_amount: Decimal | None = None) -> dict:
    """Fill at the first qualified quote at or after decision + latency, or record a nonfill with its reason."""
    out = {"ref": ref, "side": side, "decision_time": iso(decision_time), "status": "NONFILL"}
    _check_execution_limits(execution_limits)
    if not _fixed_size_funded(fixed_amount, book, inst, side, cost):
        return {**out, "reason": "INSUFFICIENT_SETTLED_BALANCE"}
    earliest, deadline = decision_time + cost.latency, decision_time + cost.max_wait
    top = next((x for x in tops[start:] if x.ts_avail >= earliest and qualified(x)), None)
    if top is None or top.ts_avail > deadline:
        return {**out, "reason": "NO_QUALIFIED_QUOTE"}
    t = top.ts_avail
    intent = "ENTRY" if side == "BUY" else "EXIT"
    day = tehran_day(t)
    mid = (top.bid + top.ask) / 2
    change = None if day_open is None else ((mid - day_open) / day_open * 100).quantize(Decimal("0.01"))
    v = evaluate(rules, inst, side, intent, t, live=False, used=quota_used.get(day, Decimal(0)),
                 day_change_pct=change)
    if not v.allowed:
        b = v.blockers[0]
        return {**out, "fill_time": iso(t), "reason": f"RULE:{b['rule_id']}", "rule": b}
    best = price = top.ask if side == "BUY" else top.bid
    if limit_price is not None:  # a resting order fills at its own price and pays the maker fee
        best = price = limit_price
    fee_rate = Decimal(0) if cost.zero_fee else cost.maker_fee if limit_price is not None else cost.fee_rate
    levels = None
    if cost.walk_depth and limit_price is None:
        if top.depth is None:
            return {**out, "fill_time": iso(t), "reason": "DEPTH_UNAVAILABLE"}
        levels = top.depth[1] if side == "BUY" else top.depth[0]
    if execution_limits is not None and side == "BUY" and top.spread_bps > execution_limits["max_spread_bps"]:
        return {**out,"fill_time":iso(t),"reason":"ENTRY_SPREAD_LIMIT"}
    qty = _order_size(book, inst, side, fraction, price, levels, top, cost, spec, v.quota_remaining, max_qty, out,
                      fixed_amount=fixed_amount)
    if qty is None:
        return {**out, "fill_time": iso(t), "reason": "DISPLAYED_CAPACITY_UNAVAILABLE"}
    if levels and qty > 0 and _trips_price_guard(levels, qty):
        return {**out, "fill_time": iso(t), "reason": "VENUE_PRICE_GUARD"}
    notional = _walk(levels, qty) if levels and qty > 0 else qty * price
    if levels and qty > 0:
        price = notional / qty  # volume-weighted across the levels taken
    if cost.impact_models is not None or cost.hourly_costs is not None or cost.postfill_costs is not None:
        modeled = _apply_modeled_cost(cost, inst, side, out, t, top, mid, best, levels, book, fraction, spec,
                                      limit_price, qty, price, notional, fee_rate)
        if modeled is None:
            return {**out, "fill_time": iso(t), "reason": "MODELED_IMPACT_PRICE_GUARD"}
        qty, price, notional, fee_rate = modeled
        if cost.zero_fee:
            fee_rate = Decimal(0)
    if qty <= 0 or price <= 0 or (spec.min_qty and qty < spec.min_qty) or (spec.min_notional and notional < spec.min_notional):
        return {**out, "fill_time": iso(t), "reason": "BELOW_MIN_NOTIONAL"}
    if side == "BUY" and notional > book.get(inst.quote):
        return {**out, "fill_time": iso(t), "reason": "MODELED_COST_EXCEEDS_CASH"}
    if execution_limits is not None:
        available = top.ask_qty if side == "BUY" else top.bid_qty
        try:
            available = decimal(available,"displayed capacity",positive=True)
        except ValueError:
            return {**out,"fill_time":iso(t),"reason":"DISPLAYED_CAPACITY_UNAVAILABLE"}
        if qty > available * execution_limits["participation_bps"] / 10000:
            return {**out,"fill_time":iso(t),"reason":"DISPLAYED_CAPACITY_LIMIT"}
        if side == "BUY" and sellable_quantity(book.get(inst.base)+qty*(1-cost.fee_rate),top.bid,spec) == 0:
            return {**out,"fill_time":iso(t),"reason":"NET_HOLDING_BELOW_EXIT_MINIMUM"}
    return _settle(book, inst, side, out, t, ref, qty, price, notional, fee_rate,
                   mid=mid, best=best, decision_quote=decision_quote, rules=rules, quota_used=quota_used, day=day)


@dataclass(frozen=True)
class SharedMarketReceipt:
    """Allocate one observed best bid and ask, in caller-defined order priority, to one account."""

    book: CashBook
    instrument: InstrumentId
    top: BookTop
    cost: CostModel
    spec: Spec
    rules: list[Rule]
    quota_used: dict
    used: dict[str, Decimal] = field(default_factory=dict, init=False)
    filled_refs: set[str] = field(default_factory=set, init=False)

    def __post_init__(self):
        cost = self.cost
        if self.top.symbol != self.instrument.symbol:
            raise ValueError("shared receipt must belong to the order instrument")
        if (cost.max_participation is None or cost.order_type != "market" or cost.walk_depth
                or cost.impact_models or cost.hourly_costs or cost.postfill_costs):
            raise ValueError("shared receipt requires capped best-level market execution")

    def execute(self, side, base_quantity, decision_time, decision_quote, ref, *, day_open=None):
        """Cancel the remainder of this immediate order, without reusing a previous fill reference."""
        if side not in ("BUY", "SELL") or not ref:
            raise ValueError("shared receipt order requires a valid side and reference")
        requested = decimal(base_quantity, "base_quantity", positive=True)
        out = {"ref": ref, "side": side, "decision_time": iso(decision_time), "status": "NONFILL",
               "requested_qty": str(requested), "cancelled_qty": str(requested)}
        if ref in self.filled_refs:
            return {**out, "reason": "DUPLICATE_RECEIPT_FILL"}
        if "CLOSED" in self.top.flags:
            return {**out, "reason": "CLOSED_RECEIPT"}
        shown = self.top.ask_qty if side == "BUY" else self.top.bid_qty
        if shown is None or not shown.is_finite() or shown <= 0:
            return {**out, "reason": "DISPLAYED_CAPACITY_UNAVAILABLE"}
        used = self.used.get(side, Decimal(0))
        with localcontext() as ctx:
            ctx.prec = 160
            remaining = _floor(shown * self.cost.max_participation - used, self.spec.qty_decimals)
        if remaining <= 0:
            return {**out, "reason": "SHARED_DISPLAYED_CAPACITY_EXHAUSTED"}
        result = market_order(self.book, self.instrument, side, Decimal(1), decision_time, decision_quote,
                              [self.top], 0, self.cost, self.spec, self.rules, self.quota_used, ref, day_open,
                              max_qty=min(requested, remaining))
        filled = Decimal(result.get("qty", "0"))
        if result["status"] == "FILLED":
            with localcontext() as ctx:
                ctx.prec = 160
                self.used[side] = used + filled
            self.filled_refs.add(ref)
        return {**result, "requested_qty": str(requested), "cancelled_qty": str(requested - filled)}


def _trips_price_guard(levels, qty: Decimal) -> bool:
    """Wallex cancels a market order that would move the price 2% (developers.wallex.ir spot-types, 2026-11-08);
    the best observed level stands in for the venue's last-trade reference."""
    if _KERNEL is not None:
        trips = _exact(_KERNEL.trips_price_guard, [(_plain(p), _plain(z)) for p, z in levels], _plain(qty))
        if trips is not None:
            return trips
    taken, worst = Decimal(0), levels[0][0]
    for level_price, size in levels:
        if taken >= qty:
            break
        taken, worst = taken + size, level_price
    return abs(worst / levels[0][0] - 1) > MARKET_PRICE_GUARD


def _order_size(book, inst, side, fraction, price, levels, top, cost, spec, quota_remaining, max_qty, out,
                *, fixed_amount=None):
    """Quantity after cash or holdings, venue quota, observed depth, displayed capacity and any remainder cap.

    Records the binding resize in `out`; returns None when displayed capacity is required but unknown.
    """
    if side == "BUY":
        with localcontext() as ctx:
            ctx.rounding = ROUND_DOWN  # 28-digit division must never round the quantity up past the cash
            budget = book.get(inst.quote) * fraction if fixed_amount is None else fixed_amount
            qty = _floor(_budget_qty(levels, budget) if levels else budget / price, spec.qty_decimals)
        if quota_remaining is not None and qty > quota_remaining:
            qty = _floor(quota_remaining, spec.qty_decimals)  # resize the excess, never exceed the cap
            out["resized"] = "VenueQuota"
    else:
        qty = _floor(book.get(inst.base) * fraction if fixed_amount is None else fixed_amount, spec.qty_decimals)
    requested = qty
    if levels is not None:
        depth_total = sum((size for _, size in levels), Decimal(0))
        if qty > depth_total:
            qty, out["resized"] = _floor(depth_total, spec.qty_decimals), "ObservedDepth"
    if cost.max_participation is not None:
        shown = depth_total if levels is not None else top.ask_qty if side == "BUY" else top.bid_qty
        if shown is None or not shown.is_finite() or shown <= 0:
            return None
        cap = _floor(shown * cost.max_participation, spec.qty_decimals)
        if qty > cap:
            qty, out["resized"] = cap, "DisplayedCapacity"
    if max_qty is not None and qty > max_qty:
        qty = _floor(max_qty, spec.qty_decimals)  # the unfilled rest of a resized order
    if qty < requested and out.get("resized") in ("ObservedDepth", "DisplayedCapacity"):
        out["requested_qty"] = str(requested if max_qty is None else min(requested, max_qty))
    return qty


def _apply_modeled_cost(cost, inst, side, out, t, top, mid, best, levels, book, fraction, spec, limit_price,
                        qty, price, notional, fee_rate):
    """Add a cost model's excess over the observed half-spread; returns (qty, price, notional, fee_rate) or None
    when the modeled impact trips the price guard. For buys the size is recomputed to conserve cash."""
    def estimate(quantity):
        return modeled_execution_cost(cost, inst.symbol, t, quantity, top.bid, top.ask, maker=limit_price is not None)

    modeled = estimate(qty)
    if modeled is None:
        return qty, price, notional, fee_rate
    fee_rate = modeled["fee_rate"]
    if modeled["uplift_bps"] > 200:
        return None
    if limit_price is None and qty > 0 and modeled["uplift_bps"] > 0:
        uplift = mid * modeled["uplift_bps"] / 10000
        if side == "BUY":
            budget = book.get(inst.quote) * fraction
            gross = notional + qty * uplift
            if gross > budget:
                qty = _floor(qty * budget / gross, spec.qty_decimals)
                out["resized"] = "ModeledImpactBudget"
                if qty > 0:
                    notional = _walk(levels, qty) if levels else qty * best
                    price = notional / qty
                    modeled = estimate(qty)
                    uplift = mid * modeled["uplift_bps"] / 10000
        if qty > 0:
            price = price + uplift if side == "BUY" else price - uplift
            notional = qty * price
    out["pricing"] = modeled["pricing"]
    return qty, price, notional, fee_rate


def _check_execution_limits(execution_limits) -> None:
    if execution_limits is not None and (
            type(execution_limits) is not dict or set(execution_limits) != {"max_spread_bps", "participation_bps"}
            or type(execution_limits["max_spread_bps"]) is not int or not 1 <= execution_limits["max_spread_bps"] <= 1000
            or type(execution_limits["participation_bps"]) is not int or not 1 <= execution_limits["participation_bps"] <= 10000):
        raise ValueError("invalid paper execution limits")


def _settle(book: CashBook, inst: InstrumentId, side: str, out: dict, t: datetime, ref: str, qty: Decimal,
            price: Decimal, notional: Decimal, fee_rate: Decimal, *, mid: Decimal, best: Decimal,
            decision_quote: Decimal, rules: list[Rule], quota_used: dict, day) -> dict:
    """Post one fill to the cash book (fee in the received asset) and describe its costs."""
    native = None if _KERNEL is None else _exact(_KERNEL.settle, side == "BUY", _plain(qty),
                                                _plain(notional), _plain(fee_rate))
    # Posting order and the active Decimal context are part of historical run identities.
    fee = +Decimal(native[0]) if native is not None else (qty if side == "BUY" else notional) * fee_rate
    if side == "BUY":
        if (book.get(inst.base) + qty) - fee <= book.get(inst.base):
            return {**out, "fill_time": iso(t), "reason": "NET_BASE_ROUNDS_TO_ZERO"}
        book.post(t, inst.quote, -notional, "buy", ref)
        book.post(t, inst.base, qty, "buy", ref)
        book.post(t, inst.base, -fee, "fee", ref)
        # Spread is execution price against mid, so it includes walked depth; drift is the best-level move during latency.
        fee_value, spread, drift = fee * price, (price - mid) * qty, (best - decision_quote) * qty
        if inst.base in {r.params.get("asset") for r in rules if r.family == "VenueQuota"}:
            quota_used[day] = quota_used.get(day, Decimal(0)) + qty
    else:
        book.post(t, inst.base, -qty, "sell", ref)
        book.post(t, inst.quote, notional, "sell", ref)
        book.post(t, inst.quote, -fee, "fee", ref)
        fee_value, spread, drift = fee, (mid - price) * qty, (decision_quote - best) * qty
    return {**out, "status": "FILLED", "fill_time": iso(t), "qty": str(qty), "price": str(price), "fee": str(fee),
            "fee_ccy": inst.base if side == "BUY" else inst.quote,
            "costs": {"spread": spread, "fees": fee_value, "latency_drift": drift}}
