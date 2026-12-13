"""Shared owners retain receipt bytes and can load without their dispatch facades."""

import copy
import json
import subprocess
import sys
from datetime import UTC, datetime
from decimal import localcontext
from pathlib import Path

import pytest

from gym.domain import opening_trade_ledger, performance
from gym.domain.trade_ledger import trade_ledger
from gym.services import (
    autonomous_paper_replay,
    autonomous_paper_results,
    evidence,
    trial_catalog,
)
from gym.services.trial_governance import check_registration_budget

FIXTURE = json.loads((Path(__file__).parent / "fixtures/receipt_ledger_owner_parity.json").read_text())


@pytest.mark.parametrize("precision", [6, 160])
@pytest.mark.parametrize("case", FIXTURE["cases"], ids=lambda row: row["case"])
def test_receipt_fifo_matches_pre_extraction_results_and_failures(case, precision):
    # These complete strings were captured before extraction at the fixture's
    # baseline commit; low ambient precision must not alter either FIFO path.
    with localcontext() as context:
        context.prec = precision
        arguments = copy.deepcopy(case["arguments"])
        if "error" in case:
            with pytest.raises(ValueError) as found:
                trade_ledger(**arguments)
            assert str(found.value) == case["error"]
        else:
            assert trade_ledger(**arguments) == case["result"]


def test_historical_imports_resolve_to_the_same_implementation():
    assert performance.trade_ledger is trade_ledger
    from gym.domain.trade_ledger import opening_trade_ledger as opening

    assert opening_trade_ledger.opening_trade_ledger is opening
    assert evidence.trials is trial_catalog.trials
    assert evidence._final_probability is trial_catalog._final_probability
    assert evidence.TRIAL_LOG == trial_catalog.TRIAL_LOG
    for name in ("_conservation", "native_result", "report_result"):
        assert getattr(autonomous_paper_replay, name) is getattr(autonomous_paper_results, name)


@pytest.mark.parametrize(("owner", "facades"), [
    ("gym.domain.trade_ledger", ["gym.domain.performance", "gym.domain.portfolio_diagnostics",
                                "gym.domain.opening_trade_ledger"]),
    ("gym.services.trial_catalog", ["gym.services.evidence", "gym.services.trial_governance"]),
    ("gym.services.autonomous_paper_results", ["gym.services.autonomous_paper_replay",
                                               "gym.services.autonomous_paper_shared"]),
])
def test_shared_owner_import_does_not_load_its_facades(owner, facades):
    code = ("import importlib,json,sys; sys.path=json.loads(sys.argv[1]); "
            "importlib.import_module(sys.argv[2]); "
            "assert not set(json.loads(sys.argv[3])).intersection(sys.modules)")
    subprocess.run([getattr(sys, "_base_executable", sys.executable), "-I", "-c", code,
                    json.dumps(sys.path), owner, json.dumps(facades)],
                   check=True, capture_output=True, text=True)


def test_budget_and_evidence_use_the_same_trial_rows(tmp_path, monkeypatch):
    path = tmp_path / "trial-log.md"
    path.write_text(
        "| alpha-trend | 2026-12-01 | Alpha. | Source. | Gate. | |\n"
        "| beta-trend | 2026-12-02 | Beta. | Source. | Gate. | |\n"
        "| gamma-trend | 2026-12-03 | Gamma. | Source. | Gate. | **ABORTED** |\n")
    monkeypatch.setattr(trial_catalog, "TRIAL_LOG", path)
    report = evidence.evidence(None, path)
    assert report["trial_budget"]["active"] == 2
    assert report["tally"]["ABORTED"] == 1
    now = datetime(2026, 12, 10, tzinfo=UTC)
    with pytest.raises(ValueError, match="trial budget full"):
        check_registration_budget(tmp_path, "live", now, "delta-trend")
    accepted = check_registration_budget(tmp_path, "live", now, "delta-trend", supersedes="alpha-trend")
    assert accepted["active_trials"] == ["beta-trend", "delta-trend"]
    path.write_text("")
    with pytest.raises(ValueError, match="empty trial log"):
        check_registration_budget(tmp_path, "live", now, "delta-trend")
