"""Atomic multi-account FX execution retains independent cash and recovery."""

import copy
import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from fractions import Fraction

import pytest

from gym.domain.accounting.cash_fx import CashFXPhase, CashFXTerms
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
from gym.domain.spot_risk import (
    SpotAdmissionRisk,
    SpotGrossRiskPolicy,
    illustrative_spot_stresses,
)
from gym.domain.strategy import digest
from gym.services import (
    paper_financial_actions,
    paper_portfolio_enrollment,
    persistent_paper,
)
from gym.services.persistent_paper_snapshots import account_scope
from tests.test_cash_fx_settlement import terms
from tests.test_paper_account_transfers import separate_accounts, setup_accounts
from tests.test_persistent_financial_actions import balances, instruction


@pytest.fixture(params=[False, True], ids=["same-journal", "cross-journal"])
def batch(tmp_path, monkeypatch, request):
    if request.param == "risk":
        from gym.services import experiment_registry
        from tests.support import START
        from tests.test_persistent_paper import opening

        roots, clock = (tmp_path / "source", tmp_path / "destination"), [START]
        for module in (persistent_paper, experiment_registry):
            monkeypatch.setattr(module, "now_utc", lambda: clock[0])
        source = persistent_paper.initialize_paper_account(roots[0], {
            **opening(), "opening_cash": "200", "opening_positions": [
                {"symbol": "BTCUSDT", "quantity": "1", "cost_basis_quote": "100"}]})
        destination = persistent_paper.initialize_paper_account(roots[1], {
            **opening(), "account_id": "destination", "initialization_id": "destination-opening",
            "opening_cash": "200", "opening_positions": []})
    elif request.param:
        roots, clock, source, destination = separate_accounts(tmp_path, monkeypatch)
    else:
        root, clock, source, destination = setup_accounts(tmp_path, monkeypatch)
        roots = (root,)
    accounts = (source, destination)
    for module in (paper_portfolio_enrollment, paper_financial_actions):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    marks, cash_marks = {"BTC": Fraction(100), "ETH": Fraction(10)}, {"TMN": Fraction(1, 120001), "USD": Fraction(1)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(3, 10) if request.param == "risk" else Fraction(1, 2),
                                 illustrative_spot_stresses(marks, "USDT", cash_marks), cash_marks)
    mandate = PortfolioRiskMandate("batch-policy", tuple(account_scope(row["account_id"]) for row in accounts),
                                  policy, clock[0], clock[0] + timedelta(minutes=5), "declared-marks", "declared-rights")
    refs = [digest(str((root / "experiments.sqlite3").resolve())) for root in roots]
    members = [{"journal_index": index if request.param else 0, "account_id": row["account_id"],
                "expected_state_id": row["state_id"]} for index, row in enumerate(accounts)]
    enrollment = {"schema": paper_portfolio_enrollment.SCHEMA, "owner_id": source["owner_id"],
                  "mandate_id": source["mandate_id"], "journal_refs": refs, "members": members, "terms": mandate.body()}
    paper_portfolio_enrollment.enroll_paper_portfolio(roots[0], enrollment, peer_roots=roots[1:])
    clock[0] += timedelta(seconds=1)
    quote = terms(send_at=clock[0], arrive_at=clock[0] + timedelta(minutes=10),
                  quote_observed_at=clock[0] - timedelta(seconds=1), quote_known_at=clock[0],
                  quote_expires_at=clock[0] + timedelta(minutes=1), rights_expires_at=clock[0] + timedelta(minutes=1))
    second = replace(quote, conversion_id="exchange-2", quote_evidence_ref="finite-quote-2",
                     destination_scale=AssetScaleSpec("USD", 2), rate_numerator=1, destination_fee_quanta=1)
    actions = [instruction(clock[0], 1, CashFXPhase.EXECUTE.value, term.body(), f"batch-leg-{index}", row["account_id"])
               for index, (term, row) in enumerate(zip((quote, second), accounts, strict=True))]
    for action, row in zip(actions, accounts, strict=True):
        action.update(owner_id=row["owner_id"], mandate_id=row["mandate_id"])
    packet = {"schema": "tradinggym-paper-fx-batch/1", "request_id": "fx-batch-one", "actions": actions,
              "portfolio_guard": {"schema": "tradinggym-paper-order-portfolio-guard/1", "journal_refs": refs,
                                  "members": members, "risk": SpotAdmissionRisk(policy, 0).body()}}
    return roots, clock, accounts, packet


def apply(batch):
    from gym.services.paper_fx_batch import apply_paper_fx_batch

    roots, _, _, packet = batch
    return apply_paper_fx_batch(roots[0], packet, peer_roots=roots[1:])


def assert_unchanged(batch):
    roots, _, accounts, _ = batch
    for index, account in enumerate(accounts):
        root = roots[index if len(roots) == 2 else 0]
        assert persistent_paper.read_paper_account(root, account["account_id"]) == account


def test_atomic_fx_batch_and_delayed_closure(batch):
    roots, clock, accounts, packet = batch
    result = apply(batch)
    first, second = (result["states"][row["account_id"]] for row in accounts)
    assert first["revision"] == second["revision"] == 2
    assert balances(first)["TMN", "CLEARING_UNSETTLED", "cash-fx:exchange-1"] == 119901
    assert balances(second)["USD", "CLEARING_UNSETTLED", "cash-fx:exchange-2"] == 99
    assert balances(first)["USDT", "ASSET_AVAILABLE", ""] == 998989999
    assert balances(second)["USDT", "ASSET_AVAILABLE", ""] == 8989999
    assert result["funded_authority"] is False
    assert first["report"]["portfolio_guard"]["fx_batch_sha256"] == result["batch_sha256"]
    assert first["report"]["portfolio_guard"]["bounds"] == second["report"]["portfolio_guard"]["bounds"]
    clock[0] += timedelta(minutes=10)
    for index, account in enumerate(accounts):
        quote = CashFXTerms.from_body(packet["actions"][index]["operation"]["terms"])
        settle = instruction(clock[0], 2, CashFXPhase.SETTLE.value, quote.body(), f"settle-{index}", account["account_id"])
        settle.update(owner_id=account["owner_id"], mandate_id=account["mandate_id"])
        root = roots[index if len(roots) == 2 else 0]
        final = paper_financial_actions.apply_paper_financial_action(root, settle)
        assert final["revision"] == 3
        assert balances(final)[quote.destination_scale.asset, "ASSET_AVAILABLE", ""] == quote.destination_credit_quanta
    assert apply(batch) == result
    changed = copy.deepcopy(packet)
    changed["actions"][1]["request_id"] = "different-leg"
    with pytest.raises(ValueError, match="identity"):
        apply((*batch[:3], changed))


def test_batch_rejects_duplicate_quote_and_stale_state(batch):
    _, _, _, packet = batch
    changed = copy.deepcopy(packet)
    changed["actions"][1]["operation"]["terms"]["quote_evidence_ref"] = changed["actions"][0]["operation"]["terms"]["quote_evidence_ref"]
    with pytest.raises(ValueError, match="quote"):
        apply((*batch[:3], changed))
    changed = copy.deepcopy(packet)
    changed["portfolio_guard"]["members"][1]["expected_state_id"] = "0" * 64
    with pytest.raises(ValueError, match="state changed"):
        apply((*batch[:3], changed))
    assert_unchanged(batch)


def test_batch_rejects_insufficient_peer_cash(batch):
    _, _, _, packet = batch
    changed = copy.deepcopy(packet)
    quote = CashFXTerms.from_body(changed["actions"][1]["operation"]["terms"])
    changed["actions"][1]["operation"]["terms"] = replace(quote, source_quanta=20_000_000, max_source_quanta=20_000_000).body()
    with pytest.raises(ValueError, match="ASSET_AVAILABLE|custody|balance|cash"):
        apply((*batch[:3], changed))
    assert_unchanged(batch)


def test_batch_rolls_back_after_second_publication(batch, monkeypatch):
    original = paper_financial_actions.append_account_state

    def interrupted(*args, **kwargs):
        record = original(*args, **kwargs)
        if record["account_id"] == "destination":
            raise RuntimeError("interrupted batch")
        return record

    with monkeypatch.context() as fault:
        fault.setattr(paper_financial_actions, "append_account_state", interrupted)
        with pytest.raises(RuntimeError, match="interrupted batch"):
            apply(batch)
    assert_unchanged(batch)
    assert apply(batch)["states"]["destination"]["revision"] == 2


@pytest.mark.parametrize("batch", [True], indirect=True)
def test_batch_retry_detects_independent_restore(batch, tmp_path):
    roots, _, _, _ = batch
    peer_path = roots[1] / "experiments.sqlite3"
    backup = tmp_path / "before-fx-batch.sqlite"
    with closing(sqlite3.connect(peer_path)) as current, closing(sqlite3.connect(backup)) as saved:
        current.backup(saved)
    apply(batch)
    with closing(sqlite3.connect(peer_path)) as current, closing(sqlite3.connect(backup)) as saved:
        saved.backup(current)
    with pytest.raises(ValueError, match="counterpart"):
        apply(batch)


@pytest.mark.parametrize("batch", [True], indirect=True)
def test_restored_peer_cannot_admit_new_fx_after_batch(batch, tmp_path):
    roots, clock, accounts, packet = batch
    peer_path = roots[1] / "experiments.sqlite3"
    backup = tmp_path / "before-fx-batch.sqlite"
    with closing(sqlite3.connect(peer_path)) as current, closing(sqlite3.connect(backup)) as saved:
        current.backup(saved)
    for action in packet["actions"]:
        quote = CashFXTerms.from_body(action["operation"]["terms"])
        action["operation"]["terms"] = replace(quote, arrive_at=clock[0] + timedelta(seconds=1)).body()
    apply(batch)
    clock[0] += timedelta(seconds=1)
    quote = CashFXTerms.from_body(packet["actions"][0]["operation"]["terms"])
    settle = instruction(clock[0], 2, CashFXPhase.SETTLE.value, quote.body(), "close-source", accounts[0]["account_id"])
    settle.update(owner_id=accounts[0]["owner_id"], mandate_id=accounts[0]["mandate_id"])
    closed = paper_financial_actions.apply_paper_financial_action(roots[0], settle)
    with closing(sqlite3.connect(peer_path)) as current, closing(sqlite3.connect(backup)) as saved:
        saved.backup(current)
    # Use the current histories rather than stale caller assertions. The
    # restored peer still has its enrollment but no batch completion receipt.
    clock[0] += timedelta(seconds=1)
    quote = replace(quote, conversion_id="next-exchange", quote_evidence_ref="fresh-quote",
                    send_at=clock[0], arrive_at=clock[0] + timedelta(seconds=1))
    request = instruction(clock[0], 3, CashFXPhase.EXECUTE.value, quote.body(), "next-fx", accounts[0]["account_id"])
    request.update(owner_id=accounts[0]["owner_id"], mandate_id=accounts[0]["mandate_id"])
    request["portfolio_guard"] = copy.deepcopy(packet["portfolio_guard"])
    request["portfolio_guard"]["members"][0]["expected_state_id"] = closed["state_id"]
    with pytest.raises(ValueError, match="counterpart"):
        paper_financial_actions.apply_paper_financial_action(roots[0], request, peer_roots=[roots[1]])
    assert persistent_paper.read_paper_account(roots[0], accounts[0]["account_id"]) == closed


@pytest.mark.parametrize("batch", [True], indirect=True)
def test_batch_completion_receipt_failure_rolls_back_all_journals(batch, monkeypatch):
    from gym.services.experiment_registry import RegistryEventView
    from gym.services.paper_fx_batch import RECORD

    roots, _, _, _ = batch
    append = RegistryEventView.append

    def interrupted(registry, kind, parent, value):
        result = append(registry, kind, parent, value)
        if registry.root == roots[1] and value.get("record_type") == RECORD:
            raise RuntimeError("interrupted reciprocal batch receipt")
        return result

    with monkeypatch.context() as fault:
        fault.setattr(RegistryEventView, "append", interrupted)
        with pytest.raises(RuntimeError, match="interrupted reciprocal batch receipt"):
            apply(batch)
    assert_unchanged(batch)
    assert apply(batch)["states"]["destination"]["revision"] == 2


@pytest.mark.parametrize("batch", [True], indirect=True)
def test_batch_cli(batch, tmp_path, capsys):
    import json

    from gym.cli import main

    roots, _, _, packet = batch
    path = tmp_path / "fx-batch.json"
    path.write_text(json.dumps(packet), encoding="utf-8")
    assert main(["workbench", "paper-fx-batch", str(roots[0]), str(path), "--peer-root", str(roots[1])]) == 0
    assert json.loads(capsys.readouterr().out) == apply(batch)


@pytest.mark.parametrize("batch", ["risk"], indirect=True)
def test_combined_fx_losses_are_assessed_together(batch):
    from gym.services.paper_account_transfers import atomic_paper_journals
    from gym.services.paper_fx_batch import _actions, _prepare_effects
    from gym.services.paper_workspace import prepare_enrolled_cash_guard

    roots, clock, _, packet = batch
    for action in packet["actions"]:
        quote = CashFXTerms.from_body(action["operation"]["terms"])
        action["operation"]["terms"] = replace(quote, source_quanta=60_000_000, max_source_quanta=60_000_000,
                                               source_fee_quanta=0, rate_numerator=1,
                                               rate_denominator=1 if quote.destination_scale.asset == "TMN" else 100,
                                               destination_fee_quanta=0).body()
    refs = packet["portfolio_guard"]["journal_refs"]
    actions = _actions(packet, refs)
    paths = {ref: root / "experiments.sqlite3" for ref, root in zip(refs, roots, strict=True)}
    with atomic_paper_journals(paths, store="demo") as registries:
        assessment = prepare_enrolled_cash_guard(registries, refs, actions[0][1], consumed_at=clock[0])
        for action in actions:
            _, report = _prepare_effects(registries, [action], assessment, clock[0])
            assert report.allowed
    with pytest.raises(ValueError, match="RISK_LIMIT_BREACH"):
        apply(batch)
    assert_unchanged(batch)
