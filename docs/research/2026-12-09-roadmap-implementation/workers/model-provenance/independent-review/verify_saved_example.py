"""Read-only verification of existing native fixture bytes under reviewed contracts."""
import json
import sqlite3
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from gym.domain.model_provenance import (
    binding_key,
    paired_diagnostics,
    validate_forecast,
    validate_model,
    validate_protocol,
)
from gym.domain.strategy import digest

WORKER = Path(__file__).resolve().parent
EXAMPLE = WORKER.parent / "example-01"


def main():
    original = json.loads((WORKER / "original-example-manifest.json").read_text())["original_native_artifacts"]
    assert {name: sha256((WORKER.parent / name).read_bytes()).hexdigest() for name in original} == original
    requests = [json.loads(line) for line in (EXAMPLE / "requests.jsonl").read_text().splitlines()]
    receipts = [json.loads(line) for line in (EXAMPLE / "receipts.jsonl").read_text().splitlines()]
    assert len(requests) == len(receipts) == 22
    events = []
    for request, receipt in zip(requests, receipts, strict=True):
        assert receipt["state"] == "RECORDED" and receipt["result"]["action"] == request["action"]
        if request["action"] != "census":
            event = receipt["result"]["event"]
            assert event["operation_id"] == request["request_id"] and event["request_sha256"] == digest(request)
            assert event["id"] == digest({key: value for key, value in event.items() if key != "id"})
            events.append(event)
    exported = json.loads((EXAMPLE / "events.json").read_text())["events"]
    assert [row["id"] for row in exported] == [row["id"] for row in events]
    # This is a pinned, closed fixture whose manifest has no live WAL. Immutable
    # read mode also prevents SQLite from creating temporary WAL/SHM sidecars.
    wal = EXAMPLE / "experiments.sqlite3-wal"
    assert not wal.exists() or wal.stat().st_size == 0
    with closing(sqlite3.connect((EXAMPLE / "experiments.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as database:
        native = database.execute("SELECT id,body FROM events ORDER BY seq").fetchall()
    assert [key for key, _ in native] == [row["id"] for row in events]
    assert all(digest(json.loads(body)) == key for key, body in native)
    models = [row for row in events if row["record_type"] == "MODEL_VERSION"]
    for row in models:
        validate_model(row["model"])
    assert len({binding_key(row["model"]) for row in models}) == 2
    protocol = next(row for row in events if row["record_type"] == "MODEL_PROTOCOL")
    definition = protocol["definition"]
    validate_protocol(definition)
    variants = [value for unit in definition["units"] for value in unit["variants"].values()]
    assert len(variants) == len(set(variants)) == 6
    forecasts = [row for row in events if row["record_type"] == "MODEL_FORECAST"]
    outcomes = [row for row in events if row["record_type"] == "MODEL_OUTCOME"]
    expected = {(unit["unit_id"], model, variant) for unit in definition["units"]
                for model in (definition["baseline_model_id"], definition["candidate_model_id"]) for variant in unit["variants"]}
    observed = set()
    for row in forecasts:
        value = row["forecast"]
        validate_forecast(value)
        observed.add((value["unit_id"], value["model_version_id"], value["variant"]))
    assert observed == expected and len(forecasts) == 12 and len(outcomes) == 2
    matrix_digest = digest(sorted(row["id"] for row in forecasts))
    frozen = max(row["recorded_at"] for row in forecasts)
    assert all(row["forecast_set_sha256"] == matrix_digest and row["forecasts_frozen_through"] == frozen
               and frozen <= row["recorded_at"] for row in outcomes)
    result = json.loads((EXAMPLE / "result.json").read_text())
    diagnostics = paired_diagnostics(definition, [row["forecast"] for row in forecasts], [row["outcome"] for row in outcomes])
    for key in ("baseline_comparisons", "sensitivity", "declared_independent_units"):
        assert diagnostics[key] == result["report"]["diagnostics"][key]
    assert not result["report"]["eligible_for_independent_temporal_review"]
    assert not diagnostics["variant_inputs_reused_across_units"] and not diagnostics["independent_unit_identity_verified"]
    assert result["registered_attempts"] == 2 and result["terminal_states"] == {"COMPLETED": 1, "INCOMPLETE": 1}
    after = {name: sha256((WORKER.parent / name).read_bytes()).hexdigest() for name in original}
    assert after == original
    receipt = {"status": "VERIFIED_SCOPED", "existing_example": "example-01", "original_files_unchanged": True,
               "original_files": len(original), "requests": len(requests), "native_events": len(events),
               "model_bindings_distinct": True, "paired_forecasts": len(forecasts), "outcomes": len(outcomes),
               "variant_inputs": 6, "distinct_variant_inputs": 6, "stricter_protocol_validation": "PASSED",
               "native_matrix_digest_matches": True, "exact_loss_diagnostics_unchanged": True,
               "historical_eligibility": False, "independent_unit_identity_verified": False,
               "model_invocations": 0, "new_study_or_example_created": False,
               "correction": "The saved native fixture already has unique per-unit input hashes. The repeated hashes were in the old unit-test helper; the saved example is not rejected by the stricter duplicate-input contract."}
    (WORKER / "saved-example-verification.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
