"""Incremental paper-session engine. No venue orders; replay and polling share this path."""
from bisect import bisect_left
from datetime import datetime, timedelta
from decimal import ROUND_DOWN, Decimal, localcontext

from ..domain.bars import BarSpec, CloseSubscriptions, qualified
from ..domain.market_models import decimal
from ..domain.model import TEHRAN, UTC, iso, parse_ts
from ..domain.portfolio import portfolio_sizing
from ..domain.rules import closures, evaluate, is_closed, session_period, tehran_day
from ..domain.sim import CashBook, market_order, sellable_quantity
from ..domain.strategy import Snapshot, digest
from .session_limits import PendingOrder, _SessionLimitMixin

# 14/15: a waiting venue stop must not suppress a due closed-bar time exit. Older artifacts keep their identity.
ENGINE_VERSION = "paper-session/16"
LIMIT_ENGINE_VERSION = "paper-session/17"


class PaperSession(_SessionLimitMixin):
    def __init__(self, portal, rules_for, strategy, symbol, start, resolution, cash, cost, subscriptions=(), reference_symbol=None,
                 auxiliary_symbols=(), *, shared_book=None):
        if shared_book is None and (not cash.is_finite() or cash <= 0):
            raise ValueError("cash must be positive and finite")
        self.portal = portal
        self.rules_for = rules_for
        self.strategy = strategy
        self.observed_obv_volume = strategy.params.get("obv_volume_policy") == "require-positive"
        self.inventory_model = strategy.params.get("position_model")
        self.exact_inventory = self.inventory_model in ("inventory/1", "inventory/2")
        self.symbol = symbol
        self.instrument = portal.instrument(symbol)
        metadata = portal.metadata_at(symbol, start)
        raw = metadata["raw"] if metadata else {}
        self.cost = cost.for_market(symbol, zero_fee=raw.get("isZeroFee", raw.get("is_zero_fee")) is True)
        self.execution_limits = getattr(strategy, "execution_limits", None)
        self.track_positions = self.execution_limits is not None or getattr(strategy, "requires_position_context", False)
        if self.execution_limits is not None and cost.order_type == "limit":
            raise ValueError("compound strategies do not support limit orders; use market orders")
        if self.execution_limits is not None and cost.carry_remainder:
            raise ValueError("compound strategies do not support working order remainders")
        self.position_entry = self.position_stop = self.position_opened = self.position_id = None
        self.position_closed = True
        self.venue_stop = None
        self.venue_stop_trades = []
        if strategy.params.get("exit_venue_stop") and self.execution_limits is not None:
            raise ValueError("venue stops require a single-rule strategy")
        if strategy.params.get("exit_venue_stop") == 3 and (cost.impact_models or cost.hourly_costs or cost.postfill_costs):
            raise ValueError("stop-limit replay requires recorded touch prices without modeled price adjustments")
        self.bar_spec = BarSpec(resolution, "MID")
        required = getattr(strategy, "required_resolutions", ())
        if any(BarSpec(r).step <= self.bar_spec.step for r in required):
            raise ValueError("confirmation resolution must be longer than the decision resolution")
        resolutions = tuple(dict.fromkeys((resolution, *subscriptions, *required)))
        self.reference_symbol = reference_symbol or getattr(strategy, "reference_symbol", None)
        if self.reference_symbol == symbol:
            raise ValueError("reference asset must differ from the traded asset")
        if self.reference_symbol and getattr(strategy, "same_quote_reference", False) and portal.instrument(self.reference_symbol).quote != self.instrument.quote:
            raise ValueError("lead-lag reference must use the traded quote currency")
        self.auxiliary_symbols = tuple(sorted(set(auxiliary_symbols) | set(getattr(strategy, "reference_symbols", lambda _: ())(self.instrument))))
        self.latest_bars = {}
        periods = {"session": self.session_of} if "session" in resolutions else {}
        self.closes = CloseSubscriptions(symbol, resolutions, periods)
        self.consolidator = self.closes.by_resolution[resolution]
        self.book = shared_book if shared_book is not None else CashBook({self.instrument.quote: cash})
        self.allocation = None  # portfolio hook: rescales an entry fraction against shared cash
        self.intent_sink = None
        self.market_order_executor = None  # optional shared receipt budget; account books remain separate
        self.decision_filter = None
        self.warmup_until = None  # No simulated orders can enter before this boundary.
        self.risk_budget = None
        self.limit_trades = []  # trade prints that decided limit fills; part of the data identity
        self._limit_print_fingerprints = set()  # identities without a venue trade ID; NEVER deduplicate fills
        self.last_quote = None
        self.pending: PendingOrder | None = None
        self.cursor = start
        self.decisions = []
        self.rule_snapshots = {}
        self.orders = []
        self.curve = []
        self.quota = {}
        self.events = []
        self.bar_events = []
        self.skipped = []
        self.reopenings = []
        self.day_open = {}
        self._day, self._closures = (start, start, None), (None, None, ())
        self.state = "CONFIGURED"
        self.events.append({"state": self.state, "t": iso(start)})
        self.transition("WARMING_UP", start)
        self.running_at = None

    def session_of(self, t):
        return session_period(self.rules_for(t), self.instrument, t)

    def transition(self, state, at, reason=None):
        self.state = state
        self.events.append({"state": state, "t": iso(at), "reason": reason})

    def _decision_snapshot(self, bar, quote, context, reference, execution, auxiliary):
        volume_evidence, observed = None, None
        if self.observed_obv_volume:
            prints = self.portal.trades_by_event(self.symbol, bar.start, bar.end, as_of=bar.avail)
            supported = [p for p in prints if p.ts_event <= p.ts_avail and p.qty.is_finite() and p.qty > 0]
            observed = sum((p.qty for p in supported), Decimal(0)) if supported else None
            volume_evidence = {
                "volume": str(observed) if observed is not None else None,
                "observations": len(supported),
                "digest": digest([(iso(p.ts_event), iso(p.ts_avail), p.price, p.qty, p.aggressor) for p in supported]),
                "basis": "OBSERVED_PRINTS",
            }
        snapshot = Snapshot(bar.avail, self.symbol, bar, quote and quote.bid, quote and quote.ask,
                            quote and quote.ts_avail, context, reference, execution, tuple(auxiliary), observed)
        if volume_evidence is None:
            return snapshot, snapshot.id, {}
        return (snapshot, snapshot.evidence_id(self.strategy.config_hash, volume_evidence["digest"]),
                {"volume_evidence": volume_evidence})

    def inventory_at(self, quantity, quote, at):
        if not self.exact_inventory:
            return {}
        status, sellable = "FLAT", Decimal(0)
        if quantity > 0:
            status, sellable = "HELD_UNKNOWN", None
            if quote is not None:
                spec = self.portal.spec_at(self.symbol, at)
                lot = sellable_quantity(quantity, quote.bid, spec)
                if lot == 0:
                    status, sellable = "HELD_DUST", lot
                elif None not in (spec.qty_decimals, spec.min_qty, spec.min_notional):
                    status, sellable = "HELD_SELLABLE", lot
        pending = self.pending
        working = None if pending is None else {
            "ref": pending.record["ref"], "side": pending.record["side"],
            "status": pending.record["status"], "remaining_qty": str(pending.max_qty) if pending.max_qty is not None else None,
        }
        return {"position_known": {
            "state": status, "asset": self.instrument.base, "quantity": str(quantity),
            "sellable_quantity_at_bid": str(sellable) if sellable is not None else None, "working_order": working,
            **({"exit_check": self._exit_check(status, sellable, quote, at)} if self.inventory_model == "inventory/2" else {}),
        }}

    def _exit_check(self, status, lot, quote, at):
        if status == "FLAT":
            return "NO_HOLDING"
        if self.pending is not None:
            return "WORKING_ORDER"
        rules = self.rules_for(at)
        if not evaluate(rules, self.instrument, "SELL", "EXIT", at, live=False,
                        used=self.quota.get(tehran_day(at), Decimal(0))).allowed:
            return "BLOCKED_BY_RULE"
        if status == "HELD_DUST":
            return "BELOW_LOT_OR_MINIMUM"
        if (status != "HELD_SELLABLE" or quote is None or not qualified(quote)
                or not timedelta(0) <= at - quote.ts_avail <= timedelta(seconds=120)):
            return "UNKNOWN"
        metadata = self.portal.metadata_at(self.symbol, at)
        raw = metadata["raw"] if metadata else {}
        market_enabled = raw.get("isMarketTypeEnable", raw.get("is_market_type_enable"))
        if self.cost.order_type != "market":
            return "UNKNOWN"
        if market_enabled is False:
            return "BLOCKED_BY_MARKET_STATUS"
        if (market_enabled is not True or quote.bid_qty is None or quote.bid_qty < lot
                or (self.cost.walk_depth and not quote.depth)):
            return "UNKNOWN"
        day_open = self.day_open.get(tehran_day(at))
        change = None if day_open is None else (((quote.bid + quote.ask) / 2 - day_open) / day_open * 100).quantize(Decimal("0.01"))
        verdict = evaluate(rules, self.instrument, "SELL", "EXIT", at, live=False,
                           used=self.quota.get(tehran_day(at), Decimal(0)), day_change_pct=change)
        if not verdict.allowed or (verdict.quota_remaining is not None and verdict.quota_remaining < lot):
            return "BLOCKED_BY_RULE"
        return "UNKNOWN" if verdict.warnings else "PAPER_CHECKS_PASS"

    def _collect_context_quotes(self, bar_avail):
        reference = None
        if self.reference_symbol:
            refs = self.portal.tops(self.reference_symbol, bar_avail - timedelta(seconds=120),
                                    bar_avail + timedelta(microseconds=1))
            reference = next((q for q in reversed(refs) if qualified(q)), None)
        auxiliary = []
        rules = self.rules_for(bar_avail)
        for sym in self.auxiliary_symbols:
            if is_closed(rules, self.portal.instrument(sym), bar_avail):
                continue
            rows = self.portal.tops(sym, bar_avail - timedelta(seconds=120), bar_avail + timedelta(microseconds=1))
            latest = next((q for q in reversed(rows) if qualified(q)), None)
            if latest is not None:
                auxiliary.append(latest)
        return reference, auxiliary

    def _build_execution_context(self, bar, quote, quantity):
        if not self.track_positions:
            holding = bool(quote) and quantity * quote.bid > self.book.equity(self.instrument, quote.bid) / 100
            return None, holding
        tradable = sellable_quantity(quantity, quote.bid, self.portal.spec_at(self.symbol, bar.avail)) if quote else quantity
        holding = quantity > 0 and (not self.position_closed or tradable > 0)
        execution = {
            "equity": self.book.equity(self.instrument, quote.bid) if quote else None,
            "position_qty": quantity, "tradable_qty": tradable,
            "position_state": "OPEN" if holding else "DUST" if quantity > 0 else "FLAT",
            "fee_rate": self.cost.maker_fee if self.cost.order_type == "limit" else self.cost.fee_rate,
            "bid_qty": quote.bid_qty if quote else None, "ask_qty": quote.ask_qty if quote else None,
            "entry_price": self.position_entry, "stop_price": self.position_stop,
            "entry_time": iso(self.position_opened), "position_id": self.position_id,
        }
        for key, value in execution.items():
            if isinstance(value, Decimal):
                try:
                    execution[key] = format(decimal(value, key), "f")
                except ValueError:
                    execution[key] = None
        return execution, holding

    def _apply_decision_guards(self, snapshot, quote, bar, holding):
        action, fraction, reasons, feature_hash = self.strategy.decide(snapshot, holding)
        if self.warmup_until is not None and bar.avail <= self.warmup_until:
            action, fraction, reasons = "ABSTAIN_WARMUP", Decimal(0), (*reasons, "pre-test indicators only; no orders")
        if self.decision_filter is not None:
            action, fraction, reasons = self.decision_filter(action, fraction, reasons)
            if action in ("BUY_REQUEST", "SELL_REQUEST") and quote is None:
                action, fraction, reasons = "ABSTAIN_NO_QUOTE", Decimal(0), (*reasons, "fresh quote required for portfolio order")
        if action == "BUY_REQUEST" and self.strategy.params.get("entry_risk_bps") and not self.pending:
            fraction, sizing = self.size_risk_entry(fraction, quote, bar.avail)
            self.strategy.feature_values["entry_sizing"] = sizing
            feature_hash = digest(self.strategy.feature_values)[:16]
            if fraction <= 0:
                action, reasons = "ABSTAIN_RISK_SIZING", (sizing["status"],)
        return action, fraction, reasons, feature_hash

    def _submit_signal_order(self, action, fraction, bar, quote, decision):
        side = action.split("_")[0]
        if side == "SELL" and getattr(self.strategy, "requires_position_context", False) and self.pending and self.pending.record["side"] == "BUY":
            self.pending.record.update(status="CANCELLED", reason="EXIT_CANCELS_WORKING_ENTRY")
            self.pending = None
        if side == "BUY" and not self.pending and (self.cost.max_fraction is not None or self.cost.vol_target is not None):
            ranges = [(Decimal(d["bar_known"]["high"]), Decimal(d["bar_known"]["low"]))
                      for d in self.decisions[-self.cost.vol_lookback:]] + [(bar.high, bar.low)]
            fraction = self.cost.size(fraction, [Decimal(d["close"]) for d in self.decisions] + [bar.close], ranges=ranges)
            decision["sized_fraction"] = str(fraction)
        if side == "BUY" and not self.pending and self.allocation is not None:
            fraction = self.allocation(fraction)
            decision["allocated_fraction"] = str(fraction)
        if self.pending:
            decision["skipped"] = "PENDING_ORDER"
            return
        if ("sized_fraction" in decision or "allocated_fraction" in decision) and fraction <= 0:
            decision["skipped"] = "SIZED_TO_ZERO"
            return
        ref = f"{self.symbol}#{len(self.orders) + 1}"
        order = {"ref": ref, "side": side, "decision_time": iso(bar.avail), "status": "PENDING"}
        self.orders.append(order)
        stop_distance = None
        if self.execution_limits is not None and side == "BUY":
            stop_distance = Decimal(self.strategy.feature_values["stop_distance_bps"])
            if not stop_distance.is_finite() or not 0 < stop_distance < 10000:
                raise ValueError("invalid proposed paper stop distance")
        self.pending = PendingOrder(order, fraction, bar.avail, quote.ask if side == "BUY" else quote.bid, stop_distance)
        self._capture_intent(decision, quote)
        decision["order"] = ref

    def _record_bar_decision(self, bar, at, closed_bars):
        quote = self.last_quote if self.last_quote and bar.avail - self.last_quote.ts_avail <= timedelta(seconds=120) else None
        visible = {**self.latest_bars, **{b.spec.resolution: b for b in closed_bars if b.avail <= bar.avail}}
        context = tuple(b for r, b in sorted(visible.items()) if r != self.bar_spec.resolution)
        reference, auxiliary = self._collect_context_quotes(bar.avail)
        quantity = self.book.get(self.instrument.base)
        execution, holding = self._build_execution_context(bar, quote, quantity)
        snapshot, snapshot_id, bar_evidence = self._decision_snapshot(bar, quote, context, reference, execution, auxiliary)
        held = quantity > 0 if self.exact_inventory else holding
        action, fraction, reasons, feature_hash = self._apply_decision_guards(snapshot, quote, bar, held)
        if self.state == "WARMING_UP" and getattr(self.strategy, "ready", action not in ("ABSTAIN_WARMUP", "ABSTAIN_NO_REFERENCE", "ABSTAIN_NO_VOLUME")):
            self.running_at = bar.avail
            self.transition("RUNNING", bar.avail)
        decision = {
            "t": iso(bar.avail), "snapshot": snapshot_id, "close": str(bar.close), "action": action,
            "reasons": list(reasons), "features": feature_hash, "bid": quote and str(quote.bid), "ask": quote and str(quote.ask),
            "quote_time": quote and iso(quote.ts_avail), **self.inventory_at(quantity, quote, bar.avail),
            "feature_values": self.strategy.feature_values,
        }
        if execution is not None:
            decision["execution_known"] = execution
            decision["execution_snapshot"] = digest([snapshot_id, execution])[:16]
        decision["balances_before"] = {k: str(v) for k, v in self.book.balances.items()}
        decision["bar_known"] = {"start": iso(bar.start), "end": iso(bar.end), "available_at": iso(bar.avail),
                                 "open": str(bar.open), "high": str(bar.high), "low": str(bar.low), **bar_evidence}
        decision["context_known"] = [
            {"resolution": b.spec.resolution, "start": iso(b.start), "end": iso(b.end),
             "available_at": iso(b.avail), "open": str(b.open), "high": str(b.high), "low": str(b.low), "close": str(b.close)}
            for b in context
        ]
        decision["reference_known"] = None if reference is None else {
            "symbol": reference.symbol, "available_at": iso(reference.ts_avail), "bid": str(reference.bid), "ask": str(reference.ask),
        }
        if self.auxiliary_symbols:
            decision["auxiliary_known"] = [
                {"symbol": q.symbol, "available_at": iso(q.ts_avail), "bid": str(q.bid), "ask": str(q.ask)} for q in auxiliary
            ]
        rules_known = [
            {"id": r.id, "family": r.family, "class": r.cls, "action": r.action,
             "scope": r.scope, "params": r.params, "effective_from": iso(r.effective_from),
             "effective_until": r.effective_until and iso(r.effective_until), "status": r.status,
             "disabled": r.disabled, "source": r.source, "last_confirmed_at": r.last_confirmed_at and iso(r.last_confirmed_at),
             "review_hours": r.review_hours, "exit_confirmed": r.exit_confirmed}
            for r in self.rules_for(bar.avail)
        ]
        decision["rules_ref"] = digest(rules_known)
        self.rule_snapshots[decision["rules_ref"]] = rules_known
        if action in ("BUY_REQUEST", "SELL_REQUEST"):
            self._submit_signal_order(action, fraction, bar, quote, decision)
        self.decisions.append(decision)
        if quote:
            self.curve.append((iso(bar.avail), str(self.book.equity(self.instrument, quote.bid))))
        next_start = self.consolidator.period_of(at)[0]
        if next_start > bar.end:
            venue_closed = is_closed(self.rules_for(bar.end), self.instrument, bar.end)
            self.skipped.append({"from": iso(bar.end), "to": iso(next_start),
                                 "reason": "VENUE_CLOSED" if venue_closed else "NO_OBSERVATIONS"})

    def scan(self, at):
        closed_bars = self.closes.scan(at)
        for bar in closed_bars:
            self.bar_events.append({"t": iso(bar.avail), "resolution": bar.spec.resolution,
                                    "start": iso(bar.start), "close": str(bar.close)})
            if bar.spec == self.bar_spec:
                self._record_bar_decision(bar, at, closed_bars)
        self.latest_bars.update({b.spec.resolution: b for b in closed_bars})

    def _capture_intent(self, decision, quote):
        if self.intent_sink is None:
            return
        pending = self.pending
        at, side = pending.decision_time, pending.record["side"]
        asset = self.instrument.quote if side == "BUY" else self.instrument.base
        self.intent_sink({
            "symbol": self.symbol, "ref": pending.record["ref"], "side": side,
            "decision_at": iso(at), "snapshot": decision["snapshot"], "quote_at": iso(quote.ts_avail),
            "decision_price": str(pending.decision_price), "arrival_at": iso(at + self.cost.latency),
            "deadline": iso(at + self.cost.max_wait), "amount_asset": asset,
            "amount": str(self.book.get(asset) * pending.fraction), "remainder_policy": "cancel",
        })

    def settle(self, top, at, closing=False):
        if not self.pending:
            return
        if self.cost.order_type == "limit" and self.execution_limits is None:
            return self.settle_limit(top, at, closing)
        pending = self.pending
        order = pending.record
        eligible_quote = top is not None and qualified(top) and top.ts_avail >= pending.decision_time + self.cost.latency
        timed_out = at > pending.decision_time + self.cost.max_wait
        if eligible_quote or timed_out:
            if eligible_quote and order["side"] == "BUY" and self.strategy.params.get("entry_risk_bps"):
                spec = self.portal.spec_at(self.symbol, at)
                if spec.qty_decimals is None or spec.min_notional is None:
                    order.update(status="NONFILL", reason="UNKNOWN_RISK_SIZING_RULES", fill_time=iso(at))
                    self.pending = None
                    return
                _, capacity = self.risk_cash(top)
                quote_bal = self.book.get(self.instrument.quote)
                pending.fraction = min(pending.fraction, (capacity / quote_bal).quantize(Decimal("0.000000000001"), ROUND_DOWN)) if quote_bal else Decimal(0)
            previous_base, previous_cash = self.book.get(self.instrument.base), self.book.get(self.instrument.quote)
            execute = self.market_order_executor or market_order
            result = execute(
                self.book, self.instrument, order["side"], pending.fraction,
                pending.decision_time, pending.decision_price, [top] if top is not None else [], 0,
                self.cost, self.portal.spec_at(self.symbol, at), self.rules_for(at), self.quota, order["ref"],
                self.day_open.get(tehran_day(top.ts_avail)) if top is not None else None,
                execution_limits=self.execution_limits, max_qty=pending.max_qty,
            )
            order.update(result)
            if self.execution_limits is not None and result["status"] == "FILLED":
                self._apply_compound_position_fill(order, pending, result, top, at, previous_base, previous_cash)
            elif self.track_positions and result["status"] == "FILLED":
                self.record_position_fill(order, previous_base, previous_cash, top, at)
            self.pending = None
            if (self.cost.carry_remainder and self.execution_limits is None and result["status"] == "FILLED"
                    and "requested_qty" in result and not closing):
                parent = order.get("parent", order["ref"])
                child = {"ref": f"{parent}.{sum(o.get('parent') == parent for o in self.orders) + 1}",
                         "parent": parent, "side": order["side"], "decision_time": order["decision_time"], "status": "PENDING"}
                self.orders.append(child)
                self.pending = PendingOrder(child, Decimal(1), pending.decision_time, pending.decision_price,
                                            max_qty=Decimal(result["requested_qty"]) - Decimal(result["qty"]))
        elif closing:
            order.update(status="NONFILL", reason="SESSION_ENDED_BEFORE_SETTLEMENT")
            self.pending = None

    def _apply_compound_position_fill(self, order, pending, result, top, at, previous_base, previous_cash):
        if order["side"] == "BUY":
            cost_basis = previous_base * (self.position_entry or Decimal(0)) + previous_cash - self.book.get(self.instrument.quote)
            self.position_entry = cost_basis / self.book.get(self.instrument.base)
            self.position_stop = self.position_entry * (1 - pending.stop_distance_bps / 10000)
            self.position_opened, self.position_id = parse_ts(result["fill_time"]), order["ref"]
            self.position_closed = False
            return
        remaining = self.book.get(self.instrument.base)
        self.position_closed = sellable_quantity(remaining, top.bid, self.portal.spec_at(self.symbol, at)) == 0
        order["residual_base"] = str(remaining)
        if remaining == 0:
            self.position_entry = self.position_stop = self.position_opened = self.position_id = None

    def risk_cash(self, quote):
        if self.risk_budget is not None:
            return self.risk_budget()
        equity = self.book.equity(self.instrument, quote.bid)
        held_cost = self.book.get(self.instrument.base) * (self.position_entry or Decimal(0))
        rate = Decimal(self.strategy.params["entry_risk_bps"]) / 10000
        stop = Decimal(self.strategy.params["exit_stop_bps"]) / 10000
        return equity, max(Decimal(0), equity * rate / stop - held_cost)

    def size_risk_entry(self, fraction, quote, at):
        spec = self.portal.spec_at(self.symbol, at)
        if spec.qty_decimals is None or spec.min_notional is None:
            return Decimal(0), {"status": "UNKNOWN_VENUE_MINIMUM_OR_PRECISION"}
        equity, capacity = self.risk_cash(quote)
        cash = min(self.book.get(self.instrument.quote) * fraction, capacity)
        fee = self.cost.maker_fee if self.cost.order_type == "limit" else self.cost.fee_rate
        stop = quote.ask * (1 - Decimal(self.strategy.params["exit_stop_bps"]) / 10000) / (1 - fee) ** 2
        if equity <= 0 or cash <= 0 or stop >= quote.ask:
            return Decimal(0), {"status": "NO_RISK_CAPACITY_OR_INVALID_FEE_ADJUSTED_STOP"}
        with localcontext() as context:
            context.prec = 160
            report = portfolio_sizing(self.instrument.quote, format(equity, "f"), format(cash, "f"),
                format(Decimal(self.strategy.params["entry_risk_bps"]) / 10000, "f"), "0", "1", format(fee, "f"), "0", [{
                    "symbol": self.symbol, "entry_price": format(quote.ask, "f"), "stop_price": format(stop, "f"),
                    "risk_fraction": format(Decimal(self.strategy.params["entry_risk_bps"]) / 10000, "f"),
                    "max_position_fraction": "1", "quantity_step": format(Decimal(1).scaleb(-spec.qty_decimals), "f")}])
        row = report["allocations"][0]
        if row["entry_cash_quote"] < spec.min_notional or spec.min_qty is not None and row["gross_base_quantity"] < spec.min_qty:
            return Decimal(0), {"status": "BELOW_VENUE_MINIMUM"}
        fraction = (row["entry_cash_quote"] / self.book.get(self.instrument.quote)).quantize(Decimal("0.000000000001"), ROUND_DOWN)
        return fraction, {"status": row["status"], "quantity": str(row["gross_base_quantity"]),
            "entry_cash_quote": str(row["entry_cash_quote"]), "modeled_loss_quote": str(row["modeled_loss_quote"]),
            "remaining_capacity_quote": str(capacity), "stop_execution_verified": False}

    def feed(self, top):
        if self.state in ("ENDED", "ABORTED") or top.ts_avail < self.cursor:
            raise ValueError("session closed or observation out of order")
        if self.state != "FINISHING":
            self.scan(top.ts_avail)
        usable = qualified(top)
        if usable:
            day = self._day[2] if self._day[0] <= top.ts_avail < self._day[1] else self._enter_day(top.ts_avail)
            if day not in self.day_open:
                self.day_open[day] = (top.bid + top.ask) / 2
            self.mark_reopening(top, day)
        if self.strategy.params.get("exit_venue_stop"):
            self.settle_venue_stop(top)
        self.settle(top, top.ts_avail)
        if usable:
            self.closes.update(top.ts_avail, self.bar_spec.price(top))
            self.last_quote = top
        self.cursor = top.ts_avail

    def _enter_day(self, at):
        """Tehran day of `at`, remembered with its UTC bounds so quotes inside it skip the zone conversion."""
        day = tehran_day(at)
        start = datetime.combine(day, datetime.min.time(), TEHRAN)
        self._day = (start.astimezone(UTC), (start + timedelta(days=1)).astimezone(UTC), day)
        if not self._day[0] <= at < self._day[1]:
            self._day = (at, at, day)
        return day

    def mark_reopening(self, top, day):
        """Mark the gap once, on the first qualified quote after a venue closure the position was held across."""
        last = self.last_quote
        if last is None:
            return
        rules = self.rules_for(top.ts_avail)
        if self._closures[0] is not rules or self._closures[1] != day:
            self._closures = (rules, day, closures(rules, self.instrument, top.ts_avail))
        spans = self._closures[2]
        crossed = [(s, e) for s, e in spans if last.ts_avail < e <= top.ts_avail]
        if not crossed:
            return
        held = self.book.get(self.instrument.base)
        self.reopenings.append({
            "closed_from": iso(crossed[0][0]), "reopened_at": iso(crossed[-1][1]), "first_quote": iso(top.ts_avail),
            "pre_close_bid": str(last.bid), "reopen_bid": str(top.bid), "base_held": str(held),
            "gap_value": str(held * (top.bid - last.bid)),
        })
        self.curve.append((iso(top.ts_avail), str(self.book.equity(self.instrument, top.bid))))

    def finish(self, at, reason=None):
        if self.state in ("ENDED", "ABORTED") or at < self.cursor:
            raise ValueError("session closed or finish before cursor")
        if self.state != "FINISHING" and not reason:
            self.scan(at)
        if self.state != "FINISHING":
            self.transition("FINISHING", at)
        self.settle(None, at, closing=True)
        self.cursor = at
        self.transition("ABORTED" if reason else "ENDED", at, reason)


def outcome_marks(decisions, tops, end):
    """First qualified mark on/after each horizon; never read beyond the session cut."""
    quotes = [quote for quote in tops if qualified(quote) and quote.ts_avail <= end]
    times = [quote.ts_avail for quote in quotes]
    for decision in decisions:
        decision["marks"] = {}
        for minutes in (15, 60, 240):
            due = parse_ts(decision["t"]) + timedelta(minutes=minutes)
            index = bisect_left(times, due)
            mark = {"due": iso(due), "status": "PENDING" if due > end else "MISSING"}
            if due <= end and index < len(quotes):
                quote = quotes[index]
                delay = (quote.ts_avail - due).total_seconds()
                mark.update(
                    status="OBSERVED_AFTER_GAP" if delay > 120 else "MATURE",
                    at=iso(quote.ts_avail), bid=str(quote.bid), ask=str(quote.ask), delay_s=delay,
                )
            decision["marks"][str(minutes)] = mark
