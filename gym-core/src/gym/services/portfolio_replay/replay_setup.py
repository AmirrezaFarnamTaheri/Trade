"""Initialization, currency configuration, route selection, and FX rebalance helpers for portfolio replay."""
from __future__ import annotations

import hashlib
from dataclasses import asdict
from datetime import timedelta
from decimal import ROUND_DOWN, Decimal, localcontext

from ...domain.bars import qualified
from ...domain.model import InstrumentId, iso, parse_ts
from ...domain.portfolio_policy import PortfolioPolicy
from ...domain.registry import create_strategy
from ...domain.rules import is_closed
from ...domain.sim import CashBook
from ...domain.strategy import digest
from ..session import PaperSession
from .replay_helpers import (
    MAX_OBSERVATIONS,
    _check_fx_budget,
    _checked_observation_limit,
    _fx_tops,
    _ReconcilingCashBook,
    _rule_timeline,
    fx_rebalance_limits,
    validate_mixed_exposure_policy,
)
from .routing import configure_routes, count_listed_routes, select_route_for_base


class _ReplaySetupMixin:
    """Setup and currency/FX routing lifecycle for portfolio replay."""

    def __init__(self, portal, symbols, t0, t1, *, resolution, cash, cost, strategy_id, params, rules_mode, store, policy,
                 checkpoint, universe_selection, booked_accounting, cash_by_currency, dynamic_routes, funding_legs,
                 fx_rebalance, margin_plans, rank_gate, valuation_symbol, intent_sink=None, opening_holdings=None,
                 observation_limit: int = MAX_OBSERVATIONS):
        self.observation_limit = _checked_observation_limit(observation_limit)
        self.db, self.symbols, self.t0, self.t1 = portal.db, symbols, t0, t1
        self.resolution, self.cash, self.cost, self.strategy_id = resolution, cash, cost, strategy_id
        self.rules_mode, self.store, self.policy, self.checkpoint = rules_mode, store, policy, checkpoint
        self.universe_selection = universe_selection
        self.booked_accounting = booked_accounting
        self.portal = portal
        self.rank_gate = rank_gate
        self.rules_for, self.rule_evidence, self._next_rule_revision = _rule_timeline(self.db, rules_mode)
        self.instruments = {s: self.portal.instrument(s) for s in symbols}
        if any(inst.kind != "SPOT" for inst in self.instruments.values()):
            raise ValueError("portfolio spot sessions require spot instruments")
        self.reference_routes = {}
        quotes = {inst.quote for inst in self.instruments.values()}
        self.multicurrency = cash_by_currency is not None
        self.valuation_symbol = valuation_symbol
        self.margin = None
        self.margin_plans = margin_plans
        if margin_plans is not None and (not self.multicurrency or not booked_accounting or rules_mode != "point-in-time"):
            raise ValueError("margin positions require point-in-time mixed-currency booked accounting")
        if funding_legs is not None and (not self.multicurrency or not booked_accounting or rules_mode != "point-in-time"):
            raise ValueError("opening funding legs require point-in-time mixed-currency booked accounting")
        self.funding_legs, self.funding_result = funding_legs, None
        self.fx_rebalance = fx_rebalance
        self.otc_fx = None
        self.fx_pending, self.fx_orders, self.fx_quotas = None, [], {}
        if fx_rebalance is not None:
            self.fx_target, self.fx_band, self.fx_cap = fx_rebalance_limits(
                fx_rebalance, explicit_pair=self.valuation_symbol is not None)
            if (not self.multicurrency or not booked_accounting or rules_mode != "point-in-time"
                    or cost.order_type != "market"
                    or cost.walk_depth or cost.max_participation is None or cost.impact_models
                    or cost.hourly_costs or cost.postfill_costs):
                raise ValueError("invalid in-window FX rebalance settings")
            from ..portfolio_otc import PortfolioOTC

            self.otc_fx = PortfolioOTC.from_policy(fx_rebalance)
        if type(dynamic_routes) is not bool or (dynamic_routes and (
                not self.multicurrency or strategy_id != "ema-trend" or cost.order_type != "market"
                or cost.walk_depth or cost.max_participation is None or cost.market_fees
                or cost.impact_models or cost.hourly_costs or cost.postfill_costs
                or (params or {}).get("exit_venue_stop", 0) not in (0, 3))):
            raise ValueError("dynamic routes require mixed-currency EMA and capped best-level spot execution")
        self.dynamic_routes = dynamic_routes
        self.entry_windows = (universe_selection or {}).get("entry_windows", {})
        self.variable_routes = dynamic_routes or (self.multicurrency and bool(self.entry_windows))
        self.listed = {s: t0 for s in symbols if s not in self.entry_windows}
        self.listing_events = iter(sorted(
            (parse_ts(stamp), symbol, entering)
            for symbol, intervals in self.entry_windows.items() for begin, end in intervals
            for stamp, entering in ((begin, True), (end, False)) if parse_ts(stamp) < t1))
        self.next_listing = next(self.listing_events, None)
        self.route_changes = []
        if self.multicurrency:
            self._configure_currencies(quotes, cash_by_currency)
        elif len(quotes) != 1:
            raise ValueError("portfolio markets must share one quote currency")
        if not self.multicurrency and len({inst.base for inst in self.instruments.values()}) != len(symbols):
            raise ValueError("portfolio markets must have distinct base assets")
        if not self.multicurrency:
            self.quote = quotes.pop()
            self.book = CashBook({self.quote: cash})
        self.marks: dict[str, Decimal] = {}
        self.mark_times, self.mark_order = {}, {}
        self.held, self.held_order = set(), []
        traded_symbols = [s for s in symbols if s not in self.reference_routes]
        self.controller = PortfolioPolicy({} if policy is None else policy, traded_symbols)
        if self.controller.usdt_fx_risk and (self.quote != "TMN" or portal.venue != "wallex"):
            raise ValueError("usdt_fx_risk is only applicable to TMN-quoted portfolios")
        self.fx_risk_tops = _fx_tops(self.portal, t0, t1, "portfolio FX risk", observation_limit=self.observation_limit) if self.controller.usdt_fx_risk else []
        self.fx_risk_times = [top.ts_avail for top in self.fx_risk_tops]
        self.weights = self.controller.weights({})
        self.reserved, self.histories, self.policy_events = {}, {s: [] for s in symbols}, []
        self.rebalance_pending = set()
        self.next_rebalance, self.risk_state, self.next_close = t0, None, None
        self.sessions = {}
        self.quote_counts = {s: [0, 0] for s in symbols}
        for s in traded_symbols:
            strategy = create_strategy(strategy_id, params)
            starting_cash = self.book.get(self.instruments[s].quote) if self.multicurrency else cash
            session = PaperSession(self.portal, self.rules_for, strategy, s, t0, resolution, starting_cash, cost,
                                   shared_book=self.book)
            session.intent_sink = intent_sink
            session.allocation = lambda fraction, symbol=s: self.allocate(symbol, fraction)
            session.decision_filter = (lambda action, fraction, reasons, symbol=s:
                                       self.filter_decision(symbol, action, fraction, reasons))
            self.sessions[s] = session
            if strategy.params.get("entry_risk_bps"):
                if self.multicurrency:
                    raise ValueError("entry risk sizing requires a single quote currency")
                session.risk_budget = lambda symbol=s: self.risk_budget(symbol)
        if self.entry_windows:
            self._advance_listings(t0)
            if self.multicurrency:
                self._count_listed_routes()
        if checkpoint is not None and (type(checkpoint.get("quote_count")) is not int or
                checkpoint["quote_count"] < 1):
            raise ValueError("portfolio checkpoint cursor exceeds observed quotes")
        self.curve = []
        self.prefix = hashlib.sha256(b"[") if checkpoint is not None else None
        self.opening_inventory, self.starting_equity, self.shared_execution = {}, self.cash, None
        self.opening_policy_state = None
        if opening_holdings is not None:
            from .opening_inventory import seed_opening_inventory

            seed_opening_inventory(self, opening_holdings)

    def _configure_currencies(self, quotes, opening):
        pair = self.valuation_symbol
        inst = self.portal.instrument(pair) if pair else InstrumentId.wallex("USDTTMN")
        if quotes != {inst.base, inst.quote} or opening.keys() != quotes:
            raise ValueError("multi-currency replay requires opening cash and traded quote currencies matching the valuation pair")
        if pair and (inst.kind != "SPOT" or self._fx_spot_terms(self.t0) is None):
            raise ValueError("valuation_symbol requires recorded spot terms at the opening cutoff")
        if self.policy is not None:
            validate_mixed_exposure_policy(self.policy)
        self.opening_cash = opening
        self.quote, self.secondary_currency = inst.base, inst.quote
        self.fx_valuation_instrument = inst
        reconciles = pair or self.margin_plans or {"otc_routes", "mixed_routes"} & (self.fx_rebalance or {}).keys()
        book_type = _ReconcilingCashBook if reconciles else CashBook
        self.book = book_type(dict(self.opening_cash))
        if self.funding_legs is not None:
            self._fund_opening_account()
        if self.margin_plans:
            from ..portfolio_margin import PortfolioMargin

            self.margin = PortfolioMargin(self.portal, self.rules_for, self.t0, self.t1, self.margin_plans, self.book, self.cost)
        self._configure_routes(quotes)
        fx_start = self.t0 - timedelta(days=1)
        if pair:
            _check_fx_budget(self.portal, inst.symbol, fx_start, self.t1, "explicit valuation pair",
                             observation_limit=self.observation_limit)
        self.fx_stream = iter(self.portal.iter_tops(inst.symbol, fx_start, self.t1))
        self.fx_next = next(self.fx_stream, None)
        self.fx_mark = None
        self.fx_evidence = hashlib.sha256()
        self._fx_valuation_calendar = (None, None, ())
        self._fx_valuation_interval = None
        self._advance_fx(self.t0)
        if self.fx_mark is None or (pair and (self.t0 - self.fx_mark.ts_avail > timedelta(seconds=120)
                                            or self._fx_valuation_closed(self.t0))):
            raise ValueError(f"multi-currency replay requires an opening {inst.symbol} valuation observation")
        self.opening_fx = self.fx_mark
        self.cash = self._combined_equity(self.opening_cash)
        if self.fx_rebalance is not None:
            self.fx_instrument = self.portal.instrument(inst.symbol)
            metadata = self.portal.metadata_at(inst.symbol, self.t0)
            terms = metadata["raw"] if metadata else {}
            self.fx_cost = self.cost.for_market(inst.symbol, zero_fee=terms.get("isZeroFee", terms.get("is_zero_fee")) is True)

    def _fx_spot_terms(self, at):
        metadata = self.portal.metadata_at(self.valuation_symbol, at)
        return metadata["raw"] if metadata and metadata["raw"].get("is_spot") is True else None

    def _fund_opening_account(self):
        from ..conversion_replay import replay_mixed_route

        self.funding_result = replay_mixed_route(
            self.db, {"opening_balances": self.opening_cash, "legs": self.funding_legs},
            funding_cutoff=self.t0)
        balances = self.funding_result["closing_balances"]
        if any(Decimal(amount) for currency, amount in balances.items() if currency not in self.opening_cash):
            raise ValueError("opening funding route left inventory outside the portfolio cash currencies")
        self.book = type(self.book)(
            {currency: Decimal(amount) for currency, amount in balances.items()},
            [{"t": posting["at"], "ccy": posting["asset"], "amount": posting["amount"],
              "kind": posting["kind"], "ref": f"opening-funding/{posting['leg']}"}
             for posting in self.funding_result["postings"]],
        )

    def _configure_routes(self, quotes):
        margin_symbols = self.margin.symbols if self.margin else set()
        mixed = self.otc_fx.mixed if self.otc_fx else ()
        self.route_candidates, ref_routes, self.trade_routes, self.quote_market_counts = configure_routes(
            symbols=self.symbols,
            instruments=self.instruments,
            quotes=quotes,
            primary_quote=self.quote,
            book=self.book,
            margin_symbols=margin_symbols,
            mixed_bases={route.base for route in mixed},
            mixed_symbols={route.symbol for route in mixed},
            variable_routes=self.variable_routes,
        )
        self.reference_routes.update(ref_routes)

    def _choose_routes(self, at):
        """Choose a freshly observed, funded route before scanning any symbol at this close."""
        for base, symbols in self.route_candidates.items():
            should_update, choice = select_route_for_base(
                base=base,
                symbols=symbols,
                at=at,
                dynamic_routes=self.dynamic_routes,
                entry_windows=bool(self.entry_windows),
                listed=self.listed,
                trade_routes=self.trade_routes,
                primary_quote=self.quote,
                secondary_currency=self.secondary_currency,
                book=self.book,
                sessions=self.sessions,
                instruments=self.instruments,
                rules_for=self.rules_for,
                reserved_in=self.reserved_in,
                equity_in=self.equity_in,
                quote_market_counts=self.quote_market_counts,
                portal=self.portal,
                fx_mark=self.fx_mark,
            )
            if should_update:
                self._set_route(base, choice, at)

    def _set_route(self, base, choice, at):
        previous = self.trade_routes.pop(base, None)
        if choice is not None:
            self.trade_routes[base] = choice
        if choice != previous:
            self.route_changes.append({"at": iso(at), "asset": base, "previous": previous, "selected": choice})

    def _count_listed_routes(self):
        self.quote_market_counts = count_listed_routes(
            dynamic_routes=self.dynamic_routes,
            route_candidates=self.route_candidates,
            trade_routes=self.trade_routes,
            listed=self.listed,
            instruments=self.instruments,
        )

    def _advance_listings(self, at):
        if self.next_listing is None or self.next_listing[0] > at:
            return
        while self.next_listing is not None and self.next_listing[0] <= at:
            stamp, symbol, entering = self.next_listing
            if entering:
                self.listed[symbol] = stamp
            else:
                self.listed.pop(symbol, None)
                self.histories[symbol].clear()
                if self.rank_gate:
                    self.rank_gate.tops.pop(symbol, None)
                    self.rank_gate.previous.pop(symbol, None)
                session = self.sessions.get(symbol)
                if session and session.pending and session.pending.record["side"] == "BUY":
                    session.pending.record.update(status="CANCELLED", reason="SPOT_MEMBERSHIP_ENDED", cancelled_at=iso(stamp))
                    session.pending = None
                    self.reserved.pop(symbol, None)
            self.next_listing = next(self.listing_events, None)
        if self.multicurrency:
            self._count_listed_routes()

    def _advance_fx(self, at):
        while self.fx_next is not None and self.fx_next.ts_avail < at:
            top = self.fx_next
            if self.fx_pending is not None:
                self._fill_fx_rebalance(top)
            if qualified(top) and (not self.valuation_symbol or
                                   ("CLOSED" not in top.flags and self._fx_spot_terms(top.ts_avail) is not None)):
                self.fx_mark = top
                book_size = (top.bid_qty, top.ask_qty) if self.fx_rebalance is not None else ()
                self.fx_evidence.update(digest((iso(top.ts_avail), top.bid, top.ask, sorted(top.flags), *book_size)).encode())
            self.fx_next = next(self.fx_stream, None)

    def _request_fx_rebalance(self, close):
        if self.fx_pending is not None or (self.otc_fx and self.otc_fx.pending) or self.risk_state:
            return
        free_base = max(Decimal(0), self.book.get(self.quote) - self.reserved_in(self.quote))
        free_quote = max(Decimal(0), self.book.get(self.secondary_currency) - self.reserved_in(self.secondary_currency))
        cash = self._combined_equity({self.quote: free_base, self.secondary_currency: free_quote})
        gap = cash * self.fx_target - free_base
        if abs(gap) <= cash * self.fx_band:
            return
        side = "BUY" if gap > 0 else "SELL"
        price = self.fx_mark.ask if side == "BUY" else self.fx_mark.bid
        quantity = min(abs(gap), self.fx_cap)
        if self.otc_fx and self.otc_fx.select(close, side, quantity, cash=free_quote if side == "BUY" else free_base,
                                             spot_price=price, spot_fee=self.fx_cost.fee_rate,
                                             latency=self.fx_cost.latency, end=self.t1,
                                             mixed_context=(self.portal, self.rules_for, self.fx_cost.max_participation)):
            return
        self.fx_pending = (close, side, quantity, price)

    def _fill_fx_rebalance(self, top):
        from ...domain.sim import market_order

        submitted, side, amount, price = self.fx_pending
        at = top.ts_avail
        if at > submitted + self.cost.max_wait:
            self._expire_fx_rebalance()
            return
        inst = self.fx_instrument
        rules = self.rules_for(at)
        if (at <= submitted or at < submitted + self.cost.latency or not qualified(top)
                or "CLOSED" in top.flags or is_closed(rules, inst, at)):
            return
        fill_cost = self.fx_cost
        if self.valuation_symbol:
            terms = self._fx_spot_terms(at)
            if terms is None:
                return
            fill_cost = self.cost.for_market(inst.symbol, zero_fee=terms.get("isZeroFee", terms.get("is_zero_fee")) is True)
        currency = inst.quote if side == "BUY" else inst.base
        free = max(Decimal(0), self.book.get(currency) - self.reserved_in(currency))
        debit = min(free, amount * top.ask if side == "BUY" else amount)
        with localcontext() as ctx:
            ctx.rounding = ROUND_DOWN
            fraction = debit / self.book.get(currency) if debit else Decimal(0)
            spec = self.portal.spec_at(inst.symbol, at)
            result = market_order(self.book, inst, side, fraction, submitted, price, [top], 0, fill_cost,
                                  spec, rules, self.fx_quotas,
                                  f"fx-rebalance/{len(self.fx_orders) + 1}", max_qty=amount)
        result["terms_digest"] = digest({"spec": asdict(spec), "rules": rules, "cost": fill_cost.describe()})
        if "costs" in result:
            result["costs"] = {key: str(value) for key, value in result["costs"].items()}
        self.fx_orders.append(result)
        self.fx_pending = None

    def _expire_fx_rebalance(self):
        submitted, side, _, _ = self.fx_pending
        self.fx_orders.append({"decision_time": iso(submitted), "side": side,
                               "status": "NONFILL", "reason": "NO_QUALIFIED_QUOTE"})
        self.fx_pending = None
