"""Unit-normalized costs for independent, counterfactual queue replays."""

from dataclasses import dataclass, replace
from decimal import Decimal, localcontext
from fractions import Fraction

from ..market_models import decimal, fields, instant
from .queue_replay import ASSUMPTIONS

_ZERO = Decimal(0)
_BPS = Decimal(10_000)
_SCENARIO_FIELDS = (
    "known_at reference_nav_quote nav_grid_quote volume_quote base_increment volatility_bps "
    "impact_coefficient fee_bps replenishment_bps gross_edge_bps min_fill_ratio"
)


@dataclass(frozen=True, slots=True)
class CapacityScenario:
    reference_nav: Decimal
    nav_grid: tuple[Decimal, ...]
    volume: Decimal
    base_increment: Decimal
    volatility_bps: Decimal
    impact_coefficient: Decimal
    fee_bps: Decimal
    replenishment_bps: Decimal
    gross_edge_bps: Decimal
    min_fill_ratio: Decimal

    @classmethod
    def from_request(cls, payload, start):
        fields(payload, _SCENARIO_FIELDS)
        if instant(payload["known_at"]) > start:
            raise ValueError("capacity assumptions must be known by the replay start")
        grid = payload["nav_grid_quote"]
        if type(grid) is not list or not 1 <= len(grid) <= 12:
            raise ValueError("capacity requires one to twelve NAV points")
        navs = tuple(decimal(row, "NAV", positive=True) for row in grid)
        if tuple(sorted(set(navs))) != navs:
            raise ValueError("capacity NAV points must be strictly increasing")
        ratio = decimal(payload["min_fill_ratio"], "minimum fill ratio")
        if ratio > 1:
            raise ValueError("capacity minimum fill ratio must be between zero and one")
        return cls(decimal(payload["reference_nav_quote"], "reference NAV", positive=True), navs,
                   decimal(payload["volume_quote"], "quote volume", positive=True),
                   decimal(payload["base_increment"], "base increment", positive=True),
                   decimal(payload["volatility_bps"], "volatility in basis points"),
                   decimal(payload["impact_coefficient"], "impact coefficient"),
                   decimal(payload["fee_bps"], "fees in basis points"),
                   decimal(payload["replenishment_bps"], "replenishment in basis points"),
                   decimal(payload["gross_edge_bps"], "gross edge in basis points"), ratio)

    def scaled_orders(self, orders, nav):
        scale = Fraction(nav) / Fraction(self.reference_nav) / Fraction(self.base_increment)
        with localcontext(prec=360):
            scaled = tuple(replace(order, quantity=int(Fraction(order.quantity) * scale) * self.base_increment)
                           for order in orders)
        return tuple(order for order in scaled if order.quantity)


def _fill_totals(orders, states):
    turnover = {"BUY": _ZERO, "SELL": _ZERO}
    filled = _ZERO
    for order in orders:
        for _, _, price, quantity in states[order.order_id]["fills"]:
            filled += quantity
            turnover[order.side] += price * quantity
    return filled, turnover


def _point_status(requested, filled, filled_ratio, net, scenario):
    if not requested:
        return "NO_ORDER_AT_LOT_INCREMENT"
    if not filled:
        return "NO_MODELED_FILL"
    if net is None:
        return "OUTSIDE_REPLAY_VOLUME"
    if filled_ratio < scenario.min_fill_ratio:
        return "BELOW_MINIMUM_FILL"
    return "POSITIVE_MODELED_EDGE" if net > 0 else "NONPOSITIVE_MODELED_EDGE"


def _capacity_point(scenario, nav, orders, states):
    filled, turnover = _fill_totals(orders, states)
    requested = sum((row.quantity for row in orders), _ZERO)
    ratio = filled / requested if requested else _ZERO
    notional = sum(turnover.values(), _ZERO)
    participation = {side: value / scenario.volume for side, value in turnover.items()}
    gross = notional * scenario.gross_edge_bps / _BPS
    fees = notional * scenario.fee_bps / _BPS
    replenishment = notional * scenario.replenishment_bps / _BPS
    impact = net = net_on_nav = None
    if notional <= scenario.volume:
        # Aggregate by side before impact. With x = NAV * weight change, the normalized
        # square-root cost multiplied by NAV reduces to |x| * sqrt(|x| / volume).
        impact = scenario.impact_coefficient * scenario.volatility_bps / _BPS * sum((
            value * participation[side].sqrt() for side, value in turnover.items()), _ZERO)
        net = gross - impact - fees - replenishment
        net_on_nav = net / nav
    status = _point_status(requested, filled, ratio, net, scenario)
    return {
        "nav_quote": str(nav), "status": status, "requested_base": str(requested), "filled_base": str(filled),
        "filled_ratio": str(ratio), "filled_quote": str(notional),
        "participation": {side: str(value) for side, value in participation.items()},
        "gross_edge_quote": str(gross), "fee_quote": str(fees), "replenishment_cost_quote": str(replenishment),
        "impact_cost_quote": None if impact is None else str(impact),
        "net_edge_quote": None if net is None else str(net),
        "net_edge_on_nav": None if net_on_nav is None else str(net_on_nav),
    }


def evaluate_capacity_curve(scenario, orders, replay):
    """Rebuild queue state independently at each requested NAV and sensitivity."""
    by_assumption = {assumption: [] for assumption in ASSUMPTIONS}
    with localcontext(prec=100):
        for nav in scenario.nav_grid:
            scaled = scenario.scaled_orders(orders, nav)
            for assumption, points in by_assumption.items():
                points.append(_capacity_point(scenario, nav, scaled, replay(scaled, assumption) if scaled else {}))
    return {
        assumption: {"points": points, "largest_tested_positive_nav_quote": next((
            point["nav_quote"] for point in reversed(points) if point["status"] == "POSITIVE_MODELED_EDGE"), None)}
        for assumption, points in by_assumption.items()
    }
