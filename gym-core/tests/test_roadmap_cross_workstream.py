"""Exact sizing, financial intelligence and prospective evidence regressions."""

from dataclasses import replace
from datetime import timedelta
from fractions import Fraction

import pytest

from gym.domain.accounting.cash_fx import CashFXTerms
from gym.domain.financial_statement_review import statement_ratios
from gym.domain.financial_statements import GAAP
from gym.domain.model import iso
from gym.services.prospective_inference import freeze_inference_plan, governed_inference
from tests.support import START
from tests.test_cash_fx_settlement import terms


def test_exact_fx_inverse_includes_both_fees_and_integer_rounding():
    quote = terms()
    sized = quote.size_for_credit(59_900, available_source_quanta=510_000, at=quote.send_at)
    assert sized.source_quanta == 499_996
    assert sized.destination_credit_quanta == 59_900
    assert sized.source_debit_quanta == 509_996
    assert replace(sized, source_quanta=sized.source_quanta - 1).destination_credit_quanta < 59_900
    assert CashFXTerms.from_body(sized.body()) == sized
    assert sized.quote_evidence_ref == quote.quote_evidence_ref
    assert sized.max_source_quanta == quote.max_source_quanta
    assert quote.source_quanta == 1_000_001


@pytest.mark.parametrize("target,available,change", [(59_900, 509_995, {}), (59_900, 2_000_000, {"max_source_quanta": 499_995}),
                                                      (0, 2_000_000, {}), (True, 2_000_000, {}),
                                                      (59_900, True, {}), (10**30, 2_000_000, {})])
def test_fx_inverse_refuses_unfunded_or_unbounded_size(target, available, change):
    quote = terms(**change)
    with pytest.raises(ValueError):
        quote.size_for_credit(target, available_source_quanta=available, at=quote.send_at)


def test_fx_inverse_refuses_expired_quote():
    quote = terms(quote_expires_at=terms().send_at)
    with pytest.raises(ValueError):
        quote.size_for_credit(10, available_source_quanta=2_000_000, at=quote.send_at)


def selected(label, concept, value, *, decimals="INF", basis="DURATION", start="2025-01-01", end="2025-12-31", unit="USD"):
    return {"label": label, "concept": "{" + GAAP + "}" + concept, "value": value, "decimals": decimals,
            "unit": unit, "context": {"entity": {"scheme": "issuer", "identifier": "a"}, "dimensions": {},
                                         "basis": basis, "start": start, "end": end}, "fact_ids": [label],
            "locators": ["fact:" + label]}


def ratio_request(kind="NET_MARGIN"):
    return [{"id": "metric", "kind": kind, "bindings": {"numerator": "income", "denominator": "revenue"}}]


def test_exact_ratio_reports_fraction_provenance_and_rounding_interval():
    rows = {"income": selected("income", "NetIncomeLoss", "12", decimals="0"),
            "revenue": selected("revenue", "Revenues", "100", decimals="0")}
    result, = statement_ratios(ratio_request(), rows)
    assert result["value"] == "3/25"
    assert Fraction(result["rounding_lower"]) == Fraction(23, 201)
    assert Fraction(result["rounding_upper"]) == Fraction(25, 199)
    assert result["fact_ids"] == ["income", "revenue"]
    assert result["accounting_semantics_verified"] is False


@pytest.mark.parametrize("value,decimals", [("0", "INF"), ("0.1", "0"), ("-1", "INF")])
def test_ratio_refuses_nonpositive_or_rounding_ambiguous_denominator(value, decimals):
    rows = {"income": selected("income", "NetIncomeLoss", "-12"),
            "revenue": selected("revenue", "Revenues", value, decimals=decimals)}
    result, = statement_ratios(ratio_request(), rows)
    assert result["status"] == "UNDEFINED_NONPOSITIVE_DENOMINATOR"
    assert result["value"] is None and result["rounding_upper"] is None


@pytest.mark.parametrize("change", [{"end": "2024-12-31"}, {"unit": "EUR"}, {"concept": "Assets"}])
def test_ratio_refuses_mismatched_concept_currency_or_period(change):
    rows = {"income": selected("income", "NetIncomeLoss", "12"),
            "revenue": selected("revenue", "Revenues", "100", **{k: v for k, v in change.items() if k != "concept"})}
    if "concept" in change:
        rows["revenue"]["concept"] = "{" + GAAP + "}" + change["concept"]
    with pytest.raises(ValueError):
        statement_ratios(ratio_request(), rows)


def inference_inputs():
    times = [iso(START + timedelta(minutes=i)) for i in range(41)]
    returns = {"control": [Fraction(i % 5 - 2, 1000) for i in range(40)],
               "challenger": [Fraction(i % 5 - 1, 1000) for i in range(40)]}
    assessment = {"assessment_sha256": "a" * 64, "attempt_ids": list(returns), "effective_trials": "2"}
    return times, returns, assessment


def test_preregistered_matched_strategy_control_uses_paired_excess_returns():
    times, returns, assessment = inference_inputs()
    plan = freeze_inference_plan({"hac_lags": 2, "mean_block_length": 4, "simulations": 99, "seed": 47,
                                  "benchmark_candidate_index": 0})
    result = governed_inference({"resolution": "1min", "inference_plan": plan}, times, returns, assessment,
                                candidate_attempt_ids=("control", "challenger"))
    assert result["benchmark_attempt_id"] == "control"
    assert result["benchmark"] == "FROZEN_COMPARISON_CANDIDATE"
    assert set(result["candidates"]) == {"challenger"}
    assert result["candidates"]["challenger"]["hac_mean_excess_return"]["mean"] == pytest.approx(0.001)
    assert result["funded_authority"] is False
    assert result["spa"]["status"] == "NOT_APPLICABLE_SINGLE_CHALLENGER"


@pytest.mark.parametrize("change", ["short", "extra", "duplicate", "nonfinite", "impossible"])
def test_prospective_inference_rejects_malformed_return_census(change):
    times, returns, assessment = inference_inputs()
    if change == "short":
        returns["challenger"].pop()
    elif change == "extra":
        returns["unregistered"] = list(returns["control"])
    elif change == "duplicate":
        assessment["attempt_ids"].append("control")
    elif change == "nonfinite":
        returns["control"][0] = float("nan")
    else:
        returns["control"][0] = Fraction(-2)
    plan = freeze_inference_plan({"hac_lags": 2, "mean_block_length": 4, "simulations": 99, "seed": 47})
    with pytest.raises(ValueError, match="return panel"):
        governed_inference({"resolution": "1min", "inference_plan": plan}, times, returns, assessment)
