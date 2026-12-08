"""Verify multidimensional QualificationRecord, strategy qualification gates, benchmarks, and 8-mode degradation."""

from datetime import UTC, datetime, timedelta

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
    stamps = tuple((datetime(2026, 1, 1, tzinfo=UTC) + timedelta(hours=i)).isoformat() for i in range(n))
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
    assert ok["verdict"] == "NOT_ESTABLISHED"
    assert ok["diagnostic_status"] == "CHECKS_PASSED_UNBOUND"
    assert not ok["independent_final_evidence"]
    assert ok["r16_conditional_edge_bps"] > ok["r16_unconditional_edge_bps"] > 0
    assert not ok["funded_authority"]

    # Low sample count -> automatically NOT_ESTABLISHED
    underpowered = evaluate_strategy_qualification(
        _evidence(
            common_timestamps=("2026-01-01T00:00:00Z",) * 5,
            net_returns_by_cost_bps={16: (0.001,) * 5, 40: (0.001,) * 5, 65: (0.001,) * 5},
            benchmark_returns={b: (0.0,) * 5 for b in FAMILY_NULL_BENCHMARKS["MAKER"]},
        )
    )
    assert underpowered["verdict"] == "NOT_ESTABLISHED"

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
