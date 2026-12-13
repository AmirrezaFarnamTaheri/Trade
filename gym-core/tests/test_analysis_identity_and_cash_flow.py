"""Frozen control identity and cash-flow ratios use explicit evidence bindings."""

from datetime import timedelta
from fractions import Fraction

import pytest

from gym.domain.financial_statement_review import statement_ratios
from gym.domain.financial_statements import GAAP
from gym.domain.model import iso
from gym.services.prospective_inference import freeze_inference_plan, governed_inference
from tests.support import START


def test_frozen_control_independent_of_mapping_order():
    times = [iso(START + timedelta(minutes=i)) for i in range(41)]
    returns = {"challenger": [Fraction(i % 5 - 1, 1000) for i in range(40)],
               "control": [Fraction(i % 5 - 2, 1000) for i in range(40)]}
    assessment = {"assessment_sha256": "a" * 64, "attempt_ids": list(returns), "effective_trials": "2"}
    plan = freeze_inference_plan({"hac_lags": 2, "mean_block_length": 4, "simulations": 99, "seed": 47,
                                  "benchmark_candidate_index": 0})
    config = {"resolution": "1min", "inference_plan": plan}
    result = governed_inference(config, times, returns, assessment, candidate_attempt_ids=("control", "challenger"))
    assert result["benchmark_attempt_id"] == "control"
    assert set(result["candidates"]) == {"challenger"}
    assert result["candidates"]["challenger"]["hac_mean_excess_return"]["mean"] == pytest.approx(0.001)
    for invalid in (None, ("control", "control"), ("control", "other")):
        with pytest.raises(ValueError, match="frozen candidate"):
            governed_inference(config, times, returns, assessment, candidate_attempt_ids=invalid)


def _fact(label, concept, value, *, end="2025-12-31", decimals="0"):
    return {"concept": "{" + GAAP + "}" + concept, "value": value, "decimals": decimals, "unit": "USD",
            "context": {"entity": {"scheme": "issuer", "identifier": "a"}, "dimensions": {},
                        "basis": "DURATION", "start": "2025-01-01", "end": end},
            "fact_ids": [label], "locators": ["fact:" + label]}


def _fcf(capex="20", revenue="100", *, end="2025-12-31"):
    selected = {"ocf": _fact("ocf", "NetCashProvidedByUsedInOperatingActivities", "35"),
                "capex": _fact("capex", "PaymentsToAcquirePropertyPlantAndEquipment", capex, end=end),
                "revenue": _fact("revenue", "Revenues", revenue)}
    return statement_ratios([{"id": "fcf", "kind": "FREE_CASH_FLOW_MARGIN",
                              "bindings": {"operating_cash_flow": "ocf", "capex": "capex", "revenue": "revenue"}}], selected)[0]


def test_free_cash_flow_margin_exact_interval_and_fact_provenance():
    result = _fcf()
    assert result["value"] == "3/20"
    assert Fraction(result["rounding_lower"]) == Fraction(28, 201)
    assert Fraction(result["rounding_upper"]) == Fraction(32, 199)
    assert result["fact_ids"] == ["ocf", "capex", "revenue"]
    assert result["accounting_semantics_verified"] is False


def test_free_cash_flow_margin_rejects_sign_and_period_mismatch():
    with pytest.raises(ValueError, match="capital expenditure"):
        _fcf(capex="-20")
    with pytest.raises(ValueError, match="reporting periods"):
        _fcf(end="2024-12-31")
    assert _fcf(revenue="0")["status"] == "UNDEFINED_NONPOSITIVE_DENOMINATOR"
