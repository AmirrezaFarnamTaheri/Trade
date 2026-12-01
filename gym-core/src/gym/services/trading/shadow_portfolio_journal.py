"""Prospective reference portfolio paper account. All market connections are read-only."""

from __future__ import annotations

import hashlib
import json
from contextlib import closing
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal, localcontext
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
from ...domain.strategy import digest as data_digest
from .._journal_lock import append_jsonl, journal_lock
from .reproducibility import compute_reproducibility_manifest
from .shadow_operations import ShadowOperations, policy_rollover_tz

JOURNAL = "allocation/reference-portfolio-journal.jsonl"
POLICY_JOURNAL = "allocation/reference-portfolio-policy-journal.jsonl"
ENGINE = "REFERENCE_SPOT_V1"
POLICY_ENGINE = "REFERENCE_SPOT_POLICY_SHADOW"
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


def checked(path, digest, *, engine=ENGINE, cohort_id=None, policy_sha=None):
    rows, corrupt = read_jsonl_records(path)
    identity = (engine, digest, cohort_id or cohort(digest), "DISARMED")
    keys = ("engine", "engine_digest", "cohort_id", "executor_state")
    if corrupt or any(tuple(row.get(k) for k in keys) != identity for row in rows):
        raise ValueError("invalid reference portfolio journal or mixed cohort")
    if policy_sha is not None and any(row.get("owner_policy_sha256") != policy_sha for row in rows):
        raise ValueError("shadow journal policy digest mismatch")
    slots = [row["slot_key"] for row in rows]
    if slots != sorted(set(slots)):
        raise ValueError("duplicate or unordered reference portfolio slots")
    return rows


def quote_snapshot(con, now, *, allowed_venues=("wallex", "nobitex")):
    if not allowed_venues or set(allowed_venues) - {"wallex", "nobitex"}:
        raise ValueError("unsupported shadow quote venue")
    stamp = iso(now)
    result = {}
    for sym in BASE_13_SYMBOLS:
        rows = {}
        if "wallex" in allowed_venues:
            rows["wallex"] = con.execute(
                "SELECT ts_avail,ts_event,bid,ask,bid_qty,ask_qty,flags FROM book_top "
                "WHERE instrument_id=? AND ts_avail<=? ORDER BY ts_avail DESC LIMIT 1",
                ("wallex:" + sym, stamp),
            ).fetchone()
        if "nobitex" in allowed_venues:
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
            (now - parse_ts(q[k])).total_seconds() for k in ("ts_avail", "ts_event") if q[k] is not None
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


def live_decision_snapshot(ledger, goal, marks, quotes, now, policy, rules, owner_policy=None, *,
                           venue="wallex", operations=None):
    from ...domain.rebalance_planner import (
        AccountHoldings,
        DecisionSnapshot,
        ExecutionConstraints,
        MarketQuoteSnapshot,
    )

    books = {}
    for symbol, mark in marks.items():
        q = quotes[symbol][venue]
        age = (
            max(
                int((now - parse_ts(q[k])).total_seconds() * 1000)
                for k in ("ts_event", "ts_avail") if q[k] is not None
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
                venue,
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

        constraints = apply_owner_policy(
            constraints, owner_policy, rules, ledger.fills, now, max_age_ms=2000,
            admitted_orders_today=None if operations is None else operations.admitted_orders_today,
        )
    if goal:
        targets = cap_slot_metals(targets, ledger, books, constraints, nav)
    return DecisionSnapshot(
        now, AccountHoldings(ledger.cash, ledger.units), books, targets, constraints
    )


def settle(ledger, goal, marks, quotes, now, policy, rules):
    return _settle_slot(ledger, goal, marks, quotes, now, policy, rules)[:2]


def _settle_slot(ledger, goal, marks, quotes, now, policy, rules, *, owner_policy=None, operations=None, venue="wallex"):
    from .portfolio_engine import plan_rebalance, settle_paper_plan

    plan = plan_rebalance(live_decision_snapshot(
        ledger, goal, marks, quotes, now, policy, rules, owner_policy, venue=venue, operations=operations,
    ))
    fills = settle_paper_plan(ledger, plan)
    if operations is not None:
        with localcontext() as exact:
            exact.prec = 128
            operations = operations.admitted_and_filled(plan, fills)
    remaining = {s: str(q - ledger.units.get(s, ZERO)) for s, q in goal.items()}
    return remaining, [
        {"symbol": s.symbol, "reason": s.reason, "target_weight":str(s.target_weight), "quantity":str(s.intended_quantity)} for s in plan.trace
    ], operations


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


def slot_data(root, slot, now, prev, *, owner_policy=None):
    policy, ledger = balances(prev)
    venue = owner_policy["venue"] if owner_policy is not None else "wallex"
    allowed_venues = (venue,) if owner_policy is not None else ("wallex", "nobitex")
    operations = ShadowOperations.restore(prev, owner_policy, now) if owner_policy is not None else None
    marks = {s: Decimal(v) for s, v in prev.get("marks", {}).items()}
    venue_uri = (root / "multi_venue_quotes.sqlite3").resolve().as_uri() + "?mode=ro"
    with closing(open_readonly_market_db(root / "market.db")) as con:
        if "nobitex" in allowed_venues:
            con.execute("ATTACH DATABASE ? AS venue", (venue_uri,))
        with readonly_snapshot(con):
            if "nobitex" in allowed_venues:
                con.execute(
                    "SELECT (SELECT count(*) FROM main.sqlite_schema),(SELECT count(*) FROM venue.sqlite_schema)"
                ).fetchone()
            quotes = quote_snapshot(con, now, allowed_venues=allowed_venues)
            rules = lot_rules(con, now)
            if slot.hour == 0:
                weights, goal = new_decision(con, slot, marks, ledger, policy)
            elif prev.get("decision_day") == slot.date().isoformat():
                weights = prev["target_weights"]
                goal = {s: Decimal(q) for s, q in prev["target_units"].items()}
            else:
                weights, goal = {}, {}
    for s, venues in quotes.items():
        q = venues[venue]
        if q["fresh"]:
            marks[s] = (Decimal(str(q["bid"])) + Decimal(str(q["ask"]))) / 2
    before = ledger.units.copy()
    residual, trace, operations = _settle_slot(
        ledger, goal, marks, quotes, now, policy, rules,
        owner_policy=owner_policy, operations=operations, venue=venue,
    )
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
            if quotes[s][venue]["fresh"]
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
                venue=venue,
                price=f.price,
                gross_units=f.gross_qty,
                fee=f.fee_amount,
                fee_asset=f.fee_asset,
            )
            for f in ledger.fills
        ],
        **({"operations": operations.receipt()} if operations is not None else {}),
    )


def _load_shadow_owner_policy(root, policy_path):
    from ..arm_preflight import validate_policy

    path = Path(policy_path) if policy_path is not None else root / "arm-policy.json"
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        if policy_path is not None or (root / POLICY_JOURNAL).exists():
            raise
        return None, None
    policy = json.loads(raw)
    if not isinstance(policy, dict):
        raise ValueError("invalid shadow owner policy")
    problems = validate_policy({key: value for key, value in policy.items() if key != "rollover_tz"})
    if problems or policy.get("quote_asset") != "USDT":
        raise ValueError("shadow reference requires a valid Wallex USDT owner policy")
    policy_rollover_tz(policy)
    return policy, raw


def _manifest(entries, artifact_receipts=None):
    package = Path(__file__).resolve().parents[2]
    return compute_reproducibility_manifest(
        package, entries, lockfile=package.parents[1] / "uv.lock",
        artifact_receipts=artifact_receipts,
    )


def _journal_identity(root, owner_policy, policy_bytes):
    if owner_policy is None:
        fingerprint = engine_digest()
        return root / JOURNAL, ENGINE, fingerprint, cohort(fingerprint), None
    policy_sha = hashlib.sha256(policy_bytes).hexdigest()
    manifest = _manifest(
        ("gym.services.trading.shadow_portfolio_journal",),
        {"owner_policy_sha256": policy_sha},
    )
    fingerprint = manifest["manifest_sha256"]
    cohort_id = data_digest([POLICY_ENGINE, fingerprint, "1000", owner_policy["venue"], "6h"])
    return root / POLICY_JOURNAL, POLICY_ENGINE, fingerprint, cohort_id, policy_sha


def record(root, now=None, *, policy_path=None):
    owner_policy, pinned = _load_shadow_owner_policy(root, policy_path)
    path, engine, digest, cohort_id, policy_sha = _journal_identity(root, owner_policy, pinned)
    with journal_lock(path):
        now = now or datetime.now(UTC)
        if now.utcoffset() is None:
            raise ValueError("shadow slot time must include a timezone")
        now = now.astimezone(UTC)
        rows = checked(path, digest, engine=engine, cohort_id=cohort_id, policy_sha=policy_sha)
        slot = now.replace(hour=now.hour // 6 * 6, minute=0, second=0, microsecond=0)
        if not rows:
            key = iso(now)
            payload = dict(event="ENROLLMENT", nav=CASH, cash=CASH, units={}, fills=[])
            if owner_policy is not None:
                payload["operations"] = ShadowOperations.restore({}, owner_policy, now).receipt()
        elif now - slot >= timedelta(minutes=5) or iso(slot) <= rows[-1]["slot_key"]:
            return {"status": "WAITING_FOR_NEXT_SLOT"}
        else:
            key = iso(slot)
            payload = dict(event="SLOT", **slot_data(root, slot, now, rows[-1], owner_policy=owner_policy))
        if policy_sha is not None:
            payload["owner_policy_sha256"] = policy_sha
        row = dict(
            engine=engine,
            engine_digest=digest,
            cohort_id=cohort_id,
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
            "cohort_id": cohort_id,
        }


def score(root, *, policy_path=None):
    owner_policy, pinned = _load_shadow_owner_policy(root, policy_path)
    path, engine, digest, cohort_id, policy_sha = _journal_identity(root, owner_policy, pinned)
    with journal_lock(path):
        rows = checked(path, digest, engine=engine, cohort_id=cohort_id, policy_sha=policy_sha)
    nav = [Decimal(str(row["nav"])) for row in rows]
    peak, drawdown = CASH, ZERO
    for value in nav:
        peak = max(peak, value)
        drawdown = max(drawdown, 1 - value / peak)
    return dict(
        status="CLEAN_SINGLE_COHORT" if rows else "EMPTY",
        cohort_id=cohort_id,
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
    owner_policy, policy_bytes = _load_shadow_owner_policy(root, policy_path)
    if owner_policy is None:
        raise ValueError("owner policy required for a reference portfolio ticket preview")
    path, engine, digest, cohort_id, policy_sha = _journal_identity(root, owner_policy, policy_bytes)
    with journal_lock(path):
        rows = checked(path, digest, engine=engine, cohort_id=cohort_id, policy_sha=policy_sha)
    prev = rows[-1] if rows else {}
    policy,ledger = balances(prev)
    venue = owner_policy["venue"]
    marks = {s:Decimal(v) for s,v in prev.get("marks",{}).items()}
    slot = now.replace(hour=0,minute=0,second=0,microsecond=0)
    with closing(open_readonly_market_db(root/"market.db")) as con, readonly_snapshot(con):
        quotes = quote_snapshot(con, now, allowed_venues=(venue,))
        rules = lot_rules(con, now)
        if prev.get("decision_day") == slot.date().isoformat():
            goal = {s: Decimal(v) for s, v in prev["target_units"].items()}
        else:
            _, goal = new_decision(con, slot, marks, ledger, policy)
    operations = ShadowOperations.restore(prev, owner_policy, now)
    snap = live_decision_snapshot(
        ledger, goal, marks, quotes, now, policy, rules, owner_policy, venue=venue, operations=operations,
    )
    plan = plan_rebalance(snap)
    manifest = _manifest(
        ("gym.services.trading.shadow_portfolio_journal", "gym.services.arm_preflight"),
        {"owner_policy_sha256": policy_sha,
         "lot_rules_sha256": data_digest({symbol: asdict(rule) for symbol, rule in rules.items()}),
         "market_quotes_sha256": data_digest(quotes)},
    )
    return dict(mode="DRY_RUN",funded_authority=False,order_submitted=False,
                policy_sha256=policy_sha, reproducibility_manifest=manifest,
                observed_at=iso(now), eligibility=ticket_feasibility(root, now=now, policy_bytes=policy_bytes),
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
