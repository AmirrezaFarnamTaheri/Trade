"""Limit-order queue accounting and venue stop-order simulation for PaperSession."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import ROUND_DOWN, Decimal, localcontext

from ..domain.bars import qualified
from ..domain.market_models import decimal
from ..domain.model import iso, parse_ts
from ..domain.rules import tehran_day
from ..domain.sim import market_order, sellable_quantity


@dataclass
class PendingOrder:
    record: dict
    fraction: Decimal
    decision_time: datetime
    decision_price: Decimal
    stop_distance_bps: Decimal | None = None
    max_qty: Decimal | None = None  # set on the working remainder of a resized order
    limit: Decimal | None = None  # resting price of a limit order, once placed
    queue_ahead: Decimal | None = None
    checked: datetime | None = None
    limit_prints_considered: int = 0
    suspected_identical_prints: int = 0
    identical_print_capacity_qty: Decimal = Decimal(0)


class _SessionLimitMixin:
    """Resting limit-order and venue stop-limit lifecycle mixin for PaperSession."""

    def _place_limit_order(self, pending: PendingOrder, order: dict, top, at, buy: bool) -> None:
        shown = top.bid_qty if buy else top.ask_qty
        try:
            shown = decimal(shown, "displayed queue")
        except ValueError:
            order.update(status="NONFILL", reason="QUEUE_UNKNOWN", fill_time=iso(top.ts_avail))
            self.pending = None
            return
        pending.limit, pending.queue_ahead, pending.checked = (top.bid if buy else top.ask), shown, top.ts_avail
        spec = self.portal.spec_at(self.symbol, at)
        with localcontext() as ctx:
            ctx.rounding = ROUND_DOWN
            quantity = (
                self.book.get(self.instrument.quote) * pending.fraction / pending.limit
                if buy
                else self.book.get(self.instrument.base) * pending.fraction
            )
            if spec.qty_decimals is not None:
                quantity = quantity.quantize(Decimal(1).scaleb(-spec.qty_decimals), ROUND_DOWN)
        pending.max_qty = quantity if pending.max_qty is None else min(quantity, pending.max_qty)
        order.update(limit_price=str(pending.limit), placed_at=iso(top.ts_avail), queue_ahead=str(shown))
        order["remaining_qty"] = str(pending.max_qty)

    def _scan_limit_prints(self, pending: PendingOrder, order: dict, top, buy: bool) -> Decimal:
        placed = parse_ts(order["placed_at"])
        prints = [
            x
            for x in self.portal.trades_by_event(self.symbol, placed, top.ts_avail + timedelta(microseconds=1))
            if pending.checked < x.ts_avail <= top.ts_avail
        ]
        capacity = Decimal(0)
        aggressor_side = "SELL" if buy else "BUY"
        for trade in prints:
            if trade.aggressor != aggressor_side:
                continue
            try:
                decimal(trade.price, "trade price", positive=True)
                decimal(trade.qty, "trade quantity", positive=True)
            except ValueError:
                continue
            self.limit_trades.append(
                (iso(trade.ts_event), iso(trade.ts_avail), str(trade.price), str(trade.qty), trade.aggressor)
            )
            capacity += self._account_print_capacity(pending, trade, buy)
        return capacity

    def _account_print_capacity(self, pending: PendingOrder, trade, buy: bool) -> Decimal:
        eligible = trade.price <= pending.limit if buy else trade.price >= pending.limit
        repeated = False
        if eligible:
            fingerprint = (iso(trade.ts_event), str(trade.price), str(trade.qty), trade.aggressor)
            repeated = fingerprint in self._limit_print_fingerprints
            self._limit_print_fingerprints.add(fingerprint)
            pending.limit_prints_considered += 1
            if repeated:
                pending.suspected_identical_prints += 1
        better = trade.price < pending.limit if buy else trade.price > pending.limit
        if better:
            pending.queue_ahead = Decimal(0)
            if repeated:
                pending.identical_print_capacity_qty += trade.qty
            return trade.qty
        if trade.price == pending.limit:
            ahead = min(pending.queue_ahead, trade.qty)
            pending.queue_ahead -= ahead
            modeled = trade.qty - ahead
            if repeated:
                pending.identical_print_capacity_qty += modeled
            return modeled
        return Decimal(0)

    def _limit_buy_capacity(self, pending: PendingOrder, order: dict, top, at, capacity: Decimal) -> Decimal | None:
        previous_cash = self.book.get(self.instrument.quote)
        if self.allocation is not None:
            capacity = min(capacity, previous_cash * pending.fraction / pending.limit)
            if capacity <= 0:
                return None
        if self.strategy.params.get("entry_risk_bps"):
            spec = self.portal.spec_at(self.symbol, at)
            if spec.qty_decimals is None or spec.min_notional is None:
                order.update(status="NONFILL", reason="UNKNOWN_RISK_SIZING_RULES", fill_time=iso(at))
                self.pending = None
                return None
            _, budget = self.risk_cash(top)
            capacity = min(capacity, budget / pending.limit)
            if capacity <= 0:
                return None
        return capacity

    def settle_limit(self, top, at, closing):
        """Rest at the near touch; each fill is bounded by observed trades or crossing quote capacity."""
        pending, order = self.pending, self.pending.record
        buy = order["side"] == "BUY"
        if closing or at > pending.decision_time + self.cost.max_wait:
            order.update(status="NONFILL", reason="SESSION_ENDED_BEFORE_SETTLEMENT" if closing else "LIMIT_EXPIRED")
            self.pending = None
            return
        if top is None or not qualified(top) or top.ts_avail < pending.decision_time + self.cost.latency:
            return
        if pending.limit is None:
            self._place_limit_order(pending, order, top, at, buy)
            return
        if top.ts_avail <= pending.checked:
            return
        capacity = self._scan_limit_prints(pending, order, top, buy)
        pending.checked = top.ts_avail
        if top.ask <= pending.limit if buy else top.bid >= pending.limit:
            try:
                shown = decimal(top.ask_qty if buy else top.bid_qty, "crossing quantity") or Decimal(0)
            except ValueError:
                shown = Decimal(0)
            capacity = max(capacity, shown)
            pending.queue_ahead = Decimal(0)
        if capacity <= 0:
            return
        if buy:
            bounded = self._limit_buy_capacity(pending, order, top, at, capacity)
            if bounded is None:
                return
            capacity = bounded
        self._execute_limit_fill(pending, order, top, at, capacity)

    def _execute_limit_fill(self, pending: PendingOrder, order: dict, top, at, capacity: Decimal) -> None:
        previous_base, previous_cash = self.book.get(self.instrument.base), self.book.get(self.instrument.quote)
        result = market_order(
            self.book, self.instrument, order["side"], Decimal(1), pending.decision_time,
            pending.decision_price, [top], 0, self.cost, self.portal.spec_at(self.symbol, at),
            self.rules_for(at), self.quota, order["ref"],
            self.day_open.get(tehran_day(top.ts_avail)), max_qty=min(pending.max_qty, capacity), limit_price=pending.limit,
        )
        if result["status"] != "FILLED" and result.get("reason") == "BELOW_MIN_NOTIONAL":
            order["last_nonfill_reason"] = result["reason"]
            return
        order.update({k: v for k, v in result.items() if k not in ("ref", "side", "decision_time")})
        order["maker"] = True
        self.pending = None
        if result["status"] != "FILLED":
            return
        order.update(
            limit_prints_considered=pending.limit_prints_considered,
            suspected_identical_prints=pending.suspected_identical_prints,
            identical_print_capacity_qty=str(pending.identical_print_capacity_qty),
        )
        if self.track_positions:
            self.record_position_fill(order, previous_base, previous_cash, top, at)
        remaining = pending.max_qty - Decimal(result["qty"])
        order["requested_qty"], order["remaining_qty"] = str(pending.max_qty), str(remaining)
        if remaining > 0:
            parent = order.get("parent", order["ref"])
            child = {
                "ref": f"{parent}.{sum(o.get('parent') == parent for o in self.orders) + 1}",
                "parent": parent, "side": order["side"], "decision_time": order["decision_time"],
                "status": "PENDING", "limit_price": str(pending.limit), "placed_at": order["placed_at"],
                "queue_ahead": str(pending.queue_ahead), "remaining_qty": str(remaining),
            }
            self.orders.append(child)
            self.pending = PendingOrder(
                child, Decimal(1), pending.decision_time, pending.decision_price,
                max_qty=remaining, limit=pending.limit, queue_ahead=pending.queue_ahead, checked=pending.checked,
            )

    def record_position_fill(self, order, previous_base, previous_cash, top, at):
        quantity = self.book.get(self.instrument.base)
        if order["side"] == "BUY":
            self.position_entry = (
                previous_base * (self.position_entry or Decimal(0)) + previous_cash - self.book.get(self.instrument.quote)
            ) / quantity
            if self.position_closed:
                self.position_opened, self.position_id = parse_ts(order["fill_time"]), order.get("parent", order["ref"])
            self.position_closed = False
            stop_mode = self.strategy.params.get("exit_venue_stop")
            if stop_mode:
                stop = self.position_entry * (1 - Decimal(self.strategy.params["exit_stop_bps"]) / 10000) / (1 - self.cost.fee_rate)
                if stop_mode == 3:
                    self._place_stop_limit(order, at, stop)
                    return
                if stop_mode == 2:
                    high = max(Decimal(order["price"]), (self.venue_stop or {}).get("high_water", Decimal(0)))
                    trail = 1 - Decimal(self.strategy.params["exit_stop_bps"]) / 10000
                    self.venue_stop = {"created": at, "checked": at, "price": high * trail, "activation": None,
                                       "high_water": high, "trail_multiplier": trail}
                else:
                    self.venue_stop = {"created": at, "checked": at, "price": stop, "activation": None}
        else:
            self.position_closed = sellable_quantity(quantity, top.bid, self.portal.spec_at(self.symbol, at)) == 0
            order["residual_base"] = str(quantity)
            if quantity == 0:
                self.position_entry = self.position_stop = self.position_opened = self.position_id = None
                self.venue_stop = None

    def _place_stop_limit(self, entry, at, price):
        """Protect a long only when a received reference establishes a downward trigger."""
        self.venue_stop = None
        reference = self.portal.last_trade_before(self.symbol, at)
        if reference is None or not reference.price.is_finite() or reference.price <= 0:
            entry["protection"] = {"status": "NO_VALID_PRIOR_TRADE", "kind": "VENUE_STOP_LIMIT"}
            return
        evidence = (iso(reference.ts_event), iso(reference.ts_avail), str(reference.price), str(reference.qty), reference.aggressor)
        self.venue_stop_trades.append(evidence)
        if price >= reference.price:
            entry["protection"] = {"status": "NOT_BELOW_REFERENCE", "kind": "VENUE_STOP_LIMIT", "reference": evidence}
            return
        offset = Decimal(self.strategy.params.get("exit_stop_limit_offset_bps", 0)) / 10000
        limit_price = price * (1 - offset)
        self.venue_stop = {"created": at, "checked": at, "price": price, "activation": None, "limit_price": limit_price}
        entry["protection"] = {"status": "WAITING_FOR_TRADE", "kind": "VENUE_STOP_LIMIT", "reference": evidence,
                               "stop_price": str(price), "limit_price": str(limit_price)}

    def settle_venue_stop(self, top):
        """Waiting stops reserve no balance; received trades activate a market exit with working remainders."""
        stop, at = self.venue_stop, top.ts_avail
        if stop is None:
            return
        if stop["activation"] is None:
            ticks = self.portal.trades_by_availability(self.symbol, stop["checked"], at)
            stop["checked"] = at
            self.venue_stop_trades.extend((iso(t.ts_event), iso(t.ts_avail), str(t.price), str(t.qty), t.aggressor) for t in ticks)
            if len(self.venue_stop_trades) > 200_000:
                raise ValueError("venue stop trade budget exceeded")
            hit = None
            for tick in ticks:
                if tick.ts_event < stop["created"]:
                    continue
                if "high_water" in stop and tick.price > stop["high_water"]:
                    stop["high_water"] = tick.price
                    stop["price"] = tick.price * stop["trail_multiplier"]
                if tick.price <= stop["price"]:
                    hit = tick
                    break
            if hit is None:
                return
            stop["activation"] = hit.ts_avail
            stop["trigger_event"] = hit.ts_event
        if self.pending:
            self.pending.record.update(status="CANCELLED", reason="VENUE_STOP_ACTIVATED")
            self.pending = None
        if "limit_price" in stop:
            self._settle_stop_limit(top, stop)
            return
        trailing = "high_water" in stop
        active_at = stop["activation"] + max(self.cost.latency, timedelta(microseconds=1)) if trailing else stop["activation"]
        if at < active_at or not qualified(top):
            return
        previous_base, previous_cash = self.book.get(self.instrument.base), self.book.get(self.instrument.quote)
        ref = f"{self.symbol}#{len(self.orders) + 1}"
        participation = (self.cost.max_participation or Decimal(1)) if trailing else self.cost.max_participation
        result = market_order(
            self.book, self.instrument, "SELL", Decimal(1), active_at, stop["price"],
            [top], 0, replace(self.cost, latency=timedelta(0), max_wait=at - active_at, order_type="market",
                              max_participation=participation),
            self.portal.spec_at(self.symbol, at), self.rules_for(at), self.quota, ref, self.day_open.get(tehran_day(at)),
        )
        result.update(kind="VENUE_STOP_MARKET", stop_price=str(stop["price"]), created_at=iso(stop["created"]),
                      trigger_event_time=iso(stop["trigger_event"]), trigger_available_at=iso(stop["activation"]))
        if trailing:
            result.update(kind="VENUE_TRAILING_STOP_MARKET", high_water=str(stop["high_water"]), active_at=iso(active_at))
        if result["status"] == "FILLED":
            self.orders.append(result)
            self.record_position_fill(result, previous_base, previous_cash, top, at)
            self.curve.append((iso(at), str(self.book.equity(self.instrument, top.bid))))
        elif result.get("reason") != stop.get("last_nonfill"):
            self.orders.append(result)
            stop["last_nonfill"] = result.get("reason")

    def _settle_stop_limit(self, top, stop):
        """Take available displayed bids at or above the limit on later open receipts."""
        at = top.ts_avail
        if at <= stop.get("examined_at", stop["activation"]) or "CLOSED" in top.flags or not qualified(top):
            return
        stop["examined_at"] = at
        ref = f"{self.symbol}#{len(self.orders) + 1}"
        activation, limit = stop["activation"], stop["limit_price"]
        previous_base, previous_cash = self.book.get(self.instrument.base), self.book.get(self.instrument.quote)
        if previous_base == 0:
            self.venue_stop = None
            return
        if top.bid < limit:
            result = {"ref": ref, "side": "SELL", "status": "NONFILL", "decision_time": iso(activation),
                      "reason": "STOP_LIMIT_NOT_MARKETABLE", "observed_at": iso(at)}
        else:
            cost = replace(self.cost, latency=timedelta(0), max_wait=at - activation, order_type="market",
                           walk_depth=False, max_participation=self.cost.max_participation or Decimal(1))
            result = market_order(self.book, self.instrument, "SELL", Decimal(1), activation, limit, [top], 0, cost,
                                  self.portal.spec_at(self.symbol, at), self.rules_for(at), self.quota, ref,
                                  self.day_open.get(tehran_day(at)))
        result.update(kind="VENUE_STOP_LIMIT", created_at=iso(stop["created"]), stop_price=str(stop["price"]),
                      limit_price=str(limit), trigger_event_time=iso(stop["trigger_event"]), trigger_available_at=iso(activation))
        if result["status"] == "FILLED":
            self.orders.append(result)
            self.record_position_fill(result, previous_base, previous_cash, top, at)
            self.curve.append((iso(at), str(self.book.equity(self.instrument, top.bid))))
        elif result["reason"] != stop.get("last_nonfill"):
            self.orders.append(result)
            stop["last_nonfill"] = result["reason"]

    def venue_stop_state(self):
        if self.venue_stop is None:
            return None
        return {key: iso(value) if isinstance(value, datetime) else str(value) if isinstance(value, Decimal) else value
                for key, value in self.venue_stop.items()}
