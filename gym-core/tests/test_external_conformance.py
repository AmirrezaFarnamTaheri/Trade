"""Frozen external-oracle evidence must preserve failures and numerical boundaries."""
import hashlib
import importlib.metadata
import importlib.util
import json
from fractions import Fraction
from pathlib import Path

import pytest

CORE = Path(__file__).resolve().parents[1]
ARTIFACTS = CORE.parent / "docs/research/2026-12-09-roadmap-implementation/workers/external-innovation"
PROTOCOL = ARTIFACTS / "conformance-protocol.json"
SPEC = importlib.util.spec_from_file_location("external_conformance", CORE / "scripts/external_conformance.py")
conformance = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(conformance)


def candidate(**changes):
    return {"schema": "external-weights/1", "assets": ["AUSD", "BUSD"], "weights": ["0.8", "0.2"],
            "protocol_sha256": conformance.PROTOCOL_SHA256, "authority": "NONE", **changes}


@pytest.mark.parametrize("weights", [["NaN", "0.2"], ["Infinity", "0"], [0.8, "0.2"], [True, "0"],
                                     ["0.8", "0.8"], ["0", "0"], ["-0.1", "1.1"], ["0.8"],
                                     ["1e0", "0"], ["0.8", None]])
def test_serialized_weights_require_finite_decimals_and_matched_budget(weights):
    with pytest.raises(ValueError):
        conformance.decode_weights(json.dumps(candidate(weights=weights)))


@pytest.mark.parametrize("changes", [{"authority": "FUNDED"}, {"protocol_sha256": "0" * 64},
                                     {"assets": ["AUSD", "OTHER"]}, {"pickle": "arbitrary"}])
def test_candidate_cannot_change_protocol_scope_or_gain_authority(changes):
    with pytest.raises(ValueError):
        conformance.decode_weights(json.dumps(candidate(**changes)))


def test_duplicate_key_and_nonfinite_json_are_refused():
    with pytest.raises(ValueError, match="duplicate"):
        conformance.decode_weights(json.dumps(candidate())[:-1] + ', "authority": "NONE"}')
    with pytest.raises(ValueError, match="finite"):
        conformance.decode_weights(json.dumps(candidate(weights=[float("nan"), "0.2"])))
    assert conformance.decode_weights(json.dumps(candidate())) == [0.8, 0.2]


def test_protocol_changed_bytes_are_refused_before_any_fit(tmp_path, monkeypatch):
    changed = tmp_path / "protocol.json"
    changed.write_bytes(PROTOCOL.read_bytes() + b"\n")
    monkeypatch.setattr(conformance, "_fold", lambda *args: pytest.fail("must not fit changed protocol"))
    with pytest.raises(ValueError, match="protocol bytes differ"):
        conformance.run_conformance(changed)


def test_comparator_version_change_is_not_silently_accepted(monkeypatch):
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "0.0.0")
    monkeypatch.setattr(conformance, "_fold", lambda *args: pytest.fail("must not fit changed comparator"))
    with pytest.raises(ValueError, match="versions differ"):
        conformance.run_conformance(PROTOCOL)


def test_existing_result_cannot_be_overwritten(tmp_path):
    previous = tmp_path / "result.json"
    previous.write_text("original evidence")
    with pytest.raises(ValueError, match="preserve prior results"):
        conformance.main(["--protocol", str(PROTOCOL), "--output", str(previous)])
    assert previous.read_text() == "original evidence"


def test_measured_failure_remains_a_failed_exit_with_a_readable_report(tmp_path, monkeypatch):
    result = json.loads((ARTIFACTS / "conformance-result-complete.json").read_text())
    monkeypatch.setattr(conformance, "run_conformance", lambda _: result)
    output = tmp_path / "failed-result.json"
    assert conformance.main(["--protocol", str(PROTOCOL), "--output", str(output)]) == 1
    assert json.loads(output.read_text()) == result
    assert result["funded_authority"] is False


def test_frozen_records_keep_analytic_reference_and_original_failures():
    protocol = json.loads(PROTOCOL.read_text())
    initial = json.loads((ARTIFACTS / "conformance-result-initial.json").read_text())
    result = json.loads((ARTIFACTS / "conformance-result-complete.json").read_text())
    assert hashlib.sha256(PROTOCOL.read_bytes()).hexdigest() == result["protocol_sha256"]
    pattern = [[Fraction(value) for value in row] for row in protocol["data"]["pattern"]]
    # Independent exact calculation: zero covariance, variance ratio 1:4.
    variance_a = sum(row[0] ** 2 for row in pattern)
    variance_b = sum(row[1] ** 2 for row in pattern)
    assert sum(row[0] * row[1] for row in pattern) == 0
    assert variance_b / variance_a == 4
    assert variance_b / (variance_a + variance_b) == Fraction(4, 5)
    assert Fraction(2, 1 + 2) == Fraction(2, 3)  # sigma_B / (sigma_A + sigma_B).
    assert initial["positive_conformance_pass"] is False
    assert result["failed_checks"] == ["fold_1_weights", "fold_2_weights"]
    assert result["all_preregistered_checks_pass"] is False
    for row in result["folds"]:
        assert row["maximum_weight_errors"]["native_risk_parity"] < 1e-12
        assert row["maximum_weight_errors"]["cvxpy_minimum_variance"] < 1e-6
        assert row["cost_convention"]["unconverted_multiple"] == pytest.approx(8)
        assert all(record["record"]["authority"] == "NONE" for record in row["roundtrip"].values())


def test_live_frozen_probe_reports_analytic_and_failure_semantics():
    for package, version in json.loads(PROTOCOL.read_text())["packages"].items():
        pytest.importorskip(package)
        if importlib.metadata.version(package) != version:
            pytest.skip(f"frozen study needs {package} {version}; current package is a different experiment")
    result = conformance.run_conformance(PROTOCOL)
    assert result["all_preregistered_checks_pass"] is all(result["acceptance_checks"].values())
    assert result["funded_authority"] is False
    assert "DO_NOT_REPLACE_NATIVE_FINANCIAL_POLICY" in result["decision"]
    for row in result["folds"]:
        assert row["maximum_weight_errors"]["cvxpy_minimum_variance"] <= 1e-5
        assert row["maximum_weight_errors"]["native_risk_parity"] <= 1e-5
        assert row["causal_slice_check_pass"]
        assert row["cost_convention"]["conversion_pass"]
        assert row["cost_convention"]["unconverted_multiple"] == pytest.approx(8)
    negatives = result["negative_controls"]
    assert negatives["infeasible_full_investment"]["cvxpy"]["value"]["status"] == "infeasible"
    assert negatives["infeasible_full_investment"]["native_cash_retention"]["weights"] == {
        "AUSD": "0.400000000000", "BUSD": "0.400000000000"}
    assert all(item["kind"] == "REJECTED" for item in negatives["nonfinite_input"].values())
    assert negatives["zero_variance"]["native"]["value"]["status"] == "ZERO_VARIANCE"
    assert all(item["kind"] == "REJECTED" for item in negatives["serialized_candidates"].values())
