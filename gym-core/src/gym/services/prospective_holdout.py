"""Use one ledger to guard governed comparisons before any holdout observations are read."""

from contextlib import closing
from datetime import timedelta

from ..domain.model import iso, parse_ts
from ..domain.strategy import digest
from .holdout_ledger import HoldoutLedger

HOLDOUT_POLICY = "SINGLE_LOOK_IN_DATASET_SCOPE"


def _scope(record, attempt):
    config = record["configuration"]
    last = iso(parse_ts(config["test_to"]) - timedelta(microseconds=1))
    spec = {
        "schema": "prospective-holdout/1", "store": record["store"],
        "coverage": {config["symbol"]: [config["test_from"], last]},
        "comparison_id": record["id"], "attempt_id": attempt["id"],
    }
    return digest(spec), spec, len(config["candidates"])


def consume_holdout(registry, record, attempt, now):
    window, spec, count = _scope(record, attempt)
    with closing(HoldoutLedger(registry.root / "holdout_ledger.sqlite3")) as ledger:
        ledger.look(window, spec, count, rescore=False, now=now)
    return window


def verify_holdout(registry, record, attempt, outcome):
    if record["configuration"].get("holdout_policy") != HOLDOUT_POLICY:
        return None
    reference = outcome.get("report", outcome).get("holdout_window")
    if reference is None and outcome["kind"] == "PROSPECTIVE_FAILURE":
        return None
    window, spec, count = _scope(record, attempt)
    path = registry.root / "holdout_ledger.sqlite3"
    if reference != window or not path.is_file():
        raise ValueError("comparison is missing its recorded holdout look")
    with closing(HoldoutLedger(path, read_only=True)) as ledger:
        return ledger.verify_first_look(window, spec, count)
