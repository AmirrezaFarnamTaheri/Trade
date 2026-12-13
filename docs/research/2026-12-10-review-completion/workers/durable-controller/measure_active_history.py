"""Extend a copied >128-cycle synthetic account with changing financial states.

Run with PYTHONPATH=gym-core/src:gym-core. The source databases remain unchanged.
Clock patching is explicit fixture scaffolding, not installed-host evidence.
"""

import argparse
import hashlib
import json
import shutil
import sqlite3
import time
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from gym.domain.market_models import instant
from gym.services import experiment_registry, paper_treasury_actions, persistent_paper
from gym.services.paper_history_storage import inspect_paper_history_storage
from tests.test_decision_workflow import proposal
from tests.test_paper_treasury_actions_contract import request as treasury_request
from tests.test_persistent_paper import decision


def measured(call):
    started = time.perf_counter()
    result = call()
    return result, time.perf_counter() - started


def source_hashes(args):
    return {"account": hashlib.sha256((args.account_root / "experiments.sqlite3").read_bytes()).hexdigest(),
            "evidence": hashlib.sha256((args.evidence_root / "research_protocol.sqlite3").read_bytes()).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account-root", type=Path, required=True)
    parser.add_argument("--evidence-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    original_source_hashes = source_hashes(args)
    args.output.mkdir(parents=True, exist_ok=False)
    root, evidence = args.output / "account", args.output / "evidence"
    root.mkdir()
    with sqlite3.connect((args.account_root / "experiments.sqlite3").as_uri() + "?mode=ro", uri=True) as source:
        with sqlite3.connect(root / "experiments.sqlite3") as target:
            source.backup(target)
    shutil.copytree(args.evidence_root, evidence)
    original, read_seconds = measured(lambda: persistent_paper.read_paper_account(root, "case-1"))
    assert original["revision"] > 128
    baseline = inspect_paper_history_storage(root, "case-1")
    clock, results = [instant(original["decision_as_of"])], []
    latest = original
    with patch.object(persistent_paper, "now_utc", lambda: clock[0]), \
            patch.object(experiment_registry, "now_utc", lambda: clock[0]), \
            patch.object(paper_treasury_actions, "now_utc", lambda: clock[0]):
        for operation in ("BUY", "SELL", "RESERVE", "RELEASE"):
            clock[0] += timedelta(seconds=10)
            if operation in ("BUY", "SELL"):
                value = decision()
                value.update(request_id="measure-" + operation.lower(), expected_account_revision=latest["revision"],
                             as_of=clock[0].isoformat(), expires_at=(clock[0] + timedelta(minutes=1)).isoformat())
                value["proposals"] = [{**proposal(), "target_weight": "0.4" if operation == "BUY" else "0"}]
                for market in value["markets"]:
                    market.update(observed_at=clock[0].isoformat(), available_at=clock[0].isoformat())
                latest, seconds = measured(lambda: persistent_paper.persistent_paper_decision(root, value, evidence_root=evidence))
                assert latest["report"]["orders"][0]["side"] == operation
            else:
                value = treasury_request({"type": "SET_RESERVE", "treasury": {
                    "minimum_buffer": "100" if operation == "RESERVE" else "0", "liabilities": []},
                    "reason_ref": "synthetic-storage-measurement"})
                value.update(request_id="measure-" + operation.lower(), expected_account_revision=latest["revision"],
                             as_of=clock[0].isoformat(), expires_at=(clock[0] + timedelta(minutes=1)).isoformat())
                value["facts"].update(observed_at=clock[0].isoformat(), known_at=clock[0].isoformat())
                latest, seconds = measured(lambda: paper_treasury_actions.apply_paper_treasury_action(root, value))
            storage = inspect_paper_history_storage(root, "case-1")
            results.append({"operation": operation, "revision": latest["revision"], "action_seconds": seconds,
                            "financial_head": latest["report"]["financial_head"], "storage": storage})
            (args.output / (operation.lower() + ".json")).write_text(json.dumps(latest, indent=2) + "\n")
    reread, final_read_seconds = measured(lambda: persistent_paper.read_paper_account(root, "case-1"))
    assert reread == latest and latest["revision"] == original["revision"] + 4
    assert latest["report"]["financial_head"]["seq"] == original["report"]["financial_head"]["seq"] + 18
    final = results[-1]["storage"]
    assert source_hashes(args) == original_source_hashes
    receipt = {"schema": "tradinggym-durable-history-measurement/1", "basis": "SYNTHETIC_DECLARED_FIXTURE_WITH_PATCHED_CLOCK",
               "initial_revision": original["revision"], "final_revision": latest["revision"],
               "initial_read_seconds": read_seconds, "final_read_seconds": final_read_seconds,
               "baseline": baseline, "actions": results,
               "new_unique_page_bytes": final["unique_page_bytes"] - baseline["unique_page_bytes"],
               "new_logical_snapshot_bytes": final["logical_snapshot_bytes"] - baseline["logical_snapshot_bytes"],
               "source_database_sha256": original_source_hashes,
               "claim": "FOUR_CHANGING_FINANCIAL_REVISIONS_ABOVE_128_NOT_MONTH_QUALIFICATION",
               "source_databases_unchanged": True, "funded_authority": False}
    (args.output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
