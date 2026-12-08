"""Deterministic synthetic review cases; no market or user-performance evidence."""
from copy import deepcopy
from datetime import timedelta

from gym.domain.strategy import digest
from gym.services.paper import paper
from tests.support import START, market_db, quote_history


def portable_review_cases(tmp_path):
    db = market_db(tmp_path, quote_history(n=180))
    try:
        cases = {name: paper(db, "BTCUSDT", START, START + timedelta(minutes=minutes),
                             resolution="1min", fast=2, slow=3, store="demo")
                 for name, minutes in (("current-open", 12), ("current-flat", 29), ("stale-cutoff", 40))}
    finally:
        db.c.close()
    # Controlled legacy/incomplete-record examples. Bind their changed fixture
    # content; they are not claimed to be untouched historical engine outputs.
    legacy = deepcopy(cases["current-open"])
    legacy["inputs"]["test_fixture"] = "missing-baseline-lineage"
    legacy["inputs"]["auxiliary_evidence"]["baselines"] = {}
    cases["missing-baseline-lineage"] = legacy
    missing = deepcopy(cases["current-open"])
    missing["inputs"]["test_fixture"] = "missing-terminal-mark"
    missing["result"]["end"] = None
    cases["missing-terminal-mark"] = missing
    for record in cases.values():
        record["run_id"] = digest(record["inputs"])[:16]
        record["outputs_digest"] = digest({k: record[k] for k in ("result", "baselines", "ranking", "fx")})[:16]
    return cases
