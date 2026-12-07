"""Qualification gate: a claim must rest on a frozen plan, a finalized receipt and unused evidence."""

from datetime import UTC, datetime, timedelta

from gym.services.evidence_protocol import ComparisonPlan
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.governance.qualification import (
    FAMILY_NULL_BENCHMARKS,
    QualificationEvidenceInput,
)
from gym.services.governance.qualification_gate import (
    EVIDENCE_USE_ENGINEERING,
    EVIDENCE_USE_INDEPENDENT,
    QualificationClaim,
    gate_qualification,
    recorded_windows,
)
from gym.services.prospective_comparisons import register_comparison
from gym.services.research_protocol import ResearchProtocol
from gym.services.research_receipts import begin_registration, finalize_registration
from tests.support import START, market_db, quote_history

HOLDOUT = "SINGLE_LOOK_IN_DATASET_SCOPE"
WINDOW = (datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 2, 1, tzinfo=UTC))


def evidence(**overrides) -> QualificationEvidenceInput:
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
        "factor_attribution_bps": dict.fromkeys(
            ("Forecast", "Allocation", "Execution", "Risk", "Universe", "Financing", "Routing", "Interaction"), 2.0),
        "target_per_period_sharpe": 0.30,
    }
    return QualificationEvidenceInput(**{**base, **overrides})


def plan(**overrides) -> ComparisonPlan:
    base = {
        "strategy_id": "maker-as-glft",
        "primary_benchmark": "fixed_offset",
        "required_controls": FAMILY_NULL_BENCHMARKS["MAKER"],
        "test_from": WINDOW[0],
        "test_to": WINDOW[1],
        "sample_unit": "DAY",
        "min_net_effect_bps": 5.0,
        "min_power": 0.80,
        "trial_count": 120,
        "executable_cost_bps": 40,
        "fill_fidelity": "BAR_CLOSE",
    }
    return ComparisonPlan(**{**base, **overrides})


def claim(tmp_path, **overrides) -> QualificationClaim:
    identifier = "f" * 64
    begin_registration(tmp_path, identifier)
    finalize_registration(tmp_path, identifier, attempts=1)
    base = {"plan": plan(), "evidence": evidence(), "receipts": (identifier,), "holdout_class": HOLDOUT}
    return QualificationClaim(**{**base, **overrides})


def test_a_supported_claim_qualifies_and_is_marked_independent(tmp_path):
    result = gate_qualification(tmp_path, claim(tmp_path))

    assert result["verdict"] == "QUALIFIED"
    assert result["statistical_verdict"] == "QUALIFIED"
    assert result["evidence_use"] == EVIDENCE_USE_INDEPENDENT
    assert result["reasons"] == []
    assert result["qualification"]["verdict"] == "QUALIFIED"
    assert not result["funded_authority"] and not result["independent_final_evidence"]


def test_an_underpowered_sample_stays_insufficient_and_is_not_upgraded(tmp_path):
    stamps = tuple(f"2026-01-{i + 1:02d}T00:00:00Z" for i in range(5))
    insufficient = evidence(
        common_timestamps=stamps,
        net_returns_by_cost_bps={16: (0.001,) * 5, 40: (0.001,) * 5, 65: (0.001,) * 5},
        benchmark_returns={b: (0.0,) * 5 for b in FAMILY_NULL_BENCHMARKS["MAKER"]},
    )
    result = gate_qualification(tmp_path, claim(tmp_path, evidence=insufficient))

    assert result["statistical_verdict"] == "NOT_ESTABLISHED"
    assert result["verdict"] == "NOT_ESTABLISHED"
    assert result["reasons"] == []


def test_a_claim_without_a_finalized_receipt_is_invalid(tmp_path):
    empty = gate_qualification(tmp_path, claim(tmp_path, receipts=()))
    assert empty["verdict"] == "INVALID_INPUT"
    assert "MISSING_REGISTRATION_RECEIPT" in empty["reasons"]

    unknown = gate_qualification(tmp_path, claim(tmp_path, receipts=("0" * 64,)))
    assert f"MISSING_RECEIPT:{'0' * 64}" in unknown["reasons"]

    pending = "e" * 64
    begin_registration(tmp_path, pending)
    unresolved = gate_qualification(tmp_path, claim(tmp_path, receipts=(pending,)))
    assert f"UNRESOLVED_RECEIPT:{pending}:PENDING" in unresolved["reasons"]
    assert unresolved["verdict"] == "INVALID_INPUT"


def test_a_reused_window_is_downgraded_to_engineering_evidence(tmp_path):
    """The sampler still scores the numbers; the gate refuses to let them count."""
    reused = claim(tmp_path, consumed_windows=((datetime(2026, 1, 20, tzinfo=UTC), WINDOW[1]),))
    result = gate_qualification(tmp_path, reused)

    assert result["qualification"]["verdict"] == "QUALIFIED"
    assert result["statistical_verdict"] == "QUALIFIED"
    assert result["verdict"] == "ENGINEERING_ONLY"
    assert result["evidence_use"] == EVIDENCE_USE_ENGINEERING
    assert "WINDOW_ALREADY_SEEN" in result["reasons"]


def test_a_disjoint_prior_window_does_not_block_the_claim(tmp_path):
    prior = ((datetime(2025, 11, 1, tzinfo=UTC), datetime(2025, 12, 1, tzinfo=UTC)),)
    result = gate_qualification(tmp_path, claim(tmp_path, consumed_windows=prior))

    assert result["verdict"] == "QUALIFIED"
    assert result["evidence_use"] == EVIDENCE_USE_INDEPENDENT


def test_thresholds_may_be_raised_but_never_lowered(tmp_path):
    lowered = gate_qualification(tmp_path, claim(tmp_path, evidence=evidence(min_economic_edge_bps=4.0)))
    assert lowered["verdict"] == "INVALID_INPUT"
    assert "THRESHOLD_WEAKENED:min_economic_edge_bps" in lowered["reasons"]

    raised = gate_qualification(tmp_path, claim(tmp_path, evidence=evidence(min_economic_edge_bps=6.0)))
    assert raised["verdict"] == "QUALIFIED"


def test_a_sample_outside_the_registered_window_is_invalid(tmp_path):
    narrower = plan(test_from=datetime(2026, 3, 1, tzinfo=UTC), test_to=datetime(2026, 4, 1, tzinfo=UTC))
    result = gate_qualification(tmp_path, claim(tmp_path, plan=narrower))

    assert result["verdict"] == "INVALID_INPUT"
    assert "SAMPLE_OUTSIDE_REGISTERED_WINDOW" in result["reasons"]


def test_a_missing_holdout_class_and_a_weaker_power_gate_are_recorded(tmp_path):
    result = gate_qualification(tmp_path, claim(tmp_path, holdout_class="", evidence=evidence(min_power=0.5)))
    assert result["verdict"] == "INVALID_INPUT"
    assert "MISSING_HOLDOUT_CLASS" in result["reasons"]
    assert "THRESHOLD_WEAKENED:min_power" in result["reasons"]


def test_recorded_windows_reads_the_durable_registrations(tmp_path):
    """The reuse rule needed a caller: this is the evidence it now receives."""
    assert recorded_windows(tmp_path) == ()

    request = {
        "symbol": "BTCUSDT",
        "candidates": [
            {"strategy": "ema-trend", "params": {"fast": 2, "slow": 3}},
            {"strategy": "ema-trend", "params": {"fast": 3, "slow": 5}},
        ],
        "selection_end": (START - timedelta(hours=1)).isoformat(),
        "test_from": START.isoformat(),
        "test_to": (START + timedelta(minutes=40)).isoformat(),
        "resolution": "1min",
        "cash": "1000",
        "fee_rate": "0.001",
    }
    with ExperimentRegistry(tmp_path, store="demo") as registry:
        register_comparison(registry, request, now=START - timedelta(minutes=1))

    windows = recorded_windows(tmp_path)
    assert (START, START + timedelta(minutes=40)) in windows

    # The claim must sit inside the durable window, or the window check hides the reuse downgrade.
    inside = evidence(common_timestamps=tuple(
        (START + timedelta(seconds=10 * i)).isoformat() for i in range(120)))
    overlapping = plan(test_from=START, test_to=START + timedelta(minutes=40))
    result = gate_qualification(
        tmp_path, claim(tmp_path, plan=overlapping, evidence=inside, consumed_windows=windows))
    assert result["verdict"] == "ENGINEERING_ONLY"
    assert "WINDOW_ALREADY_SEEN" in result["reasons"]


def test_recorded_windows_ignores_a_registration_that_was_never_inspected(tmp_path):
    """A frozen future window is not yet 'seen'; only a consumed one is."""
    window = {"selection_end": (START - timedelta(minutes=10)).isoformat(), "test_from": START.isoformat(),
              "test_to": (START + timedelta(minutes=29)).isoformat(), "resolution": "1min",
              "symbol": "BTCUSDT", "strategy": "ema-trend", "params": {"fast": 2, "slow": 3},
              "cash": "1000", "fee_rate": "0.002"}
    with ResearchProtocol(tmp_path, clock=lambda: START - timedelta(minutes=5)) as protocol:
        protocol.register(window)

    assert recorded_windows(tmp_path) == ()


def test_recorded_windows_reads_a_consumed_evaluation(tmp_path):
    window = {"selection_end": (START - timedelta(minutes=10)).isoformat(), "test_from": START.isoformat(),
              "test_to": (START + timedelta(minutes=29)).isoformat(), "resolution": "1min",
              "symbol": "BTCUSDT", "strategy": "ema-trend", "params": {"fast": 2, "slow": 3},
              "cash": "1000", "fee_rate": "0.002"}
    db = market_db(tmp_path, quote_history(n=180))
    try:
        with ResearchProtocol(tmp_path, clock=lambda: START - timedelta(minutes=5)) as protocol:
            key = protocol.register(window)["evaluation_id"]
        with ResearchProtocol(tmp_path, clock=lambda: START + timedelta(hours=1)) as protocol:
            assert protocol.consume(key, db)["state"] == "EVALUATED"
    finally:
        db.c.close()

    assert (START, START + timedelta(minutes=29)) in recorded_windows(tmp_path)
