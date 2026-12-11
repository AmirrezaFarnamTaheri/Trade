"""Native-clock, supplied-prediction fixture. Never invokes or trains a model.

Run with this checkout's gym-core/src on PYTHONPATH. Each request is fsynced
before execution; preserve the new root if interrupted and replay the exact
last request identity instead of changing an existing prediction.
"""

import argparse
import json
import os
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from gym.services.experiment_registry import ExperimentRegistry
from gym.services.model_provenance import SCHEMA, model_provenance_action


def hashed(text):
    return sha256(text.encode()).hexdigest()


def append_journal(path, record):
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, sort_keys=True, allow_nan=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


class Example:
    def __init__(self, root):
        self.root, self.sequence = root, 0

    def call(self, action, **body):
        self.sequence += 1
        request = {"schema": SCHEMA, "action": action, **body}
        if action != "census":
            request["request_id"] = f"synthetic-example-{self.sequence:03}"
        append_journal(self.root / "requests.jsonl", request)
        try:
            result = model_provenance_action(self.root, request)
        except (ValueError, OSError) as error:
            append_journal(self.root / "receipts.jsonl", {"step": self.sequence, "state": "FAILED",
                                                        "request_id": request.get("request_id"), "reason": str(error)})
            raise
        append_journal(self.root / "receipts.jsonl", {"step": self.sequence, "state": "RECORDED", "result": result})
        return result.get("event", result)


def model(name):
    baseline = name == "baseline"
    return {"model_key": f"synthetic-{name}", "version_tag": "fixture-v1", "provider": "no-provider-invoked",
            "provider_version": "declared-fixture-v1", "checkpoint_sha256": hashed(f"fictional {name} weights"),
            "released_at": "2023-01-01T00:00:00Z" if baseline else "2025-01-01T00:00:00Z",
            "pretraining_cutoff": "2022-01-01T00:00:00Z" if baseline else "2024-06-01T00:00:00Z",
            "adaptation_status": "NONE_DECLARED" if baseline else "UNKNOWN", "adaptation_cutoff": None,
            "provenance_status": "DECLARED_DOCUMENTED", "provenance_refs": ["fixture:synthetic-metadata-not-provider-evidence"]}


def unit(index):
    return {"unit_id": f"synthetic-unit-{index}", "independent_unit_id": f"synthetic-issuer-{index}",
            "item_sha256": hashed(f"fictional source item {index}"), "item_evidence_ref": "fixture:fictional-item",
            "event_at": "2024-01-01T00:00:00Z", "published_at": "2024-01-01T01:00:00Z",
            "received_at": "2024-01-01T02:00:00Z", "decision_at": "2024-01-03T00:00:00Z",
            "outcome_at": "2024-01-04T00:00:00Z", "retrieval_available_at": None,
            "variants": {name: hashed(f"fictional {name} input for item {index}")
                         for name in ("ORIGINAL", "ANONYMIZED", "COUNTERFACTUAL")}}


def predictions(example, attempt, models, units):
    for item in units:
        positive = item["unit_id"].endswith("1")
        for name, version in models.items():
            for variant, identity in item["variants"].items():
                # Both variants move the candidate probability toward the original target.
                # Anonymization loss falls; the counterfactual's reversed-target loss rises.
                probability = "0.5" if name == "baseline" or variant == "ORIGINAL" else "0.9" if positive else "0.1"
                example.call("forecast", attempt_id=attempt["id"], forecast={
                    "model_version_id": version["id"], "unit_id": item["unit_id"], "variant": variant,
                    "input_sha256": identity, "probability": probability,
                    "forecast_created_at": datetime.now(UTC).isoformat(),
                    "served_checkpoint_sha256": version["model"]["checkpoint_sha256"],
                    "served_provider_version": version["model"]["provider_version"], "retrieval_snapshot_sha256": None,
                    "evidence_ref": "fixture:supplied-number-no-model-inference"})


def run(root):
    example = Example(root)
    models = {name: example.call("register_model", model=model(name)) for name in ("baseline", "candidate")}
    units = [unit(1), unit(2)]
    protocol = example.call("register_protocol", definition={
        "hypothesis": "Synthetic diagnostic: mixed sensitivity signs cannot establish clean historical skill",
        "claim": "CLEAN_HISTORICAL", "baseline_model_id": models["baseline"]["id"],
        "candidate_model_id": models["candidate"]["id"], "attempt_budget": 2, "units": units,
        "retrieval_policy": {"policy_id": "disabled", "policy_sha256": hashed("no retrieval"),
                             "mode": "NONE", "snapshot_sha256": None}})
    first = example.call("begin_attempt", protocol_id=protocol["id"], trial_label="retained-incomplete-fixture")
    incomplete = example.call("evaluate", attempt_id=first["id"])
    second = example.call("begin_attempt", protocol_id=protocol["id"], trial_label="complete-paired-fixture")
    predictions(example, second, models, units)
    for item in units:
        example.call("outcome", attempt_id=second["id"], outcome={
            "unit_id": item["unit_id"], "original_outcome": int(item["unit_id"].endswith("1")),
            "outcome_observed_at": "2024-01-05T00:00:00Z", "evidence_ref": "fixture:preknown-synthetic-outcome"})
    complete = example.call("evaluate", attempt_id=second["id"])
    census = example.call("census", protocol_id=protocol["id"])
    with ExperimentRegistry(root, store="demo") as registry:
        exported = registry.page({"kind": None, "parent": None, "after": 0, "through": None, "limit": 100})
    if exported["next_after"] is not None:
        raise ValueError("fixture unexpectedly exceeds bounded export; retain root and page remaining records")
    (root / "events.json").write_text(json.dumps(exported, indent=2) + "\n", encoding="utf-8")
    report = complete["report"]
    reasons = sorted({record["reason"] for record in report["blockers"]})
    if (report["eligible_for_independent_temporal_review"] or report["clean_historical_skill_established"]
            or census["registry_census"]["terminal_states"] != {"COMPLETED": 1, "INCOMPLETE": 1}):
        raise AssertionError("fixture violated negative-claim or attempt-retention oracle")
    return {"schema": "model-provenance-synthetic-example/1", "recorded_at": datetime.now(UTC).isoformat(),
            "native_clock": True, "model_invocations": 0, "training_runs": 0, "protected_cohort_reads": 0,
            "protocol_id": protocol["id"], "incomplete_result_id": incomplete["id"], "complete_result_id": complete["id"],
            "registered_attempts": census["registry_census"]["registered_attempts"],
            "terminal_states": census["registry_census"]["terminal_states"], "native_event_count": len(exported["events"]),
            "expected_blocker_reasons": reasons, "report": report,
            "artifact_sha256": {name: sha256((root / name).read_bytes()).hexdigest()
                                for name in ("requests.jsonl", "receipts.jsonl", "events.json", "experiments.sqlite3")},
            "qualification": "All identities, inputs, predictions and outcomes are synthetic. Old outcomes were known to the fixture author. "
                             "The native receipt clock is real; this is an intentionally blocked historical diagnostic, not a prospective experiment."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="new disposable evidence directory; existing paths are refused")
    parser.add_argument("--output", type=Path, required=True, help="new result JSON path; existing paths are refused")
    args = parser.parse_args()
    if args.root.exists() or args.output.exists():
        parser.error("use new root and output paths; preserve earlier and interrupted evidence")
    if not args.output.parent.is_dir():
        parser.error("the output parent must already exist")
    args.root.mkdir(parents=True)
    result = run(args.root)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps({"registered_attempts": result["registered_attempts"], "terminal_states": result["terminal_states"],
                      "temporal_review_eligible": result["report"]["eligible_for_independent_temporal_review"],
                      "model_invocations": 0, "result": str(args.output)}, sort_keys=True))


if __name__ == "__main__":
    main()
