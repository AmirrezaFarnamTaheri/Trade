"""Bounded research results cannot inherit a caller's rounding, exponents or traps."""
from contextlib import contextmanager
from decimal import ROUND_UP, Inexact, Rounded, localcontext
from fractions import Fraction

import pytest

from gym.domain.model_provenance import paired_diagnostics
from gym.domain.task_value import evaluate_task_value
from gym.services.investment_thesis import evaluate_thesis
from gym.services.research_protocol import ResearchProtocol
from tests.support import START
from tests.test_investment_thesis import example, ingest
from tests.test_model_provenance import unit
from tests.test_task_value import task_case


@contextmanager
def caller_context(kind):
    with localcontext() as context:
        context.prec = 4
        if kind == "exponents":
            context.Emax, context.Emin = 2, -2
        elif kind == "rounding":
            context.rounding = ROUND_UP
        else:
            context.traps[Inexact] = context.traps[Rounded] = True
        before = (context.prec, context.Emin, context.Emax, context.rounding, dict(context.traps))
        yield
        assert before == (context.prec, context.Emin, context.Emax, context.rounding, dict(context.traps))


@pytest.mark.parametrize("kind", ["exponents", "rounding", "traps"])
def test_task_value_preserves_declared_rounding_and_exact_cost_oracle(kind):
    request = task_case()
    request["baseline_costs"].update(hourly_labor="1", capital="10000")
    request["candidate_costs"]["hourly_labor"] = "1"
    request["tasks"][0].update(baseline_minutes="1", candidate_minutes="2")
    expected = evaluate_task_value(request)
    # 10000 + 1/60 - (2 + 1 + 2/60), displayed at six places.
    assert expected["incremental_value"] == "9996.983333"
    with caller_context(kind):
        assert evaluate_task_value(request) == expected


@pytest.mark.parametrize("kind", ["exponents", "rounding", "traps"])
def test_typed_evidence_and_full_thesis_ignore_ambient_arithmetic(tmp_path, kind):
    rows, request = example()
    rows[0]["value"] = "10000"
    rows[0]["evidence"]["measure"]["scale"] = 3
    request["workflow_costs"]["labor"] = "10000"
    with ResearchProtocol(tmp_path, store="demo", clock=lambda: START) as ledger:
        ingest(ledger, rows)
        expected = evaluate_thesis(ledger, request)
        assert expected["workflow_costs"]["total"] == "10001"
        actual = Fraction(expected["scenarios"][0]["intrinsic_scenario_per_share"])
        oracle = (Fraction(10_000_000) / Fraction(11, 10) + Fraction(10_000_000) / Fraction(121, 100)) / 10
        assert abs(actual - oracle) < Fraction(1, 10**145)
        changes = ledger.conn.total_changes
        with caller_context(kind):
            assert evaluate_thesis(ledger, request) == expected
        assert ledger.conn.total_changes == changes


@pytest.mark.parametrize("kind", ["exponents", "rounding", "traps"])
def test_nonterminating_paired_means_have_fixed_precision_and_rounding(kind):
    units = [unit(index) for index in (1, 2, 3)]
    protocol = {"baseline_model_id": "baseline", "candidate_model_id": "candidate", "units": units}
    predictions = [{"unit_id": item["unit_id"], "model_version_id": model, "variant": variant,
                    "probability": probability}
                   for item, baseline in zip(units, ("0.1", "0.2", "0.3"), strict=True)
                   for model, probability in (("baseline", baseline), ("candidate", "0.9"))
                   for variant in item["variants"]]
    outcomes = [{"unit_id": item["unit_id"], "original_outcome": 1} for item in units]
    expected = paired_diagnostics(protocol, predictions, outcomes)
    original = next(row for row in expected["baseline_comparisons"] if row["variant"] == "ORIGINAL")
    assert abs(Fraction(original["baseline_brier"]) - Fraction(194, 300)) < Fraction(1, 10**159)
    with caller_context(kind):
        assert paired_diagnostics(protocol, predictions, outcomes) == expected
