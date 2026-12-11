"""Frozen, research-only external portfolio conformance; no execution API calls.

Run with the existing verification group. Outputs are diagnostic candidates, not
financial permits. No dependency is installed and no upstream model is pickled.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import inspect
import json
import platform
import sys
import time
import tracemalloc
import warnings
from datetime import UTC, datetime
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

PROTOCOL_SHA256 = "7ad504a05e29ba543db0611f7bf2c3675ebddd9e1c081f469fb0cb0d8dd19f7e"
ASSETS = ["AUSD", "BUSD"]


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def decode_weights(raw):
    """Strict numerical-candidate JSON, without executable objects or authority."""
    from gym.domain.model import strict_loads
    from gym.services.research_grounding import _number

    data = strict_loads(raw, what="external candidate")
    if type(data) is not dict or set(data) != {"schema", "assets", "weights", "protocol_sha256", "authority"}:
        raise ValueError("unexpected external candidate fields")
    if data["schema"] != "external-weights/1" or data["assets"] != ASSETS or data["authority"] != "NONE":
        raise ValueError("unsupported external candidate scope")
    if data["protocol_sha256"] != PROTOCOL_SHA256:
        raise ValueError("external candidate is not bound to the frozen protocol")
    values = data["weights"]
    if type(values) is not list or len(values) != 2:
        raise ValueError("two candidate weights are required")
    numbers = [_number(value) for value in values]
    if any(value < 0 or value > 1 for value in numbers) or abs(sum(numbers) - 1) > Decimal("0.000001"):
        raise ValueError("candidate violates bounded numerical budget")
    return [float(value) for value in numbers]


def _roundtrip(weights):
    record = {"schema": "external-weights/1", "assets": ASSETS,
              "weights": [format(float(value), ".17f") for value in weights],
              "protocol_sha256": PROTOCOL_SHA256, "authority": "NONE"}
    raw = json.dumps(record, sort_keys=True, allow_nan=False)
    decoded = decode_weights(raw)
    return {"record": record, "sha256": hashlib.sha256(raw.encode()).hexdigest(),
            "max_weight_error": max(abs(a - float(b)) for a, b in zip(decoded, weights, strict=True))}


def _measure(fn):
    tracemalloc.start()
    started = time.perf_counter()
    try:
        result = fn()
        elapsed = time.perf_counter() - started
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return result, {"elapsed_seconds": elapsed, "python_allocation_peak_bytes": peak,
                    "scope": "single call after imports; Python allocations only, excludes native solver memory"}


def _native_observations(returns):
    result = {}
    with localcontext() as context:
        context.prec = 100
        for column, asset in enumerate(ASSETS):
            price = Decimal(100)
            prices = [(0, price)]
            for position, row in enumerate(returns, 1):
                price *= 1 + Decimal(str(row[column]))
                prices.append((position, price))
            result[asset] = prices
    return result


def _prior():
    from skfolio.moments import EmpiricalCovariance, EmpiricalMu
    from skfolio.prior import EmpiricalPrior

    return EmpiricalPrior(mu_estimator=EmpiricalMu(), covariance_estimator=EmpiricalCovariance(ddof=1, nearest=False))


def _min_risk(matrix, solver, *, cap=1):
    from skfolio.optimization import MeanRisk

    return MeanRisk(prior_estimator=_prior(), min_weights=0, max_weights=cap, budget=1,
                    solver="CLARABEL", solver_params=solver, raise_on_failure=True, fallback=None).fit(matrix)


def _risk_parity(matrix, solver):
    from skfolio.optimization import RiskBudgeting

    return RiskBudgeting(prior_estimator=_prior(), min_weights=0, max_weights=1,
                         solver="CLARABEL", solver_params=solver, raise_on_failure=True, fallback=None).fit(matrix)


def _cvx_minimum(covariance, solver, *, cap=1):
    import cvxpy as cp

    weight = cp.Variable(2)
    problem = cp.Problem(cp.Minimize(cp.quad_form(weight, covariance)),
                         [weight >= 0, weight <= cap, cp.sum(weight) == 1])
    problem.solve(solver="CLARABEL", **solver)
    return {"status": problem.status, "weights": None if weight.value is None else weight.value.tolist()}


def _outcome(fn):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            value = fn()
        except Exception as error:
            return {"kind": "REJECTED", "error_type": type(error).__name__, "message": str(error)[:500],
                    "warnings": [str(item.message)[:300] for item in caught]}
    if hasattr(value, "weights_"):
        value = {"weights": None if value.weights_ is None else value.weights_.tolist()}
    return {"kind": "RETURNED", "value": value, "warnings": [str(item.message)[:300] for item in caught]}


def _cost_check(matrix, weights):
    import numpy as np
    from skfolio import Portfolio

    bars = len(matrix)
    one_off, per_bar = 0.001, 0.001 / bars
    adjusted = Portfolio(X=matrix, weights=weights, previous_weights=np.zeros(2), transaction_costs=per_bar)
    wrong = Portfolio(X=matrix, weights=weights, previous_weights=np.zeros(2), transaction_costs=one_off)
    gross = matrix @ weights
    intended_total = one_off * float(np.abs(weights).sum())
    observed_total = float((gross - adjusted.returns).sum())
    wrong_total = float((gross - wrong.returns).sum())
    return {"evaluation_bars": bars, "one_off_rate": one_off, "converted_per_bar_rate": per_bar,
            "intended_arithmetic_cost": intended_total, "observed_arithmetic_cost": observed_total,
            "unconverted_negative_control_cost": wrong_total,
            "unconverted_multiple": wrong_total / intended_total,
            "conversion_pass": abs(observed_total - intended_total) <= 1e-12,
            "negative_control_detected": abs(wrong_total - intended_total) > 1e-12,
            "scope": "linear per-period return diagnostic; not self-financing ledger P&L or realized venue fees"}


def _fold(all_returns, fold, solver):
    import numpy as np

    from gym.domain.portfolio_policy import PortfolioPolicy

    train = all_returns[slice(*fold["train"])]
    evaluation = all_returns[slice(*fold["evaluation"])]
    covariance = np.cov(train, rowvar=False, ddof=1)
    cvx, cvx_time = _measure(lambda: _cvx_minimum(covariance, solver))
    minimum, minimum_time = _measure(lambda: _min_risk(train, solver))
    parity, parity_time = _measure(lambda: _risk_parity(train, solver))
    observations = _native_observations(train)
    native, native_time = _measure(lambda: PortfolioPolicy({"method": "risk-parity", "lookback": len(train)}, ASSETS).weights(observations))
    equal = PortfolioPolicy({"method": "equal"}, ASSETS).weights(observations)
    native_w = [float(native["weights"][asset]) for asset in ASSETS]
    exact_min, exact_parity = [Fraction(4, 5), Fraction(1, 5)], [Fraction(2, 3), Fraction(1, 3)]
    candidates = {"cvxpy_minimum_variance": cvx["weights"], "skfolio_minimum_variance": minimum.weights_.tolist(),
                  "skfolio_risk_parity": parity.weights_.tolist(), "native_risk_parity": native_w,
                  "native_equal_baseline": [float(equal["weights"][asset]) for asset in ASSETS]}
    errors = {name: max(abs(w - float(oracle)) for w, oracle in zip(weights,
              exact_parity if "parity" in name else exact_min, strict=True))
              for name, weights in candidates.items() if "baseline" not in name}
    # Refit the unchanged training slice while a separate future slice is mutated.
    changed = all_returns.copy()
    changed[slice(*fold["evaluation"])] *= 100
    refit = _min_risk(changed[slice(*fold["train"])], solver)
    causal_error = float(np.max(np.abs(refit.weights_ - minimum.weights_)))
    return {"fold": fold, "training_digest": _digest(train.tolist()), "covariance_ddof1": covariance.tolist(),
            "native_status": native["status"], "cvxpy_status": cvx["status"], "weights": candidates,
            "analytic_reference": {"minimum_variance": [str(x) for x in exact_min], "risk_parity": [str(x) for x in exact_parity]},
            "maximum_weight_errors": errors, "all_weight_errors_within_1e_5": all(value <= 1e-5 for value in errors.values()),
            "constraint_residuals": {name: {"sum_minus_one": sum(weights) - 1, "minimum": min(weights), "maximum": max(weights)} for name, weights in candidates.items()},
            "future_slice_mutation_weight_error": causal_error, "causal_slice_check_pass": causal_error <= 1e-12,
            "roundtrip": {name: _roundtrip(weights) for name, weights in candidates.items()},
            "cost_convention": _cost_check(evaluation, minimum.weights_),
            "measurements": {"cvxpy_minimum": cvx_time, "skfolio_minimum": minimum_time,
                             "skfolio_parity": parity_time, "native_parity": native_time}}


def _negative_controls(matrix, solver):
    import numpy as np

    from gym.domain.portfolio_policy import PortfolioPolicy

    observations = _native_observations(matrix)
    nan_matrix = matrix.copy()
    nan_matrix[0, 0] = np.nan
    bad_prices = _native_observations(matrix)
    bad_prices[ASSETS[0]][1] = (1, Decimal("NaN"))
    zero = np.zeros_like(matrix)
    native_zero = {asset: [(i, Decimal(100)) for i in range(len(matrix) + 1)] for asset in ASSETS}
    return {
        "infeasible_full_investment": {
            "cvxpy": _outcome(lambda: _cvx_minimum(np.cov(matrix, rowvar=False, ddof=1), solver, cap=0.4)),
            "skfolio": _outcome(lambda: _min_risk(matrix, solver, cap=0.4)),
            "native_cash_retention": PortfolioPolicy({"method": "equal", "max_weight": "0.4"}, ASSETS).weights(observations),
            "interpretation": "Different feasible sets: native retains cash; external full-investment constraint is infeasible. Direct replacement is not equivalent.",
        },
        "nonfinite_input": {
            "skfolio": _outcome(lambda: _min_risk(nan_matrix, solver)),
            "native": _outcome(lambda: PortfolioPolicy({"method": "risk-parity", "lookback": len(matrix)}, ASSETS).weights(bad_prices)),
        },
        "zero_variance": {
            "skfolio": _outcome(lambda: _min_risk(zero, solver)),
            "native": _outcome(lambda: PortfolioPolicy({"method": "risk-parity", "lookback": len(matrix)}, ASSETS).weights(native_zero)),
            "interpretation": "A mathematical solution does not establish a qualified allocation when observed variance is degenerate.",
        },
        "serialized_candidates": _serialization_controls(),
    }


def _serialization_controls():
    valid = {"schema": "external-weights/1", "assets": ASSETS, "weights": ["0.8", "0.2"],
             "protocol_sha256": PROTOCOL_SHA256, "authority": "NONE"}
    cases = {
        "nonfinite_string": json.dumps({**valid, "weights": ["NaN", "0.2"]}),
        "nonfinite_number": json.dumps({**valid, "weights": [float("nan"), "0.2"]}),
        "numeric_float": json.dumps({**valid, "weights": [0.8, "0.2"]}),
        "duplicate_key": json.dumps(valid)[:-1] + ', "authority": "FUNDED"}',
        "authority_escalation": json.dumps({**valid, "authority": "FUNDED"}),
        "wrong_protocol": json.dumps({**valid, "protocol_sha256": "0" * 64}),
        "excess_budget": json.dumps({**valid, "weights": ["0.8", "0.8"]}),
        "insufficient_budget": json.dumps({**valid, "weights": ["0", "0"]}),
    }
    return {name: _outcome(lambda raw=raw: decode_weights(raw)) for name, raw in cases.items()}


def _acceptance_checks(folds, negatives, tolerances):
    checks = {}
    for index, row in enumerate(folds, 1):
        prefix = f"fold_{index}"
        checks[prefix + "_weights"] = all(error <= tolerances["absolute_weight"] for error in row["maximum_weight_errors"].values())
        checks[prefix + "_constraints"] = all(abs(residual["sum_minus_one"]) <= tolerances["budget"]
            and residual["minimum"] >= -tolerances["budget"] and residual["maximum"] <= 1 + tolerances["budget"]
            for residual in row["constraint_residuals"].values())
        checks[prefix + "_roundtrip"] = all(item["max_weight_error"] <= tolerances["arithmetic_return"] for item in row["roundtrip"].values())
        checks[prefix + "_causal_slice"] = row["causal_slice_check_pass"]
        checks[prefix + "_cost_conversion"] = row["cost_convention"]["conversion_pass"]
        checks[prefix + "_cost_negative_control"] = row["cost_convention"]["negative_control_detected"]
    infeasible = negatives["infeasible_full_investment"]
    checks["infeasible_external_budget"] = (infeasible["cvxpy"]["kind"] == "RETURNED"
        and infeasible["cvxpy"]["value"]["status"] == "infeasible"
        and infeasible["cvxpy"]["value"]["weights"] is None and infeasible["skfolio"]["kind"] == "REJECTED")
    native_cash = infeasible["native_cash_retention"]
    checks["different_native_cash_semantics_observed"] = (native_cash["status"] == "READY"
        and all(Decimal(value) == Decimal("0.4") for value in native_cash["weights"].values()))
    checks["nonfinite_inputs_refused"] = all(item["kind"] == "REJECTED" for item in negatives["nonfinite_input"].values())
    zero = negatives["zero_variance"]
    checks["zero_variance_refusals_observed"] = (zero["skfolio"]["kind"] == "REJECTED"
        and zero["native"]["kind"] == "RETURNED" and zero["native"]["value"]["status"] == "ZERO_VARIANCE")
    checks["malformed_candidates_refused"] = all(item["kind"] == "REJECTED" for item in negatives["serialized_candidates"].values())
    return checks


def run_conformance(protocol_path):
    raw = Path(protocol_path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != PROTOCOL_SHA256:
        raise ValueError("protocol bytes differ from the preregistered version")
    protocol = json.loads(raw)
    versions = {name: importlib.metadata.version(name) for name in ("cvxpy", "skfolio", "numpy", "scipy", "scikit-learn", "clarabel")}
    if any(versions[key] != value for key, value in protocol["packages"].items()):
        raise ValueError("installed comparator versions differ from the frozen protocol")
    import cvxpy
    import numpy as np
    from skfolio.optimization import MeanRisk, RiskBudgeting

    data = protocol["data"]
    matrix = np.array(data["pattern"] * data["repetitions"], dtype=float)
    solver = {key: value for key, value in protocol["solver"].items() if key != "name"}
    folds = [_fold(matrix, fold, solver) for fold in protocol["folds"]]
    negatives = _negative_controls(matrix[:20], solver)
    hashes = {str(Path(inspect.getsourcefile(obj)).name): hashlib.sha256(Path(inspect.getsourcefile(obj)).read_bytes()).hexdigest()
              for obj in (cvxpy.Problem, MeanRisk, RiskBudgeting)}
    checks = _acceptance_checks(folds, negatives, protocol["tolerances"])
    positive = all(value for key, value in checks.items() if key.startswith("fold_"))
    return {"schema": "external-portfolio-conformance/1", "protocol_id": protocol["protocol_id"],
            "protocol_sha256": PROTOCOL_SHA256, "input_digest": _digest(matrix.tolist()),
            "recorded_at_utc": datetime.now(UTC).isoformat(), "versions": versions, "installed_source_sha256": hashes,
            "platform": {"python": sys.version.split()[0], "os": platform.system(), "architecture": platform.machine()},
            "positive_conformance_pass": positive, "all_preregistered_checks_pass": all(checks.values()),
            "acceptance_checks": checks, "failed_checks": [key for key, value in checks.items() if not value],
            "folds": folds, "negative_controls": negatives,
            "decision": "RETAIN_AS_VERIFICATION_ONLY; DO_NOT_REPLACE_NATIVE_FINANCIAL_POLICY",
            "funded_authority": False, "empirical_task_utility": "NOT_ESTABLISHED",
            "limits": protocol["limits"] + ["External budget/cash and degenerate-data semantics differ from the native policy.",
                                            "Observed timing and Python allocation peaks are not throughput or total-memory benchmarks."]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.output.exists():
        raise ValueError("preserve prior results; choose a fresh output path")
    result = run_conformance(args.protocol)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "positive_conformance_pass": result["positive_conformance_pass"], "decision": result["decision"]}))
    return 0 if result["all_preregistered_checks_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
