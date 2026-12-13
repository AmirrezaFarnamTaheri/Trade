"""Finite DCF verified by rational arithmetic; synthetic facts grant no authority."""
import copy
from datetime import timedelta
from decimal import Decimal, localcontext
from fractions import Fraction

import pytest

from gym.services.investment_thesis import evaluate_thesis
from gym.services.research_protocol import ResearchProtocol
from tests.support import START
from tests.test_evidence_semantics import add, fact, reference, revision


def example():
    cash = fact()
    shares = fact("10", series="shares", unit="shares")
    shares["evidence"]["measure"] = {"kind": "SHARES", "currency": None, "scale": 0}
    shares["evidence"]["reporting_context"].update(concept="SharesOutstanding", basis="INSTANT", period_start=START.isoformat())
    rights = fact("Synthetic common-equity residual-claim declaration; no legal entitlement asserted.",
                  series="holder-rights", kind="NEWS", unit="text")
    del rights["measured_at"]
    rights["evidence"]["measure"] = {"kind": "TEXT", "currency": None, "scale": 0}
    rights["evidence"]["reporting_context"].update(concept="CommonEquityResidualClaim", basis="INSTANT", period_start=START.isoformat())
    for row in (cash, shares, rights):
        row["evidence"]["rights"]["uses"].append("DISPLAY")
        row["evidence"]["reporting_context"]["dimensions"]["claim_id"] = "synthetic-equity:common"
    request = {
        "thesis_id": "synthetic-common-equity-review", "subject": cash["subject"], "claim_id": "synthetic-equity:common",
        "as_of": START.isoformat(), "expires_at": (START + timedelta(days=1)).isoformat(),
        "synthetic": True, "claim_kind": "COMMON_EQUITY", "cashflow_reference": reference(cash),
        "shares_reference": reference(shares), "holder_rights_reference": reference(rights),
        "scenarios": [{"name": "flat-two-years", "currency": "USD", "growth_rates": ["0", "0"],
                       "discount_rate": "0.1", "terminal_multiple": "0",
                       "assumption_basis": "Synthetic two-year finite cash-flow scenario with no terminal value.",
                       "calibration_id": None}],
        "invalidation_rules": [{"reference": reference(cash), "operator": "LT", "threshold": "80", "unit": "USD",
                                "reason": "Declared holder cash flow below the scenario's minimum support."}],
        "max_age_seconds": 366 * 86400,
        "workflow_costs": {"status": "DECLARED_SCENARIO", "currency": "USD", "data": "0", "compute": "1",
                           "labor": "2", "other": "0", "basis": "Synthetic workflow-cost assumptions; not observed expenses."},
    }
    return [cash, shares, rights], request


def ingest(ledger, rows):
    return ledger.ingest_observations({"observations": rows})["imported_ids"]


def test_end_to_end_source_linked_scenario_matches_independent_fraction_oracle(tmp_path):
    rows, request = example()
    with ResearchProtocol(tmp_path, store="demo", clock=lambda: START) as ledger:
        source_ids = ingest(ledger, rows)
        changes = ledger.conn.total_changes
        result = evaluate_thesis(ledger, request)
        assert ledger.conn.total_changes == changes and not ledger.conn.in_transaction
        assert result["status"] == "HYPOTHETICAL_REVIEW"
        scenario = result["scenarios"][0]
        # Hand-defined cash flows and rational discount factors, independent of
        # the implementation's iterative Decimal projection.
        expected = (Fraction(100, 1) / Fraction(11, 10) + Fraction(100, 1) / Fraction(121, 100)) / 10
        with localcontext() as context:
            context.prec = 160
            oracle = Decimal(expected.numerator) / Decimal(expected.denominator)
            assert abs(Decimal(scenario["intrinsic_scenario_per_share"]) - oracle) < Decimal("1e-150")
        assert scenario["per_share_unit"] == "USD/share"
        assert all(row["basis_observation_ids"] == source_ids for row in scenario["annual_projection"])
        assert result["workflow_costs"]["total"] == "3"
        assert result["market_mark"] is None and result["account_nav"] is None
        assert result["task_utility"] == "NOT_MEASURED" and result["synthetic"] is True
        assert all(result[key] is False for key in ("funded_authority", "order_submitted", "promotion_authority",
                                                    "rights_verified", "holder_rights_verified", "source_authenticity_verified"))
        assert evaluate_thesis(ledger, request) == result


def test_divergent_growth_and_terminal_assumptions_remain_scenarios_not_probabilities(tmp_path):
    rows, request = example()
    request["scenarios"] = [{**request["scenarios"][0], "name": "growth", "growth_rates": ["0.1", "-0.2"], "terminal_multiple": "2"}]
    with ResearchProtocol(tmp_path, store="demo", clock=lambda: START) as ledger:
        ingest(ledger, rows)
        scenario = evaluate_thesis(ledger, request)["scenarios"][0]
        expected = (Fraction(110) / Fraction(11, 10) + Fraction(88 + 176) / Fraction(121, 100)) / 10
        with localcontext() as context:
            context.prec = 160
            assert abs(Decimal(scenario["intrinsic_scenario_per_share"]) - Decimal(expected.numerator) / Decimal(expected.denominator)) < Decimal("1e-150")
        assert scenario["probability"] is None and scenario["calibration_status"] == "UNESTABLISHED"


@pytest.mark.parametrize("mutation", [
    "zero-shares", "wrong-share-unit", "revenue-is-not-holder-cash", "wrong-scenario-currency",
    "string-boolean", "nonexistent-calibration", "nan-discount", "nan-growth", "negative-terminal",
    "unsupported-holder-claim", "wrong-invalidation-unit", "invented-approval", "wrong-share-class",
])
def test_material_model_contract_failures_are_rejected(tmp_path, mutation):
    rows, request = example()
    if mutation == "zero-shares":
        rows[1]["value"] = "0"
    elif mutation == "wrong-share-unit":
        rows[1]["unit"] = "USD"
        rows[1]["evidence"]["measure"] = {"kind": "MONEY", "currency": "USD", "scale": 0}
        request["shares_reference"] = reference(rows[1])
    elif mutation == "revenue-is-not-holder-cash":
        rows[0]["evidence"]["reporting_context"]["concept"] = "Revenue"
    elif mutation == "wrong-scenario-currency":
        request["scenarios"][0]["currency"] = "EUR"
    elif mutation == "string-boolean":
        request["synthetic"] = "false"
    elif mutation == "nonexistent-calibration":
        request["scenarios"][0]["calibration_id"] = "not-a-real-calibration"
    elif mutation == "nan-discount":
        request["scenarios"][0]["discount_rate"] = "NaN"
    elif mutation == "nan-growth":
        request["scenarios"][0]["growth_rates"] = ["NaN"]
    elif mutation == "negative-terminal":
        request["scenarios"][0]["terminal_multiple"] = "-1"
    elif mutation == "unsupported-holder-claim":
        request["claim_kind"] = "TOKEN_PRICE_TRACKS_REVENUE"
    elif mutation == "wrong-invalidation-unit":
        request["invalidation_rules"][0]["unit"] = "EUR"
    elif mutation == "wrong-share-class":
        rows[1]["evidence"]["reporting_context"]["dimensions"]["claim_id"] = "synthetic-equity:preferred"
    else:
        request["approved"] = True
    with ResearchProtocol(tmp_path, store="demo", clock=lambda: START) as ledger:
        ingest(ledger, rows)
        changes = ledger.conn.total_changes
        with pytest.raises(ValueError):
            evaluate_thesis(ledger, request)
        assert ledger.conn.total_changes == changes and not ledger.conn.in_transaction


def test_current_invalidation_abstention_and_historical_receipts_are_distinct(tmp_path):
    clock = {"at": START}
    rows, request = example()
    with ResearchProtocol(tmp_path, store="demo", clock=lambda: clock["at"]) as ledger:
        initial = ingest(ledger, rows)
        clock["at"] += timedelta(minutes=1)
        add(ledger, revision(rows[0], initial[0], clock["at"], value="70"))
        stale = evaluate_thesis(ledger, request)
        assert stale["status"] == "ABSTAIN" and stale["reason"] == "SUPERSEDED_AT_CONSUMPTION"
        current = evaluate_thesis(ledger, {**request, "as_of": clock["at"].isoformat()})
        assert current["status"] == "INVALIDATED" and current["scenarios"] == []
        assert current["invalidation"][0]["value"] == "70"
        assert ledger.observation(reference(rows[0]), START)["value"] == "100"


@pytest.mark.parametrize("problem,reason", [
    ("missing", "MISSING_EVIDENCE"), ("conflict", "CONFLICTING_EVIDENCE"),
    ("denied-rights", "USAGE_RIGHTS_UNAVAILABLE"), ("unknown-cost", "WORKFLOW_COST_UNKNOWN"),
    ("expired", "THESIS_EXPIRED"), ("stale", "STALE_EVIDENCE"),
])
def test_missing_or_unusable_support_returns_explicit_abstention(tmp_path, problem, reason):
    rows, request = example()
    clock = {"at": START}
    if problem == "denied-rights":
        rows[0]["evidence"]["rights"]["status"] = "DENIED"
    elif problem == "unknown-cost":
        request["workflow_costs"].update(status="UNKNOWN", data=None, compute=None, labor=None, other=None)
    with ResearchProtocol(tmp_path, store="demo", clock=lambda: clock["at"]) as ledger:
        ingest(ledger, rows[1:] if problem == "missing" else rows)
        if problem == "conflict":
            duplicate = copy.deepcopy(rows[0])
            duplicate["value"] = "120"
            add(ledger, duplicate)
        elif problem == "expired":
            clock["at"] += timedelta(days=1)
        elif problem == "stale":
            clock["at"] += timedelta(seconds=11)
            request["max_age_seconds"] = 10
        result = evaluate_thesis(ledger, request)
        assert result["status"] == "ABSTAIN" and result["reason"] == reason
        assert result["scenarios"] == [] and not result["order_submitted"]


def test_real_label_does_not_convert_declared_facts_into_verified_claims(tmp_path):
    rows, request = example()
    request["synthetic"] = False
    with ResearchProtocol(tmp_path, clock=lambda: START) as ledger:
        ingest(ledger, rows)
        report = evaluate_thesis(ledger, request)
        assert not report["rights_verified"] and not report["source_authenticity_verified"]
        assert report["prospective_evidence"] == "NOT_ESTABLISHED"


def bank_example():
    rows, request = example()
    book = rows[0]
    book["series"] = "book-equity"
    book["evidence"]["reporting_context"].update(concept="CommonEquityBookValue", basis="INSTANT",
                                               period_start=START.isoformat())
    for row in rows:
        row["evidence"]["reporting_context"]["dimensions"]["sector"] = "banking"
    del request["cashflow_reference"]
    request.update(valuation_model="BANK_RESIDUAL_INCOME", book_equity_reference=reference(book), invalidation_rules=[])
    scenario = request["scenarios"][0]
    del scenario["growth_rates"]
    scenario.update(return_on_equity=["0.2", "0.15"], payout_ratios=["0.5", "0.4"], terminal_multiple="2")
    return rows, request


def test_bank_residual_income_matches_independent_rational_clean_surplus_oracle(tmp_path):
    rows, request = bank_example()
    with ResearchProtocol(tmp_path, store="demo", clock=lambda: START) as ledger:
        source_ids = ingest(ledger, rows)
        changes = ledger.conn.total_changes
        report = evaluate_thesis(ledger, request)
        assert report["model"] == "finite-bank-common-equity-residual-income/1"
        assert report["status"] == "HYPOTHETICAL_REVIEW"
        scenario = report["scenarios"][0]
        # Book 100 -> 110 -> 119.9; residuals 10 and 5.5; terminal residual multiple 2.
        expected = (Fraction(100) + Fraction(10, 1) / Fraction(11, 10)
                    + (Fraction(11, 2) + 11) / Fraction(121, 100)) / 10
        with localcontext() as context:
            context.prec = 160
            assert abs(Decimal(scenario["intrinsic_scenario_per_share"]) - Decimal(expected.numerator) / Decimal(expected.denominator)) < Decimal("1e-150")
        assert Decimal(scenario["annual_projection"][-1]["closing_book_equity"]) == Decimal("119.9")
        assert all(row["basis_observation_ids"] == source_ids for row in scenario["annual_projection"])
        assert scenario["clean_surplus_assumed"] and not scenario["capital_adequacy_verified"]
        assert not report["funded_authority"] and not report["rights_verified"]
        assert ledger.conn.total_changes == changes and not ledger.conn.in_transaction
        assert evaluate_thesis(ledger, request) == report


@pytest.mark.parametrize("mutation, message", [
    ("wrong-concept", "common-equity book value"), ("wrong-sector", "banking sector"),
    ("different-period", "same reporting instant"), ("negative-roe-payout", "negative bank earnings"),
    ("zero-cost", "positive cost of equity"), ("mismatched-payout", "matched annual"),
    ("insolvency", "positive common equity"),
])
def test_bank_model_rejects_ambiguous_claims_and_unsupported_scenarios(tmp_path, mutation, message):
    rows, request = bank_example()
    scenario = request["scenarios"][0]
    if mutation == "wrong-concept":
        rows[0]["evidence"]["reporting_context"]["concept"] = "TotalAssets"
    elif mutation == "wrong-sector":
        rows[1]["evidence"]["reporting_context"]["dimensions"]["sector"] = "insurance"
    elif mutation == "different-period":
        at = (START - timedelta(days=1)).isoformat()
        rows[1]["evidence"]["reporting_context"].update(period_start=at, period_end=at)
        rows[1]["measured_at"] = at
    elif mutation == "negative-roe-payout":
        scenario["return_on_equity"] = ["-0.1", "0.15"]
    elif mutation == "zero-cost":
        scenario["discount_rate"] = "0"
    elif mutation == "mismatched-payout":
        scenario["payout_ratios"] = ["0.5"]
    elif mutation == "insolvency":
        scenario.update(return_on_equity=["-1"], payout_ratios=["0"])
    with ResearchProtocol(tmp_path, store="demo", clock=lambda: START) as ledger:
        ingest(ledger, rows)
        with pytest.raises(ValueError, match=message):
            evaluate_thesis(ledger, request)
        assert not ledger.conn.in_transaction
