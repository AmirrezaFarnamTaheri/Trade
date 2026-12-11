"""Capture actual-clock public CLI evidence against an explicitly pinned runtime.

This consumes the retained synthetic autonomous artifact without modifying it.
The fixed helper creates separate fresh synthetic evidence/books. A different
canonical account is then initialized, advanced and reassessed through gymctl.
No clocks, historical source targets, expiry policies or runtime code are patched.
"""

import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

HELPER = "docs/research/2026-12-10-continuation/workers/persistent-accounts/bridge-example/run.py"
ACCOUNT_FAMILY = "PERSISTENT_CANONICAL_PAPER_V1"


def now():
    return datetime.now(UTC)


def iso(value):
    return value.isoformat().replace("+00:00", "Z")


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()


def sha(content):
    return hashlib.sha256(content).hexdigest()


def write(root, name, value):
    (root / name).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def git(worktree, *arguments):
    return subprocess.check_output(["git", "-C", str(worktree), *arguments], text=True).strip()


def journal_rows(root, family=None):
    with sqlite3.connect((root / "experiments.sqlite3").as_uri() + "?mode=ro", uri=True) as connection:
        rows = connection.execute("SELECT id,body FROM events ORDER BY seq").fetchall()
    return [row for row in rows if family is None or json.loads(row[1]).get("family") == family]


def native_identity(root, result_id):
    rows = journal_rows(root)
    by_id = {key: json.loads(body) for key, body in rows}
    result = by_id[result_id]
    registration = by_id[result["parent"]]
    files = [root / "experiments.sqlite3", *sorted((root / "autonomous-inputs").glob("*.sqlite3"))]
    return {"result_id": result_id, "registration_id": result["parent"], "report_sha256": result["report_sha256"],
        "registration_recorded_at": registration["recorded_at"], "result_recorded_at": result["recorded_at"],
        "request_schema": registration["request"]["schema"], "request_sha256": registration["request_sha256"],
        "source_sha256": registration["source_sha256"], "snapshot_sha256": registration["source"]["snapshot_sha256"],
        "journal_records": len(rows), "journal_records_sha256": sha(encoded(rows)),
        "files_sha256": {str(path.relative_to(root)): sha(path.read_bytes()) for path in files}}


def run(arguments):
    worktree, output = arguments.worktree.resolve(), arguments.output.resolve()
    source = arguments.autonomous_root.resolve()
    source_head = git(worktree, "rev-parse", "HEAD")
    changed = git(worktree, "diff", "--name-only", arguments.runtime_base, "HEAD").splitlines()
    if changed != [HELPER]:
        raise ValueError("integration requires the pinned runtime plus only the declared helper fix")
    if git(worktree, "status", "--porcelain", "--", "gym-core/src", "gym-core/pyproject.toml", "gym-core/uv.lock"):
        raise ValueError("runtime source and lock must be clean")
    expected_helper = subprocess.check_output(["git", "-C", str(worktree), "show", arguments.example_fix + ":" + HELPER])
    if expected_helper != (worktree / HELPER).read_bytes():
        raise ValueError("the fixed helper does not match the declared source commit")
    output.mkdir(parents=True, exist_ok=False)
    environment = {**os.environ, "TMPDIR": "/workspace/scratch/ccc213fb78bf/test-tmp",
        "PYTHONPATH": str(worktree / "gym-core/src"), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1"}
    cwd = worktree / "gym-core"
    commands = []

    def invoke(label, argv, *, retain=None):
        started = now()
        completed = subprocess.run([str(value) for value in argv], cwd=cwd, env=environment,
                                   capture_output=True, text=True, timeout=60, check=False)
        finished = now()
        entry = {"label": label, "argv": [str(value) for value in argv], "cwd": str(cwd),
            "started_at": iso(started), "finished_at": iso(finished), "exit_code": completed.returncode,
            "stdout_sha256": sha(completed.stdout.encode()), "stderr": completed.stderr}
        commands.append(entry)
        write(output, "commands.json", commands)
        if completed.returncode:
            (output / (label + "-failed-stdout.txt")).write_text(completed.stdout)
            raise RuntimeError(f"{label} failed with {completed.returncode}: {completed.stderr}")
        parsed = json.loads(completed.stdout)
        entry["json_sha256"] = sha(encoded(parsed))
        write(output, "commands.json", commands)
        if retain:
            write(output, retain, parsed)
        return parsed

    before_source = native_identity(source, arguments.result_id)
    generator = output / "generated"
    generated = invoke("fixed-synthetic-generator", [arguments.python, worktree / HELPER, source,
        arguments.result_id, generator], retain="generator-receipt.json")
    for name in ("initialization.json", "bridge-request.json", "fresh-synthetic-evidence.json"):
        (output / name).write_bytes((generator / name).read_bytes())
    cli_root = output / "cli-account"
    cli = [arguments.python, arguments.python.parent / "gymctl", "--data", output / "cli-data", "workbench"]
    initialize = [*cli, "paper-account-init", cli_root, output / "initialization.json", "--store", "demo"]
    bridge = [*cli, "paper-account-bridge", cli_root, output / "bridge-request.json", "--store", "demo",
        "--evidence-root", generator / "evidence", "--autonomous-root", source]
    read = [*cli, "paper-account", cli_root, "paper-1", "--store", "demo"]
    initial = invoke("cli-initialize", initialize, retain="initial-state.json")
    final = invoke("cli-bridge-new-decision", bridge, retain="bridge-result.json")
    assert final["revision"] == 2 and final["previous_state_id"] == initial["state_id"]
    assert final["report"]["status"] == "SIMULATED" and len(final["report"]["orders"]) == 2
    assert invoke("cli-bridge-exact-retry", bridge) == final
    assert invoke("cli-account-readback", read) == final
    assert invoke("cli-initialization-retry-after-continuation", initialize) == initial
    assert invoke("cli-account-after-initialization-retry", read) == final
    before_canonical = journal_rows(cli_root, ACCOUNT_FAMILY)
    through = max(datetime.fromisoformat(final["recorded_at"]),
                  datetime.fromisoformat(final["report"]["account"]["journal_through"]))
    waited = 0.0
    while now() < through:
        interval = min(1.0, (through - now()).total_seconds() + 0.01)
        if interval <= 0:
            break
        if waited + interval > 10:
            raise ValueError("unexpectedly distant simulated journal clock; no clock override permitted")
        time.sleep(interval)
        waited += interval
    observed, known, cutoff = now(), now(), now()
    assessment = {"schema": "tradinggym-paper-treasury-reassessment/1", "request_id": "cli-fresh-treasury-" + sha(iso(cutoff).encode())[:16],
        "owner_id": "declared-owner", "mandate_id": "autonomous-research", "account_id": "paper-1",
        "expected_account_revision": final["revision"], "as_of": iso(cutoff),
        "expires_at": iso(cutoff + timedelta(minutes=5)), "max_fact_age_seconds": 60,
        "facts": {"minimum_buffer": "150", "liabilities": [{"liability_id": "fresh-synthetic-obligation",
            "amount": "650.000001", "due_at": iso(cutoff + timedelta(hours=1)), "priority": 0,
            "evidence_ref": "synthetic:cli-current-obligation"}], "status": "FROZEN", "access_expires_at": None,
            "observed_at": iso(observed), "known_at": iso(known), "evidence_ref": "synthetic:cli-current-treasury"}}
    write(output, "treasury-request.json", assessment)
    assess = [*cli, "paper-treasury-reassess", cli_root, output / "treasury-request.json", "--store", "demo"]
    treasury = invoke("cli-treasury-reassessment", assess, retain="treasury-result.json")
    assert invoke("cli-treasury-exact-retry", assess) == treasury
    assert invoke("cli-account-after-treasury", read) == final
    after_canonical = journal_rows(cli_root, ACCOUNT_FAMILY)
    assert before_canonical == after_canonical
    report = treasury["report"]
    balances = final["report"]["account"]["balances"]
    available = sum(int(row["quanta"]) for row in balances if (row["asset"], row["class"]) == ("USDT", "ASSET_AVAILABLE"))
    reserve = sum(int(row["quanta"]) for row in balances if (row["asset"], row["class"], row["sub_key"]) ==
                  ("USDT", "RESERVATION_HOLD", "paper-treasury-reserve"))
    required = 150000000 + 650000001
    assert reserve == 300000000
    assert report["physical_cash_backing_quanta"] == available + reserve
    assert report["physical_cash_backing_shortfall_quanta"] == max(0, required - available - reserve)
    assert report["additional_reserve_needed_quanta"] == max(0, required - reserve)
    assert report["currently_accessible_available_quanta"] == 0
    assert report["additional_reservation_accessible_cash_gap_quanta"] == max(0, required - reserve)
    assert report["account_state_id"] == final["state_id"]
    assert report["financial_account_updated"] is report["treasury_payments_executed"] is report["reservation_changed"] is False
    native_records = [(key, json.loads(body)) for key, body in journal_rows(cli_root)]
    manifests = {}
    for kind, label, expected in (("DECISION", "bridge", final["report"]["source_manifest_sha256"]),
                                  ("ASSESSMENT", "treasury", report["source_manifest_sha256"])):
        selected = [(key, body) for key, body in native_records if body.get("record_type") == kind]
        assert len(selected) == 1
        key, record = selected[0]
        manifest = record["source_identity"]
        assert manifest["manifest_sha256"] == expected
        assert sha(encoded({key: value for key, value in manifest.items() if key != "manifest_sha256"})) == expected
        manifests[label] = {"record_id": key, "manifest": manifest}
    write(output, "runtime-manifests.json", manifests)
    after_source = native_identity(source, arguments.result_id)
    assert before_source == after_source
    write(output, "native-source-identity.json", before_source)
    context = final["report"]["automation_source"]
    receipt = {"kind": "ACTUAL_CLOCK_PUBLIC_CLI_INTEGRATION_WITH_EXPLICIT_SYNTHETIC_FACTS",
        "captured_at": iso(now()), "runtime_base_commit": arguments.runtime_base,
        "checked_out_commit": source_head, "checked_out_tree": git(worktree, "rev-parse", "HEAD^{tree}"),
        "example_fix_original_commit": arguments.example_fix, "non_runtime_difference_from_base": changed,
        "helper_file_sha256": sha((worktree / HELPER).read_bytes()),
        "capture_script_sha256": sha(Path(__file__).read_bytes()),
        "python": sys.version, "interpreter_invoked": str(arguments.python), "interpreter_binary": str(arguments.python.resolve()),
        "subprocess_environment_overrides": {key: environment[key] for key in
            ("TMPDIR", "PYTHONPATH", "PYTHONDONTWRITEBYTECODE", "PYTHONNOUSERSITE")},
        "bridge_source_runtime_manifest_sha256": final["report"]["source_manifest_sha256"],
        "generator_runtime_manifest_sha256": generated["runtime_manifest_sha256"],
        "treasury_source_runtime_manifest_sha256": report["source_manifest_sha256"],
        "complete_runtime_manifests": "runtime-manifests.json",
        "canonical_account_root": str(cli_root), "native_autonomous_root": str(source),
        "native_source_unchanged_bytes_and_records": before_source == after_source,
        "source_result_id": context["result_id"], "source_registration_id": context["registration_id"],
        "source_report_sha256": context["report_sha256"], "selected_target": context["selected_target"],
        "selected_target_sha256": context["selected_target_sha256"],
        "target_semantics": context["mapping"]["target_semantics"],
        "max_target_age_seconds": context["max_target_age_seconds"],
        "initial_state_id": initial["state_id"], "final_state_id": final["state_id"], "final_revision": final["revision"],
        "financial_head": final["report"]["financial_head"], "financial_journal_sha256": final["report"]["financial_journal"]["sha256"],
        "canonical_event_rows_sha256_before_and_after_assessment": sha(encoded(before_canonical)),
        "canonical_financial_events_unchanged_by_assessment": before_canonical == after_canonical,
        "bridge_exact_retry_and_readback_equal": True, "initialization_retry_did_not_reset_account": True,
        "treasury_exact_retry_equal": True, "treasury_account_readback_equal": True,
        "clock_wait_seconds_before_treasury_facts": waited, "native_clock_monkeypatching": False,
        "historical_quotes_or_target_retimestamped": False,
        "cash_arithmetic_quanta": {"canonical_available": available, "protected_reserve": reserve,
            "physical_cash_backing": available + reserve, "new_required_reserve": required,
            "physical_backing_shortfall": max(0, required - available - reserve),
            "additional_reserve_needed": max(0, required - reserve), "accessible_available": 0,
            "additional_reservation_accessibility_gap": max(0, required - reserve)},
        "scenario_access_fact": "FROZEN_CALLER_DECLARED_SYNTHETIC", "commands": len(commands),
        "all_command_exit_codes": [row["exit_code"] for row in commands],
        "financial_authority": False, "order_submitted": False, "treasury_payments_executed": False,
        "reservation_changed_by_assessment": False, "native_fills_or_balances_imported": False,
        "installed_service_or_strategy_efficacy_claimed": False,
        "input_kind": "RETAINED_SYNTHETIC_NATIVE_ALLOCATION_PLUS_FRESH_SYNTHETIC_BOOKS_EVIDENCE_AND_TREASURY_FACTS"}
    files = [path for path in sorted(output.glob("*.json")) if path.name != "receipt.json"]
    receipt["retained_files_sha256"] = {path.name: sha(path.read_bytes()) for path in files}
    write(output, "receipt.json", receipt)
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worktree", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--runtime-base", required=True)
    parser.add_argument("--example-fix", required=True)
    parser.add_argument("--autonomous-root", type=Path, required=True)
    parser.add_argument("--result-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args())
