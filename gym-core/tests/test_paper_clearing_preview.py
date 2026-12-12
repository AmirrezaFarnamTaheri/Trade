"""Enrolled clearing previews must not publish financial or registry events."""

import json
from datetime import timedelta
from fractions import Fraction

import pytest

from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
from gym.domain.spot_risk import (
    SpotAdmissionRisk,
    SpotGrossRiskPolicy,
    illustrative_spot_stresses,
)
from gym.domain.strategy import digest
from gym.services import (
    experiment_registry,
    paper_portfolio_enrollment,
    paper_workspace,
    persistent_paper,
)
from gym.services.persistent_paper_snapshots import account_scope
from tests.test_multilateral_cash_plan import AT, packet
from tests.test_paper_fx_batch import journal_metadata
from tests.test_persistent_paper import opening


@pytest.fixture(params=[False, True], ids=["same-journal", "cross-journal"])
def enrolled_clearing(tmp_path, monkeypatch, request):
    for module in (experiment_registry, paper_portfolio_enrollment, paper_workspace, persistent_paper):
        monkeypatch.setattr(module, "now_utc", lambda: AT)
    keys = ("a", "b", "c")
    roots = tuple(tmp_path / key for key in keys) if request.param else (tmp_path / "accounts",)
    accounts = {}
    locations = {}
    for index, (key, cash) in enumerate(zip(keys, ("0.000032", "0.000003", "0.000004"), strict=True)):
        journal_index = index if request.param else 0
        locations[key] = roots[journal_index]
        accounts[key] = persistent_paper.initialize_paper_account(
            locations[key], {**opening(), "initialization_id": "initial-" + key, "account_id": key,
                             "owner_id": "owner", "mandate_id": "mandate", "opened_at": AT.isoformat(),
                             "opening_cash": cash})
    marks = {"BTC": Fraction(100), "ETH": Fraction(10)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1, 2), illustrative_spot_stresses(marks, "USDT"))
    terms = PortfolioRiskMandate("clearing-policy", tuple(account_scope(key) for key in keys), policy,
                                 AT, AT + timedelta(minutes=5), "declared-marks", "declared-rights")
    enrollment = {"schema": "tradinggym-paper-portfolio-enrollment/1", "owner_id": "owner", "mandate_id": "mandate",
                  "journal_refs": [digest(str((root / "experiments.sqlite3").resolve())) for root in roots],
                  "members": [{"journal_index": roots.index(locations[key]), "account_id": key,
                               "expected_state_id": accounts[key]["state_id"]} for key in keys],
                  "terms": terms.body()}
    receipt = paper_portfolio_enrollment.enroll_paper_portfolio(roots[0], enrollment, peer_roots=roots[1:])
    value = packet({key: {"revision": row["revision"], "id": row["state_id"]} for key, row in accounts.items()})
    value["portfolio_guard"] = {"schema": "tradinggym-paper-order-portfolio-guard/1",
                                "journal_refs": enrollment["journal_refs"], "members": enrollment["members"],
                                "risk": SpotAdmissionRisk(policy, 0).body()}
    return roots, locations, accounts, receipt, value


def test_clearing_preview_checks_enrolled_risk_without_mutation(enrolled_clearing):
    roots, locations, accounts, receipt, value = enrolled_clearing
    before = journal_metadata(roots)
    result = paper_workspace.preview_paper_clearing(roots[0], value, peer_roots=roots[1:])
    assert result["allowed"]
    assert result["enrollment_sha256"] == receipt["enrollment_sha256"]
    assert result["read_only"] and not result["atomic_admission"]
    assert not result["financial_account_updated"] and not result["external_settlement_verified"]
    assert not result["funded_authority"]
    assert {row["node_id"]: row["net_payable_quanta"] + row["fee_quanta"] for row in result["positions"]} == {
                "a": 32, "b": 3, "c": 4}
    assert journal_metadata(roots) == before
    for key, state in accounts.items():
        assert persistent_paper.read_paper_account(locations[key], key) == state


@pytest.mark.parametrize("mutation", ["missing-guard", "stale", "risk", "fee"])
def test_clearing_preview_rejects_invalid_enrollment_or_prefunding(enrolled_clearing, mutation):
    roots, _, _, _, value = enrolled_clearing
    before = journal_metadata(roots)
    if mutation == "missing-guard":
        del value["portfolio_guard"]
    elif mutation == "stale":
        value["participants"][1]["expected_state_id"] = "0" * 64
    elif mutation == "risk":
        value["portfolio_guard"]["risk"]["max_gross_weight"] = "1"
    else:
        value["obligations"][1]["fee"] = "0.000004"
    with pytest.raises(ValueError):
        paper_workspace.preview_paper_clearing(roots[0], value, peer_roots=roots[1:])
    assert journal_metadata(roots) == before


def test_clearing_preview_cli_is_read_only(enrolled_clearing, tmp_path, capsys):
    from gym.cli import main

    roots, _, _, _, value = enrolled_clearing
    path = tmp_path / "clearing.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    before = journal_metadata(roots)
    arguments = ["workbench", "paper-clearing-plan", str(roots[0]), str(path)]
    for root in roots[1:]:
        arguments.extend(("--peer-root", str(root)))
    assert main(arguments) == 0
    assert json.loads(capsys.readouterr().out)["read_only"] is True
    assert journal_metadata(roots) == before
