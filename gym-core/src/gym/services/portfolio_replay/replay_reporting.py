"""Output valuation, metadata inputs, and reproducibility digests for portfolio replay."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from datetime import timedelta
from itertools import islice

from ...domain.model import iso
from ...domain.strategy import digest
from ..data_portal import curve_valuation
from ..session import ENGINE_VERSION, LIMIT_ENGINE_VERSION
from .receipts import build_portfolio_output
from .replay_helpers import _fx_tops, _market_summaries, _portfolio_version


class _ReplayReportingMixin:
    """Terminal valuation and summary output assembly for portfolio replay."""

    def _data_digest(self):
        """Hash the legacy canonical JSON shape without retaining its quote arrays."""
        hasher = hashlib.sha256(b"{")
        encode = json.JSONEncoder(default=str, sort_keys=True).encode
        for position, symbol in enumerate(sorted(self.symbols)):
            trades = self.sessions[symbol].limit_trades if self.cost.order_type == "limit" and symbol in self.sessions else []
            header = (", " if position else "") + encode(symbol) + ': {"limit_trades": ' + encode(trades) + ', "quotes": ['
            hasher.update(header.encode())
            if self.cost.walk_depth:
                rows = ((iso(top.ts_avail), top.bid, top.ask, top.bid_qty, top.ask_qty, sorted(top.flags), top.depth)
                        for top in self.portal.iter_tops(symbol, self.t0, self.t1))
            else:
                rows = self.portal.iter_best_level_evidence(symbol, self.t0, self.t1)
            rows = iter(rows)
            separator = b""
            while block := list(islice(rows, 256)):
                hasher.update(separator)
                # Strip the batch's outer brackets to retain the legacy quote array bytes.
                hasher.update(encode(block)[1:-1].encode())
                separator = b", "
            hasher.update(b"]}")
        hasher.update(b"}")
        return hasher.hexdigest()

    def _inputs(self, metadata, valuation):
        cost, sessions, symbols, controller = self.cost, self.sessions, self.symbols, self.controller
        first = next(iter(sessions.values())).strategy
        inputs = {"engine": LIMIT_ENGINE_VERSION if cost.order_type == "limit" else ENGINE_VERSION,
                  "kind": "portfolio", "portfolio_version": 5,
                  "symbols": symbols, "from": iso(self.t0), "to": iso(self.t1),
                  "resolution": self.resolution, "strategy": self.strategy_id, "params": first.params,
                  "strategy_version": first.version,
                  "config_hash": first.config_hash, "cash": str(self.cash), "cost": cost.describe(),
                  "rules_mode": self.rules_mode, "store": self.store,
                  "instruments": {s: asdict(inst) for s, inst in self.instruments.items()},
                  "snapshots": digest({s: [(d["t"], d["snapshot"]) for d in session.decisions]
                                       for s, session in sessions.items()}),
                  "rules": digest(self.rule_evidence), "metadata": digest(metadata), "valuation": digest(valuation),
                  "data": self._data_digest()}
        if self.policy is not None:
            inputs["policy"] = self.policy if self.multicurrency else controller.description
        if self.portal.venue != "wallex":
            inputs["venue"] = self.portal.venue
        if self.universe_selection is not None:
            inputs["universe_selection"] = self.universe_selection
        if controller.usdt_fx_risk:
            inputs["fx_risk_data"] = digest([(iso(top.ts_avail), top.bid, top.ask, sorted(top.flags))
                                             for top in self.fx_risk_tops])
        inputs["portfolio_version"] = _portfolio_version(controller, cost, self.policy, self.universe_selection)
        if first.params.get("exit_venue_stop"):
            inputs["stop_trades"] = digest({s: session.venue_stop_trades for s, session in sessions.items()})
        if self.booked_accounting:
            inputs["trade_accounting"] = "booked-notional/1"
        if self.multicurrency:
            inputs["portfolio_version"] = 14
            inputs["cash_by_currency"] = {q: str(v) for q, v in sorted(self.opening_cash.items())}
            inputs["fx_data"] = self.fx_evidence.hexdigest()
        if self.reference_routes:
            inputs["portfolio_version"] = 15
            inputs["reference_routes"] = self.reference_routes
        if self.dynamic_routes:
            inputs.update(portfolio_version=16, dynamic_routes=True)
        if self.funding_result is not None:
            inputs.update(portfolio_version=17, funding_legs=self.funding_legs,
                          funding_evidence=digest(self.funding_result))
        if self.fx_rebalance is not None:
            version = 20 if "otc_routes" in self.fx_rebalance else 19 if self.otc_fx else 18
            inputs.update(portfolio_version=version, fx_rebalance=self.fx_rebalance, fx_execution_evidence=digest(self.fx_orders))
        if self.margin:
            inputs.update(portfolio_version=21, margin_positions=self.margin.requests, margin_data=self.margin.evidence)
        if self.otc_fx and self.otc_fx.mixed:
            inputs["portfolio_version"] = 23 if self.otc_fx.residual_attempts else 22
        if self.margin and any("entry_breakout_ticks" in request for request in self.margin.requests):
            inputs["portfolio_version"] = 24
        if self.margin and any("protection_edits" in request for request in self.margin.requests):
            inputs["portfolio_version"] = 25
        if self.rank_gate:
            inputs.update(portfolio_version=26, rank_gate=self.rank_gate.config, rank_evidence=digest(self.rank_gate.events))
        if self.opening_inventory:
            inputs.update(portfolio_version=28, opening_inventory=self.opening_inventory,
                          opening_policy_state=self.opening_policy_state)
        if self.shared_execution is not None:
            inputs.update(portfolio_version=29, shared_execution=self.shared_execution)
        return inputs

    def _output(self):
        db, t0, t1, cash, quote = self.db, self.t0, self.t1, self.cash, self.quote
        end_equity = self.equity()
        metadata = {s: db.c.execute("SELECT valid_from, valid_to, spec, source FROM instrument_specs "
                                   "WHERE instrument_id=? AND valid_from<? AND (valid_to IS NULL OR valid_to>?) "
                                   "ORDER BY valid_from, rowid", (self.portal.instrument_key(s), iso(t1), iso(t0))).fetchall()
                    for s in self.symbols}
        fx_tops = _fx_tops(self.portal, t0, t1, "portfolio FX", observation_limit=self.observation_limit) if quote == "TMN" and self.portal.venue == "wallex" else []
        valuation = curve_valuation(quote, self.curve, t0, t1, fx_tops, self.rules_for)
        if self.multicurrency:
            valuation["conversion"] = {
                "pair": self.fx_valuation_instrument.symbol, "basis": "observed mid", "start_at": iso(self.opening_fx.ts_avail),
                "end_at": iso(self.fx_mark.ts_avail), "end_status": self.valuation_state(t1),
            }
        if self.valuation_symbol is not None:
            valuation["conversion"].update(
                reporting_currency=self.quote, secondary_currency=self.secondary_currency,
                opening_rate=str((self.opening_fx.bid + self.opening_fx.ask) / 2),
                closing_rate=str((self.fx_mark.bid + self.fx_mark.ask) / 2),
            )
            metadata[self.valuation_symbol] = db.c.execute(
                "SELECT valid_from,valid_to,spec,source FROM instrument_specs "
                "WHERE instrument_id=? AND valid_from<? AND (valid_to IS NULL OR valid_to>?) ORDER BY valid_from,rowid",
                (self.portal.instrument_key(self.valuation_symbol), iso(t1), iso(t0 - timedelta(days=1)))).fetchall()
        inputs = self._inputs(metadata, valuation)
        if self.valuation_symbol is not None:
            inputs.update(portfolio_version=27, valuation_symbol=self.valuation_symbol)
        markets = _market_summaries(self.sessions, self.instruments, None, self.book, self.marks, self.mark_times, t1,
                                    booked_accounting=self.booked_accounting, quote_counts=self.quote_counts,
                                    opening_inventory=self.opening_inventory,
                                    trade_routes=self.trade_routes if self.variable_routes else None)
        if inputs["params"].get("exit_venue_stop") == 3:
            for symbol, session in self.sessions.items():
                markets[symbol]["venue_stop"] = session.venue_stop_state()
        for symbol, route in self.reference_routes.items():
            count, usable = self.quote_counts[symbol]
            markets[symbol] = {"observations": count, "qualified": usable, "orders": [], "fills": 0,
                               "holding": "0", "mark_status": "REFERENCE_ONLY", **route}

        return build_portfolio_output(
            quote=quote,
            cash=cash,
            t1=t1,
            end_equity=end_equity,
            valuation_status=self.valuation_state(t1),
            curve=self.curve,
            valuation=valuation,
            inputs=inputs,
            markets=markets,
            balances=self.book.balances,
            booked_accounting=self.booked_accounting,
            postings=self.book.postings if self.booked_accounting else None,
            variable_routes=self.variable_routes,
            route_changes=self.route_changes if self.variable_routes else None,
            funding_result=self.funding_result,
            fx_rebalance=self.fx_rebalance,
            fx_orders=self.fx_orders if self.fx_rebalance is not None else None,
            mixed_residuals=self.otc_fx.residuals if (self.otc_fx and self.otc_fx.mixed) else None,
            margin_report=self.margin.report() if self.margin else None,
            risk_state=self.risk_state,
            rank_gate_events=self.rank_gate.events if self.rank_gate else None,
            policy_active=self.policy is not None,
            policy_events=self.policy_events if self.policy is not None else None,
            policy_weights=self.weights if self.policy is not None else None,
            multicurrency=self.multicurrency,
            opening_inventory=self.opening_inventory,
            starting_equity=self.starting_equity,
        )
