"""Cash allocation searches exact feasible subsets, including the no-trade choice."""

from fractions import Fraction

import pytest

from gym.domain.accounting.double_entry_ledger import (
    AccountClass,
    FinancialEnvironment,
    LedgerAccount,
    LedgerScope,
)
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.portfolio.paper_sizing import (
    cash_choice_count,
    choose_cash_allocation,
    choose_cash_alternatives,
)
from gym.domain.spot_risk import SpotGrossRiskPolicy, illustrative_spot_stresses

ONE = LedgerScope(FinancialEnvironment.PAPER, "paper", "a")
TWO = LedgerScope(FinancialEnvironment.PAPER, "paper", "b")
USDT = AssetScaleSpec("USDT", 6)
USD = AssetScaleSpec("USD", 2)
TMN = AssetScaleSpec("TMN", 0)
BTC = AssetScaleSpec("BTC", 8)
TARGET = {"USDT": "1/2", "USD": "1/4", "TMN": "1/4"}


def policy(cap=1):
    marks, cash_marks = {"BTC": Fraction(100)}, {"USD": Fraction(1), "TMN": Fraction(1)}
    return SpotGrossRiskPolicy("USDT", marks, cap, illustrative_spot_stresses(marks, "USDT", cash_marks), cash_marks)


def balance(scale, units, *, held=False, unsettled=False):
    kind = (AccountClass.RESERVATION_HOLD if held else AccountClass.CLEARING_UNSETTLED if unsettled
            else AccountClass.ASSET_AVAILABLE)
    return LedgerAccount(scale, kind, "cash-hold" if held else "cash-fx:sample" if unsettled else ""), units * 10**scale.atomic_exponent


def state(*balances):
    return balances, ()


def simple():
    scopes = {ONE: state(balance(USDT, 100)), TWO: state(balance(USDT, 100))}
    candidates = {ONE: state(balance(USDT, 50), balance(USD, 49, unsettled=True)),
                  TWO: state(balance(USDT, 50), balance(TMN, 49, unsettled=True))}
    return scopes, candidates


def test_cash_allocation_selects_combined_exact_target_and_accounts_for_fees():
    scopes, candidates = simple()
    result = choose_cash_allocation(policy(), scopes, candidates, TARGET, "2")
    assert result["selected"] == (ONE, TWO)
    assert result["target_values"] == {"USDT": 100, "USD": 50, "TMN": 50}
    assert result["projected_values"] == {"USDT": 100, "USD": 49, "TMN": 49}
    assert result["deviation_before"] == 200 and result["deviation_after"] == 2
    assert result["marked_loss_budget_used"] == 2 and result["risk_report"].allowed
    assert result["subsets_considered"] == 4


def test_cash_allocation_tie_breaks_by_account_not_input_order():
    scopes, candidates = simple()
    result = choose_cash_allocation(policy(), dict(reversed(list(scopes.items()))),
                                    dict(reversed(list(candidates.items()))), TARGET, "1")
    assert result["selected"] == (ONE,)
    assert result["marked_loss_budget_used"] == 1
    assert result["deviation_after"] == 101


def test_cash_allocation_includes_no_trade_and_rejects_nonimprovement():
    scopes, candidates = simple()
    result = choose_cash_allocation(policy(), scopes, candidates, {"USDT": "1", "USD": "0", "TMN": "0"}, "100")
    assert result["selected"] == ()
    assert result["deviation_before"] == result["deviation_after"] == 0
    assert result["risk_report"] is None


def test_cash_allocation_uses_fixed_preconversion_targets_not_shrunken_equity():
    scopes, candidates = simple()
    candidates[ONE] = state(balance(USDT, 0), balance(USD, 1, unsettled=True))
    candidates[TWO] = state(balance(USDT, 0), balance(TMN, 1, unsettled=True))
    result = choose_cash_allocation(policy(), scopes, candidates, TARGET, "200")
    assert result["target_values"] == {"USDT": 100, "USD": 50, "TMN": 50}
    assert len(result["selected"]) == 1  # both destroy too much wealth to improve the fixed targets
    assert result["deviation_after"] == 99


def test_cash_allocation_does_not_net_positive_cost_against_apparent_marked_gain():
    scopes, candidates = simple()
    candidates[ONE] = state(balance(USDT, 50), balance(USD, 40, unsettled=True))
    candidates[TWO] = state(balance(USDT, 50), balance(TMN, 60, unsettled=True))
    result = choose_cash_allocation(policy(), scopes, candidates, TARGET, "0")
    assert result["selected"] == (TWO,)
    assert result["marked_loss_budget_used"] == 0
    assert result["net_marked_loss"] == -10


def test_cash_allocation_checks_combined_stressed_risk_not_individual_admissions():
    risk = policy(Fraction(3, 10))
    scopes = {ONE: state(balance(USDT, 200), balance(BTC, 1)), TWO: state(balance(USDT, 200))}
    candidates = {ONE: state(balance(USDT, 140), balance(BTC, 1), balance(USD, 1, unsettled=True)),
                  TWO: state(balance(USDT, 140), balance(TMN, 1, unsettled=True))}
    assert all(risk.assess_cash_batch(scopes, {key: value}).allowed for key, value in candidates.items())
    assert not risk.assess_cash_batch(scopes, candidates).allowed
    result = choose_cash_allocation(risk, scopes, candidates, {"USDT": "0.7", "USD": "0.15", "TMN": "0.15"}, "120")
    assert result["selected"] == (ONE,) and result["risk_report"].allowed


def test_cash_allocation_uses_marked_reserves_but_does_not_spend_peer_cash():
    scopes = {ONE: state(balance(USDT, 40), balance(USDT, 60, held=True)), TWO: state(balance(USDT, 100))}
    candidates = {ONE: state(balance(USDT, -10), balance(USDT, 60, held=True), balance(USD, 49, unsettled=True))}
    result = choose_cash_allocation(policy(), scopes, candidates, TARGET, "10")
    assert result["before_values"]["USDT"] == 200
    assert result["selected"] == ()


@pytest.mark.parametrize("weights, budget", [
    ({"USDT": "1", "USD": "0"}, "1"),
    ({"USDT": "1", "USD": "1", "TMN": "0"}, "1"),
    ({"USDT": 0.5, "USD": "1/4", "TMN": "1/4"}, "1"),
    ({"USDT": "1e1000000", "USD": "0", "TMN": "0"}, "1"),
    (TARGET, "-1"),
    (TARGET, "1/0"),
])
def test_cash_allocation_rejects_ambiguous_or_unbounded_targets(weights, budget):
    scopes, candidates = simple()
    with pytest.raises(ValueError):
        choose_cash_allocation(policy(), scopes, candidates, weights, budget)


def test_cash_allocation_can_select_jointly_safe_effect_without_individual_admission():
    risk = policy(Fraction(3, 10))
    scopes = {ONE: state(balance(USDT, 150), balance(BTC, 1)), TWO: state(balance(USDT, 150))}
    candidates = {ONE: state(balance(USDT, 90), balance(BTC, 1), balance(USD, 30, unsettled=True)),
                  TWO: state(balance(USDT, 90), balance(TMN, 90, unsettled=True))}
    assert not risk.assess_cash_batch(scopes, {ONE: candidates[ONE]}).allowed
    assert risk.assess_cash_batch(scopes, candidates).allowed
    result = choose_cash_allocation(risk, scopes, candidates, {"USDT": "3/5", "USD": "1/10", "TMN": "3/10"}, "30")
    assert result["selected"] == (ONE, TWO) and result["deviation_after"] == 0
    assert result["marked_loss_budget_used"] == 30


def test_cash_alternatives_choose_only_one_size_per_account():
    scopes = {ONE: state(balance(USDT, 100))}
    candidates = {ONE: {"small": state(balance(USDT, 70), balance(USD, 30, unsettled=True)),
                        "large": state(balance(USDT, 40), balance(USD, 60, unsettled=True))}}
    result = choose_cash_alternatives(policy(), scopes, candidates, {"USDT": "2/5", "USD": "3/5", "TMN": "0"}, "0")
    assert result["selected_candidates"] == ((ONE, "large"),)
    assert result["selected"] == (ONE,) and result["deviation_after"] == 0
    assert result["subsets_considered"] == 3


def test_cash_alternatives_find_jointly_best_routes_not_independent_nearest_targets():
    scopes, _ = simple()
    candidates = {ONE: {"usd": state(balance(USDT, 50), balance(USD, 50, unsettled=True)),
                        "tmn": state(balance(USDT, 50), balance(TMN, 50, unsettled=True))},
                  TWO: {"usd-only": state(balance(USDT, 50), balance(USD, 50, unsettled=True))}}
    result = choose_cash_alternatives(policy(), scopes, candidates, TARGET, "0")
    assert result["selected_candidates"] == ((ONE, "tmn"), (TWO, "usd-only"))
    assert result["deviation_after"] == 0 and result["subsets_considered"] == 6


def test_cash_alternatives_cannot_combine_two_partial_conversions_from_same_account():
    scopes = {ONE: state(balance(USDT, 100))}
    candidates = {ONE: {"a": state(balance(USDT, 70), balance(USD, 30, unsettled=True)),
                        "b": state(balance(USDT, 70), balance(USD, 30, unsettled=True))}}
    result = choose_cash_alternatives(policy(), scopes, candidates, {"USDT": "2/5", "USD": "3/5", "TMN": "0"}, "0")
    assert result["selected_candidates"] == ((ONE, "a"),)
    assert result["deviation_after"] == 60
    reversed_result = choose_cash_alternatives(policy(), scopes, {ONE: dict(reversed(list(candidates[ONE].items())))},
                                               {"USDT": "2/5", "USD": "3/5", "TMN": "0"}, "0")
    assert reversed_result["selected_candidates"] == result["selected_candidates"]


def test_cash_alternatives_respect_loss_budget_across_different_sizes():
    scopes = {ONE: state(balance(USDT, 100))}
    candidates = {ONE: {"cheap": state(balance(USDT, 75), balance(USD, 24, unsettled=True)),
                        "costly": state(balance(USDT, 50), balance(USD, 45, unsettled=True))}}
    result = choose_cash_alternatives(policy(), scopes, candidates, {"USDT": "1/2", "USD": "1/2", "TMN": "0"}, "1")
    assert result["selected_candidates"] == ((ONE, "cheap"),)
    assert result["marked_loss_budget_used"] == 1


@pytest.mark.parametrize("sizes", [[5], [2] * 8, [4] * 5, [0], [1] * 9])
def test_cash_alternatives_reject_unbounded_search(sizes):
    with pytest.raises(ValueError, match="allocation"):
        cash_choice_count(sizes)


def test_cash_alternatives_reject_duplicate_candidate_identity():
    scopes, candidates = simple()
    with pytest.raises(ValueError, match="distinct candidate"):
        choose_cash_alternatives(policy(), scopes, {scope: {"same": value} for scope, value in candidates.items()}, TARGET, "2")


def test_cash_choice_count_includes_no_trade_and_accepts_exact_search_bound():
    assert cash_choice_count([1] * 8) == 256
    assert cash_choice_count([3, 3, 3, 1, 1, 1, 1]) == 1024
    assert cash_choice_count([4] * 4) == 625
