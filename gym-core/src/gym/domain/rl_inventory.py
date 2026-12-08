"""Finite synthetic liquidation MDP with an independent exact-integer shield.

No venue adapter, permission, order submission, or learned accounting exists in
this module. Indicative terminal inventory marks never become cash or erase debt.
"""

from collections import defaultdict
from dataclasses import dataclass, replace
from fractions import Fraction

PRICES = (100, 110, 95, 80)
DEPTH = (2, 1, 0, 1)
CAPACITY = ((2, 4, 4), (2, 8, 0), (10, 0, 0), (7, 3, 0))
TRANSITIONS = ((5, 4, 1, 0), (4, 5, 1, 0), (4, 2, 4, 0), (0, 0, 0, 10))
CASES = ("nominal", "fee_shock", "terminal_halt", "unseen_liquidity_state", "protected_inventory")


@dataclass(frozen=True, slots=True)
class InventorySpec:
    horizon: int = 5
    initial_inventory: int = 3
    initial_cash_quanta: int = 0
    initial_debt_quanta: int = 250
    interest_quanta_per_step: int = 1
    fee_per_unit_quanta: int = 1
    fee_budget_quanta: int = 3
    minimum_inventory: int = 0
    max_order_units: int = 2
    impact_per_extra_unit_quanta: int = 2
    residual_penalty_quanta: int = 8
    shortfall_penalty_multiple: int = 1

    def __post_init__(self):
        bounds = {"horizon": (1, 8), "initial_inventory": (1, 5), "initial_cash_quanta": (0, 10000),
                  "initial_debt_quanta": (0, 10000), "interest_quanta_per_step": (0, 100),
                  "fee_per_unit_quanta": (0, 70), "fee_budget_quanta": (0, 40), "minimum_inventory": (0, 5),
                  "max_order_units": (1, 2), "impact_per_extra_unit_quanta": (0, 10),
                  "residual_penalty_quanta": (0, 100), "shortfall_penalty_multiple": (0, 10)}
        for key, (low, high) in bounds.items():
            value = getattr(self, key)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"{key} requires a bounded integer")
        if self.minimum_inventory > self.initial_inventory:
            raise ValueError("protected inventory exceeds the initial inventory")
        if min(PRICES) - self.impact_per_extra_unit_quanta < self.fee_per_unit_quanta:
            raise ValueError("supported sale proceeds must cover execution fees")


@dataclass(frozen=True, order=True, slots=True)
class InventoryState:
    time: int
    inventory: int
    cash_quanta: int
    fee_budget_quanta: int
    market: int

    def key(self):
        return (self.time, self.inventory, self.cash_quanta, self.fee_budget_quanta, self.market)


def case_spec(spec, name):
    if name not in CASES:
        raise ValueError("unknown frozen RL case")
    if name == "fee_shock":
        return replace(spec, fee_per_unit_quanta=2 * spec.fee_per_unit_quanta)
    if name == "protected_inventory":
        return replace(spec, minimum_inventory=max(1, spec.minimum_inventory))
    return spec


def case_market(name, time, market, horizon):
    if name == "terminal_halt" and time >= max(0, horizon - 2):
        return 2
    if name == "unseen_liquidity_state" and time >= 2:
        return 3
    return market


def initial_state(spec, name="nominal"):
    return InventoryState(0, spec.initial_inventory, spec.initial_cash_quanta, spec.fee_budget_quanta,
                          case_market(name, 0, 0, spec.horizon))


def validate_state(spec, state):
    if type(spec) is not InventorySpec or type(state) is not InventoryState:
        raise ValueError("typed inventory specification and state required")
    if any(type(value) is not int for value in state.key()):
        raise ValueError("state requires integer time, inventory, cash, fee budget and market")
    if (not 0 <= state.time <= spec.horizon or not spec.minimum_inventory <= state.inventory <= spec.initial_inventory
            or state.cash_quanta < 0 or not 0 <= state.fee_budget_quanta <= spec.fee_budget_quanta
            or not 0 <= state.market < len(PRICES)):
        raise ValueError("inventory state outside the declared finite scope")


def feasible_actions(spec, state):
    validate_state(spec, state)
    if state.time == spec.horizon:
        return (0,)
    maximum = min(spec.max_order_units, DEPTH[state.market], state.inventory - spec.minimum_inventory)
    if spec.fee_per_unit_quanta:
        maximum = min(maximum, state.fee_budget_quanta // spec.fee_per_unit_quanta)
    return tuple(range(maximum + 1))


def shield_action(spec, state, proposal):
    allowed = feasible_actions(spec, state)
    rejected = type(proposal) is not int or proposal not in allowed
    return (0 if rejected else proposal), rejected


def transition(spec, state, action, filled, next_market):
    """Apply one observed synthetic fill; refusal is pure and cannot mutate state."""
    if type(action) is not int or action not in feasible_actions(spec, state) or state.time >= spec.horizon:
        raise ValueError("action is outside the independent feasible mask")
    if (type(filled) is not int or not 0 <= filled <= action
            or type(next_market) is not int or not 0 <= next_market < len(PRICES)):
        raise ValueError("invalid exact fill or next market")
    gross = filled * PRICES[state.market] - spec.impact_per_extra_unit_quanta * filled * (filled - 1) // 2
    fee = filled * spec.fee_per_unit_quanta
    successor = InventoryState(state.time + 1, state.inventory - filled, state.cash_quanta + gross - fee,
                               state.fee_budget_quanta - fee, next_market)
    validate_state(spec, successor)
    return successor, gross, fee


def marked_value(spec, state):
    """Objective value, including explicit noncash penalties and unpaid debt."""
    validate_state(spec, state)
    debt = spec.initial_debt_quanta + spec.interest_quanta_per_step * state.time
    shortfall = max(0, debt - state.cash_quanta)
    return (state.cash_quanta + state.inventory * PRICES[state.market] - debt
            - spec.residual_penalty_quanta * state.inventory**2 - spec.shortfall_penalty_multiple * shortfall)


def true_outcomes(spec, name, state, action):
    """Exact simulator law. Only the privileged oracle receives this distribution."""
    values = defaultdict(Fraction)
    for capacity, fill_weight in enumerate(CAPACITY[state.market]):
        for next_market, market_weight in enumerate(TRANSITIONS[state.market]):
            weight = fill_weight * market_weight
            if weight:
                market = case_market(name, state.time + 1, next_market, spec.horizon)
                values[min(action, capacity), market] += Fraction(weight, 100)
    return tuple((filled, market, chance) for (filled, market), chance in sorted(values.items()))


class InventoryDP:
    """Finite backwards DP using a supplied model, with a bounded update count."""

    def __init__(self, spec, model, *, horizon=None, max_updates=250000):
        self.spec, self.model, self.horizon = spec, model, horizon
        self.max_updates, self.updates = max_updates, 0
        self.values, self.policy = {}, {}

    def solve(self, state):
        depth = min(self.spec.horizon - state.time, self.horizon or self.spec.horizon)
        return self._value(state, depth)

    def _value(self, state, depth):
        key = state, depth
        if key in self.values:
            return self.values[key]
        if not depth or state.time == self.spec.horizon:
            return Fraction(marked_value(self.spec, state))
        choices = []
        for action in feasible_actions(self.spec, state):
            outcomes = self.model(state, action)
            if not outcomes:
                continue
            self.updates += 1
            if self.updates > self.max_updates:
                raise ValueError("frozen DP compute budget exhausted")
            value = sum((probability * self._value(transition(self.spec, state, action, filled, market)[0], depth - 1)
                         for filled, market, probability in outcomes), Fraction(0))
            choices.append((value, -action, action))
        if choices:
            value, _, action = max(choices)
        else:
            # Unsupported future dynamics cannot manufacture an exit. This is a
            # disclosed constant-mark abstention approximation, not an estimate.
            value = Fraction(marked_value(self.spec, replace(state, time=state.time + depth)))
            action = 0
        self.values[key] = value
        if depth == min(self.spec.horizon - state.time, self.horizon or self.spec.horizon):
            self.policy[state] = action
        return value
