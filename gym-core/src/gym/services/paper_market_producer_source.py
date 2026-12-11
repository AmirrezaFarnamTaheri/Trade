"""Native published market cuts and closed-bar strategy evaluations."""

from dataclasses import asdict
from datetime import timedelta

from ..domain.bars import BarSpec, Consolidator, qualified
from ..domain.model import iso
from ..domain.paper_financial_actions import require_spot_financial_controls
from ..domain.paper_instruments import (
    MULTI_QUOTE_ACCOUNT_SCHEMA,
    other_quote_assets,
    require_decision_instruments,
)
from ..domain.registry import create_strategy
from ..domain.strategy import Snapshot, digest
from .autonomous_paper_sources import _validate_native_clocks, frozen_market
from .data_portal import DataPortal

MAX_QUOTES = 20000


def _books(portal, symbol, start, through):
    result = []
    previous = None
    for top in portal.iter_tops(symbol, start, through + timedelta(microseconds=1)):
        if len(result) >= MAX_QUOTES:
            raise ValueError("producer window exceeds 20000 native quote receipts per instrument")
        if previous == top.ts_avail:
            raise ValueError("producer requires unambiguous native quote receipt clocks")
        result.append(top)
        previous = top.ts_avail
    return result


def _market(request, portal, symbol, through, consumed_at):
    terms = portal.metadata_at(symbol, through)
    instrument = portal.instrument(symbol)
    stored = portal.db.c.execute("SELECT venue,symbol,base,quote,kind FROM instruments WHERE instrument_id=?",
                                (portal.instrument_key(symbol),)).fetchone()
    quote = request["mandate"]["quote_asset"]
    base = symbol.removesuffix(quote)
    expected = (request["venue"], symbol, base, quote, "SPOT")
    if (stored != expected or terms is None or instrument.kind != "SPOT"
            or instrument.quote != quote or instrument.base != base):
        raise ValueError("native producer requires explicit matching spot instrument terms")
    top = portal.latest_published_top(symbol, through=through,
        not_before=consumed_at - timedelta(seconds=request["mandate"]["max_quote_age_seconds"]))
    if top is None or not qualified(top) or top.bid_qty is None or top.ask_qty is None:
        raise ValueError("producer requires a fresh qualified published quote")
    proven = top.clock_status == "EVENT_CLOCK_PROVEN" and top.ts_event is not None
    if not proven and request["clock_policy"] == "REQUIRE_EVENT_CLOCK_PROVEN":
        raise ValueError("producer requires a proven quote event clock")
    observed = top.ts_event if proven else top.ts_avail
    if consumed_at - observed > timedelta(seconds=request["mandate"]["max_quote_age_seconds"]):
        raise ValueError("native quote observation is stale at producer consumption")
    market = {"symbol": symbol, "bid": str(top.bid), "ask": str(top.ask), "bid_size": str(top.bid_qty),
              "ask_size": str(top.ask_qty), "observed_at": iso(observed), "available_at": iso(top.ts_avail),
              "fee_rate": request["fee_rate"]}
    return market, {"native_terms": terms, "clock_basis": "EVENT_CLOCK_PROVEN" if proven else "STORED_AVAILABILITY_PROXY"}


def _strategy(request, symbol, tops, through, holding, consumed_at):
    spec = BarSpec(request["resolution"])
    consolidator = Consolidator(symbol, spec)
    bars = []
    for top in tops:
        bars.extend(consolidator.update_quote(top))
    bars.extend(consolidator.scan(through))
    bars = bars[-request["lookback_bars"]:]
    if not bars or any(bar.forming or bar.avail > through for bar in bars):
        raise ValueError("producer has no available closed native bars")
    if any(left.end != right.start for left, right in zip(bars, bars[1:])):
        raise ValueError("producer cannot interpolate missing closed-bar intervals")
    if consumed_at - bars[-1].avail > timedelta(seconds=request["max_bar_age_seconds"]):
        raise ValueError("original native closed bar is stale; new computation cannot refresh it")
    strategy = create_strategy(request["strategy"]["id"], request["strategy"]["params"])
    if len(bars) < strategy.params["slow"] + 1:
        raise ValueError("insufficient native closed bars for declared strategy warmup")
    quote_index, last_quote = 0, None
    for bar in bars:
        while quote_index < len(tops) and tops[quote_index].ts_avail < bar.avail:
            if qualified(tops[quote_index]):
                last_quote = tops[quote_index]
            quote_index += 1
        snapshot = Snapshot(bar.avail, symbol, bar, last_quote.bid if last_quote else None,
            last_quote.ask if last_quote else None, last_quote.ts_avail if last_quote else None)
        action, fraction, reasons, feature_hash = strategy.decide(snapshot, holding)
    stable = {"venue": request["venue"], "symbol": symbol, "strategy_config_hash": strategy.config_hash,
              "bars_sha256": digest([asdict(bar) for bar in bars]), "last_bar": asdict(bars[-1])}
    return {**stable, "signal_id": "native-" + digest(stable)[:48], "native_action": action,
            "fraction": str(fraction), "reasons": list(reasons), "feature_hash": feature_hash,
            "features": strategy.feature_values, "holding_at_evaluation": holding,
            "warmup_bars": len(bars), "warmup_policy": "RECOMPUTE_FIXED_DECLARED_WINDOW_NO_ASSUMED_HISTORICAL_FILLS"}


def _sleeve_holdings(account, request, consumed_at):
    projection = account["report"]["account"]
    holdings = {row["asset"] for row in projection["balances"]
                if row["class"] == "ASSET_AVAILABLE" and int(row["quanta"]) > 0}
    if account.get("schema") == MULTI_QUOTE_ACCOUNT_SCHEMA:
        require_decision_instruments(account, request)
        opening = {"schema": account["schema"], "instruments": account["instruments"],
                   "quote_asset": account.get("quote_asset", "USDT")}
        foreign = require_spot_financial_controls(projection, opening, consumed_at,
                                                  markets=[{"symbol": symbol} for symbol in request["symbols"]])
        holdings -= other_quote_assets(opening, request["mandate"]["quote_asset"],
                                       {*foreign, opening["quote_asset"]})
    return holdings


def evaluate_source(root, source, request, account, consumed_at):
    with frozen_market(root, source) as database:
        _validate_native_clocks(database, {"accounts": [{"venue": request["venue"], "symbols": request["symbols"]}]})
        portal = DataPortal(database, venue=request["venue"])
        through = portal.publication()
        if through is None or not timedelta(0) <= consumed_at - through <= timedelta(seconds=request["publication_max_age_seconds"]):
            raise ValueError("producer requires a fresh nonfuture native collector publication watermark")
        stored = database.c.execute("SELECT through FROM collector_publication WHERE singleton=1").fetchone()[0]
        if iso(through) != stored:
            raise ValueError("native collector publication requires a canonical fixed-width UTC timestamp")
        spec = BarSpec(request["resolution"])
        start = spec.bucket(through) - spec.step * request["lookback_bars"]
        holdings = _sleeve_holdings(account, request, consumed_at)
        quote = request["mandate"]["quote_asset"]
        if holdings - {quote, *(symbol.removesuffix(quote) for symbol in request["symbols"])}:
            raise ValueError("producer must quote every existing canonical holding")
        markets, signals = [], []
        for symbol in sorted(request["symbols"]):
            tops = _books(portal, symbol, start, through)
            market, metadata = _market(request, portal, symbol, through, consumed_at)
            signal = _strategy(request, symbol, tops, through, symbol.removesuffix(quote) in holdings, consumed_at)
            markets.append(market)
            signals.append({**signal, **metadata, "receipt_rows": len(tops)})
        return {"collector_through": iso(through), "window_start": iso(start), "markets": markets, "signals": signals,
                "venue_mapping": "NATIVE_MARKET_OBSERVATIONS_TO_CANONICAL_PAPER_NOT_VENUE_EXECUTION"}
