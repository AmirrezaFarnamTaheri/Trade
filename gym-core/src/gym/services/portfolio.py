"""Shared-cash paper portfolio: one strategy over several markets of one quote currency."""
from __future__ import annotations

import re
from contextlib import nullcontext
from datetime import datetime
from decimal import Decimal

from ..adapters.store import MarketDB
from ..domain.bars import BarSpec
from ..domain.research_arithmetic import research_decimal_context
from ..domain.sim import CostModel
from .data_portal import DataPortal
from .portfolio_rank import PortfolioRank
from .portfolio_replay.replay_engine import _Replay
from .portfolio_replay.replay_helpers import (  # noqa: F401
    MAX_MARKETS,
    MAX_MULTICURRENCY_BOOK_OBSERVATIONS,
    MAX_OBSERVATIONS,
    _market_summaries,
    _ReconcilingCashBook,
    _rule_timeline,
    fx_rebalance_limits,
    validate_mixed_exposure_policy,
)
from .portfolio_replay.replay_helpers import (
    _check_request as _check_request_impl,
)


def _check_request(*args, **kwargs):
    """Compatibility adapter; the replay helper receives its limit explicitly."""
    kwargs.setdefault("observation_limit", MAX_OBSERVATIONS)
    return _check_request_impl(*args, **kwargs)


def portfolio_currency_inputs(venue, opening, valuation_symbol):
    """Validate the shared account cash units before resolving recorded instrument terms."""
    from ..domain.market_models import decimal

    if valuation_symbol is not None:
        if (venue == "wallex" or type(valuation_symbol) is not str
                or not re.fullmatch(r"[A-Z0-9]{2,24}", valuation_symbol)):
            raise ValueError("valuation_symbol must identify a market in an alternate archive")
    if opening is None:
        if valuation_symbol is not None:
            raise ValueError("valuation_symbol requires cash_by_currency")
        return None
    if venue == "wallex":
        if type(opening) is not dict or opening.keys() != {"TMN", "USDT"}:
            raise ValueError("multi-currency replay requires explicit TMN and USDT opening cash")
    elif (valuation_symbol is None or type(opening) is not dict or len(opening) != 2
          or any(type(ccy) is not str or not re.fullmatch(r"[A-Z0-9]{2,24}", ccy) for ccy in opening)):
        raise ValueError("alternate-venue FX needs valuation_symbol and two named cash currencies")
    parsed = {currency: decimal(amount, currency) for currency, amount in opening.items()}
    if not any(parsed.values()):
        raise ValueError("multi-currency replay requires positive opening capital")
    return parsed


def portfolio(db: MarketDB, symbols: list[str], t0: datetime, t1: datetime, *, resolution: str = "15min",
              cash: Decimal = Decimal(1000), cost: CostModel = CostModel(), strategy_id: str = "ema-trend",
              params: dict | None = None, rules_mode: str = "point-in-time", store: str = "live", policy: dict | None = None,
              checkpoint: dict | None = None, universe_selection: dict | None = None, booked_accounting: bool = True,
              cash_by_currency: dict | None = None, dynamic_routes: bool = False,
              funding_legs: list | None = None, fx_rebalance: dict | None = None, margin_plans=None,
              venue: str = "wallex", rank_gate: dict | None = None, valuation_symbol: str | None = None,
              intent_sink=None, opening_holdings=None) -> dict:
    """Replay one shared-cash portfolio using a read-isolated chronological snapshot."""
    if db.c.in_transaction:
        raise ValueError("portfolio requires its own read snapshot")
    db.c.execute("BEGIN")
    try:
        context = research_decimal_context(160) if opening_holdings is not None else nullcontext()
        with context:
            return _portfolio(DataPortal(db, venue=venue), symbols, t0, t1, resolution=resolution, cash=cash, cost=cost,
                              strategy_id=strategy_id, params=params, rules_mode=rules_mode, store=store,
                              policy=policy, checkpoint=checkpoint, universe_selection=universe_selection,
                              booked_accounting=booked_accounting, cash_by_currency=cash_by_currency, dynamic_routes=dynamic_routes,
                              funding_legs=funding_legs, fx_rebalance=fx_rebalance, margin_plans=margin_plans,
                              rank_gate=rank_gate, valuation_symbol=valuation_symbol, intent_sink=intent_sink,
                              opening_holdings=opening_holdings)
    finally:
        db.c.rollback()


def _portfolio(portal, symbols, t0, t1, *, resolution, cash, cost, strategy_id, params, rules_mode, store, policy, checkpoint,
               universe_selection, booked_accounting, cash_by_currency, dynamic_routes, funding_legs, fx_rebalance,
               margin_plans, rank_gate, valuation_symbol, intent_sink=None, opening_holdings=None):
    """Replay strictly prior market observations against a shared simulated cash book."""
    cash_by_currency = portfolio_currency_inputs(portal.venue, cash_by_currency, valuation_symbol)
    if intent_sink is not None and (cost.order_type != "market" or cost.carry_remainder or margin_plans
                                    or (params or {}).get("exit_venue_stop")):
        raise ValueError("intent capture requires spot market orders without carried remainders or venue stops")
    if valuation_symbol is not None and (funding_legs is not None or margin_plans is not None):
        raise ValueError("opening funding routes and margin receipts require Wallex terms")
    observation_limit = MAX_OBSERVATIONS
    _check_request(portal, symbols, t0, t1, cost, rules_mode, universe_selection,
                   multicurrency=cash_by_currency is not None, observation_limit=observation_limit)
    if rank_gate is not None:
        step = BarSpec(resolution).step
        if resolution == "session" or ((t1 - t0) // step + 2) * len(symbols) > 100_000:
            raise ValueError("rank replay requires fixed bars and at most 100000 instrument cutoffs")
        rank_gate = PortfolioRank(rank_gate, step)
    if cash_by_currency is not None or rank_gate is not None:
        symbols = sorted(symbols)
    return _Replay(portal, symbols, t0, t1, resolution=resolution, cash=cash, cost=cost, strategy_id=strategy_id,
                   params=params, rules_mode=rules_mode, store=store, policy=policy, checkpoint=checkpoint,
                   universe_selection=universe_selection, booked_accounting=booked_accounting,
                   cash_by_currency=cash_by_currency, dynamic_routes=dynamic_routes, funding_legs=funding_legs,
                   fx_rebalance=fx_rebalance, margin_plans=margin_plans,
                   rank_gate=rank_gate, valuation_symbol=valuation_symbol, intent_sink=intent_sink,
                   opening_holdings=opening_holdings,
                   observation_limit=observation_limit).run()
