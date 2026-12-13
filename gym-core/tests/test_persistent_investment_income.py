"""Persistent product income uses one native account history and closure identity."""

from dataclasses import replace
from datetime import timedelta

import pytest

from gym.domain.accounting.investment_income import (
    IncomeEvent,
    IncomePhase,
    IncomeTerms,
)
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.model import iso
from gym.services import paper_financial_actions, persistent_paper
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.paper_account_history import pending_account_operations
from tests.test_cash_fx_settlement import AT, USD, terms
from tests.test_persistent_financial_actions import balances, instruction
from tests.test_persistent_paper import opening


@pytest.fixture
def income_account(tmp_path, monkeypatch):
    clock = [AT - timedelta(minutes=1)]
    for module in ("persistent_paper", "experiment_registry", "paper_financial_actions"):
        monkeypatch.setattr("gym.services." + module + ".now_utc", lambda: clock[0])
    initial = persistent_paper.initialize_paper_account(tmp_path, {
        **opening(), "owner_id": "owner", "mandate_id": "mandate", "account_id": "one",
        "opened_at": iso(clock[0]), "opening_cash": "10", "opening_positions": [
            {"symbol": "BTCUSDT", "quantity": "1.25", "cost_basis_quote": "100"}]})
    clock[0] = AT
    contract = IncomeTerms("yield-1", "DEFI_REWARD", AssetScaleSpec("BTC", 8), USD, 125_000_000,
                           2, 1, 100_000, AT, clock[0], AT + timedelta(days=1), "terms-1", "rights-1")
    return tmp_path, clock, initial, contract


def request(contract, phase, revision, at, key):
    event = IncomeEvent(phase, contract, "declared-" + phase.name, at)
    return instruction(at, revision, phase.value, event.body(), key)


def apply(root, packet):
    return paper_financial_actions.apply_paper_financial_action(root, packet)


@pytest.mark.parametrize("terminal", [IncomePhase.PAY, IncomePhase.WRITE_OFF])
def test_persistent_income_locks_claim_and_resolves_after_due_date(income_account, terminal):
    root, clock, initial, contract = income_account
    start = request(contract, IncomePhase.ACCRUE, 1, AT, "accrue")
    accrued = apply(root, start)
    assert accrued["revision"] == 2 and accrued["previous_state_id"] == initial["state_id"]
    claim = ("USDT", "CLEARING_UNSETTLED", "investment-income:yield-1")
    assert balances(accrued)[claim] == 2_400_000
    assert balances(accrued)[("USDT", "ASSET_AVAILABLE", "")] == 10_000_000
    with ExperimentRegistry(root, store="demo") as registry:
        assert "investment-income:yield-1" in pending_account_operations(registry, "one")
    with pytest.raises(ValueError, match="unfinished"):
        apply(root, instruction(AT, 2, "CASH_FX_EXECUTE", terms().body(), "fx"))
    clock[0] = contract.due_at
    close = request(contract, terminal, 2, clock[0], "close")
    result = apply(root, close)
    assert result["revision"] == 3 and balances(result).get(claim, 0) == 0
    assert balances(result)[("USDT", "ASSET_AVAILABLE", "")] == (12_400_000 if terminal == IncomePhase.PAY else 10_000_000)
    assert persistent_paper.read_paper_account(root, "one") == result
    assert apply(root, start) == accrued and apply(root, close) == result
    with ExperimentRegistry(root, store="demo") as registry:
        assert not pending_account_operations(registry, "one")
    assert not result["report"]["funded_authority"]


def test_persistent_income_rejects_bad_entitlement_and_atomic_publication_failure(income_account, monkeypatch):
    root, _, initial, contract = income_account
    bad = request(replace(contract, units_quanta=125_000_001), IncomePhase.ACCRUE, 1, AT, "bad")
    with pytest.raises(ValueError, match="entitlement"):
        apply(root, bad)
    assert persistent_paper.read_paper_account(root, "one") == initial
    good = request(contract, IncomePhase.ACCRUE, 1, AT, "accrue")
    original = paper_financial_actions.append_account_state

    def fail(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("income publication interrupted")

    with monkeypatch.context() as fault:
        fault.setattr(paper_financial_actions, "append_account_state", fail)
        with pytest.raises(RuntimeError, match="interrupted"):
            apply(root, good)
    assert persistent_paper.read_paper_account(root, "one") == initial
    assert apply(root, good)["revision"] == 2


def test_income_claim_is_visible_at_inclusive_historical_cutoff(income_account):
    from gym.services.paper_account_history import outstanding_income_claims

    root, clock, _, contract = income_account
    with ExperimentRegistry(root, store="demo") as registry:
        before = registry.conn.execute("SELECT max(seq) FROM events").fetchone()[0]
    apply(root, request(contract, IncomePhase.ACCRUE, 1, AT, "accrue"))
    with ExperimentRegistry(root, store="demo") as registry:
        at = registry.conn.execute("SELECT max(seq) FROM events").fetchone()[0]
        assert not outstanding_income_claims(registry, "one", through_seq=before)
        assert outstanding_income_claims(registry, "one", through_seq=at) == ["investment-income:yield-1"]
    clock[0] = contract.due_at
    apply(root, request(contract, IncomePhase.PAY, 2, clock[0], "close"))
    with ExperimentRegistry(root, store="demo") as registry:
        assert not outstanding_income_claims(registry, "one")
        assert outstanding_income_claims(registry, "one", through_seq=at) == ["investment-income:yield-1"]
