"""Paper replay orchestration, matched baselines and portfolio result aggregation."""
from datetime import datetime, timedelta
from decimal import Decimal

from ..adapters.store import MarketDB
from ..domain.bars import qualified
from ..domain.model import dec, iso, parse_ts
from ..domain.registry import create_strategy
from ..domain.sim import CostModel, Spec
from ..domain.strategy import BuyAndHold, digest
from .data_portal import DataPortal, curve_valuation
from .rules import RuleService
from .session import ENGINE_VERSION, LIMIT_ENGINE_VERSION

CENT = Decimal("1e-8")


class PaperDataUnavailable(ValueError):
    """A paper replay has no qualified market observations."""


def run(portal: DataPortal, rules_for, strategy, symbol: str, t0: datetime, t1: datetime, resolution: str,
        cash: Decimal, cost: CostModel, subscriptions=(), reference_symbol=None, auxiliary_symbols=(),
        digest_cache: dict | None = None, *, warmup_until: datetime | None = None) -> dict:
    """`digest_cache` lets a caller that replays the same quote slice many times (the sweep) hash it once."""
    from .session import PaperSession

    tops = portal.tops(symbol, t0, t1)
    session = PaperSession(portal, rules_for, strategy, symbol, t0, resolution, cash, cost, subscriptions, reference_symbol, auxiliary_symbols)
    session.warmup_until = warmup_until
    for top in tops:
        session.feed(top)
    session.finish(t1)
    key = None
    if (digest_cache is not None and cost.order_type != "limit" and not strategy.params.get("exit_venue_stop")
            and not session.observed_obv_volume):
        key = (symbol, t0, t1, bool(cost.walk_depth), len(tops))
    return session_result(session, tops, cash, digest_cache=digest_cache, digest_key=key)


def session_result(session, tops, cash, *, digest_cache=None, digest_key=None):
    from .session import outcome_marks

    book, last_q, inst = session.book, session.last_quote, session.instrument
    strategy, symbol, cost = session.strategy, session.symbol, session.cost
    decisions, orders, curve = session.decisions, session.orders, session.curve
    outcome_marks(decisions, tops, session.cursor)

    fills = [o for o in orders if o["status"] == "FILLED"]
    # Reported to 1e-8 so the components add up to net exactly; directional is the remainder.
    costs = {k: sum((o["costs"][k] for o in fills), Decimal(0)).quantize(CENT) for k in ("spread", "fees", "latency_drift")}
    end = None
    if last_q:
        eq = book.equity(inst, last_q.bid)
        net = (eq - cash).quantize(CENT)
        end = {"mark_time": iso(last_q.ts_avail), "bid": str(last_q.bid), "equity": str(eq), "net": str(net),
               # Modeled, separately: what selling the holding at that bid would leave after the fee. Not done.
               "net_liquidation_estimate": str(book.get(inst.quote) + book.get(inst.base) * last_q.bid * (1 - cost.fee_rate)),
               "waterfall": {"directional": str(net + sum(costs.values())), **{k: str(-v) for k, v in costs.items()},
                             "net": str(net)}}
        for o in fills:
            o["costs"] = {k: str(v) for k, v in o["costs"].items()}
    nonfills: dict[str, int] = {}
    for o in orders:
        if o["status"] == "NONFILL":
            nonfills[o["reason"]] = nonfills.get(o["reason"], 0) + 1
    result = {"strategy": strategy.name, "params": strategy.params, "symbol": symbol, "quote": inst.quote, "base": inst.base,
            "start_cash": str(cash), "observations": len(tops), "qualified": sum(map(qualified, tops)),
            "data_digest": _data_digest(session, tops, cost, digest_cache, digest_key),
            "bars": len(decisions), "fills": len(fills), "nonfills": nonfills, "end": end,
            "balances": {k: str(v) for k, v in book.balances.items()}, "curve": curve,
            "decisions": decisions, "orders": orders, "postings": book.postings,
            "session": {"state": session.state, "events": session.events, "cursor": iso(session.cursor),
                        "running_at": session.running_at and iso(session.running_at), "skipped": session.skipped,
                        "subscriptions": list(session.closes.by_resolution), "bar_events": session.bar_events,
                        "reopenings": session.reopenings, "rule_snapshots": session.rule_snapshots}}
    if cost.zero_fee or cost.market_fees:
        result["effective_cost"] = cost.describe()
    if strategy.params.get("exit_venue_stop"):
        result["session"]["venue_stop"] = session.venue_stop_state()
        result["session"]["venue_stop_model"] = {1: "received-trade-stop-market/1", 2: "received-trade-trailing-stop-market/1",
                                                 3: "received-trade-marketable-stop-limit/1"}[strategy.params["exit_venue_stop"]]
    if cost.order_type == "limit":
        result["session"]["price_band_reference"] = {
            "status": "ESTIMATED", "basis": "FIRST_OBSERVED_TEHRAN_DAY_MID",
            "venue_reference_documented": False,
            "limitation": "The venue publishes no daily reference price or price band; the first observed midpoint may be wrong.",
        }
        result["limit_fill_diagnostics"] = {
            "trade_ids_available": False, "identical_prints_deduplicated": False,
            "suspected_identical_prints": sum(o.get("suspected_identical_prints", 0) for o in fills),
            "affected_fills": sum(o.get("suspected_identical_prints", 0) > 0 for o in fills),
            "identical_print_capacity_qty": str(sum((Decimal(o.get("identical_print_capacity_qty", "0")) for o in fills), Decimal(0))),
            "limitation": "Identical event-time/price/qty/aggressor prints have no venue IDs; counted, not removed. This is potential modeled fill capacity, not proven duplicate execution.",
        }
    return result


def _data_digest(session, tops, cost, cache, key):
    if cache is not None and key is not None and key in cache:
        return cache[key]
    value = digest([(iso(x.ts_avail), x.bid, x.ask, x.bid_qty, x.ask_qty, sorted(x.flags),
                     *((x.depth,) if cost.walk_depth else ())) for x in tops]
                   + ([("limit_trades", session.limit_trades)] if cost.order_type == "limit" else [])
                   + ([("stop_trades", session.venue_stop_trades)] if session.strategy.params.get("exit_venue_stop") else [])
                   + ([("obv_volume", [(d["t"], d["bar_known"]["volume_evidence"]["digest"]) for d in session.decisions])]
                      if session.observed_obv_volume else []))
    if cache is not None and key is not None:
        cache[key] = value
    return value


def _once(function):
    seen = {}

    def cached(*key):
        if key not in seen:
            seen[key] = function(*key)
        return seen[key]
    return cached


def _rules_by_vintage(db: MarketDB, svc):
    """Rules in force at a time, asking the store once per vintage instead of once per quote."""
    held = [None, None, None]  # from, until, rules

    def rules_for(t):
        if held[0] is None or t < held[0] or (held[1] is not None and t >= held[1]):
            until = db.next_rule_change(t)
            held[:] = [t, None if until is None else parse_ts(until), svc.load(t)[1]]
        return held[2]
    return rules_for


def paper(db: MarketDB, symbol: str, t0: datetime, t1: datetime, *, resolution: str = "15min", fast: int = 8,
          slow: int = 21, cash: Decimal = Decimal(1000), cost: CostModel = CostModel(), rules_mode: str = "point-in-time",
          store: str = "live", subscriptions=(), strategy_id="ema-trend", params=None, reference_symbol=None, outages=(), auxiliary_symbols=()) -> dict:
    """A replayable paper run plus matched baselines. Same inputs give the same run_id and outputs."""
    cost.assert_causal(t0)
    if rules_mode not in ("point-in-time", "today"):
        raise ValueError("rules_mode must be 'point-in-time' or 'today'")
    if any(not t0 <= start < end <= t1 for start, end in outages):
        raise ValueError("outage intervals must be inside the replay window")
    portal, svc = DataPortal(db, excluded=outages), RuleService(db)
    today = svc.load()[1]
    rules_for = (lambda t: today) if rules_mode == "today" else _rules_by_vintage(db, svc)
    portal.tops = _once(portal.tops)  # the hold-the-asset baseline replays the main market's quotes
    inst = portal.instrument(symbol)
    strategy = create_strategy(strategy_id, {"fast": fast, "slow": slow} if params is None and strategy_id == "ema-trend" else params)
    subscriptions = tuple(dict.fromkeys((resolution, *subscriptions, *getattr(strategy, "required_resolutions", ()))))
    reference_symbol = reference_symbol or getattr(strategy, "reference_symbol", None)
    digests = {}  # the baselines replay the main market's quotes: hash them once
    main = run(portal, rules_for, strategy, symbol, t0, t1, resolution, cash, cost, subscriptions, reference_symbol, auxiliary_symbols,
               digest_cache=digests)
    if main["qualified"] == 0:
        raise PaperDataUnavailable(f"no qualified {symbol} quotes between {iso(t0)} and {iso(t1)}")
    base_syms = {f"hold {inst.base}": symbol}
    if inst.quote == "TMN":
        base_syms["hold USDT"] = "USDTTMN"
    if inst.base != "BTC":
        base_syms["hold BTC"] = "BTC" + inst.quote
    baselines = {f"hold {inst.quote}": {"end": {"equity": str(cash), "net": "0"}, "fills": 0}}
    baseline_evidence = {}
    for name, s in base_syms.items():
        baseline = BuyAndHold()
        if "position_model" in strategy.params:
            baseline.params = {**baseline.params, "position_model": strategy.params["position_model"]}
        b = run(portal, rules_for, baseline, s, t0, t1, resolution, cash, cost, subscriptions, digest_cache=digests)
        # Keep raw-data and rule/spec-dependent results before reducing the baseline display.
        baseline_evidence[s] = digest(b)
        baselines[name] = {k: b[k] for k in ("symbol", "end", "fills", "nonfills")} if b["end"] else {"unavailable": f"no qualified {s} quotes"}

    # Headline numeraire: USDT-equivalent through a disclosed, non-executable valuation rate.
    fx = None
    if inst.quote == "TMN":
        u = portal.tops("USDTTMN", t0 - timedelta(days=1), t1)
        main["valuation"] = curve_valuation(inst.quote, main["curve"], t0, t1, u, rules_for)
        r0, r1 = main["valuation"]["start"], main["valuation"]["end"]
        if r0["rate"] and r1["rate"]:
            fx = {"pair": "USDTTMN", "start": r0["rate"], "start_time": r0["at"], "end": r1["rate"], "end_time": r1["at"],
                  "basis": "MID of last qualified quote; derived valuation rate, not executable"}
            for edge, rate in (("start", r0), ("end", r1)):
                fx[f"{edge}_age_seconds"] = rate["age_seconds"]
                fx[f"{edge}_status"] = rate["status"]
    for row in [main, *baselines.values()]:
        e = row.get("end")
        if not e:
            continue
        if inst.quote == "USDT":
            e["net_usdt_eq"] = e["net"]
        elif fx:
            e["net_usdt_eq"] = str((dec(e["equity"]) / dec(fx["end"]) - cash / dec(fx["start"])).quantize(Decimal("0.0001")))
    metadata = portal.metadata_at(symbol, t0)
    metadata_ref = None if metadata is None else {
        "version": metadata["version"], "valid_from": iso(metadata["valid_from"]),
        "valid_to": metadata["valid_to"] and iso(metadata["valid_to"]), "source": metadata["source"],
        "raw_digest": metadata["raw_digest"],
    }
    inputs = {"engine": LIMIT_ENGINE_VERSION if cost.order_type == "limit" else ENGINE_VERSION, "symbol": symbol, "from": iso(t0), "to": iso(t1), "resolution": resolution,
              "subscriptions": list(subscriptions), "params": main["params"],
              "strategy": strategy.name, "strategy_version": strategy.version, "config_hash": strategy.config_hash,
              "reference_symbol": reference_symbol,
              "cash": str(cash), "cost": cost.describe(), "rules_mode": rules_mode, "store": store,
              "data": main["data_digest"],
              "auxiliary_evidence": {"baselines": baseline_evidence, "fx": fx},
              "snapshots": digest([(d["t"], d["snapshot"]) for d in main["decisions"]]),
              "metadata": metadata_ref, "ruleset_version_now": svc.load()[0],
              "modeled_feed_outages": [(iso(start), iso(end)) for start, end in outages]}
    effective_auxiliary = sorted(set(auxiliary_symbols) | set(
        strategy.reference_symbols(inst) if hasattr(strategy, "reference_symbols") else ()
    ))
    if effective_auxiliary:
        inputs["auxiliary_symbols"] = effective_auxiliary
    if inst.quote == "TMN":
        inputs["valuation"] = {"model": "causal-fx-curve/1", "digest": digest(main["valuation"])}
    rank = ranking(main, baselines)
    out = {"run_id": digest(inputs)[:16], "mode": "PAPER", "inputs": inputs, "numeraire": "USDT-equivalent" if fx or inst.quote == "USDT" else inst.quote,
           "fx": fx, "result": main, "baselines": baselines, "ranking": rank,
           "warnings": warnings(main, store, rules_mode, portal, symbol, t0, cost)}
    if fx and "STALE_CLOSED" in (fx["start_status"], fx["end_status"]):
        out["warnings"].append("USDT/IRT was closed at a valuation boundary: the FX factor is STALE_CLOSED (last pre-closure mid).")
    if fx and "STALE" in (fx["start_status"], fx["end_status"]):
        out["warnings"].append(
            "USDT/IRT FX factor is STALE at an open-market valuation boundary "
            f"(start age {fx['start_age_seconds']:g}s; end age {fx['end_age_seconds']:g}s). "
            "USDT-equivalent results and ranking use the last known MID, not a current price.")
    if inst.quote == "TMN" and fx is None:
        out["warnings"].append("USDT-equivalent unavailable: no point-in-time FX valuation at the window start/end.")
    out["outputs_digest"] = digest({k: out[k] for k in ("result", "baselines", "ranking", "fx")})[:16]
    return out


def ranking(main, baselines, main_name="strategy"):
    """Matched ranking view; zero-trade results remain visible but are not active strategies."""
    rows = []
    for name, record in {main_name: main, **baselines}.items():
        end = record.get("end")
        if not end:
            rows.append({"name": name, "status": "UNAVAILABLE", "reason": record.get("unavailable")})
            continue
        fills = record.get("fills", 0)
        rows.append({"name": name, "status": "AVAILABLE", "fills": fills,
                     "classification": "ACTIVE" if fills else "ABSTAINER",
                     "net_quote": end["net"], "quote": main["quote"],
                     "net_usdt_eq": end.get("net_usdt_eq")})
    active = [row.copy() for row in rows
              if row.get("classification") == "ACTIVE" and row.get("net_usdt_eq") is not None]
    active.sort(key=lambda row: (Decimal(row["net_usdt_eq"]), row["name"]), reverse=True)
    for i, row in enumerate(active, 1):
        row["rank"] = i
    return {"headline": "USDT-equivalent", "active": active,
            "abstainers": [row for row in rows if row.get("classification") == "ABSTAINER"], "all": rows,
            "note": "Zero-trade runs are retained as abstainers and excluded from active-trading rank."}


def warnings(main, store, rules_mode, portal, symbol, t0, cost) -> list[str]:
    """Retain deterministic artifact warnings, preserving historical market-run identities."""
    w = []
    if store == "demo":
        w.append("DEMO data: synthetic quotes. Not evidence; can never reach a gate report.")
    if rules_mode == "today":
        w.append("Re-run under TODAY's rules, not the rules known at each decision.")
    metadata = portal.metadata_at(symbol, t0)
    if metadata is None:
        w.append("Public instrument metadata was unavailable at the window start; fees, flags and capacity remain UNKNOWN.")
    else:
        # The venue has served these under both spellings; either one makes the fact known.
        missing = [camel for camel, snake in (("isZeroFee", "is_zero_fee"), ("isMarketTypeEnable", "is_market_type_enable"))
                   if camel not in metadata["raw"] and snake not in metadata["raw"]]
        if missing:
            w.append("Historical public metadata leaves " + ", ".join(missing) + " UNKNOWN; current values were not backfilled.")
    spec = portal.spec_at(symbol, t0)
    if spec == Spec():
        w.append("Precision and minimums unknown at the start of the window; not enforced.")
    else:
        missing_constraints = [label for label, value in (
            ("quantity precision", spec.qty_decimals), ("minimum quantity", spec.min_qty),
            ("minimum notional", spec.min_notional),
        ) if value is None]
        if missing_constraints:
            w.append("Historical order constraints unknown at window start: "
                     + ", ".join(missing_constraints) + "; not enforced.")
    compacted = portal.db.c.execute("SELECT detail FROM quality_events WHERE flag='COMPACTED' AND instrument_id IS NULL "
                                    "AND substr(detail, 8, 27) > ? ORDER BY rowid DESC LIMIT 1", (iso(t0),)).fetchone()
    if compacted:
        w.append(f"Quotes in this window were compacted ({compacted[0]}); intra-bucket quote changes are gone. Raw archive keeps them.")
    if main["fills"] < 30:
        w.append(f"Only {main['fills']} fills: far too few to claim anything about this strategy.")
    if cost.order_type == "limit":
        w.append("Price-band reference ESTIMATED from the first observed Tehran-day midpoint; Wallex does not publish a daily reference price or band.")
    effective = main.get("effective_cost", cost.describe())
    w.append(f"Modeled fee rate {Decimal(effective['fee_rate']) * 100}% per side; fee currency is an assumption. Confirm the account and pair fee.")
    if main.get("params", {}).get("exit_venue_stop") == 3:
        w.append("Paper stop-limit: a received trade triggers protection. Only later displayed bids at or above the limit supply fills. Resting queue and venue execution are unverified.")
    elif main.get("params", {}).get("exit_venue_stop") == 2:
        w.append("Trailing paper stop-market: received trades raise the high-water mark and trigger the exit. The modeled delay and displayed quotes govern fills. No venue order is placed.")
    elif main.get("params", {}).get("exit_venue_stop"):
        w.append("Fixed paper stop-market: received public trades trigger the exit; observed quotes supply fills. Gaps and insufficient depth can delay or prevent the exit; no venue order is placed.")
    if main["strategy"] in ("trend-pullback","adaptive-channel"):
        w.append("Compound paper policy: entry spread and displayed top-depth participation are checked at decision and fill; no queue or full-depth fill model. Baselines retain their original unconstrained execution model.")
        w.append("Stops and the session drawdown lock are evaluated at closed-bar decisions; gaps, minimums or insufficient displayed depth can prevent an exit or exceed the risk budget. No venue stop order or funded authority.")
    return w
