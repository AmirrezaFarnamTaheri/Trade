"""Prepare and verify detached releases of governed prospective paper comparisons."""

import re

from ..domain.market_models import fields, instant
from ..domain.model import now_utc
from ..domain.strategy import digest
from .prospective_comparisons import (
    comparison_attempt_id,
    comparison_returns,
    comparison_trial_scope,
    verified_comparison_runs,
)
from .prospective_holdout import verify_holdout
from .prospective_inference import governed_inference
from .trial_governance import build_release_bundle, verify_release_attestation
from .trial_ledger import TrialLedger


def _terminal_outcome(record, released_at):
    attempts = [event for event in record["events"] if event["kind"] == "PROSPECTIVE_ATTEMPT"]
    outcomes = [event for event in record["events"] if event["kind"] in ("PROSPECTIVE_RESULT", "PROSPECTIVE_FAILURE")]
    if len(attempts) != 1 or len(outcomes) != 1:
        raise ValueError("release requires one consumed comparison with a retained terminal outcome")
    attempt, outcome = attempts[0], outcomes[0]
    config = record["configuration"]
    if (attempt["frozen_configuration_digest"] != digest(config)
            or instant(attempt["recorded_at"]) > instant(outcome["recorded_at"])
            or instant(outcome["recorded_at"]) > released_at):
        raise ValueError("release must follow the bound terminal outcome")
    if outcome.get("report", outcome)["attempt_id"] != attempt["id"]:
        raise ValueError("terminal outcome refers to a different comparison attempt")
    return attempt, outcome


def _trial_evidence(registry, record, report, assessment_id):
    config = record["configuration"]
    candidates = {comparison_attempt_id(record, index): row["config_hash"]
                  for index, row in enumerate(config["candidates"])}
    with TrialLedger(registry.root) as ledger:
        question, registration, attempts = ledger.question_snapshot(**comparison_trial_scope(config))
        if (registration["question_id"] != question or registration["max_trial_budget"] != config["trial_budget"]
                or registration["missing_data_rules_sha256"] != digest(config["sample_policy"])
                or registration["regime_rules_sha256"] != digest(config["regime_policy"])
                or any(attempts.get(key) != value for key, value in candidates.items())):
            raise ValueError("trial registration or attempt identities disagree with the frozen comparison")
        assessment = ledger.release_assessment(question, assessment_id) if assessment_id else None
    inference = None
    if assessment is not None:
        if report is None:
            raise ValueError("an aborted comparison has no matched returns to assess")
        times, returns = comparison_returns(registry, record, report)
        if (assessment["registration_sha256"] != digest(registration)
                or assessment["attempt_ids"] != list(attempts)
                or attempts.keys() != returns.keys()
                or digest(times[1:]) != assessment["common_sample_sha256"]
                or digest(tuple(returns[key] for key in attempts)) != assessment["returns_sha256"]):
            raise ValueError("multiplicity assessment disagrees with the saved comparison returns")
        if "inference_plan" in config:
            inference = governed_inference(config, times, returns, assessment)
    return question, registration, list(attempts), assessment, inference


def _release_verdict(outcome):
    report = outcome.get("report")
    if report is None:
        return "ABORTED", outcome["error_type"]
    if not report["comparable"]:
        return "INCOMPLETE", "UNMATCHED_SAMPLE_OR_UNAVAILABLE_VALUATION"
    if all(row.get("modeled_target_met") is False for row in report["rows"]):
        return "FAIL", "MODELED_ECONOMIC_TARGET_NOT_MET"
    return "NOT_ESTABLISHED", None


def draft_prospective_release(registry, request):
    fields(request, "comparison_id code_commit_sha custodian released_at assessment_sha256")
    commit, custodian, assessment_id = (request[key] for key in ("code_commit_sha", "custodian", "assessment_sha256"))
    if not isinstance(commit, str) or not re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", commit):
        raise ValueError("release requires a full Git commit identity")
    if not isinstance(custodian, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", custodian):
        raise ValueError("release requires a bounded custodian identity")
    if assessment_id is not None and (not isinstance(assessment_id, str) or not re.fullmatch(r"[a-f0-9]{64}", assessment_id)):
        raise ValueError("invalid multiplicity assessment identity")
    released_at = instant(request["released_at"])
    if released_at > now_utc():
        raise ValueError("release time is in the future")
    record = registry.read(request["comparison_id"])
    if record["kind"] != "PROSPECTIVE_COMPARE" or "trial_budget" not in record["configuration"]:
        raise ValueError("release requires a governed prospective comparison")
    attempt, outcome = _terminal_outcome(record, released_at)
    config = record["configuration"]
    report = outcome.get("report")
    question, registration, attempts, assessment, inference = _trial_evidence(registry, record, report, assessment_id)
    runs = [] if report is None else [
        {"run_id": run["run_id"], "sha256": digest(run)} for run in verified_comparison_runs(registry, record, report)
    ]
    reviewed = 0 if report is None else sum(row["net_available"] for row in report["rows"])
    verdict, reason = _release_verdict(outcome)
    evidence = {
        "attempt_sha256": attempt["id"], "outcome_sha256": outcome["id"],
        "registration_sha256": digest(registration), "attempt_ids": attempts, "runs": runs,
        "common_sample": report.get("common_sample") if report is not None else None,
        "count_unit": "CANDIDATE_OUTCOMES_WITH_CURRENT_TERMINAL_VALUATION",
    }
    holdout = verify_holdout(registry, record, attempt, outcome)
    if holdout is not None:
        evidence["holdout"] = holdout
    if inference is not None:
        evidence["inference_sha256"] = digest(inference)
    return build_release_bundle(
        evaluation_id=record["id"], family_id=question, code_commit_sha=commit, engine_digest=config["engine_digest"],
        data_digest=digest(runs), family_attempts_total=len(attempts), sample_count=reviewed,
        missing_count=len(config["candidates"]) - reviewed, pass_criterion=config.get("study_intent", {}),
        verdict=verdict, custodian=custodian, independent_custody=False, released_at=released_at,
        failure_reason=reason, multiplicity_receipt=assessment, prospective_evidence=evidence,
    )


def verify_prospective_release(registry, bundle, signature, key, *, expected_digest):
    attestation = verify_release_attestation(bundle, signature, key, expected_digest=expected_digest)
    result = {**attestation, "local_evidence_verified": False, "verified": False}
    if not attestation["authenticated_signature"]:
        return result
    try:
        draft = draft_prospective_release(registry, {
            "comparison_id": bundle["evaluation_id"], "code_commit_sha": bundle["code_commit_sha"],
            "custodian": bundle["custodian"], "released_at": bundle["released_at"],
            "assessment_sha256": bundle.get("multiplicity_assessment_sha256"),
        })
    except (KeyError, ValueError) as error:
        return {**result, "status": "EVIDENCE_UNAVAILABLE_OR_CHANGED", "detail": str(error)}
    if draft != bundle:
        return {**result, "status": "EVIDENCE_MISMATCH"}
    return {**result, "local_evidence_verified": True, "verified": True, "verdict": draft["verdict"]}
