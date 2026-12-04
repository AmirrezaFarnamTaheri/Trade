"""Verify multidimensional QualificationRecord, strategy qualification gates, benchmarks, and 8-mode degradation."""

from datetime import UTC, datetime

import pytest

from gym.adapters.persistence.financial_store import (
    FinancialStore,
    ProposalAdmissionCommand,
)
from gym.domain.accounting.double_entry_ledger import (
    AccountingTransaction,
    FinancialEnvironment,
    LedgerScope,
)
from gym.domain.accounting.templates import opening_balance_postings
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.services.governance.qualification import (
    EIGHT_ATTRIBUTION_FACTORS,
    FAMILY_NULL_BENCHMARKS,
    DegradationMode,
    DegradationObservation,
    QualificationEvidenceInput,
    QualificationRecord,
    compute_ex_ante_power,
    diagnose_degradation,
    estimate_effective_sample_size,
    evaluate_strategy_qualification,
)


def _evidence(**overrides) -> QualificationEvidenceInput:
    n = 120
    stamps = tuple(f"2026-01-{(i % 28) + 1:02d}T{i % 24:02d}:00:00Z" for i in range(n))
    ret = tuple(0.0020 + (0.0005 if i % 3 == 0 else -0.0003) for i in range(n))
    ctrl = tuple(0.0002 for _ in range(n))
    base = {
        "strategy_id": "maker-as-glft",
        "family_id": "MAKER",
        "estimand_kind": "TIME_SERIES_HAC",
        "common_timestamps": stamps,
        "net_returns_by_cost_bps": {16: ret, 40: ret, 65: tuple(r - 0.0002 for r in ret)},
        "benchmark_returns": {b: ctrl for b in FAMILY_NULL_BENCHMARKS["MAKER"]},
        "abstention_count": 10,
        "total_opportunities": 100,
        "dsr_probability": 0.97,
        "placebo_p_value": 0.01,
        "queue_uncertainty_ci_low_bps": 4.2,
        "leave_one_out_pass": True,
        "parameter_plateau_pass": True,
        "subperiod_pass": True,
        "missing_data_policy_sha256": "a" * 64,
        "regime_policy_sha256": "b" * 64,
        "custodian_signature_verified": True,
        "factor_attribution_bps": dict.fromkeys(EIGHT_ATTRIBUTION_FACTORS, 2.0),
        "target_per_period_sharpe": 0.30,
    }
    return QualificationEvidenceInput(**{**base, **overrides})


def test_strategy_qualification_and_multidimensional_gates():
    rec = QualificationRecord(
        strategy_id="maker-as-glft",
        family_id="MAKER",
        research_evidence="INDEPENDENTLY_EVALUATED",
        prospective_evidence="ACCUMULATING",
        economic_qualification="QUALIFIED",
        operational_integration="VERIFIED",
        host_certification="PENDING",
        owner_authorization="DISARMED",
    )
    assert rec.eligible_for_paper_allocator and not rec.eligible_for_custody_consideration

    ok = evaluate_strategy_qualification(_evidence())
    assert ok["verdict"] == "QUALIFIED"
    assert ok["r16_conditional_edge_bps"] > ok["r16_unconditional_edge_bps"] > 0
    assert not ok["funded_authority"]

    # Low sample count -> automatically NOT_ESTABLISHED (well-formed but underpowered)
    stamps = tuple(f"2026-01-{i + 1:02d}T00:00:00Z" for i in range(5))
    underpowered = evaluate_strategy_qualification(
        _evidence(
            common_timestamps=stamps,
            net_returns_by_cost_bps={16: (0.001,) * 5, 40: (0.001,) * 5, 65: (0.001,) * 5},
            benchmark_returns={b: (0.0,) * 5 for b in FAMILY_NULL_BENCHMARKS["MAKER"]},
        )
    )
    assert underpowered["verdict"] == "NOT_ESTABLISHED"
    assert not underpowered["invalid_reasons"]

    assert compute_ex_ante_power(effective_n=5000.0)["power"] > 0.80
    assert estimate_effective_sample_size(estimand_kind="EPISODE_CLUSTERED", raw_count=45) == 45.0


def test_eight_mode_degradation_triggers_atomic_suspension_in_oms(tmp_path):
    obs = DegradationObservation(
        pre_cost_edge_bps=-2.5,
        execution_shortfall_bps=35.0,
        expected_shortfall_bps_baseline=15.0,
        calibration_brier=0.31,
        max_calibration_brier=0.25,
        cross_engine_corr=0.88,
        max_cross_engine_corr=0.70,
        fill_rate=0.10,
        min_fill_rate=0.30,
        signals_per_day=0.05,
        min_signals_per_day=0.25,
        var_breach_ratio=0.12,
        max_var_breach_ratio=0.05,
        feature_ood_rate=0.20,
        max_feature_ood_rate=0.08,
    )
    modes, stop = diagnose_degradation("rare-ignition", obs)
    assert set(modes) == set(DegradationMode)
    assert stop is not None and stop.state == "SUSPENDED"

    # Commit the StrategyStop directly into FinancialStore to verify revocation linkage
    store = FinancialStore(tmp_path / "stop.sqlite3")
    scope = LedgerScope(FinancialEnvironment.PAPER, "wallex", "acct-1")
    usdt = AssetScaleSpec("USDT", 6)
    t0 = datetime(2026, 12, 1, tzinfo=UTC)
    seq = store.commit_transaction(
        ProposalAdmissionCommand(
            AccountingTransaction(scope, "init", "OPEN", opening_balance_postings(usdt, 100_000_000), origin_frame_id="a" * 64),
            0,
        ),
        committed_at=t0,
    ).seq
    receipt = store.commit_strategy_stop(scope, stop, seq, committed_at=t0)
    assert receipt.seq > seq
def test_malformed_qualification_evidence_is_rejected_not_qualified():
    """The reproduced review fixture: invalid timestamp, empty surfaces and NaN statistics."""
    base = _evidence()
    malformed = _evidence(
        common_timestamps=(*base.common_timestamps[:-1], "not-a-timestamp"),
        net_returns_by_cost_bps={16: (), 40: base.net_returns_by_cost_bps[40], 65: ()},
        benchmark_returns=dict.fromkeys(FAMILY_NULL_BENCHMARKS["MAKER"], ()),
        dsr_probability=float("nan"),
        placebo_p_value=float("nan"),
        queue_uncertainty_ci_low_bps=float("nan"),
    )
    result = evaluate_strategy_qualification(malformed)

    assert result["verdict"] == "INVALID_INPUT"
    assert not result["funded_authority"]
    assert result["spa"] is None
    reasons = set(result["invalid_reasons"])
    assert {
        "INVALID_TIMESTAMP",
        "EMPTY_COST_SURFACE:16",
        "EMPTY_COST_SURFACE:65",
        "DSR_NOT_A_PROBABILITY",
        "PLACEBO_P_NOT_A_PROBABILITY",
        "NONFINITE_QUEUE_CI",
    } <= reasons
    assert {f"EMPTY_BENCHMARK:{b}" for b in FAMILY_NULL_BENCHMARKS["MAKER"]} <= reasons


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"common_timestamps": ("2026-01-01T00:00:00Z", "2026-01-01T00:00:00Z") + tuple(
            f"2026-01-{(i % 28) + 1:02d}T{i % 24:02d}:00:00Z" for i in range(118))}, "DUPLICATE_TIMESTAMP"),
        ({"common_timestamps": ("2026-01-01",) * 120}, "INVALID_TIMESTAMP"),
        ({"net_returns_by_cost_bps": {16: (0.001,) * 3, 40: (0.001,) * 120, 65: (0.001,) * 120}},
         "MISALIGNED_COST_SURFACE:16"),
        ({"dsr_probability": 1.5}, "DSR_NOT_A_PROBABILITY"),
        ({"placebo_p_value": -0.10}, "PLACEBO_P_NOT_A_PROBABILITY"),
        ({"factor_attribution_bps": dict.fromkeys(EIGHT_ATTRIBUTION_FACTORS, float("inf"))},
         "NONFINITE_ATTRIBUTION"),
        ({"abstention_count": 500}, "INVALID_ABSTENTION_COUNTS"),
        ({"primary_benchmark": "not_a_control"}, "UNKNOWN_PRIMARY_BENCHMARK:not_a_control"),
    ],
)
def test_each_malformed_input_independently_blocks_a_verdict(changes, expected):
    result = evaluate_strategy_qualification(_evidence(**changes))
    assert result["verdict"] == "INVALID_INPUT"
    assert expected in result["invalid_reasons"]


def test_misaligned_benchmark_series_is_invalid_input():
    base = _evidence()
    controls = {bench: base.benchmark_returns[bench] for bench in FAMILY_NULL_BENCHMARKS["MAKER"]}
    controls["fixed_offset"] = controls["fixed_offset"][:50]
    result = evaluate_strategy_qualification(_evidence(benchmark_returns=controls))
    assert result["verdict"] == "INVALID_INPUT"
    assert "MISALIGNED_BENCHMARK:fixed_offset" in result["invalid_reasons"]


def test_valid_but_failing_evidence_stays_a_failed_verdict():
    """A well-formed sample that misses a gate is FAILED, never INVALID_INPUT."""
    result = evaluate_strategy_qualification(_evidence(placebo_p_value=0.20))
    assert result["verdict"] == "FAILED"
    assert "R08_PLACEBO_P_TOO_HIGH" in result["failures"]
    assert not result["invalid_reasons"]


def test_beating_a_weak_control_cannot_qualify_without_the_primary_benchmark():
    base = _evidence()
    controls = {
        "no_quote": tuple(-0.05 for _ in range(120)),
        "fixed_offset": base.benchmark_returns["fixed_offset"],
        "inventory_neutral": tuple(0.01 for _ in range(120)),
    }
    result = evaluate_strategy_qualification(
        _evidence(benchmark_returns=controls, primary_benchmark="inventory_neutral")
    )
    assert result["verdict"] == "FAILED"
    assert "PRIMARY_BENCHMARK_NOT_BEATEN:inventory_neutral" in result["failures"]
    assert result["spa"] is not None and result["spa_status"] == "DIAGNOSTIC_ONLY"

    qualified = evaluate_strategy_qualification(
        _evidence(benchmark_returns=controls, primary_benchmark="no_quote")
    )
    assert qualified["verdict"] == "QUALIFIED"
