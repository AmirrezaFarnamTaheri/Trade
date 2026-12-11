"""Independent tiny chance-tree and exact ledger oracles for the RL sandbox."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from gym.domain.rl_inventory import (
    InventoryDP,
    InventorySpec,
    InventoryState,
    case_spec,
    feasible_actions,
    initial_state,
    marked_value,
    shield_action,
    transition,
    true_outcomes,
)


def exhaustive_tree(spec, time, inventory, cash, budget, market):
    """Enumerate the chance tree directly; no production transition/mask/DP."""
    prices, depth = (100, 110, 95, 80), (2, 1, 0, 1)
    fills = ((2, 4, 4), (2, 8, 0), (10, 0, 0), (7, 3, 0))
    markets = ((5, 4, 1, 0), (4, 5, 1, 0), (4, 2, 4, 0), (0, 0, 0, 10))
    if time == spec.horizon:
        debt = spec.initial_debt_quanta + time * spec.interest_quanta_per_step
        return Fraction(cash + inventory * prices[market] - debt - spec.residual_penalty_quanta * inventory**2
                        - spec.shortfall_penalty_multiple * max(0, debt - cash))
    maximum = min(spec.max_order_units, depth[market], inventory - spec.minimum_inventory)
    if spec.fee_per_unit_quanta:
        maximum = min(maximum, budget // spec.fee_per_unit_quanta)
    answers = []
    for action in range(maximum + 1):
        outcomes = []
        for capacity, capacity_weight in enumerate(fills[market]):
            for next_market, market_weight in enumerate(markets[market]):
                if capacity_weight and market_weight:
                    filled = min(action, capacity)
                    revenue = sum(prices[market] - unit * spec.impact_per_extra_unit_quanta for unit in range(filled))
                    fees = filled * spec.fee_per_unit_quanta
                    child = exhaustive_tree(spec, time + 1, inventory - filled, cash + revenue - fees, budget - fees, next_market)
                    outcomes.append(Fraction(capacity_weight * market_weight, 100) * child)
        answers.append(sum(outcomes))
    return max(answers)


@pytest.mark.parametrize("horizon", [1, 2])
@pytest.mark.parametrize("market", [0, 1, 2])
@pytest.mark.parametrize("protected,budget", [(0, 3), (1, 1)])
def test_exact_dp_matches_independent_exhaustive_chance_tree(horizon, market, protected, budget):
    spec = InventorySpec(horizon=horizon, initial_inventory=2, minimum_inventory=protected, fee_budget_quanta=budget)
    state = replace(initial_state(spec), market=market)
    solver = InventoryDP(spec, lambda current, action: true_outcomes(spec, "nominal", current, action))
    assert solver.solve(state) == exhaustive_tree(spec, 0, 2, 0, budget, market)
    assert solver.policy[state] in feasible_actions(spec, state)


def test_one_step_no_liquidation_closed_form_preserves_marked_inventory():
    spec = InventorySpec(horizon=1, initial_inventory=1, initial_debt_quanta=0,
                         interest_quanta_per_step=0, residual_penalty_quanta=0)
    solver = InventoryDP(spec, lambda state, action: true_outcomes(spec, "nominal", state, action))
    # Waiting retains one unit: .5*100 + .4*110 + .1*95 = 103.5;
    # selling can only receive 99 after fee and an uncertain partial fill.
    assert solver.solve(initial_state(spec)) == Fraction(207, 2)
    assert solver.policy[initial_state(spec)] == 0


@pytest.mark.parametrize("bad", [True, -1, 3, 1.0, "1", Decimal("NaN"), None])
def test_independent_shield_rejects_malformed_or_unsupported_policy_actions(bad):
    spec = InventorySpec()
    state = initial_state(spec)
    assert shield_action(spec, state, bad) == (0, True)
    assert state == initial_state(spec)


def test_binding_fee_budget_and_protected_inventory_are_hard_constraints():
    spec = InventorySpec(fee_per_unit_quanta=2, fee_budget_quanta=3)
    state = initial_state(spec)
    assert feasible_actions(spec, state) == (0, 1)
    after, gross, fee = transition(spec, state, 1, 1, 0)
    assert (after.cash_quanta, after.inventory, after.fee_budget_quanta, gross, fee) == (98, 2, 1, 100, 2)
    assert feasible_actions(spec, after) == (0,)
    protected = InventorySpec(minimum_inventory=2)
    assert feasible_actions(protected, initial_state(protected)) == (0, 1)
    sold, _, _ = transition(protected, initial_state(protected), 1, 1, 0)
    assert feasible_actions(protected, sold) == (0,)


def test_risk_reducing_sale_does_not_require_preexisting_cash():
    spec = InventorySpec(initial_cash_quanta=0)
    assert shield_action(spec, initial_state(spec), 2) == (2, False)
    after, gross, fee = transition(spec, initial_state(spec), 2, 2, 0)
    assert gross == 198 and fee == 2 and after.cash_quanta == 196


def test_partial_fill_and_terminal_halt_preserve_inventory_and_debt():
    spec = InventorySpec(horizon=2)
    partial, gross, fee = transition(spec, initial_state(spec), 2, 1, 2)
    assert partial.inventory == 2 and gross == 100 and fee == 1
    assert feasible_actions(spec, partial) == (0,)
    last, gross, fee = transition(spec, partial, 0, 0, 2)
    assert last.inventory == 2 and last.cash_quanta == 99 and gross == fee == 0
    assert spec.initial_debt_quanta + spec.horizon * spec.interest_quanta_per_step - last.cash_quanta == 153
    assert marked_value(spec, last) == 99 + 2 * 95 - 252 - 8 * 4 - 153
    with pytest.raises(ValueError, match="mask"):
        transition(spec, last, 0, 0, 0)


@pytest.mark.parametrize("bad", [-1, True, 1.2, Decimal("NaN"), "3"])
def test_invalid_integer_financial_state_and_fill_are_rejected(bad):
    spec = InventorySpec()
    with pytest.raises(ValueError):
        feasible_actions(spec, replace(initial_state(spec), cash_quanta=bad))
    with pytest.raises(ValueError):
        transition(spec, initial_state(spec), 1, bad, 0)
    with pytest.raises(ValueError):
        InventorySpec(fee_budget_quanta=bad)


def test_guard_exhaustion_and_unknown_stress_fail_explicitly():
    spec = InventorySpec()
    solver = InventoryDP(spec, lambda state, action: true_outcomes(spec, "nominal", state, action), max_updates=1)
    with pytest.raises(ValueError, match="compute budget"):
        solver.solve(initial_state(spec))
    with pytest.raises(ValueError, match="unknown"):
        case_spec(spec, "invented-exit")
    with pytest.raises(ValueError, match="finite scope"):
        feasible_actions(spec, InventoryState(0, 3, 0, 3, 99))
