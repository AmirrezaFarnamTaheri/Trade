"""D1: the trial is frozen before training, and its cohort must be evidence or say why not."""

import sqlite3
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from gym.services.experiment_registry import ExperimentRegistry
from gym.services.governance.trial_design import (
    INSUFFICIENT_EVIDENCE,
    SUFFICIENT,
    WEEKLY_MONDAY_UTC,
    ObservedCohort,
    TrialDesign,
    assess_cohort,
    freeze_trial,
    reconstruct_trial,
)

AT = datetime(2025, 1, 1, tzinfo=UTC)


def design(**overrides) -> TrialDesign:
    base = TrialDesign(
        strategy_id="astra-linear-challenger",
        control_id="astra-frozen",
        venue="wallex",
        decision_schedule="DAILY_CLOSE_UTC",
        universe_symbols=("BTCUSDT", "ETHUSDT"),
        universe_as_of=AT,
        account_sizes_quote=(Decimal("1000"), Decimal("10000"), Decimal("100000")),
        starting_state_quote=Decimal("1000"),
        quote_asset="USDT",
        primary_outcome="NET_RETURN_SAME_CALENDAR",
        benchmarks=("astra-frozen", "exposure_matched_trend"),
        exposure_matched_benchmark="exposure_matched_trend",
        cost_policy_bps=16,
        min_net_improvement_bps=Decimal("25"),
        max_drawdown_fraction=Decimal("0.20"),
        capacity_quote=Decimal("100000"),
        uncertainty_method="BLOCK_BOOTSTRAP",
        min_power=0.80,
        target_per_period_sharpe=0.30,
        estimand_kind="TIME_SERIES_HAC",
        train_from=datetime(2025, 1, 1, tzinfo=UTC),
        train_to=datetime(2025, 6, 30, tzinfo=UTC),
        tune_from=datetime(2025, 7, 10, tzinfo=UTC),
        tune_to=datetime(2025, 9, 30, tzinfo=UTC),
        test_from=datetime(2025, 10, 5, tzinfo=UTC),
        test_to=datetime(2025, 12, 31, tzinfo=UTC),
        label_overlap_gap_days=5,
        data_digest="a" * 64,
        code_digest="b" * 64,
        fee_digest="c" * 64,
    )
    return replace(base, **overrides) if overrides else base


def test_weekly_design_requires_monday_utc_endpoints():
    aligned = design(
        decision_schedule=WEEKLY_MONDAY_UTC,
        test_from=datetime(2025, 10, 6, tzinfo=UTC),
        test_to=datetime(2025, 12, 29, tzinfo=UTC),
    )
    assert aligned.structural_problems() == []
    shifted = replace(aligned, test_to=datetime(2025, 12, 30, tzinfo=UTC))
    assert shifted.structural_problems() == ["WEEKLY_WINDOW_NOT_ALIGNED"]


def test_a_frozen_design_reconstructs_the_comparison_it_froze(tmp_path):
    with ExperimentRegistry(tmp_path, store="demo") as registry:
        frozen = freeze_trial(registry, design())
        stored = registry.read(frozen["event_id"])

    assert stored["kind"] == "TRIAL_DESIGN"
    rebuilt = reconstruct_trial(stored, expected_design_id=frozen["design_id"])
    assert rebuilt == design()
    assert rebuilt.as_record() == frozen["design"]
    # Every clause a later reader needs is in the record, not inferable from the code.
    assert rebuilt.as_record()["exposure_matched_benchmark"] == "exposure_matched_trend"
    assert rebuilt.as_record()["label_overlap_gap_days"] == 5


def test_the_registry_refuses_to_rewrite_a_frozen_design(tmp_path):
    with ExperimentRegistry(tmp_path, store="demo") as registry:
        frozen = freeze_trial(registry, design())
        with pytest.raises(sqlite3.IntegrityError, match="immutable event"):
            registry.conn.execute("UPDATE events SET body=body WHERE id=?", (frozen["event_id"],))
        with pytest.raises(sqlite3.IntegrityError, match="retain event"):
            registry.conn.execute("DELETE FROM events WHERE id=?", (frozen["event_id"],))


def test_a_design_read_under_the_wrong_identity_is_refused():
    other = design(venue="nobitex")
    assert other.design_id != design().design_id
    with pytest.raises(ValueError, match="identity mismatch"):
        reconstruct_trial({"design": other.as_record()}, expected_design_id=design().design_id)


def test_the_design_id_changes_when_any_clause_changes():
    base = design().design_id
    for change in ({"min_net_improvement_bps": Decimal("30")}, {"capacity_quote": Decimal("50000")},
                   {"decision_schedule": "DAILY_OPEN_UTC"}, {"fee_digest": "d" * 64}):
        assert design(**change).design_id != base


def test_an_underpowered_cohort_is_reported_as_insufficient_evidence():
    result = assess_cohort(design(), ObservedCohort(decision_slots=20, complete=True))

    assert result["outcome"] == INSUFFICIENT_EVIDENCE
    assert result["reasons"] == [f"UNDERPOWERED:{result['evidence']['power']:.4f}<0.80"]
    assert result["evidence"]["power"] < 0.80
    assert not result["funded_authority"]


def test_a_sufficient_cohort_passes_the_declared_evidence():
    result = assess_cohort(design(), ObservedCohort(decision_slots=400, complete=True))

    assert result["outcome"] == SUFFICIENT
    assert result["reasons"] == []
    assert result["evidence"]["power"] >= 0.80


def test_an_incomplete_cohort_is_reported_as_incomplete():
    result = assess_cohort(design(), ObservedCohort(decision_slots=400, complete=False, missing_slots=12))

    assert result["outcome"] == INSUFFICIENT_EVIDENCE
    assert "INCOMPLETE_COHORT:12_MISSING" in result["reasons"]


def test_a_reused_window_cannot_become_evidence():
    consumed = ((datetime(2025, 11, 1, tzinfo=UTC), datetime(2026, 1, 31, tzinfo=UTC)),)
    result = assess_cohort(design(), ObservedCohort(decision_slots=400, complete=True, consumed_windows=consumed))

    assert result["outcome"] == INSUFFICIENT_EVIDENCE
    assert "EVIDENCE_ALREADY_SEEN" in result["reasons"]


def test_a_disjoint_prior_window_leaves_the_cohort_alone():
    consumed = ((datetime(2024, 1, 1, tzinfo=UTC), datetime(2024, 6, 30, tzinfo=UTC)),)
    result = assess_cohort(design(), ObservedCohort(decision_slots=400, complete=True, consumed_windows=consumed))

    assert result["outcome"] == SUFFICIENT


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"venue": ""}, "MISSING_VENUE"),
        ({"control_id": "astra-linear-challenger"}, "MISSING_INDEPENDENT_CONTROL"),
        ({"exposure_matched_benchmark": "astra-frozen"}, "EXPOSURE_MATCHED_REUSES_CONTROL"),
        ({"benchmarks": ("astra-frozen",)}, "EXPOSURE_MATCHED_NOT_IN_BENCHMARKS"),
        ({"test_from": datetime(2025, 9, 1, tzinfo=UTC)}, "NON_CHRONOLOGICAL_SPLIT"),
        ({"tune_from": datetime(2025, 6, 30, tzinfo=UTC)}, "LABEL_GAP_NOT_RESERVED"),
        ({"label_overlap_gap_days": 0}, "MISSING_LABEL_OVERLAP_GAP"),
        # A naive timestamp is deliberate: it is the clause that must be refused.
        ({"universe_as_of": datetime(2025, 1, 1)}, "UNDATED_UNIVERSE"),  # noqa: DTZ001
        ({"universe_symbols": ()}, "INVALID_UNIVERSE"),
        ({"account_sizes_quote": (Decimal("0"),)}, "INVALID_ACCOUNT_SIZES"),
        ({"cost_policy_bps": -1}, "NEGATIVE_COST_POLICY"),
        ({"max_drawdown_fraction": Decimal("0")}, "INVALID_DRAWDOWN_LIMIT"),
        ({"data_digest": "short"}, "MISSING_DATA_DIGEST"),
        ({"uncertainty_method": "GUESSWORK"}, "UNKNOWN_UNCERTAINTY_METHOD"),
        ({"primary_outcome": "SHARPE"}, "UNKNOWN_PRIMARY_OUTCOME"),
    ],
)
def test_an_incomplete_declaration_cannot_be_frozen(tmp_path, changes, expected):
    with ExperimentRegistry(tmp_path, store="demo") as registry:
        with pytest.raises(ValueError, match=expected):
            freeze_trial(registry, design(**changes))
    assert design(**changes).structural_problems()
