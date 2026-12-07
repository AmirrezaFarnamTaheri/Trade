"""Run weekly control targets through the shared spot planner and paper ledger."""

import argparse
import json
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import numpy as np
from adaptive_allocation import CONTROLS, COSTS, START_CASH, universe
from binance_bars import STEP, SYMBOLS
from gym.domain.paper_ledger import SelfFinancingLedger
from gym.domain.rebalance_planner import (
    AccountHoldings,
    DecisionSnapshot,
    ExecutionConstraints,
    LotRule,
    MarketQuoteSnapshot,
)
from gym.services.trading.portfolio_engine import plan_rebalance, settle_paper_plan
from receipts import digest

ARMS = CONTROLS[:4]
BAND = 0.15
WARMUP = "2021-01-01"
START, END = "2023-01-01", "2024-01-01"


def decimal(value):
    return Decimal(str(value))


def desired_weight(arm, exposure, experts):
    """Make the decision from completed bars and the predecision marked exposure."""
    if arm == "cash":
        return None
    if arm == "buy_hold":
        return 1.0 if exposure == 0 else None
    if arm == "weekly_consensus":
        target = float(experts[2])
    elif arm == "equal_blend":
        target = float(np.mean(experts))
    else:
        raise ValueError(f"Unknown control {arm}")
    return target if abs(target - exposure) >= BAND else None


def paper_plan(symbol, ledger, target, time, quote, rules):
    snapshot = DecisionSnapshot(
        at=time,
        holdings=AccountHoldings(ledger.cash, ledger.units),
        quotes={symbol: quote},
        target_weights={symbol: decimal(target)},
        constraints=rules,
    )
    return plan_rebalance(snapshot)


def simulate_weekly(tape, symbol, arm, costs):
    fee, half_spread = (decimal(value) for value in costs)
    ledger = SelfFinancingLedger(decimal(START_CASH), fee_rate=fee)
    rules = ExecutionConstraints(
        allowlist=frozenset({symbol}),
        quote_asset="USDT",
        fee_rate=fee,
        rules={symbol: LotRule(8, Decimal(0), Decimal(1))},
        min_trade_notional=Decimal(1),
    )
    proposed = 0
    shortages = Counter()
    spread = Decimal(0)
    net_marks = []
    for at, mark, arrival, capacity, experts, ready in zip(
        tape["time"],
        tape["mark"],
        tape["arrival"],
        tape["capacity"],
        tape["experts"],
        tape["ready"],
        strict=True,
    ):
        mark = decimal(mark)
        if not mark.is_finite() or mark <= 0:
            raise ValueError(f"Missing valuation mark for {symbol}")
        exposure = ledger.current_weights((symbol,), {symbol: mark})[0]
        target = desired_weight(arm, exposure, experts)
        usable = ready and np.isfinite(arrival) and arrival > 0 and capacity >= 1
        valuation = decimal(arrival) if usable else mark
        if target is not None:
            proposed += 1
            if not usable:
                shortages["UNAVAILABLE_ARRIVAL"] += 1
            else:
                mid = valuation
                notional = decimal(capacity)
                bid, ask = mid * (1 - half_spread), mid * (1 + half_spread)
                quote = MarketQuoteSnapshot(
                    mark=mid,
                    bid=bid,
                    ask=ask,
                    bid_qty=notional / bid,
                    ask_qty=notional / ask,
                    age_ms=0,
                    venue="paper",
                )
                timestamp = datetime.fromtimestamp(int(at) + STEP, UTC)
                plan = paper_plan(symbol, ledger, target, timestamp, quote, rules)
                shortages.update(item.reason.value for item in plan.skipped)
                for fill in settle_paper_plan(ledger, plan):
                    spread += abs(fill.price - mid) * fill.gross_qty
        net_marks.append(float(ledger.mark_nav({symbol: valuation})))
    terminal = ledger.mark_nav({symbol: decimal(tape["tail_close"])})
    return {
        "decisions": len(net_marks),
        "target_changes_proposed": proposed,
        "fills": len(ledger.fills),
        "ending_cash": str(ledger.cash),
        "ending_units": str(ledger.units.get(symbol, Decimal(0))),
        "ending_marked_nav": str(terminal),
        "fee_quote_equivalent": str(ledger.total_fees_quote_equiv),
        "modeled_spread_quote": str(spread),
        "turnover_quote": str(ledger.cumulative_turnover_quote),
        "skipped": dict(sorted(shortages.items())),
    }, np.array(net_marks)


def preflight(base):
    data = base / "bars-development.json"
    manifest = json.loads(data.read_bytes())
    tapes = universe(base, manifest, SYMBOLS, WARMUP, START, END, "weekly")
    combined = {}
    for arm in ARMS:
        rows = [
            simulate_weekly(tape, symbol, arm, COSTS["30bp"])
            for symbol, tape in zip(SYMBOLS, tapes, strict=True)
        ]
        accounts = dict(zip(SYMBOLS, (account for account, _ in rows), strict=True))
        ending = sum(decimal(row["ending_marked_nav"]) for row in accounts.values())
        initial = decimal(START_CASH) * len(SYMBOLS)
        nav = np.r_[
            float(initial),
            np.sum([series for _, series in rows], axis=0),
            float(ending),
        ]
        combined[arm] = {
            "fills": sum(account["fills"] for account in accounts.values()),
            "ending_marked_nav": str(ending),
            "return_pct": float(100 * (ending / initial - 1)),
            "marked_drawdown_pct": float(
                100 * np.max(1 - nav / np.maximum.accumulate(nav))
            ),
            "accounts": accounts,
        }
    return {
        "scope": "development replay through shared paper planning and settlement",
        "signal_venue": "Binance public spot archive",
        "execution": "five-minute opening price proxy plus a modeled spread and fees",
        "clock": "Monday 00:00 UTC",
        "start": START,
        "ends_exclusively": END,
        "source_manifest_sha256": digest(data),
        "symbols": SYMBOLS,
        "per_asset_start_usdt": START_CASH,
        "arms": combined,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.write_text(
        json.dumps(preflight(args.base), indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
