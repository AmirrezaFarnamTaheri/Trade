"""Prospective reference portfolio paper account. All market connections are read-only."""

from __future__ import annotations

import hashlib
import json
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from ...adapters.candle_reader import load_keyed_candles, open_readonly_market_db
from ...adapters.snapshot_io import read_jsonl_records, readonly_snapshot
from ...domain.model import iso, parse_ts
from ...domain.multi_asset_research import BASE_13_SYMBOLS
from ...domain.paper_ledger import SelfFinancingLedger
from ...domain.portfolio_policy import build_target_provider, reference_allocation
from ...domain.promoted_strategies import (
    SlowCorePolicy,
    cap_portfolio_metals,
)
from .._journal_lock import append_jsonl, journal_lock

JOURNAL = "allocation/reference-portfolio-journal.jsonl"
ENGINE = "REFERENCE_SPOT_V1"
ZERO = Decimal(0)
CASH = Decimal(1000)


def engine_digest():
    root = Path(__file__).resolve().parents[2]
    files = sorted((root / "domain").glob("*.py")) + [
        root / name
        for name in (
            "adapters/candle_reader.py",
            "services/promoted_portfolio.py",
            "domain/execution_schedule.py",
            "services/shadow_portfolio_journal.py",
            "services/portfolio_engine.py",
        )
    ]
    h = hashlib.sha256()
    files.extend(sorted((root / "services/trading").glob("*.py")))
    for path in files:
        h.update(
            path.relative_to(root).as_posix().encode()
            + b"\0"
            + path.read_bytes().replace(b"\r\n", b"\n")
            + b"\0"
        )
    return h.hexdigest()


def cohort(digest):
    return hashlib.sha256(f"{ENGINE}/{digest}/1000/wallex/6h".encode()).hexdigest()


def checked(path, digest):
    rows, corrupt = read_jsonl_records(path)
    identity = (ENGINE, digest, cohort(digest), "DISARMED")
    keys = ("engine", "engine_digest", "cohort_id", "executor_state")
    if corrupt or any(tuple(row.get(k) for k in keys) != identity for row in rows):
        raise ValueError("invalid reference portfolio journal or mixed cohort")
    slots = [row["slot_key"] for row in rows]
    if slots != sorted(set(slots)):
        raise ValueError("duplicate or unordered reference portfolio slots")
    return rows


def quote_snapshot(con, now):
    stamp = iso(now)
    result = {}
    for sym in BASE_13_SYMBOLS:
        rows = {}
        rows["wallex"] = con.execute(
            "SELECT ts_avail,ts_event,bid,ask,bid_qty,ask_qty,flags FROM book_top "
            "WHERE instrument_id=? AND ts_avail<=? ORDER BY ts_avail DESC LIMIT 1",
            ("wallex:" + sym, stamp),
        ).fetchone()
        rows["nobitex"] = con.execute(
            "SELECT ts_avail,ts_event,bid,ask,bid_qty,ask_qty,0 FROM venue.venue_quotes "
            "WHERE venue='nobitex' AND symbol=? AND ts_avail<=? ORDER BY ts_avail DESC,id DESC LIMIT 1",
            (sym, stamp),
        ).fetchone()
        result[sym] = {v: validate_quote(r, now) for v, r in rows.items()}
    return result


def validate_quote(row, now, *, max_age_seconds=30):
    if row is None:
        return {"fresh": False, "reason": "missing"}
    q = dict(
        zip(
            ("ts_avail", "ts_event", "bid", "ask", "bid_qty", "ask_qty", "flags"),
            row,
            strict=True,
        )
    )
    q["fresh"] = False
    try:
        ages = [
            (now - parse_ts(q[k])).total_seconds() for k in ("ts_avail", "ts_event")
        ]
        bid, ask, bq, aq = (
            Decimal(str(q[k])) for k in ("bid", "ask", "bid_qty", "ask_qty")
        )
        q["fresh"] = (
            all(x.is_finite() for x in (bid, ask, bq, aq))
            and 0 < bid < ask
            and min(bq, aq) > 0
            and min(ages) >= 0
            and max(ages) <= max_age_seconds
            and not q["flags"]
        )
    except (TypeError, ValueError, ArithmeticError):
        pass
    return q


def balances(prev):
    policy = SlowCorePolicy()
    ledger = SelfFinancingLedger(CASH, fee_rate=Decimal(str(policy.leg_fee_rate)))
    ledger.cash = Decimal(prev.get("cash", str(CASH)))
    ledger.units = {s: Decimal(v) for s, v in prev.get("units", {}).items()}
    return policy, ledger


def lot_rules(con, now):
    from ...domain.rebalance_planner import LotRule

    rules = {}
    for symbol in BASE_13_SYMBOLS:
        row = con.execute(
            "SELECT spec FROM instrument_specs WHERE instrument_id=? AND valid_from<=? "
            "AND (valid_to IS NULL OR valid_to>?) ORDER BY valid_from DESC LIMIT 1",
            ("wallex:" + symbol, iso(now), iso(now)),
        ).fetchone()
        spec = json.loads(row[0]) if row else {}
        if all(k in spec for k in ("stepSize", "minQty", "minNotional")):
            rules[symbol] = LotRule(
                int(spec["stepSize"]),
                Decimal(spec["minQty"]),
                Decimal(spec["minNotional"]),
            )
    return rules


def cap_slot_metals(targets, ledger, books, limits, nav):
    if not nav:
        return targets
    metals = ("XAUTUSDT", "PAXGUSDT")
    current = {
        s: float(ledger.units.get(s, ZERO) * books[s].mark / nav)
        for s in metals if s in books
    }
    sellable = {
        s: float((books[s].bid_qty or ZERO) * books[s].bid / nav)
        for s in metals
        if s in books and s in limits.allowlist and s in limits.rules
        and books[s].reason(limits.max_age_ms) is None
    }
    weights = {s: float(w) if s in metals else w for s, w in targets.items()}
    return cap_portfolio_metals(
        weights, current, float(limits.fee_rate), float(limits.min_trade_notional / nav),
        sellable,
    )


def live_decision_snapshot(ledger, goal, marks, quotes, now, policy, rules, owner_policy=None):
    from ...domain.rebalance_planner import (
        AccountHoldings,
        DecisionSnapshot,
        ExecutionConstraints,
        MarketQuoteSnapshot,
    )

    books = {}
    for symbol, mark in marks.items():
        q = quotes[symbol]["wallex"]
        age = (
            max(
                int((now - parse_ts(q[k])).total_seconds() * 1000)
                for k in ("ts_event", "ts_avail")
            )
            if q["fresh"]
            else None
        )
        books[symbol] = (
            MarketQuoteSnapshot(
                mark,
                q.get("bid"),
                q.get("ask"),
                q.get("bid_qty"),
                q.get("ask_qty"),
                age,
                "wallex",
                q["fresh"],
            )
            if q["fresh"]
            else MarketQuoteSnapshot(mark, executable=False)
        )
    nav = ledger.mark_nav(marks)
    # Ineligible holdings without a daily instruction remain in the valuation portfolio.
    targets = {
        s: goal.get(s, ledger.units.get(s, ZERO)) * mark / nav
        for s, mark in marks.items()
    }
    constraints = ExecutionConstraints(
        frozenset(goal),
        "USDT",
        ledger.fee_rate,
        fee_mode="received" if ledger.fee_in_received_asset else "quote",
        rules=rules,
        max_age_ms=30000,
        reuse_sale_proceeds=owner_policy is None,
        max_gross_weight=Decimal(str(policy.max_gross_weight)),
    )
    if owner_policy is not None:
        from .portfolio_engine import apply_owner_policy

        constraints = apply_owner_policy(constraints, owner_policy, rules, ledger.fills, now, max_age_ms=2000)
    if goal:
        targets = cap_slot_metals(targets, ledger, books, constraints, nav)
    return DecisionSnapshot(
        now, AccountHoldings(ledger.cash, ledger.units), books, targets, constraints
    )


def settle(ledger, goal, marks, quotes, now, policy, rules):
    from .portfolio_engine import plan_rebalance, settle_paper_plan

    plan = plan_rebalance(live_decision_snapshot(ledger,goal,marks,quotes,now,policy,rules))
    settle_paper_plan(ledger, plan)
    remaining = {s: str(q - ledger.units.get(s, ZERO)) for s, q in goal.items()}
    return remaining, [
        {"symbol": s.symbol, "reason": s.reason, "target_weight":str(s.target_weight), "quantity":str(s.intended_quantity)} for s in plan.trace
    ]


def new_decision(con, slot, marks, ledger, policy):
    panel = {s: load_keyed_candles(con, s, "1d", as_of=slot) for s in BASE_13_SYMBOLS}
    eligible = {
        s
        for s, bars in panel.items()
        if bars and bars[-1].ts_avail == slot and bars[-1].entry_eligible
    }
    marks.update({s: Decimal(str(bars[-1].close)) for s, bars in panel.items() if bars})
    if not eligible:
        return {}, {}
    nav = ledger.mark_nav(marks)
    current = dict(
        zip(
            BASE_13_SYMBOLS, ledger.current_weights(BASE_13_SYMBOLS, marks), strict=True
        )
    )
    weights = reference_allocation(
        build_target_provider(panel, [slot], policy), slot, current, policy,
        float(ledger.min_trade_notional / nav),
    )
    return weights, {
        s: nav * Decimal(str(weights.get(s, 0))) / marks[s] for s in sorted(eligible)
    }


def slot_data(root, slot, now, prev):
    policy, ledger = balances(prev)
    marks = {s: Decimal(v) for s, v in prev.get("marks", {}).items()}
    venue_uri = (root / "multi_venue_quotes.sqlite3").resolve().as_uri() + "?mode=ro"
    with closing(open_readonly_market_db(root / "market.db")) as con:
        con.execute("ATTACH DATABASE ? AS venue", (venue_uri,))
        with readonly_snapshot(con):
            con.execute(
                "SELECT (SELECT count(*) FROM main.sqlite_schema),(SELECT count(*) FROM venue.sqlite_schema)"
            ).fetchone()
            quotes = quote_snapshot(con, now)
            rules = lot_rules(con, now)
            if slot.hour == 0:
                weights, goal = new_decision(con, slot, marks, ledger, policy)
            elif prev.get("decision_day") == slot.date().isoformat():
                weights = prev["target_weights"]
                goal = {s: Decimal(q) for s, q in prev["target_units"].items()}
            else:
                weights, goal = {}, {}
    for s, venues in quotes.items():
        q = venues["wallex"]
        if q["fresh"]:
            marks[s] = (Decimal(str(q["bid"])) + Decimal(str(q["ask"]))) / 2
    before = ledger.units.copy()
    residual, trace = settle(ledger, goal, marks, quotes, now, policy, rules)
    return dict(
        decision_day=slot.date().isoformat(),
        target_weights=weights,
        target_units=goal,
        quotes=quotes,
        marks=marks,
        cash=ledger.cash,
        units=ledger.units,
        nav=ledger.mark_nav(marks),
        residual_units=residual,
        decision_trace=trace,
        mark_quality={
            s: "EXECUTABLE_BID_ASK"
            if quotes[s]["wallex"]["fresh"]
            else "VALUATION_ONLY_STALE"
            for s in marks
        },
        net_filled_units={
            s: ledger.units.get(s, ZERO) - before.get(s, ZERO) for s in goal
        },
        fills=[
            dict(
                symbol=f.symbol,
                side=f.side,
                venue="wallex",
                price=f.price,
                gross_units=f.gross_qty,
                fee=f.fee_amount,
                fee_asset=f.fee_asset,
            )
            for f in ledger.fills
        ],
    )


def record(root, now=None):
    path = root / JOURNAL
    digest = engine_digest()
    with journal_lock(path):
        now = now or datetime.now(UTC)
        rows = checked(path, digest)
        slot = now.replace(hour=now.hour // 6 * 6, minute=0, second=0, microsecond=0)
        if not rows:
            key = iso(now)
            payload = dict(event="ENROLLMENT", nav=CASH, cash=CASH, units={}, fills=[])
        elif now - slot >= timedelta(minutes=5) or iso(slot) <= rows[-1]["slot_key"]:
            return {"status": "WAITING_FOR_NEXT_SLOT"}
        else:
            key = iso(slot)
            payload = dict(event="SLOT", **slot_data(root, slot, now, rows[-1]))
        row = dict(
            engine=ENGINE,
            engine_digest=digest,
            cohort_id=cohort(digest),
            executor_state="DISARMED",
            funded_authority_usdt=0,
            slot_key=key,
            recorded_at=iso(now),
            **payload,
        )
        append_jsonl(
            path, json.dumps(row, default=str, sort_keys=True, allow_nan=False)
        )
        return {
            "status": payload["event"],
            "slot_key": key,
            "cohort_id": cohort(digest),
        }


def score(root):
    path = root / JOURNAL
    digest = engine_digest()
    with journal_lock(path):
        rows = checked(path, digest)
    nav = [Decimal(str(row["nav"])) for row in rows]
    peak, drawdown = CASH, ZERO
    for value in nav:
        peak = max(peak, value)
        drawdown = max(drawdown, 1 - value / peak)
    return dict(
        status="CLEAN_SINGLE_COHORT" if rows else "EMPTY",
        cohort_id=cohort(digest),
        slots=sum(r["event"] == "SLOT" for r in rows),
        fills=sum(len(r["fills"]) for r in rows),
        nav=str(nav[-1]) if nav else None,
        max_drawdown_pct=float(100 * drawdown),
        return_pct=float(100 * (nav[-1] / CASH - 1)) if nav else None,
    )


def preview_current_plan(root, *, policy_path=None):
    """Read the current daily decision, apply an owner envelope, and preview without appending."""
    from ..arm_preflight import ticket_feasibility
    from .portfolio_engine import plan_rebalance
    from .ticket_bridge import plan_to_ticket_previews

    now = datetime.now(UTC)
    path = root/JOURNAL
    with journal_lock(path):
        rows = checked(path,engine_digest())
    prev = rows[-1] if rows else {}
    policy_bytes = (policy_path if policy_path is not None else root/"arm-policy.json").read_bytes()
    owner_policy = json.loads(policy_bytes)
    policy,ledger = balances(prev)
    marks = {s:Decimal(v) for s,v in prev.get("marks",{}).items()}
    slot = now.replace(hour=0,minute=0,second=0,microsecond=0)
    venue_uri = (root/"multi_venue_quotes.sqlite3").resolve().as_uri()+"?mode=ro"
    with closing(open_readonly_market_db(root/"market.db")) as con:
        con.execute("ATTACH DATABASE ? AS venue",(venue_uri,))
        with readonly_snapshot(con):
            con.execute("SELECT (SELECT count(*) FROM main.sqlite_schema),(SELECT count(*) FROM venue.sqlite_schema)").fetchone()
            quotes = quote_snapshot(con,now)
            rules = lot_rules(con,now)
            if prev.get("decision_day")==slot.date().isoformat():
                goal = {s:Decimal(v) for s,v in prev["target_units"].items()}
            else:
                _,goal = new_decision(con,slot,marks,ledger,policy)
    snap = live_decision_snapshot(ledger,goal,marks,quotes,now,policy,rules,owner_policy)
    plan = plan_rebalance(snap)
    return dict(mode="DRY_RUN",funded_authority=False,order_submitted=False,
                policy_sha256=hashlib.sha256(policy_bytes).hexdigest(),
                observed_at=iso(now), eligibility=ticket_feasibility(root, policy_path=policy_path, now=now),
                tickets=plan_to_ticket_previews(plan,snap.quotes),
                skipped=[dict(symbol=i.symbol,reason=i.reason.value) for i in plan.skipped])


def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Record or score the local reference portfolio forward paper account"
    )
    parser.add_argument("action", choices=("record", "score"))
    parser.add_argument(
        "--root",
        required=True,
        type=Path,
        help="live or demo store containing market.db",
    )
    args = parser.parse_args()
    result = record(args.root) if args.action == "record" else score(args.root)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
