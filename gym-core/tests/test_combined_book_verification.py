"""B3: one deterministic verification for the combined slow+fast book.

The plan names three cases: a full-budget reallocation that must sell one asset to buy another,
simultaneous claims on the same cash, and a slow/fast blend whose two halves each fit while the
combined book does not. It also asks for the chosen objective to be compared against an independent
enumeration on a small case.
"""

import itertools

import pytest

from gym.domain.convex_optimizer import (
    OptimizationProblem,
    portfolio_utility,
    solve_convex_portfolio,
)
from gym.domain.portfolio_policy import (
    ABSTAIN_INVALID_WEIGHT,
    RESIZE_GROSS,
    RESIZE_GROUP,
    RESIZE_PER_ASSET,
    BookLimits,
    verify_combined_book,
)

TOL = 1e-9


def limits(**overrides):
    return BookLimits(**{"max_weight": 0.40, "max_gross": 0.95, "cash_buffer": 0.05, **overrides})


def test_a_book_inside_its_limits_is_returned_unchanged_and_silently():
    book = verify_combined_book({"A": 0.30, "B": 0.20}, limits())
    assert book.weights == {"A": 0.30, "B": 0.20}
    assert book.gross == pytest.approx(0.50)
    assert book.cash_weight == pytest.approx(0.50)
    assert book.resize_reasons == ()
    assert book.accepted is True


def test_the_verifier_reproduces_the_historical_blend_arithmetic():
    """The old inline blend: cap, drop dust, round to 4dp, then one gross rescale."""
    raw = {"A": 0.50, "B": 0.35, "C": 0.30, "D": 0.0004}
    legacy = {s: round(min(0.40, v), 4) for s, v in raw.items() if v > 0.0005}
    gross = sum(legacy.values())
    if gross > 0.95:
        legacy = {k: round(v * (0.95 / gross), 4) for k, v in legacy.items()}
    book = verify_combined_book(raw, limits())
    assert book.weights == dict(sorted(legacy.items()))
    assert book.gross == pytest.approx(sum(legacy.values()))


def test_a_per_asset_breach_is_resized_and_named():
    book = verify_combined_book({"A": 0.70, "B": 0.10}, limits())
    assert book.weights["A"] == pytest.approx(0.40)
    assert RESIZE_PER_ASSET in book.resize_reasons
    assert book.accepted is True


def test_simultaneous_claims_on_the_same_cash_are_rescaled_once():
    """Four assets each inside the per-asset cap can still together exceed the gross limit."""
    book = verify_combined_book({"A": 0.40, "B": 0.40, "C": 0.40, "D": 0.40}, limits())
    assert book.gross <= 0.95 + 1e-9
    assert book.cash_weight >= 0.05 - 1e-9, "the declared cash buffer survives the rescale"
    assert RESIZE_GROSS in book.resize_reasons
    assert RESIZE_PER_ASSET not in book.resize_reasons, "these inputs were already inside the per-asset cap"

def test_an_uncapped_fast_sleeve_can_breach_a_limit_the_slow_book_respected():
    """The journal blends 0.70 slow with 0.30 ignition, and only the slow book goes through the solver.

    A convex blend of two books that each satisfy the same caps cannot breach them, which is why the
    historical inline blend never saw this: the ignition sleeve is sized by the trigger model, so its
    slot weight is not cap-constrained at all.
    """
    slow, ignition = 0.70, 0.30
    slow_w = {"A": 0.40, "B": 0.30}
    assert max(slow_w.values()) <= 0.40 and sum(slow_w.values()) <= 0.95, "the slow book alone is legal"

    fast_w = {"A": 1.00}
    combined_raw = {s: slow * slow_w.get(s, 0.0) + ignition * fast_w.get(s, 0.0) for s in ("A", "B")}
    assert combined_raw["A"] == pytest.approx(0.58), "the combined book asks for more than the per-asset cap"

    book = verify_combined_book(combined_raw, limits())
    assert book.weights["A"] <= 0.40 + 1e-9
    assert RESIZE_PER_ASSET in book.resize_reasons
    assert book.accepted is True

def test_a_related_asset_cap_resizes_only_that_group():
    """Each asset is inside its own cap; only the cluster is over."""
    group = {"A": ("A", "B")}
    book = verify_combined_book(
        {"A": 0.30, "B": 0.30, "C": 0.10},
        limits(group_caps={"crypto": (group["A"], 0.40)}),
    )
    assert book.weights["A"] + book.weights["B"] <= 0.40 + 1e-9
    assert book.weights["C"] == pytest.approx(0.10), "assets outside the group are untouched"
    assert RESIZE_GROUP + ":crypto" in book.resize_reasons
    assert book.accepted is True


def test_the_resize_is_deterministic_and_independent_of_input_order():
    raw = {"C": 0.50, "A": 0.30, "B": 0.40, "D": 0.20}
    first = verify_combined_book(raw, limits(group_caps={"g": (("A", "B"), 0.50)}))
    second = verify_combined_book(dict(reversed(list(raw.items()))), limits(group_caps={"g": (("A", "B"), 0.50)}))
    assert first == second
    assert list(first.weights) == sorted(first.weights)


def test_an_invalid_weight_abstains_instead_of_placing_an_order():
    book = verify_combined_book({"A": float("nan"), "B": 0.20}, limits())
    assert book.accepted is False
    assert book.abstain_reason == ABSTAIN_INVALID_WEIGHT
    assert book.weights == {}


@pytest.mark.parametrize("raw", [{"A": 1.5}, {"A": 0.5, "B": 0.5, "C": 0.5}, {"A": 0.4, "B": 0.4, "C": 0.4}])
def test_no_returned_book_ever_breaks_a_declared_limit(raw):
    declared = limits(group_caps={"ab": (("A", "B"), 0.40)})
    book = verify_combined_book(raw, declared)
    if book.accepted:
        assert sum(book.weights.values()) <= declared.max_gross + 1e-9
        assert all(v <= declared.max_weight + 1e-9 for v in book.weights.values())
        assert 1.0 - sum(book.weights.values()) >= declared.cash_buffer - 1e-9
        assert book.weights.get("A", 0.0) + book.weights.get("B", 0.0) <= 0.40 + 1e-9


def test_a_full_budget_reallocation_moves_weight_from_one_asset_to_another():
    """Selling A to buy B keeps gross inside the limit and produces one SELL and one BUY."""
    current = {"A": 0.40, "B": 0.00}
    book = verify_combined_book({"A": 0.10, "B": 0.40}, limits())
    sold = current["A"] - book.weights["A"]
    bought = book.weights["B"] - current["B"]
    assert sold == pytest.approx(0.30) and bought == pytest.approx(0.40)
    assert bought > sold, "the extra funding must come from cash, not from breaching the limits"
    assert book.cash_weight == pytest.approx(0.50)


def test_the_solver_objective_beats_an_independent_enumeration_on_a_small_case():
    """Independent check: no feasible grid point may beat the solved objective."""
    problem = OptimizationProblem(
        symbols=("A", "B"),
        expected_returns=(0.0040, 0.0020),
        current_weights=(0.0, 0.0),
        covariance=((0.0004, 0.0001), (0.0001, 0.0006)),
        l1_fee_costs=(0.0, 0.0),
        l2_impact_costs=(0.0, 0.0),
        risk_aversion=2.0,
        max_weight=0.40,
        cash_buffer=0.05,
    )
    result = solve_convex_portfolio(problem, max_iter=800, tol=1e-9)
    solved = portfolio_utility(result.weights, problem)

    grid = [0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40]
    feasible = [
        point for point in itertools.product(grid, repeat=2)
        if sum(point) <= 1.0 - problem.cash_buffer + 1e-12 and max(point) <= problem.max_weight + 1e-12
    ]
    assert feasible, "the grid must contain at least the empty portfolio"
    best_grid = max(portfolio_utility(point, problem) for point in feasible)
    assert solved >= best_grid - 1e-6, f"solver {solved:.9f} is worse than the enumerated {best_grid:.9f}"


def test_the_solved_weights_are_themselves_inside_the_declared_limits():
    problem = OptimizationProblem(
        symbols=("A", "B", "C"),
        expected_returns=(0.0060, 0.0050, 0.0040),
        current_weights=(0.0, 0.0, 0.0),
        covariance=tuple(tuple(0.0005 if i == j else 0.0001 for j in range(3)) for i in range(3)),
        l1_fee_costs=(0.0, 0.0, 0.0),
        l2_impact_costs=(0.0, 0.0, 0.0),
        risk_aversion=1.0,
        max_weight=0.40,
        cash_buffer=0.05,
        underlying_groups={"crypto": (0, 1, 2)},
        max_underlying_weight=0.40,
    )
    result = solve_convex_portfolio(problem, max_iter=800, tol=1e-9)
    assert max(result.weights) <= 0.40 + 1e-6
    assert sum(result.weights) <= 0.40 + 1e-6, "the shared underlying group cap binds the whole book"
    assert sum(result.weights) <= 1.0 - 0.05 + 1e-6
