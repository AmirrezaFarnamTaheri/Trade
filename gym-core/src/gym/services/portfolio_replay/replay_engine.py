"""Chronological execution, risk gating, and bar-close loop for shared-cash portfolio replay."""
from __future__ import annotations

import heapq
import json
from bisect import bisect_left
from dataclasses import asdict
from datetime import datetime, timedelta
from decimal import ROUND_DOWN, Decimal

from ...domain.bars import qualified
from ...domain.model import TEHRAN, UTC, InstrumentId, QualityLimits, iso
from ...domain.rules import closures, is_closed, tehran_day
from ...domain.strategy import digest
from .opening_inventory import opening_policy_breaches
from .replay_helpers import _cost_band
from .replay_reporting import _ReplayReportingMixin
from .replay_setup import _ReplaySetupMixin


class _Replay(_ReplaySetupMixin, _ReplayReportingMixin):
    """One portfolio replay: shared cash book, per-market paper sessions and policy loop."""

    def _combined_equity(self, amounts):
        fx = self.fx_mark
        return amounts[self.quote] + amounts[self.secondary_currency] / ((fx.bid + fx.ask) / 2)

    def fx_at_close(self, close):
        """Select only the most recent fresh, open, strictly earlier FX quote."""
        idx = bisect_left(self.fx_risk_times, close) - 1
        if idx < 0:
            return None
        top = self.fx_risk_tops[idx]
        if (not qualified(top) or "CLOSED" in top.flags
                or is_closed(self.rules_for(close), InstrumentId.wallex("USDTTMN"), close)
                or close - top.ts_avail > timedelta(seconds=QualityLimits().stale_s)):
            return None
        return (top.bid + top.ask) / 2

    def equity(self):
        """Value all paper holdings at currently known, currency-consistent marks."""
        if self.multicurrency:
            return self._combined_equity({quote: self.equity_in(quote) for quote in self.opening_cash})
        return self.equity_in(self.quote)

    def equity_in(self, quote):
        from .valuation import equity_in_quote

        return equity_in_quote(quote, self.book, self.instruments, self.marks, self.held_order, self.margin)

    def reserved_in(self, quote, *, exclude=None):
        from .valuation import reserved_in_quote

        otc = self.otc_fx.reserved(quote) if self.otc_fx else Decimal(0)
        return reserved_in_quote(quote, self.reserved, self.instruments, exclude=exclude, otc_reserved=otc)

    def _fx_valuation_closed(self, at):
        cached = self._fx_valuation_interval
        if cached is not None and cached[0] <= at < cached[1]:
            return cached[2]

        # Timeline lookups reuse the same rules list for each recorded revision.
        rules, day = self.rules_for(at), tehran_day(at)
        cached_rules, cached_day, spans = self._fx_valuation_calendar
        if rules is not cached_rules or day != cached_day:
            spans = closures(rules, self.fx_valuation_instrument, at)
            self._fx_valuation_calendar = (rules, day, spans)
        # The answer is constant until a closure boundary, rule receipt, or new Tehran day.
        expires = datetime.combine(day + timedelta(days=1), datetime.min.time(), TEHRAN).astimezone(UTC)
        revision = self._next_rule_revision(at)
        if revision is not None:
            expires = min(expires, revision)
        closed = False
        for start, end in spans:
            if at < end:
                closed = start <= at
                expires = min(expires, end if closed else start)
                break
        self._fx_valuation_interval = (at, expires, closed)
        return closed

    def valuation_state(self, at):
        """Fail portfolio valuation when a held market lacks a fresh mark."""
        from .valuation import valuation_status_at

        return valuation_status_at(
            at,
            multicurrency=self.multicurrency,
            fx_mark=self.fx_mark if self.multicurrency else None,
            fx_valuation_closed_fn=self._fx_valuation_closed,
            margin_stale=bool(self.margin and self.margin.stale(at)),
            has_otc_residuals=bool(self.otc_fx and self.otc_fx.residuals),
            held_order=self.held_order,
            mark_times=self.mark_times,
        )

    def allocate(self, symbol, fraction):
        """Reserve only funded shared paper cash below the target risk budget."""
        book, quote, reserved = self.book, self.instruments[symbol].quote, self.reserved
        equity = self.equity_in(quote)
        available = max(Decimal(0), book.get(quote) - self.reserved_in(quote)
                        - equity * self.controller.rates["cash_buffer"])
        if available <= 0 or self.risk_state or self.weights["status"] != "READY":
            return Decimal(0)
        held = book.get(self.instruments[symbol].base) * self.marks.get(symbol, Decimal(0))
        target = (equity / self.quote_market_counts[quote] if self.multicurrency
                  else equity * Decimal(self.weights["weights"][symbol]))
        if self.multicurrency and self.policy is not None:
            target = min(target, equity * self.controller.rates["max_weight"])
        target = max(Decimal(0), target - held)
        budget = (min(available, target, book.get(quote) * fraction)
                  if self.sessions[symbol].strategy.params.get("entry_risk_bps") else min(available, target * fraction))
        fraction = min(Decimal(1), budget / book.get(quote)).quantize(Decimal("0.000001"), ROUND_DOWN)
        reserved[symbol] = book.get(quote) * fraction
        if self.policy is not None:
            self.policy_events.append({"at": iso(self.controller.previous_at), "kind": "RESERVE", "symbol": symbol,
                                       "budget_quote": str(reserved[symbol]), "cash_quote": str(book.get(quote)),
                                       "reserved_quote": str(self.reserved_in(quote)),
                                       **({"quote_currency": quote} if self.multicurrency else {})})
        return fraction

    def risk_budget(self, symbol):
        """Return entry stop-loss capacity net of filled and reserved exposure."""
        strategy = self.sessions[symbol].strategy
        stop = Decimal(strategy.params["exit_stop_bps"]) / 10000
        exposure_cost = sum((self.book.get(self.instruments[s].base) * (self.sessions[s].position_entry or Decimal(0))
                             for s in self.held_order), Decimal(0))
        other_orders = sum((amount for s, amount in self.reserved.items() if s != symbol), Decimal(0))
        capacity = max(Decimal(0), self.equity() * Decimal(strategy.params["entry_risk_bps"]) / 10000 / stop
                       - exposure_cost - other_orders)
        return self.equity(), capacity

    def risk(self, at):
        """Update portfolio loss latches and cancel unfilled entries when tripped."""
        if self.entry_windows:
            self._advance_listings(at)
        if self.otc_fx:
            self.otc_fx.advance(at, self.book, self.fx_orders, db=self.db, participation=self.fx_cost.max_participation,
                                latency=self.fx_cost.latency, end=self.t1)
        if self.multicurrency:
            self._advance_fx(at)
        if self.margin:
            self.margin.advance(at, self.book, terminal=at == self.t1)
        controller = self.controller
        if self.margin and self.margin.deficit():
            state = "MARGIN_DEFICIT"
        elif self.valuation_state(at) != "CURRENT":
            state = ("DRAWDOWN" if controller.drawdown_latched else "DAILY_LOSS" if controller.daily_latched
                     else "STALE_VALUATION")
        else:
            state = controller.observe(at, self.equity())
        if state != self.risk_state:
            self.risk_state = state
            self.policy_events.append({"at": iso(at), "kind": "RISK", "state": state, "equity": str(self.equity()),
                                       **({"reserved_by_currency": {q: str(self.reserved_in(q)) for q in sorted(self.opening_cash)}}
                                          if self.multicurrency else {"reserved_quote": str(self.reserved_in(self.quote))})})
        entry_state = state or ("INHERITED_PORTFOLIO_POLICY_BREACH" if opening_policy_breaches(self) else None)
        if entry_state:
            for s in tuple(self.reserved):
                session = self.sessions[s]
                if session.pending and session.pending.record["side"] == "BUY":
                    session.pending.record.update(status="CANCELLED", reason="PORTFOLIO_" + entry_state)
                    session.pending = None
                    self.reserved.pop(s, None)

    def filter_decision(self, symbol, action, fraction, reasons):
        """Apply portfolio risk, allowed rebalance and modeled transaction costs."""
        if self.variable_routes and self.trade_routes.get(self.instruments[symbol].base) != symbol:
            return "HOLD", Decimal(0), ("INACTIVE_ROUTE",)
        risk_state = self.risk_state
        if risk_state in ("DRAWDOWN", "DAILY_LOSS"):
            if self.book.get(self.instruments[symbol].base) > 0:
                return "SELL_REQUEST", Decimal(1), ("PORTFOLIO_" + risk_state,)
            return "ABSTAIN_PORTFOLIO_RISK", Decimal(0), ("PORTFOLIO_" + risk_state,)
        if risk_state and action == "BUY_REQUEST":
            return "ABSTAIN_PORTFOLIO_RISK", Decimal(0), (risk_state,)
        if action == "SELL_REQUEST":
            return action, fraction, reasons
        if (self.controller.description["rebalance"] and self.weights["status"] == "READY"
                and symbol in self.rebalance_pending and not risk_state
                and action in ("HOLD", "BUY_REQUEST", "SELL_REQUEST")):
            action, fraction, reasons = self._rebalance(symbol, action, fraction, reasons)
        if self.entry_windows and action == "BUY_REQUEST":
            listed_at, top = self.listed.get(symbol), self.sessions[symbol].last_quote
            if listed_at is None or top is None or top.ts_avail < listed_at:
                return "ABSTAIN_SPOT_MEMBERSHIP", Decimal(0), ("SPOT_ENTRY_UNAVAILABLE",)
        if action == "BUY_REQUEST" and opening_policy_breaches(self):
            return "ABSTAIN_PORTFOLIO_RISK", Decimal(0), ("INHERITED_PORTFOLIO_POLICY_BREACH",)
        if self.rank_gate:
            return self.rank_gate.filter_entry(symbol, action, fraction, reasons)
        return action, fraction, reasons

    def _rebalance(self, symbol, action, fraction, reasons):
        controller = self.controller
        self.rebalance_pending.discard(symbol)
        held = self.book.get(self.instruments[symbol].base) * self.marks.get(symbol, Decimal(0))
        target = self.equity() * Decimal(self.weights["weights"][symbol])
        delta = target - held
        band = controller.rates["rebalance_threshold"]
        if controller.cost_aware_rebalance and self.equity() > 0:
            band = _cost_band(controller, self.sessions[symbol].cost, symbol, self.sessions[symbol].last_quote, delta, self.equity(), band,
                              self.policy_events)
            if band is None:
                return self._skip(symbol, "NO_FRESH_QUOTE_TO_PRICE_COST", delta, action, fraction, reasons)
        if self.equity() > 0 and abs(delta) > self.equity() * band:
            if delta > 0 and action != "BUY_REQUEST":
                strategy = self.sessions[symbol].strategy
                if (held <= 0 or not getattr(strategy, "entry_allowed", True)
                        or getattr(strategy, "execution_limits", None) is not None):
                    why = "STRATEGY_NOT_HOLDING" if held <= 0 else "STRATEGY_BLOCKS_ENTRY"
                    return self._skip(symbol, why, delta, action, fraction, reasons)
            if delta > 0:
                return "BUY_REQUEST", Decimal(1), ("PORTFOLIO_REBALANCE",)
            return "SELL_REQUEST", min(Decimal(1), -delta / held), ("PORTFOLIO_REBALANCE",)
        return self._skip(symbol, "WITHIN_BAND", delta, action, fraction, reasons)

    def _skip(self, symbol, why, delta, action, fraction, reasons):
        """Record why a due rebalance did not trade, so a report can answer 'why no rebalance?'."""
        self.policy_events.append({"at": iso(self.controller.previous_at), "kind": "REBALANCE_SKIPPED", "symbol": symbol,
                                   "reason": why, "target_gap_quote": str(delta)})
        return action, fraction, reasons

    def _needs_history(self):
        controller = self.controller
        return (controller.description["method"] != "equal" or controller.description["correlation_limit"] is not None
                or controller.portfolio_volatility_target is not None or controller.usdt_fx_risk
                or controller.expected_shortfall_limit is not None)

    def _record_close(self, s, session, close, risk_fx):
        """Append this market's closed bar to its return history (or reset it on a gap)."""
        controller, histories = self.controller, self.histories
        if histories[s] and close - histories[s][-1][0] != session.bar_spec.step:
            histories[s].clear()
            if self._needs_history():
                self.weights = {"status": "WARMING_UP", "weights": {symbol: "0" for symbol in self.symbols},
                                "risk_contribution_error": None}
                self.next_rebalance = close
                self.rebalance_pending.clear()
        decision = session.decisions[-1]
        if not controller.usdt_fx_risk or risk_fx is not None:
            scale = risk_fx if controller.usdt_fx_risk else Decimal(1)
            if controller.volatility_model == "parkinson-ewma":
                known = decision["bar_known"]
                histories[s].append((close, Decimal(decision["close"]) / scale,
                                     Decimal(known["high"]) / scale, Decimal(known["low"]) / scale))
            else:
                histories[s].append((close, Decimal(decision["close"]) / scale))
        histories[s] = histories[s][-(controller.description["lookback"] + 1):]

    def _close_bar(self, close):
        controller = self.controller
        self.risk(close)
        risk_fx = self.fx_at_close(close) if controller.usdt_fx_risk else None
        if controller.usdt_fx_risk and risk_fx is None:
            # A missing FX observation breaks the return chain for all
            # TMN assets. Never recycle target weights from stale risk data.
            for history in self.histories.values():
                history.clear()
            self.weights = controller.weights({})
            self.next_rebalance = close
            self.rebalance_pending.clear()
        if self.variable_routes:
            self._choose_routes(close)
            if self.entry_windows and not self.dynamic_routes:
                self._count_listed_routes()
        if self.rank_gate:
            active = set(self.trade_routes.values()) if self.variable_routes else self.sessions
            if self.entry_windows:
                active = self.listed.keys() & active
            self.rank_gate.advance(close, self.instruments, self.rules_for(close), active)
        for session in self.sessions.values():
            session.scan(close)
        if self.fx_rebalance is not None:
            self._request_fx_rebalance(close)
        stamp = iso(close)
        for s, session in self.sessions.items():
            if session.decisions and session.decisions[-1]["t"] == stamp and (not self.entry_windows or s in self.listed):
                self._record_close(s, session, close, risk_fx)
            if session.pending is None or session.pending.record["side"] != "BUY":
                self.reserved.pop(s, None)
        if close >= self.next_rebalance:
            self.weights = controller.weights(self.histories)
            if self.weights["status"] == "READY" and controller.description["rebalance"]:
                self.rebalance_pending.update(self.symbols)
            else:
                self.rebalance_pending.clear()
            self.next_rebalance = close + timedelta(seconds=controller.description["rebalance_seconds"])
            if self.policy is not None and self.multicurrency:
                self.policy_events.append({"at": iso(close), "kind": "EXPOSURE_LIMITS",
                                           "active_markets_by_currency": dict(self.quote_market_counts),
                                           "reserved_by_currency": {q: str(self.reserved_in(q))
                                                                    for q in sorted(self.opening_cash)}})
            elif self.policy is not None:
                self.policy_events.append({"at": iso(close), "kind": "TARGETS", **self.weights,
                                           "reserved_quote": str(self.reserved_in(self.quote))})
        self.curve.append((iso(close), str(self.equity())))
        self.next_close = min((s.consolidator.cur["end"] for s in self.sessions.values() if s.consolidator.cur),
                              default=None)

    def close_through(self, at):
        """Advance every market to a common closed bar before any new quote."""
        # Close every market before revealing any later quote or settling its fills.
        while self.next_close is not None and self.next_close <= at:
            self._close_bar(self.next_close)

    def _feed(self, symbol, top):
        """One quote: marks, risk, the pending entry's funded share, the session itself and holdings bookkeeping."""
        book, quote, reserved = self.book, self.instruments[symbol].quote, self.reserved
        self.close_through(top.ts_avail)
        if self.entry_windows:
            self._advance_listings(top.ts_avail)
            if symbol not in self.listed and symbol not in self.held:
                return
        if self.rank_gate and (not self.entry_windows or symbol in self.listed):
            self.rank_gate.tops[symbol] = top
        if qualified(top):
            self.mark_order.setdefault(symbol, len(self.mark_order))
            self.marks[symbol] = top.bid
            self.mark_times[symbol] = top.ts_avail
        self.risk(top.ts_avail)
        session = self.sessions[symbol]
        if session.pending and session.pending.record["side"] == "BUY" and symbol in reserved:
            other_reserved = self.reserved_in(quote, exclude=symbol)
            capacity = max(Decimal(0), book.get(quote) - other_reserved - self.equity_in(quote) * self.controller.rates["cash_buffer"])
            session.pending.fraction = (min(Decimal(1), min(reserved[symbol], capacity) / book.get(quote))
                                        if book.get(quote) > 0 else Decimal(0))
        previous_cash = book.get(quote)
        reopenings = len(session.reopenings)
        session.feed(top)
        self._track_holding(symbol)
        current = session.consolidator.cur
        if current is not None:
            self.next_close = min(self.next_close, current["end"]) if self.next_close is not None else current["end"]
        if symbol in reserved:
            reserved[symbol] = max(Decimal(0), reserved[symbol] - max(Decimal(0), previous_cash - book.get(quote)))
            if session.pending is None:
                reserved.pop(symbol, None)
        if len(session.reopenings) > reopenings:
            self.curve.append((iso(top.ts_avail), str(self.equity())))

    def _track_holding(self, symbol):
        if self.variable_routes and self.trade_routes.get(self.instruments[symbol].base) != symbol:
            return
        if self.book.get(self.instruments[symbol].base) > 0:
            if symbol not in self.held:
                self.held.add(symbol)
                self.held_order[:] = sorted(self.held, key=self.mark_order.__getitem__)
        elif symbol in self.held:
            self.held.remove(symbol)
            self.held_order.remove(symbol)

    def _checkpoint(self, index, symbol, top):
        checkpoint = self.checkpoint
        record = (symbol, iso(top.ts_avail), top.bid, top.ask, top.bid_qty, top.ask_qty, sorted(top.flags), top.depth)
        if index > 1:
            self.prefix.update(b", ")
        self.prefix.update(json.dumps(record, sort_keys=True, default=str).encode())
        if index != checkpoint["quote_count"]:
            return
        sessions = self.sessions
        self.prefix.update(b"]")
        checkpoint.update(cursor=iso(top.ts_avail), prefix_digest=self.prefix.hexdigest(),
            pending_orders={s: session.pending.record["ref"] for s, session in sessions.items() if session.pending},
            state_digest=digest({"book": self.book, "reserved": self.reserved, "histories": self.histories,
                "weights": self.weights, "risk": self.risk_state, "policy": vars(self.controller),
                "rebalance_pending": sorted(self.rebalance_pending), "next_rebalance": self.next_rebalance,
                "marks": self.marks, "mark_times": self.mark_times, "curve": self.curve,
                **({"fx_data": self.fx_evidence.hexdigest()} if self.multicurrency else {}),
                **({"trade_routes": self.trade_routes} if self.variable_routes else {}),
                **({"listed": self.listed, "next_listing": self.next_listing} if self.entry_windows else {}),
                **({"fx_pending": self.fx_pending, "fx_orders": self.fx_orders,
                    "fx_quotas": {str(day): value for day, value in self.fx_quotas.items()}}
                   if self.fx_rebalance is not None else {}),
                **({"otc_pending": self.otc_fx.pending, "otc_used": sorted(self.otc_fx.used)} if self.otc_fx else {}),
                **({"mixed_residuals": self.otc_fx.residuals} if self.otc_fx and self.otc_fx.mixed else {}),
                **({"residual_recovery": self.otc_fx.unwind} if self.otc_fx and self.otc_fx.residual_attempts else {}),
                **({"margin": self.margin.checkpoint()} if self.margin else {}),
                **({"rank_gate": self.rank_gate.checkpoint()} if self.rank_gate else {}),
                "sessions": {s: {"cursor": session.cursor, "state": session.state, "decisions": session.decisions,
                    "orders": session.orders, "pending": asdict(session.pending) if session.pending else None,
                    "bar_events": session.bar_events, "rules": session.rule_snapshots,
                    "limit_trades": session.limit_trades,
                    **({"venue_stop": session.venue_stop, "stop_trades": session.venue_stop_trades}
                       if session.strategy.params.get("exit_venue_stop") else {})} for s, session in sessions.items()}}))
        expected = checkpoint.pop("expected_prefix", None)
        if expected is not None and any(checkpoint[key] != value for key, value in expected.items()):
            raise ValueError("portfolio checkpoint prefix, rules, risk or reservations changed")

    def _quote_stream(self, symbol):
        for index, top in enumerate(self.portal.iter_tops(symbol, self.t0, self.t1)):
            yield top.ts_avail, index, symbol, top

    def run(self):
        checkpoint = self.checkpoint
        merged = heapq.merge(*(self._quote_stream(symbol) for symbol in self.symbols))
        index = 0
        for index, (_, _, symbol, top) in enumerate(merged, 1):
            counts = self.quote_counts[symbol]
            counts[0] += 1
            counts[1] += qualified(top)
            if symbol not in self.reference_routes:
                self._feed(symbol, top)
            if checkpoint is not None and index <= checkpoint["quote_count"]:
                self._checkpoint(index, symbol, top)
        if checkpoint is not None and index < checkpoint["quote_count"]:
            raise ValueError("portfolio checkpoint cursor exceeds observed quotes")
        self.close_through(self.t1)
        self.risk(self.t1)
        if self.fx_pending is not None:
            self._expire_fx_rebalance()
        for session in self.sessions.values():
            session.finish(self.t1)
        if not self.marks:
            raise ValueError("no qualified quotes for any portfolio market")
        return self._output()
