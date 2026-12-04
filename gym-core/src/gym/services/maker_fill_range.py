"""D2 maker fill range: the same pinned orders under each recorded print mode.

A passive edge that exists only under the optimistic print assumption is not an edge. This harness runs
one pinned order set through every mode the simulator supports and reports the range, so a feature is
retired when the conservative bound removes the edge.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from ..domain.model import BookTop, TradeTick
from ..domain.passive_execution import (
    DUPLICATE_MODES,
    PassiveOrderSpec,
    simulate_passive_orders,
)
from ..domain.venue_contracts import FeeSchedule


@dataclass(frozen=True, slots=True)
class FillEdgeRange:
    per_mode_net_bps: dict[str, float]
    per_mode_filled_qty: dict[str, Decimal]
    worst_net_bps: float
    best_net_bps: float
    adopt: bool
    reason: str | None

    def record(self) -> dict:
        return {
            "schema": "maker-fill-range/1",
            "per_mode_net_bps": self.per_mode_net_bps,
            "per_mode_filled_qty": {mode: str(qty) for mode, qty in self.per_mode_filled_qty.items()},
            "worst_net_bps": self.worst_net_bps,
            "best_net_bps": self.best_net_bps,
            "adopt": self.adopt,
            "reason": self.reason,
        }


def fill_edge_range(
    *,
    specs: list[PassiveOrderSpec],
    books: list[BookTop],
    trades: list[TradeTick],
    fee_schedule: FeeSchedule,
    mid_price: Decimal,
    min_net_bps: float = 0.0,
) -> FillEdgeRange:
    """Run one pinned order set under every print mode and report the net range against the mid."""
    if not specs:
        raise ValueError("a fill range needs at least one pinned order")
    if not isinstance(mid_price, Decimal) or not mid_price.is_finite() or mid_price <= 0:
        raise ValueError("a positive mid price is required")

    net_bps: dict[str, float] = {}
    filled: dict[str, Decimal] = {}
    for mode in DUPLICATE_MODES:
        results = simulate_passive_orders(specs, books, trades, fee_schedule, duplicate_print_mode=mode)
        notional_bps = 0.0
        qty_total = Decimal(0)
        for spec, result in zip(specs, results, strict=True):
            qty_total += result.filled_qty
            if result.filled_qty <= 0 or result.avg_fill_price is None:
                continue
            edge = (mid_price - result.avg_fill_price) if spec.side == "BUY" else (result.avg_fill_price - mid_price)
            notional_bps += float(edge / mid_price * 10_000) * float(result.filled_qty)
            notional_bps -= float(result.total_fee_quote / mid_price * 10_000)
        filled[mode] = qty_total
        net_bps[mode] = round(notional_bps, 4)

    worst = min(net_bps.values())
    return FillEdgeRange(
        per_mode_net_bps=net_bps,
        per_mode_filled_qty=filled,
        worst_net_bps=worst,
        best_net_bps=max(net_bps.values()),
        adopt=worst > min_net_bps,
        reason=None if worst > min_net_bps else "CONSERVATIVE_BOUND_REMOVES_EDGE",
    )
