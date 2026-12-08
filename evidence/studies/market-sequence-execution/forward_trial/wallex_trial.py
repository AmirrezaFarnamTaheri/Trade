"""Replay the four weekly paper arms against recorded, as-of Wallex inputs."""

import argparse
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np
from binance_bars import SYMBOLS
from gym.adapters.candle_reader import load_keyed_candles, open_readonly_market_db
from gym.domain.model import iso, parse_ts
from gym.domain.paper_ledger import SelfFinancingLedger
from gym.domain.rebalance_planner import ExecutionConstraints, MarketQuoteSnapshot
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.governance.trial_design import monday_utc_boundary
from gym.services.trading.portfolio_engine import settle_paper_plan
from gym.services.trading.shadow_portfolio_journal import lot_rules
from low_turnover import policies
from receipts import digest
from strategy_features import forward_scores

from .preflight import ARMS, BAND, desired_weight, paper_plan
from .register import freeze

FEE = Decimal("0.002")
FEE_SOURCE = "https://api-docs.wallex.ir/"
INITIAL = Decimal(100)
HISTORY_DAYS = 365
DELAY = timedelta(minutes=5)
FILL_WINDOW = timedelta(seconds=120)
WEEK = timedelta(days=7)


def declaration():
    here = Path(__file__).parent
    sources = (
        Path(__file__),
        here / "preflight.py",
        here / "register.py",
        here.parent / "low_turnover.py",
        here.parent / "strategy_features.py",
    )
    return {
        "schema": "weekly-paper-protocol/1",
        "venue": "wallex_spot",
        "schedule": "WEEKLY_MONDAY_UTC",
        "symbols": list(SYMBOLS),
        "arms": list(ARMS),
        "per_asset_start_usdt": str(INITIAL),
        "rebalance_band": str(BAND),
        "paper_fee_rate": str(FEE),
        "paper_fee_source": FEE_SOURCE,
        "paper_fee_basis": "documented account-fee example; no account rate was observed",
        "signal_history_days": HISTORY_DAYS,
        "fill_delay_seconds": int(DELAY.total_seconds()),
        "fill_window_seconds": int(FILL_WINDOW.total_seconds()),
        "fill_model": "marketable order at first usable recorded bid/ask; size capped by observed top",
        "code_sha256": {file.name: digest(file) for file in sources},
    }


def signal_context(con, symbol, slot):
    start = slot - timedelta(days=HISTORY_DAYS)
    bars = load_keyed_candles(
        con, symbol, "1d", as_of=slot, since_iso=iso(start), knowledge_as_of=slot
    )
    # Keep a complete UTC day grid so a missing bar cannot shift a lag.
    by_day = {bar.ts_start: float(bar.close) for bar in bars}
    time = np.arange(int(start.timestamp()), int(slot.timestamp()) + 1, 86400)
    recent = np.r_[
        np.nan,
        [by_day.get(datetime.fromtimestamp(int(t), UTC), np.nan) for t in time[:-1]],
    ]
    if not np.all(np.isfinite(recent[-181:]) & (recent[-181:] > 0)):
        return None
    targets, _ = policies({"time": time, "recent": recent})
    names = ("weekly_buffer", "weekly_consensus", "monthly_volatility")
    experts = [0.0, *(float(forward_scores(targets[name])[-1]) for name in names)]
    return Decimal(str(recent[-1])), experts


def capture_quote(con, symbol, slot):
    start = slot + DELAY
    records = con.execute(
        """SELECT ts_avail, bid, ask, bid_qty, ask_qty FROM book_top
        WHERE instrument_id=? AND ts_avail>=? AND ts_avail<=?
        AND ts_event<=ts_avail ORDER BY ts_avail, rowid LIMIT 500""",
        ("wallex:" + symbol, iso(start), iso(start + FILL_WINDOW)),
    )
    for available, *raw in records:
        if None in raw:
            continue
        bid, ask, bid_qty, ask_qty = map(Decimal, raw)
        if (
            all(
                value.is_finite() and value > 0
                for value in (bid, ask, bid_qty, ask_qty)
            )
            and bid < ask
        ):
            return parse_ts(available), MarketQuoteSnapshot(
                mark=(bid + ask) / 2,
                bid=bid,
                ask=ask,
                bid_qty=bid_qty,
                ask_qty=ask_qty,
                venue="wallex",
                age_ms=0,
            )
    return None


def run_slot(ledger, symbol, signal, observed, rule, arm):
    mark, experts = signal
    exposure = ledger.current_weights((symbol,), {symbol: mark})[0]
    target = desired_weight(arm, exposure, experts)
    time, quote = observed
    result = {"target": target, "fills": 0}
    if target is not None:
        limits = ExecutionConstraints(
            frozenset({symbol}), "USDT", FEE, rules={symbol: rule}
        )
        plan = paper_plan(symbol, ledger, target, time, quote, limits)
        fills = settle_paper_plan(ledger, plan)
        result.update(
            fills=len(fills),
            skipped=[row.reason.value for row in plan.skipped],
            spread_usdt=str(
                sum(
                    (abs(fill.price - quote.mark) * fill.gross_qty for fill in fills),
                    Decimal(0),
                )
            ),
            quantity=str(sum((fill.gross_qty for fill in fills), Decimal(0))),
            observed_top_binding=any(
                fill.gross_qty + Decimal(1).scaleb(-rule.qty_decimals)
                > (quote.ask_qty if fill.side == "BUY" else quote.bid_qty)
                for fill in fills
            ),
        )
    result["nav_usdt"] = str(ledger.mark_nav({symbol: quote.mark}))
    return result


def replay(con, start, end):
    accounts = {
        arm: {symbol: SelfFinancingLedger(INITIAL, fee_rate=FEE) for symbol in SYMBOLS}
        for arm in ARMS
    }
    slots, last_complete = [], None
    while start < end:
        rules = lot_rules(con, start + DELAY)
        signals = {symbol: signal_context(con, symbol, start) for symbol in SYMBOLS}
        quotes = {symbol: capture_quote(con, symbol, start) for symbol in SYMBOLS}
        missing = {
            symbol: [
                name
                for name, available in (
                    ("candle_history", signals[symbol] is not None),
                    ("lot_rule", symbol in rules),
                    ("quote", quotes[symbol] is not None),
                )
                if not available
            ]
            for symbol in SYMBOLS
        }
        row = {"slot": iso(start), "missing": {s: m for s, m in missing.items() if m}}
        if not row["missing"]:
            row["quotes"] = {
                symbol: {
                    "at": iso(quotes[symbol][0]),
                    **{
                        key: str(getattr(quotes[symbol][1], key))
                        for key in ("bid", "ask", "bid_qty", "ask_qty")
                    },
                }
                for symbol in SYMBOLS
            }
            row["arms"] = {
                arm: {
                    s: run_slot(
                        accounts[arm][s], s, signals[s], quotes[s], rules[s], arm
                    )
                    for s in SYMBOLS
                }
                for arm in ARMS
            }
            last_complete = row
        slots.append(row)
        start += WEEK
    summary = {}
    if last_complete is not None:
        for arm, ledgers in accounts.items():
            rows = [
                item
                for slot in slots
                if "arms" in slot
                for item in slot["arms"][arm].values()
            ]
            nav = sum(
                (
                    Decimal(row["nav_usdt"])
                    for row in last_complete["arms"][arm].values()
                ),
                Decimal(0),
            )
            summary[arm] = {
                "ending_nav_usdt": str(nav),
                "fills": sum(row["fills"] for row in rows),
                "spread_usdt": str(
                    sum(
                        (Decimal(row.get("spread_usdt", "0")) for row in rows),
                        Decimal(0),
                    )
                ),
                "fee_usdt": str(
                    sum(
                        (ledger.total_fees_quote_equiv for ledger in ledgers.values()),
                        Decimal(0),
                    )
                ),
            }
    return {
        "slots": slots,
        "complete_slots": sum("arms" in slot for slot in slots),
        "summary": summary,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--registry-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--start", type=parse_ts, required=True)
    parser.add_argument("--end", type=parse_ts, required=True)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--reserve", action="store_true")
    modes.add_argument("--reservation-id")
    args = parser.parse_args()
    if not (
        monday_utc_boundary(args.start)
        and monday_utc_boundary(args.end)
        and args.start < args.end
    ):
        parser.error("Use an interval with ordered UTC Monday endpoints")
    now = datetime.now(UTC)
    protocol = declaration()
    if args.reserve or args.reservation_id:
        protocol["forward_window"] = {
            "start": iso(args.start),
            "end_exclusive": iso(args.end),
        }
    if args.reserve:
        if args.start <= now:
            parser.error("A reservation must be made before the first scoring slot")
        registration = freeze(args.registry_root, protocol)
        args.out.write_text(
            json.dumps(
                {
                    "scope": "prospective Wallex paper reservation",
                    "protocol": protocol,
                    "protocol_event_id": registration["id"],
                    "funded_authority": False,
                    "status": "AWAITING_FIRST_SLOT",
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        return
    score_end = args.end
    if args.reservation_id:
        with ExperimentRegistry(args.registry_root, store="demo") as registry:
            registration = registry.read(args.reservation_id)
        if (
            registration.get("protocol") != protocol
            or parse_ts(registration["recorded_at"]) >= args.start
        ):
            parser.error(
                "The earlier reservation must match this protocol and calendar"
            )
        score_end = args.start
        while score_end < args.end and score_end + DELAY + FILL_WINDOW <= now:
            score_end += WEEK
    else:
        if args.end - WEEK + DELAY + FILL_WINDOW > now:
            parser.error("The final replay slot must have elapsed")
        registration = freeze(args.registry_root, protocol)
    con = open_readonly_market_db(args.db)
    try:
        report = replay(con, args.start, score_end)
    finally:
        con.close()
    args.out.write_text(
        json.dumps(
            {
                "scope": "prospective Wallex paper replay"
                if args.reservation_id
                else "retrospective Wallex paper replay",
                "protocol": protocol,
                "start": iso(args.start),
                "scored_end_exclusive": iso(score_end),
                "protocol_event_id": registration["id"],
                "funded_authority": False,
                "complete_cohort": score_end == args.end
                and report["complete_slots"] == (args.end - args.start) // WEEK,
                **report,
            },
            indent=2,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
