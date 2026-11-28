"""Read-only one-market routing comparison using venue-specific snapshots and balances."""
from decimal import Decimal

from ...domain.rebalance_planner import RebalancePlanner


def rank_venue_alternatives(symbol, side, snapshots):
    """Return separately executable venue alternatives for a common spot decision.

    Snapshot owners supply actual per-venue balances, constraints, target and quote.
    Routes with no eligible intent are retained in the diagnostics.
    """
    if side not in {"BUY", "SELL"}:
        raise ValueError("route side must be BUY or SELL")
    if len({snapshot.at for snapshot in snapshots.values()}) > 1:
        raise ValueError("route comparison requires a common decision cutoff")
    if len({snap.constraints.quote_asset for snap in snapshots.values()}) > 1:
        raise ValueError("route comparison requires a common quote asset")
    choices = []
    for venue, snapshot in sorted(snapshots.items()):
        quote = snapshot.quotes.get(symbol)
        if quote is None or quote.venue != venue or venue == "paper":
            raise ValueError("venue quote does not match the route")
        if (set(snapshot.target_weights) | set(snapshot.holdings.units)) - {symbol}:
            raise ValueError("route comparison requires one target market")
        plan = RebalancePlanner.plan(snapshot)
        intent = next((item for item in plan.intents if item.symbol == symbol and item.side == side), None)
        if intent is None:
            choices.append({"venue": venue, "intent": None, "rate": None, "trace": plan.trace})
            continue
        rate = abs(intent.cash_delta / intent.net_units_delta)
        choices.append({"venue": venue, "intent": intent, "rate": rate, "trace": plan.trace})
    sign = Decimal(1) if side == "BUY" else Decimal(-1)
    return sorted(choices, key=lambda row: (row["rate"] is None, sign * (row["rate"] or 0), row["venue"]))
