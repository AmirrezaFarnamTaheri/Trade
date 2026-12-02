"""Prospective comparisons require a current terminal valuation, not just an end row."""
import json
from contextlib import closing
from datetime import timedelta
from decimal import Decimal

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from gym.adapters.run_store import run_path
from gym.cli import main
from gym.domain.model import iso, now_utc
from gym.domain.strategy import digest
from gym.services import prospective_comparisons
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.holdout_ledger import HoldoutLedger, HoldoutRefused
from gym.services.research_actions import research_action
from gym.services.trial_ledger import TrialLedger
from tests.support import START, market_db, quote_history


def _release_request(frozen, assessment=None):
    return {"comparison_id": frozen["id"], "code_commit_sha": "a" * 40, "custodian": "test-custodian",
            "released_at": iso(now_utc()), "assessment_sha256": assessment}


def _signed_packet(bundle, key):
    identity = bundle["bundle_sha256"]
    signature = key.sign(b"TradingGYM release-bundle/1\x00" + bytes.fromhex(identity))
    return {"bundle": bundle, "signature_hex": signature.hex(),
            "trusted_public_key_hex": key.public_key().public_bytes_raw().hex(), "expected_digest": identity}


def _comparison_request(cutoff):
    return {
        "symbol": "BTCUSDT",
        "candidates": [
            {"strategy": "ema-trend", "params": {"fast": 2, "slow": 3}},
            {"strategy": "ema-trend", "params": {"fast": 3, "slow": 5}},
        ],
        "selection_end": (START - timedelta(hours=1)).isoformat(),
        "test_from": START.isoformat(), "test_to": cutoff.isoformat(),
        "resolution": "1min", "cash": "1000", "fee_rate": "0.001",
        "trial_budget": 3,
        "inference_plan": {"hac_lags": 2, "mean_block_length": 4, "simulations": 99, "seed": 47},
        "study_intent": {"hypothesis": "Net gain over cash", "minimum_net_uplift_bps": "25",
                         "benchmark": "HOLD_QUOTE_CASH"},
    }


@pytest.mark.parametrize("valuation,misaligned", [("CURRENT", False), ("CURRENT", True),
                                                 ("STALE", False), ("UNAVAILABLE", False)])
def test_comparison_requires_matched_samples_and_current_valuation(tmp_path, monkeypatch, capsys, valuation, misaligned):
    db = market_db(tmp_path, quote_history(n=240, step=10))
    root = tmp_path / "demo"
    cutoff = START + timedelta(minutes=60 if valuation == "STALE" else 40)
    request = _comparison_request(cutoff)
    if valuation == "UNAVAILABLE" or misaligned:
        native_paper = prospective_comparisons.paper

        def incomplete_run(*args, **kwargs):
            run = native_paper(*args, **kwargs)
            if misaligned:
                # Equal counts and terminal marks can hide distinct missing decisions.
                removed = kwargs["params"]["fast"] + 5
                del run["result"]["decisions"][removed]
            else:
                run["result"]["end"] = None
            run["outputs_digest"] = digest({k: run[k] for k in ("result", "baselines", "ranking", "fx")})[:16]
            return run

        monkeypatch.setattr(prospective_comparisons, "paper", incomplete_run)
    try:
        with ExperimentRegistry(root, store="demo") as registry:
            frozen = prospective_comparisons.register_comparison(
                registry, request, now=START - timedelta(minutes=1))
            assert frozen["configuration"]["study_intent"]["evidence_use"] == "LOCAL_MODELED_PAPER"
            assert frozen["configuration"]["sample_policy"] == prospective_comparisons.SAMPLE_POLICY
            assert frozen["configuration"]["trial_budget"] == 3
            result = prospective_comparisons.evaluate_comparison(
                registry, frozen["id"], db, now=cutoff + timedelta(minutes=1))
            report = result["report"]
            assert report["comparable"] is (valuation == "CURRENT" and not misaligned)
            assert report["common_sample"]["status"] == ("UNMATCHED_OR_EMPTY" if misaligned else "MATCHED")
            if misaligned:
                assert report["common_sample"]["sha256"] is None
                assert report["common_sample"]["terminal_mark_matches"] is True
                assert len({row["decision_sample_count"] for row in report["rows"]}) == 1
                assert len({row["decision_sample_sha256"] for row in report["rows"]}) == 2
            assert report["data_gaps"] == ([] if valuation == "CURRENT" else [r["run_id"] for r in report["rows"]])
            for row in report["rows"]:
                assert row["fills"] == 2
                assert row["valuation"]["status"] == valuation
                assert row["net_available"] is (valuation == "CURRENT")
                assert (row["net"] is not None) is (valuation == "CURRENT")
                if valuation == "CURRENT":
                    assert Decimal(row["net_uplift_over_cash_bps"]) == Decimal(row["net"]) * 10
                    assert row["modeled_target_met"] == (
                        None if misaligned else Decimal(row["net_uplift_over_cash_bps"]) >= 25)
                else:
                    assert row["modeled_target_met"] is None
            assert report["funded_authority"] is False
            assert report["order_submitted"] is False
            with pytest.raises(ValueError, match="consumed"):
                prospective_comparisons.evaluate_comparison(registry, frozen["id"], db, now=cutoff)
        if valuation == "CURRENT" and not misaligned:
            evidence = research_action(root, "prospective-assess-multiplicity", frozen["id"], store="demo")
            assessment = evidence["assessment"]
            assert evidence["report_id"] == report["report_id"]
            assert evidence["funded_authority"] is False
            assert assessment["total_trials"] == 2
            assert not assessment["unobserved_attempts"]
            inference = evidence["inference"]
            assert inference["assessment_sha256"] == assessment["assessment_sha256"]
            assert inference["status"] == "DIAGNOSTIC_ONLY"
            assert main(["--data", str(tmp_path), "research", "prospective-assess-multiplicity",
                         frozen["id"], "--demo"]) == 0
            assert json.loads(capsys.readouterr().out) == evidence
            request_path = tmp_path / "release.json"
            request_path.write_text(json.dumps(_release_request(frozen, assessment["assessment_sha256"])), encoding="utf-8")
            args = ["--data", str(tmp_path), "research", "--demo"]
            assert main([*args, "prospective-release-draft", str(request_path)]) == 0
            bundle = json.loads(capsys.readouterr().out)
            assert bundle["prospective_evidence"]["outcome_sha256"] == result["id"]
            assert bundle["prospective_evidence"]["registration_sha256"] == assessment["registration_sha256"]
            assert bundle["prospective_evidence"]["holdout"]["window"] == report["holdout_window"]
            assert bundle["prospective_evidence"]["holdout"]["purpose"] == "first"
            assert bundle["multiplicity_assessment_sha256"] == assessment["assessment_sha256"]
            assert bundle["prospective_evidence"]["inference_sha256"] == digest(inference)
            assert bundle["verdict"] in ("FAIL", "NOT_ESTABLISHED")
            key = Ed25519PrivateKey.generate()
            packet = _signed_packet(bundle, key)
            request_path.write_text(json.dumps(packet), encoding="utf-8")
            verify_args = [*args, "verify-prospective-release", str(request_path)]
            assert main(verify_args) == 0
            verified = json.loads(capsys.readouterr().out)
            assert verified["local_evidence_verified"] and verified["verdict"] == bundle["verdict"]
            assert verified["independent_custody"] is verified["funded_authority"] is False
            fabricated = {field: value for field, value in bundle.items() if field != "bundle_sha256"}
            fabricated["verdict"] = "PASS"
            fabricated["bundle_sha256"] = digest(fabricated)
            request_path.write_text(json.dumps(_signed_packet(fabricated, key)), encoding="utf-8")
            assert main(verify_args) == 3
            rejected = json.loads(capsys.readouterr().out)
            assert rejected["authenticated_signature"] and rejected["status"] == "EVIDENCE_MISMATCH"
            request_path.write_text(json.dumps(packet), encoding="utf-8")
            artifact = run_path(root / "runs", report["rows"][0]["run_id"])
            original = artifact.read_bytes()
            altered = json.loads(original)
            altered["result"]["curve"][1][1] = "1"
            altered["outputs_digest"] = digest({k: altered[k] for k in ("result", "baselines", "ranking", "fx")})[:16]
            try:
                artifact.write_text(json.dumps(altered), encoding="utf-8")
                with pytest.raises(ValueError, match="frozen comparison"):
                    research_action(root, "prospective-assess-multiplicity", frozen["id"], store="demo")
                assert main(verify_args) == 3
                assert json.loads(capsys.readouterr().out)["status"] == "EVIDENCE_UNAVAILABLE_OR_CHANGED"
            finally:
                artifact.write_bytes(original)
            with TrialLedger(root) as ledger:
                trial = ledger.record(symbol="BTCUSDT", start=START, end=cutoff, hypothesis="prospective",
                                      source="prospective", config_hash="failed-extra-trial")
                with pytest.raises(ValueError, match="stale"):
                    ledger.release_assessment(trial["question_id"], assessment["assessment_sha256"])
            with pytest.raises(ValueError, match="enumerate every committed"):
                research_action(root, "prospective-assess-multiplicity", frozen["id"], store="demo")
            assert main(verify_args) == 3
            assert json.loads(capsys.readouterr().out)["status"] == "EVIDENCE_UNAVAILABLE_OR_CHANGED"
        else:
            with pytest.raises(ValueError, match="matched sample"):
                research_action(root, "prospective-assess-multiplicity", frozen["id"], store="demo")
            bundle = research_action(root, "prospective-release-draft", _release_request(frozen), store="demo")
            assert bundle["verdict"] == "INCOMPLETE"
            assert bundle["prospective_evidence"]["outcome_sha256"] == result["id"]
            if misaligned:
                packet = _signed_packet(bundle, Ed25519PrivateKey.generate())
                assert research_action(root, "verify-prospective-release", packet, store="demo")["verified"]
                with closing(HoldoutLedger(root / "holdout_ledger.sqlite3")) as ledger:
                    ledger.look("overlapping-later-look", {"coverage": {"BTCUSDT": [iso(START), iso(cutoff)]}},
                                1, rescore=True)
                rejected = research_action(root, "verify-prospective-release", packet, store="demo")
                assert not rejected["verified"] and "overlapping rescoring" in rejected["detail"]
    finally:
        db.c.close()


def test_aborted_comparison_retains_a_signable_negative_outcome(tmp_path, monkeypatch):
    cutoff = START + timedelta(minutes=40)
    db = market_db(tmp_path, quote_history(n=240, step=10))
    root = tmp_path / "demo"
    key = Ed25519PrivateKey.generate()

    def fail(*args, **kwargs):
        raise RuntimeError("fixture evaluation failed")

    monkeypatch.setattr(prospective_comparisons, "paper", fail)
    try:
        with ExperimentRegistry(root, store="demo") as registry:
            frozen = prospective_comparisons.register_comparison(
                registry, _comparison_request(cutoff), now=START - timedelta(minutes=1))
            with pytest.raises(RuntimeError, match="fixture evaluation failed"):
                prospective_comparisons.evaluate_comparison(registry, frozen["id"], db, now=cutoff)
        bundle = research_action(root, "prospective-release-draft", _release_request(frozen), store="demo")
        assert bundle["verdict"] == "ABORTED"
        assert bundle["failure_reason"] == "RuntimeError"
        assert bundle["sample_count"] == 0 and bundle["missing_count"] == bundle["family_attempts_total"] == 2
        assert bundle["prospective_evidence"]["runs"] == []
        assert bundle["prospective_evidence"]["holdout"]["purpose"] == "first"
        verified = research_action(root, "verify-prospective-release", _signed_packet(bundle, key), store="demo")
        assert verified["verified"] and verified["verdict"] == "ABORTED"
    finally:
        db.c.close()


def test_governed_comparison_rejects_prior_holdout_before_reading_market_data(tmp_path, monkeypatch):
    cutoff = START + timedelta(minutes=40)
    root = tmp_path / "demo"
    request = _comparison_request(cutoff)
    with closing(HoldoutLedger(root / "holdout_ledger.sqlite3")) as ledger:
        day = START.date().isoformat()
        ledger.look("past-study", {"coverage": {"BTCUSDT": [day, day]}}, 1, rescore=False)

    def unexpected_market_read(*args, **kwargs):
        pytest.fail("holdout was read after overlap refusal")

    monkeypatch.setattr(prospective_comparisons, "paper", unexpected_market_read)
    with ExperimentRegistry(root, store="demo") as registry:
        frozen = prospective_comparisons.register_comparison(registry, request, now=START - timedelta(minutes=1))
        with pytest.raises(HoldoutRefused, match="already scored"):
            prospective_comparisons.evaluate_comparison(registry, frozen["id"], object(), now=cutoff)
        with pytest.raises(ValueError, match="consumed"):
            prospective_comparisons.evaluate_comparison(registry, frozen["id"], object(), now=cutoff)
    bundle = research_action(root, "prospective-release-draft", _release_request(frozen), store="demo")
    assert bundle["verdict"] == "ABORTED" and bundle["failure_reason"] == "HoldoutRefused"
    assert "holdout" not in bundle["prospective_evidence"]
