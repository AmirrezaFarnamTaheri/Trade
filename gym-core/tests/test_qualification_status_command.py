"""The read-only `qualification` surface: it prints what the governance components decided."""

import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal

from gym.cli import main
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.governance.qualification import FAMILY_NULL_BENCHMARKS
from gym.services.governance.trial_design import (
    INSUFFICIENT_EVIDENCE,
    TrialDesign,
    freeze_trial,
)
from gym.services.research_receipts import begin_registration, finalize_registration

AT = datetime(2025, 1, 1, tzinfo=UTC)
WINDOW = (datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 2, 1, tzinfo=UTC))
HOLDOUT = "SINGLE_LOOK_IN_DATASET_SCOPE"


def design() -> TrialDesign:
    return TrialDesign(
        strategy_id="astra-linear-challenger",
        control_id="astra-frozen",
        venue="wallex",
        decision_schedule="DAILY_CLOSE_UTC",
        universe_symbols=("BTCUSDT", "ETHUSDT"),
        universe_as_of=AT,
        account_sizes_quote=(Decimal("1000"), Decimal("10000")),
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


def frozen_workspace(tmp_path):
    """Freeze one design in the live store the CLI reads, and return (root, design_id)."""
    root = tmp_path / "data" / "live"
    with ExperimentRegistry(root, store="live") as registry:
        frozen = freeze_trial(registry, design())
    return root, frozen["design_id"]


def evidence_payload() -> dict:
    n = 120
    stamps = [f"2026-01-{(i % 28) + 1:02d}T{i % 24:02d}:00:00Z" for i in range(n)]
    ret = [0.0020 + (0.0005 if i % 3 == 0 else -0.0003) for i in range(n)]
    control = [0.0002] * n
    return {
        "strategy_id": "maker-as-glft",
        "family_id": "MAKER",
        "estimand_kind": "TIME_SERIES_HAC",
        "common_timestamps": stamps,
        "net_returns_by_cost_bps": {"16": ret, "40": ret, "65": [value - 0.0002 for value in ret]},
        "benchmark_returns": {name: control for name in FAMILY_NULL_BENCHMARKS["MAKER"]},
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


def claim_payload(root, *, consumed_windows=()) -> dict:
    receipt = "f" * 64
    begin_registration(root, receipt)
    finalize_registration(root, receipt, attempts=1)
    return {
        "plan": {
            "strategy_id": "maker-as-glft",
            "primary_benchmark": "fixed_offset",
            "required_controls": list(FAMILY_NULL_BENCHMARKS["MAKER"]),
            "test_from": WINDOW[0].isoformat(),
            "test_to": WINDOW[1].isoformat(),
            "sample_unit": "DAY",
            "min_net_effect_bps": 5.0,
            "min_power": 0.80,
            "trial_count": 120,
            "executable_cost_bps": 40,
            "fill_fidelity": "BAR_CLOSE",
        },
        "evidence": evidence_payload(),
        "receipts": [receipt],
        "holdout_class": HOLDOUT,
        "consumed_windows": [[start.isoformat(), end.isoformat()] for start, end in consumed_windows],
    }


def run(capsys, *argv):
    code = main(["--data", argv[0], *argv[1:]])
    streams = capsys.readouterr()
    return code, streams.out, streams.err


def test_a_frozen_design_is_listed_with_its_window_and_digests(tmp_path, capsys):
    root, design_id = frozen_workspace(tmp_path)
    before = hashlib.sha256((root / "experiments.sqlite3").read_bytes()).hexdigest()

    code, out, err = run(capsys, str(tmp_path / "data"), "qualification", "list")

    assert (code, err) == (0, "")
    report = json.loads(out)
    assert report["schema"] == "qualification-status/1" and report["mode"] == "list"
    assert report["registry"] == "PRESENT" and report["store"] == "live"
    assert report["authorizes"] == "NOTHING" and report["read_only"] is True
    listed = report["designs"]
    assert [entry["design_id"] for entry in listed] == [design_id]
    entry = listed[0]
    assert entry["strategy_id"] == "astra-linear-challenger"
    assert entry["control_id"] == "astra-frozen"
    assert entry["window"]["test"] == ["2025-10-05T00:00:00.000000Z", "2025-12-31T00:00:00.000000Z"]
    assert entry["digests"] == {"data": "a" * 64, "code": "b" * 64, "fee": "c" * 64}
    assert entry["record"]["venue"] == "wallex"
    # Strictly read-only: the store is byte-for-byte the same after a listing.
    assert hashlib.sha256((root / "experiments.sqlite3").read_bytes()).hexdigest() == before


def test_a_workspace_without_a_registry_lists_nothing_instead_of_inventing_a_design(tmp_path, capsys):
    code, out, err = run(capsys, str(tmp_path / "data"), "qualification", "list")

    assert (code, err) == (0, "")
    report = json.loads(out)
    assert report["registry"] == "ABSENT" and report["designs"] == []


def test_a_cohort_that_misses_the_declared_evidence_is_reported_insufficient(tmp_path, capsys):
    _, design_id = frozen_workspace(tmp_path)
    cohort = tmp_path / "cohort.json"
    cohort.write_text(json.dumps({"decision_slots": 20, "complete": True, "missing_slots": 0,
                                  "unfilled_orders": 3}), encoding="utf-8")

    code, out, err = run(capsys, str(tmp_path / "data"), "qualification", "cohort",
                         "--design-id", design_id, "--cohort", str(cohort))

    assert (code, err) == (0, "")
    report = json.loads(out)
    assert report["schema"] == "trial-cohort/1" and report["design_id"] == design_id
    assert report["outcome"] == INSUFFICIENT_EVIDENCE
    assert report["reasons"] == [f"UNDERPOWERED:{report['evidence']['power']:.4f}<0.80"]
    assert report["evidence"]["unfilled_orders"] == 3
    assert report["authority"] == "PAPER_ONLY"
    assert report["funded_authority"] is False and report["independent_final_evidence"] is False


def test_a_reused_window_is_downgraded_to_engineering_only(tmp_path, capsys):
    root, _ = frozen_workspace(tmp_path)
    claim = tmp_path / "claim.json"
    claim.write_text(json.dumps(claim_payload(
        root, consumed_windows=((datetime(2026, 1, 20, tzinfo=UTC), WINDOW[1]),))), encoding="utf-8")

    code, out, err = run(capsys, str(tmp_path / "data"), "qualification", "gate", "--claim", str(claim))

    assert (code, err) == (0, "")
    report = json.loads(out)
    assert report["schema"] == "qualification-gate/1"
    assert report["statistical_verdict"] == "QUALIFIED" and report["verdict"] == "ENGINEERING_ONLY"
    assert report["evidence_use"] == "ENGINEERING"
    assert "WINDOW_ALREADY_SEEN" in report["reasons"]
    assert report["authority"] == "PAPER_ONLY"
    assert report["funded_authority"] is False and report["independent_final_evidence"] is False


def test_a_missing_design_id_fails_cleanly_with_a_json_error(tmp_path, capsys):
    frozen_workspace(tmp_path)
    cohort = tmp_path / "cohort.json"
    cohort.write_text(json.dumps({"decision_slots": 400, "complete": True}), encoding="utf-8")

    code, out, err = run(capsys, str(tmp_path / "data"), "qualification", "cohort",
                         "--design-id", "0" * 64, "--cohort", str(cohort))

    assert (code, err) == (2, "")
    report = json.loads(out)
    assert report["schema"] == "qualification-status/1" and report["mode"] == "cohort"
    assert report["error"].startswith("unknown design id") and report["authorizes"] == "NOTHING"


def test_cohort_mode_without_its_inputs_fails_cleanly(tmp_path, capsys):
    _, design_id = frozen_workspace(tmp_path)

    code, out, _ = run(capsys, str(tmp_path / "data"), "qualification", "cohort")
    assert code == 2 and json.loads(out)["error"] == "cohort mode requires --design-id"

    malformed = tmp_path / "cohort.json"
    malformed.write_text("{not JSON", encoding="utf-8")
    code, out, _ = run(capsys, str(tmp_path / "data"), "qualification", "cohort",
                       "--design-id", design_id, "--cohort", str(malformed))
    assert code == 2 and "invalid" in json.loads(out)["error"]
