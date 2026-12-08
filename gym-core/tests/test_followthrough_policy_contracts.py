"""Allocation targets checked against independent covariance and cash-budget examples."""
from __future__ import annotations

from datetime import timedelta
from decimal import ROUND_DOWN, localcontext
from decimal import Decimal as D
from fractions import Fraction

import pytest

from gym.domain.portfolio_policy import PortfolioPolicy
from tests.support import START

SYMBOLS = ("BTCUSDT", "ETHUSDT")


def observations(reverse=False):
    # Exactly three completed returns, with standard deviations10% and20%.
    prices = ([100, 90, 90, 99], [100, 80, 80, 96])
    if reverse:
        prices = prices[::-1]
    return {s: [(START + timedelta(days=i), D(p)) for i, p in enumerate(values)] for s, values in zip(SYMBOLS, prices)}


def test_policy_defaults_and_boundaries_publish_the_full_paper_contract():
    policy = PortfolioPolicy({}, SYMBOLS)
    assert policy.description == {"method": "equal", "lookback": 20, "rebalance_seconds": 60,
        "max_weight": "1", "cash_buffer": "0", "correlation_limit": None, "correlation_cap": "1",
        "max_drawdown": None, "daily_loss_limit": None, "rebalance": False, "rebalance_threshold": "0.01"}
    assert policy.weights({}) == {"status": "READY", "weights": {s: "0.500000000000" for s in SYMBOLS},
                                  "risk_contribution_error": None}
    for key, low, high in (("lookback", 3, 500), ("rebalance_seconds", 60, 604800)):
        for valid in (low, high):
            assert PortfolioPolicy({key: valid}, SYMBOLS).description[key] == valid
        for invalid in (low-1, high+1, True, float(low)):
            with pytest.raises(ValueError):
                PortfolioPolicy({key: invalid}, SYMBOLS)
    for key in ("cash_buffer", "correlation_limit", "rebalance_threshold"):
        assert PortfolioPolicy({key: "0"}, SYMBOLS).rates[key] == 0
        with pytest.raises(ValueError):
            PortfolioPolicy({key: "1"}, SYMBOLS)
    for key in ("max_weight", "correlation_cap"):
        assert PortfolioPolicy({key: "1"}, SYMBOLS).rates[key] == 1
    for key in ("max_weight", "correlation_cap", "max_drawdown", "daily_loss_limit"):
        with pytest.raises(ValueError):
            PortfolioPolicy({key: "0"}, SYMBOLS)
    for key in ("max_weight", "cash_buffer", "correlation_cap", "max_drawdown", "daily_loss_limit", "rebalance_threshold"):
        with pytest.raises(ValueError):
            PortfolioPolicy({key: "1.00001"}, SYMBOLS)


def test_option_flags_and_covariance_budget_do_not_coerce_invalid_risk_authority():
    for key in ("usdt_fx_risk", "rebalance", "cost_aware_rebalance"):
        for bad in (1, "true", None):
            with pytest.raises(ValueError):
                PortfolioPolicy({key: bad}, SYMBOLS)
    with pytest.raises(ValueError):
        PortfolioPolicy({"cost_aware_rebalance": True}, SYMBOLS)
    assert PortfolioPolicy({"cost_aware_rebalance": True, "rebalance": True}, SYMBOLS).cost_aware_rebalance
    for bad in ({"portfolio_volatility_target": "1.0001"}, {"volatility_model": "unknown"},
                {"expected_shortfall_limit": "1.01", "rebalance": True},
                {"expected_shortfall_limit": "0.1", "lookback": 19, "rebalance": True},
                {"expected_shortfall_limit": "0.1", "rebalance": False}):
        with pytest.raises(ValueError):
            PortfolioPolicy(bad, SYMBOLS)
    PortfolioPolicy({"expected_shortfall_limit": "1", "rebalance": True}, SYMBOLS)
    symbols100 = tuple(f"A{i}USDT" for i in range(100))
    PortfolioPolicy({"method": "hierarchical-risk-parity"}, symbols100)
    with pytest.raises(ValueError):
        PortfolioPolicy({"method": "hierarchical-risk-parity"}, symbols100 + ("EXTRA",))
    PortfolioPolicy({"method": "inverse-volatility", "lookback": 100}, symbols100)
    with pytest.raises(ValueError):
        PortfolioPolicy({"method": "inverse-volatility", "lookback": 100}, symbols100 + ("EXTRA",))


def test_inverse_volatility_and_correlation_caps_have_an_exact_analytic_allocation():
    policy = PortfolioPolicy({"method": "inverse-volatility", "lookback": 3}, SYMBOLS)
    result = policy.weights(observations())
    assert result == {"status": "READY", "weights": {SYMBOLS[0]: "0.666666666666", SYMBOLS[1]: "0.333333333333"},
                      "risk_contribution_error": None}
    capped = PortfolioPolicy({"method": "inverse-volatility", "lookback": 3, "correlation_limit": "0.99", "correlation_cap": "0.6"}, SYMBOLS)
    assert {s: D(v) for s,v in capped.weights(observations())["weights"].items()} == {SYMBOLS[0]: D("0.4"), SYMBOLS[1]: D("0.2")}
    cash = PortfolioPolicy({"cash_buffer": "0.2", "max_weight": "0.3"}, SYMBOLS)
    assert cash.weights({})["weights"] == {s: "0.300000000000" for s in SYMBOLS}


def test_covariance_history_uses_exact_aligned_prior_returns_and_rejects_bad_clocks():
    policy = PortfolioPolicy({"method": "inverse-volatility", "lookback": 3}, SYMBOLS)
    returns, covariance, shrinkage = policy._history(observations(), {}, 2, 3)
    assert returns == [[D("-.1"), D(0), D("0.1")], [D("-.2"), D(0), D("0.2")]]
    assert covariance == [[D("0.01"), D("0.02")], [D("0.02"), D("0.04")]] and shrinkage is None
    old = {s: [(START-timedelta(days=1), D("999999"))]+v for s,v in observations().items()}
    assert policy.weights(old) == policy.weights(observations())
    short = {s: v[:-1] for s,v in observations().items()}
    assert policy.weights(short)["status"] == "WARMING_UP"
    mismatch = observations()
    mismatch[SYMBOLS[1]][-1] = (START+timedelta(days=4), D(96))
    assert policy.weights(mismatch)["status"] == "WARMING_UP"
    gap = observations()
    for rows in gap.values():
        rows[-1] = (START+timedelta(days=4), rows[-1][1])
    assert policy.weights(gap)["status"] == "GAPPED_HISTORY"
    for bad in (D(0), D("-1"), D("NaN"), D("Infinity")):
        invalid = observations()
        invalid[SYMBOLS[1]][1] = (START+timedelta(days=1), bad)
        with pytest.raises(ValueError):
            policy.weights(invalid)
    for rows in gap.values():
        rows[-1] = rows[-2]
    with pytest.raises(ValueError):
        policy.weights(gap)


def test_volatility_target_scales_the_joint_portfolio_and_never_uses_spare_cash_as_leverage():
    opts = {"lookback": 3, "portfolio_volatility_target": "0.03"}
    result = PortfolioPolicy(opts, SYMBOLS).weights(observations())
    # Half of each perfectly co-moving asset has volatility .15. Scaling to
    # .03 therefore leaves .1 in each asset and .8 in cash.
    assert result["weights"] == {s: "0.100000000000" for s in SYMBOLS}
    report = result["portfolio_volatility"]
    assert set(report) == {"model", "unit", "target_per_bar", "unscaled_per_bar", "scale", "projected_per_bar", "leverage_allowed"}
    assert report["model"] == "joint-prior-covariance/1" and report["unit"] == "standard-deviation-per-closed-bar"
    assert {k: D(report[k]) for k in ("target_per_bar", "unscaled_per_bar", "scale", "projected_per_bar")} == {
        "target_per_bar": D("0.03"), "unscaled_per_bar": D("0.15"), "scale": D("0.2"), "projected_per_bar": D("0.03")}
    assert report["leverage_allowed"] is False
    high = PortfolioPolicy({**opts, "portfolio_volatility_target": "1"}, SYMBOLS).weights(observations())
    assert high["weights"] == {s: "0.500000000000" for s in SYMBOLS}
    assert D(high["portfolio_volatility"]["scale"]) == 1


def test_expected_shortfall_report_carries_the_empirical_tail_and_zero_loss_boundary():
    rows = {s: [(START+timedelta(days=i), D(p)) for i,p in enumerate([100, 60, 48]+[48]*18)] for s in SYMBOLS}
    policy = PortfolioPolicy({"lookback": 20, "rebalance": True, "expected_shortfall_limit": "0.1"}, SYMBOLS)
    out = policy.weights(rows)
    assert out["weights"] == {s: "0.125000000000" for s in SYMBOLS}
    report = out["expected_shortfall"]
    assert report == {"model": "historical-constant-target-es95/1", "confidence": "0.95", "history": 20,
        "worst_observations": 1, "unit": "loss-fraction-per-closed-bar", "limit_per_bar": "0.1",
        "unscaled_per_bar": "0.40", "scale": "0.250000000000", "scaled_per_bar": "0.10000000000000",
        "stress_losses_per_bar": ["0.40", "0.20", "0.0", "0.0", "0.0"], "realized_stress_replay": False,
        "scope": "Prior correlated bar returns with frozen current target weights, not executed margin or forced liquidation"}
    positive = {s: [(START+timedelta(days=i), D(100+i*i)) for i in range(21)] for s in SYMBOLS}
    out = policy.weights(positive)
    assert out["weights"] == {s: "0.500000000000" for s in SYMBOLS}
    assert D(out["expected_shortfall"]["unscaled_per_bar"]) == 0 and D(out["expected_shortfall"]["scale"]) == 1


def test_shrinkage_receipt_measures_half_l1_target_changes_on_the_same_weight_basis():
    policy = PortfolioPolicy({"method": "inverse-volatility", "lookback": 3,
                              "covariance_shrinkage": "ledoit-wolf-constant-correlation"}, SYMBOLS)
    first = policy.weights(observations())
    second = policy.weights(observations(True))
    assert first["weights"] == {SYMBOLS[0]: "0.666666666666", SYMBOLS[1]: "0.333333333333"}
    assert second["weights"] == {SYMBOLS[0]: "0.333333333333", SYMBOLS[1]: "0.666666666666"}
    a,b = first["covariance_shrinkage"], second["covariance_shrinkage"]
    assert a["turnover_raw"] is a["turnover_shrunk"] is None
    assert set(b) == {"method", "target", "intensity", "raw_status", "turnover_raw", "turnover_shrunk", "turnover_basis"}
    assert b["method"] == "ledoit-wolf-constant-correlation/1" and b["target"] == "constant-correlation"
    assert b["raw_status"] == "READY" and D(b["intensity"]) == 0  # sample already equals its constant-correlation target
    assert D(b["turnover_raw"]) == D(b["turnover_shrunk"]) == D("0.333333333333")
    assert b["turnover_basis"] == "half L1 change of successive target weights, not executed fills"


def test_risk_parity_publishes_actual_constrained_contributions_not_the_solver_target():
    policy = PortfolioPolicy({"method": "risk-parity", "lookback": 3, "max_weight": "0.4"}, SYMBOLS)
    result = policy.weights(observations())
    a,b = (D(result["weights"][s]) for s in SYMBOLS)
    # For perfect co-movement, risk contribution fractions are a/(a+2b)
    # and2b/(a+2b). Per-asset caps need not preserve equal risk.
    expected = abs(a/(a+2*b)-D("0.5"))
    assert D(result["risk_contribution_error"]) == pytest.approx(expected)
    assert result["risk_basis"] == "Realized target risk contributions after weight/correlation caps and rounding; constraints can prevent equal risk."
    assert expected > D("0.1")


def test_fx_risk_currency_and_range_model_metadata_cannot_claim_unobserved_history():
    fx = PortfolioPolicy({"usdt_fx_risk": True, "lookback": 3}, SYMBOLS).weights(observations())
    assert fx["risk_currency"] == "USDT"
    assert fx["risk_price_basis"] == "TMN closed price divided by prior qualified USDT/TMN midpoint"
    missing_range = PortfolioPolicy({"method": "inverse-volatility", "lookback": 3, "volatility_model": "parkinson-ewma"}, SYMBOLS)
    assert missing_range.weights(observations())["status"] == "WARMING_UP"


def orthogonal_observations():
    # Returns (-.1, 0, .1) and (.1, -.2, .1) have zero sample covariance.
    return {s: [(START + timedelta(days=i), D(p)) for i, p in enumerate(values)]
            for s, values in zip(SYMBOLS, (["100", "90", "90", "99"], ["100", "110", "88", "96.8"]))}


@pytest.mark.parametrize("status", ["WARMING_UP", "ZERO_VARIANCE", "GAPPED_HISTORY"])
def test_unready_target_reports_explicit_zero_exposure_for_every_symbol(status):
    rows = {} if status == "WARMING_UP" else observations()
    if status == "ZERO_VARIANCE":
        rows[SYMBOLS[1]] = [(at, D(100)) for at, _ in rows[SYMBOLS[1]]]
    elif status == "GAPPED_HISTORY":
        for values in rows.values():
            values[-1] = (START + timedelta(days=4), values[-1][1])
    out = PortfolioPolicy({"method": "inverse-volatility", "lookback": 3}, SYMBOLS).weights(rows)
    assert out == {"status": status, "weights": dict.fromkeys(SYMBOLS, "0"), "risk_contribution_error": None}


def test_positive_subunit_prices_preserve_dimensionless_return_allocation():
    rows = {s: [(at, price / D(1000)) for at, price in values] for s, values in observations().items()}
    out = PortfolioPolicy({"method": "inverse-volatility", "lookback": 3}, SYMBOLS).weights(rows)
    assert out["weights"] == {SYMBOLS[0]: "0.666666666666", SYMBOLS[1]: "0.333333333333"}


@pytest.mark.parametrize("method", ["inverse-volatility", "risk-parity", "hierarchical-risk-parity"])
def test_single_market_history_has_a_defined_public_target_or_explicit_hrp_degeneracy(method):
    symbol = SYMBOLS[0]
    out = PortfolioPolicy({"method": method, "lookback": 3}, (symbol,)).weights({symbol: observations()[symbol]})
    assert out["status"] == ("DEGENERATE_COVARIANCE" if method == "hierarchical-risk-parity" else "READY")
    assert out["weights"] == {symbol: "0" if method == "hierarchical-risk-parity" else "1.000000000000"}


def test_parkinson_covariance_uses_every_return_bar_range_and_the_shared_sigma_scale():
    rows = {}
    for symbol, factors in zip(SYMBOLS, ([2, 4, 1, 2], [2, 2, 2, 2])):
        rows[symbol] = [(at, price, price * factor, price) for (at, price), factor in zip(observations()[symbol], factors)]
    result = PortfolioPolicy({"method": "inverse-volatility", "lookback": 3, "volatility_model": "parkinson-ewma"}, SYMBOLS).weights(rows)
    # For high/low=2**m, the Parkinson variance is m**2 * ln(2)/4.
    # The first asset's three return-bar factors 4,1,2 give
    # [(.94**2)*1 + .06/4]*ln(2) = .8986*ln(2).
    # The second stays at .25*ln(2); the common logarithm cancels.
    with localcontext() as ctx:
        ctx.prec = 90
        a = D("0.25").sqrt() / (D("0.8986").sqrt() + D("0.25").sqrt())
        expected = [v.quantize(D("0.000000000001"), rounding=ROUND_DOWN) for v in (a, 1-a)]
    assert result["status"] == "READY" and result["volatility_model"] == "parkinson-ewma/1"
    assert [D(result["weights"][s]) for s in SYMBOLS] == expected


def test_zero_high_low_variance_never_becomes_a_division_or_a_ready_target():
    rows = {s: [(at, price, price, price) for at, price in values] for s, values in observations().items()}
    out = PortfolioPolicy({"method": "inverse-volatility", "lookback": 3, "volatility_model": "parkinson-ewma"}, SYMBOLS).weights(rows)
    assert out == {"status": "ZERO_VARIANCE", "weights": dict.fromkeys(SYMBOLS, "0"), "risk_contribution_error": None}


def test_hrp_report_declares_its_actual_algorithm_and_analytic_two_asset_allocation():
    out = PortfolioPolicy({"method": "hierarchical-risk-parity", "lookback": 3}, SYMBOLS).weights(observations())
    assert out == {"status": "READY", "weights": {SYMBOLS[0]: "0.800000000000", SYMBOLS[1]: "0.200000000000"},
                   "risk_contribution_error": None, "hierarchical_risk_parity": {
                       "method": "single-linkage-inverse-variance-bisect/1", "leaf_order": list(SYMBOLS),
                       "basis": "prior aligned closed-bar covariance, paper target weights only"}}


def test_zero_correlation_threshold_is_inclusive_and_group_caps_use_the_available_budget():
    out = PortfolioPolicy({"lookback": 3, "correlation_limit": "0", "correlation_cap": "0.5"}, SYMBOLS).weights(orthogonal_observations())
    assert out["weights"] == dict.fromkeys(SYMBOLS, "0.250000000000")
    out = PortfolioPolicy({"lookback": 3, "cash_buffer": "0.2", "correlation_limit": "0.99", "correlation_cap": "0.6"}, SYMBOLS).weights(observations())
    assert out["weights"] == dict.fromkeys(SYMBOLS, "0.300000000000")


def test_zero_joint_risk_cannot_claim_a_measured_positive_volatility_target():
    rows = observations()
    rows[SYMBOLS[1]] = [(START + timedelta(days=i), D(p)) for i, p in enumerate([100, 110, 110, 99])]
    out = PortfolioPolicy({"lookback": 3, "portfolio_volatility_target": "0.01"}, SYMBOLS).weights(rows)
    assert out == {"status": "DEGENERATE_COVARIANCE", "weights": dict.fromkeys(SYMBOLS, "0"), "risk_contribution_error": None}


def test_perfectly_opposed_returns_cannot_claim_positive_equal_risk_convergence():
    rows = observations()
    rows[SYMBOLS[1]] = [(START + timedelta(days=i), D(p)) for i, p in enumerate([100, 110, 110, 99])]
    out = PortfolioPolicy({"method": "risk-parity", "lookback": 3}, SYMBOLS).weights(rows)
    # With covariance [[.01, -.01], [-.01, .01]], equal positive risk
    # contributions do not exist: a=b makes both zero, otherwise one is negative.
    assert out == {"status": "NO_CONVERGENCE", "weights": dict.fromkeys(SYMBOLS, "0"), "risk_contribution_error": None}


def test_es_limit_above_observed_loss_never_scales_up_existing_risk():
    rows = {s: [(START + timedelta(days=i), D(p)) for i, p in enumerate([100] + [90] * 20)] for s in SYMBOLS}
    out = PortfolioPolicy({"lookback": 20, "rebalance": True, "expected_shortfall_limit": "0.2"}, SYMBOLS).weights(rows)
    assert out["weights"] == dict.fromkeys(SYMBOLS, "0.500000000000")
    assert D(out["expected_shortfall"]["unscaled_per_bar"]) == D("0.1")
    assert D(out["expected_shortfall"]["scale"]) == 1


def test_risk_parity_report_uses_squared_exposure_on_independent_asset_returns():
    out = PortfolioPolicy({"method": "risk-parity", "lookback": 3}, SYMBOLS).weights(orthogonal_observations())
    assert set(out) == {"status", "weights", "risk_contribution_error", "risk_basis"}
    assert out["status"] == "READY"
    a, b = [D(out["weights"][s]) for s in SYMBOLS]
    # Independent assets have variances .01 and .03, so marginal risk
    # contributions are .01*a**2 and .03*b**2, not their covariance diagonals.
    total = D("0.01") * a*a + D("0.03") * b*b
    error = abs(D("0.01") * a*a / total - D("0.5"))
    assert error <= D("0.0001")
    assert D(out["risk_contribution_error"]) == pytest.approx(error, abs=D("0.000000000001"))


def test_rounded_zero_risk_target_has_no_invented_risk_contribution_fraction():
    out = PortfolioPolicy({"method": "risk-parity", "lookback": 3, "max_weight": "0.0000000000001"}, SYMBOLS).weights(orthogonal_observations())
    assert out["status"] == "READY"
    assert {s: D(value) for s, value in out["weights"].items()} == dict.fromkeys(SYMBOLS, D(0))
    assert out["risk_contribution_error"] is None


def test_equal_targets_preserve_the_exact_cash_budget_at_a_64_character_boundary():
    buffer = "0.00000000000100000000000000000000000000000000000000000000000001"
    symbols = ("A", "B", "C")
    out = PortfolioPolicy({"cash_buffer": buffer}, symbols).weights({})
    exact_budget = Fraction(1) - Fraction(buffer)
    targets = [Fraction(out["weights"][s]) for s in symbols]
    # Equal unconstrained shares of this exact budget all sit just below
    # the next 12-place tick; no ordering-dependent winner is selected.
    assert targets == [Fraction(333333333332, 10**12)] * 3
    assert sum(targets) <= exact_budget


def test_unit_volatility_scale_cannot_round_a_64_character_asset_cap_upward():
    with localcontext() as ctx:
        ctx.prec = 100
        cap = format(D("0.333333333333") - D("1e-62"), "f")
    out = PortfolioPolicy({"lookback": 3, "max_weight": cap, "portfolio_volatility_target": "1"}, SYMBOLS).weights(observations())
    assert D(out["portfolio_volatility"]["scale"]) == 1
    targets = [Fraction(out["weights"][s]) for s in SYMBOLS]
    assert targets == [Fraction(333333333332, 10**12)] * 2
    assert all(value <= Fraction(cap) for value in targets)


def test_correlated_group_publication_never_rounds_above_its_exact_decimal_cap():
    with localcontext() as ctx:
        ctx.prec = 100
        cap = format(D("0.6") - D("1e-62"), "f")
    out = PortfolioPolicy({"lookback": 3, "correlation_limit": "0.99", "correlation_cap": cap}, SYMBOLS).weights(observations())
    targets = [Fraction(out["weights"][s]) for s in SYMBOLS]
    assert targets == [Fraction(299999999999, 10**12)] * 2
    assert sum(targets) <= Fraction(cap)
