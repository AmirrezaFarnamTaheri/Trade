"""Persistent product income uses one native account history and closure identity."""

import copy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from fractions import Fraction

import pytest

from gym.domain.accounting.investment_income import (
    IncomeEvent,
    IncomePhase,
    IncomeTerms,
)
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.model import iso
from gym.domain.paper_financial_actions import validate_request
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


def guarded_income_packet(phase=IncomePhase.ACCRUE):
    at = datetime(2025, 1, 1, tzinfo=UTC)
    contract = IncomeTerms("yield", "DEFI_REWARD", AssetScaleSpec("BTC", 8), AssetScaleSpec("USDT", 6),
                           100_000_000, 2, 1, 10, at, at, at + timedelta(days=1), "terms", "rights")
    if phase != IncomePhase.ACCRUE:
        at = contract.due_at
    event = IncomeEvent(phase, contract, "declared", at)
    packet = {"schema": "tradinggym-paper-financial-action/1", "request_id": "income", "owner_id": "owner",
              "mandate_id": "mandate", "account_id": "one", "expected_account_revision": 1,
              "as_of": iso(at), "expires_at": iso(at + timedelta(minutes=1)),
              "operation": {"type": phase.value, "terms": event.body()},
              "portfolio_guard": {"schema": "tradinggym-paper-order-portfolio-guard/1",
                                  "journal_refs": ["a" * 64, "b" * 64], "risk": {"minimum_quote_proceeds": "0"},
                                  "members": [{"journal_index": i, "account_id": key, "expected_state_id": str(i + 1) * 64}
                                              for i, key in enumerate(("one", "two"))]}}
    return packet, event


def test_guarded_income_accrual_validates_and_retains_guard_scope():
    packet, event = guarded_income_packet()
    assert validate_request(packet) == event
    packet["portfolio_guard"]["members"][0]["journal_index"] = 1
    with pytest.raises(ValueError, match="local proposal member"):
        validate_request(packet)


@pytest.mark.parametrize("phase", [IncomePhase.PAY, IncomePhase.WRITE_OFF])
def test_income_closure_never_requires_new_admission(phase):
    packet, event = guarded_income_packet(phase)
    with pytest.raises(ValueError, match="portfolio guard is only valid"):
        validate_request(packet)
    del packet["portfolio_guard"]
    assert validate_request(packet) == event


@pytest.mark.parametrize("cross_journal", [False, True], ids=["same-journal", "cross-journal"])
@pytest.mark.parametrize("terminal", [IncomePhase.PAY, IncomePhase.WRITE_OFF])
def test_enrolled_income_uses_atomic_portfolio_guard_and_closes_after_policy_expiry(
        income_account, terminal, cross_journal, monkeypatch):
    from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
    from gym.domain.spot_risk import (
        SpotAdmissionRisk,
        SpotGrossRiskPolicy,
        illustrative_spot_stresses,
    )
    from gym.domain.strategy import digest
    from gym.services import paper_portfolio_enrollment as enrollment
    from gym.services.persistent_paper_snapshots import account_scope
    from tests.test_paper_fx_batch import journal_metadata

    root, clock, initial, contract = income_account
    monkeypatch.setattr(enrollment, "now_utc", lambda: clock[0])
    peer_root = root / "peer" if cross_journal else root
    roots = (root, peer_root) if cross_journal else (root,)
    peer = persistent_paper.initialize_paper_account(peer_root, {
        **opening(), "owner_id": "owner", "mandate_id": "mandate", "account_id": "two",
        "initialization_id": "peer", "opened_at": iso(clock[0]), "opening_cash": "1000"})
    refs = [digest(str((path / "experiments.sqlite3").resolve())) for path in roots]
    members = [{"journal_index": 0, "account_id": "one", "expected_state_id": initial["state_id"]},
               {"journal_index": len(roots) - 1, "account_id": "two", "expected_state_id": peer["state_id"]}]
    marks = {"BTC": Fraction(100), "ETH": Fraction(10)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1, 2), illustrative_spot_stresses(marks, "USDT"))
    terms = PortfolioRiskMandate("income-policy", tuple(account_scope(key) for key in ("one", "two")),
                                policy, AT, AT + timedelta(minutes=5), "declared-marks", "declared-rights")
    registered = enrollment.enroll_paper_portfolio(root, {
        "schema": enrollment.SCHEMA, "owner_id": "owner", "mandate_id": "mandate",
        "journal_refs": refs, "members": members, "terms": terms.body()}, peer_roots=roots[1:])
    start = request(contract, IncomePhase.ACCRUE, 1, AT, "guarded-income")
    before = journal_metadata(roots)
    with pytest.raises(ValueError, match="guarded group cash execution"):
        apply(root, start)
    start["portfolio_guard"] = {"schema": "tradinggym-paper-order-portfolio-guard/1",
                                "journal_refs": refs, "members": members,
                                "risk": SpotAdmissionRisk(policy, 0).body()}
    stale = copy.deepcopy(start)
    stale["portfolio_guard"]["members"][1]["expected_state_id"] = "0" * 64
    with pytest.raises(ValueError, match="state changed"):
        paper_financial_actions.apply_paper_financial_action(root, stale, peer_roots=roots[1:])
    if cross_journal:
        with pytest.raises(ValueError, match="journal path binding"):
            apply(root, start)
    assert journal_metadata(roots) == before
    accrued = paper_financial_actions.apply_paper_financial_action(root, start, peer_roots=roots[1:])
    proof = accrued["report"]["portfolio_guard"]
    assert proof["allowed"] and proof["atomic_local_publication"] and not proof["funded_authority"]
    assert proof["enrollment_sha256"] == registered["enrollment_sha256"]
    claim = ("USDT", "CLEARING_UNSETTLED", "investment-income:yield-1")
    assert balances(accrued)[claim] == 2_400_000
    assert balances(accrued)[("USDT", "ASSET_AVAILABLE", "")] == 10_000_000
    status_request = {"schema": enrollment.STATUS_SCHEMA, "owner_id": "owner", "mandate_id": "mandate"}
    status = enrollment.inspect_enrolled_portfolio(root, status_request, peer_roots=roots[1:])
    assert status["status"] == "RECOVERY_REQUIRED"
    review, = status["recovery_schedule"]["reviews"]
    assert review["kind"] == "INCOME_CLOSURE_REVIEW"
    assert review["origin_state_id"] == accrued["state_id"]
    assert review["operation_id"] == claim[2]
    assert review["status"] == "WAIT_UNTIL_DUE"
    assert status["recovery_schedule"]["next_review_at"] == iso(contract.due_at)
    clock[0] = contract.due_at
    due = enrollment.inspect_enrolled_portfolio(root, status_request, peer_roots=roots[1:])
    assert due["checkpoint_sha256"] == status["checkpoint_sha256"]
    assert due["recovery_schedule"]["reviews"][0]["status"] == "REVIEW_DUE"
    close = request(contract, terminal, 2, clock[0], "guarded-income-close")
    closed = apply(root, close)
    assert closed["revision"] == 3 and balances(closed).get(claim, 0) == 0
    assert balances(closed)[("USDT", "ASSET_AVAILABLE", "")] == (
        12_400_000 if terminal == IncomePhase.PAY else 10_000_000)
    status = enrollment.inspect_enrolled_portfolio(root, status_request, peer_roots=roots[1:])
    assert status["status"] == "POLICY_EXPIRED" and not status["recovery_schedule"]["reviews"]
    assert paper_financial_actions.apply_paper_financial_action(root, start, peer_roots=roots[1:]) == accrued
    assert apply(root, close) == closed
    assert persistent_paper.read_paper_account(root, "one") == closed
    assert persistent_paper.read_paper_account(peer_root, "two") == peer


def test_income_accrual_rejects_submicrosecond_record_date_alias(income_account):
    root, _, initial, contract = income_account
    good = request(contract, IncomePhase.ACCRUE, 1, AT, "accrue")
    bad = {**good, "as_of": "2026-12-10T00:00:00.0000001Z"}
    with pytest.raises(ValueError, match="observation time"):
        apply(root, bad)
    assert persistent_paper.read_paper_account(root, "one") == initial
    assert apply(root, good)["revision"] == 2


def test_persistent_new_legacy_accrual_rejects_without_consuming_revision(income_account):
    root, _, initial, contract = income_account
    current = request(contract, IncomePhase.ACCRUE, 1, AT, "accrue")
    legacy = copy.deepcopy(current)
    legacy["operation"]["terms"]["schema"] = "investment-income/1"
    with pytest.raises(ValueError, match="version 2"):
        apply(root, legacy)
    assert persistent_paper.read_paper_account(root, "one") == initial
    assert apply(root, current)["revision"] == 2


def test_persistent_legacy_receipt_replays_and_can_close_with_current_contract(income_account, monkeypatch):
    from gym.adapters.persistence import store_replay

    root, clock, _, contract = income_account
    legacy = request(contract, IncomePhase.ACCRUE, 1, AT, "accrue")
    legacy["operation"]["terms"]["schema"] = "investment-income/1"
    validate = store_replay.validate_income_state
    with monkeypatch.context() as old:
        old.setattr(store_replay, "validate_income_state", lambda tx, balances: validate(tx, balances, historical=True))
        accrued = apply(root, legacy)
    assert persistent_paper.read_paper_account(root, "one") == accrued
    assert apply(root, legacy) == accrued
    clock[0] = contract.due_at
    close = request(contract, IncomePhase.PAY, 2, clock[0], "close")
    closed = apply(root, close)
    assert closed["revision"] == 3 and persistent_paper.read_paper_account(root, "one") == closed
    assert apply(root, legacy) == accrued


def test_new_standalone_income_requires_complete_known_portfolio(income_account):
    root, clock, initial, contract = income_account
    peer = persistent_paper.initialize_paper_account(root, {
        **opening(), "owner_id": "owner", "mandate_id": "mandate", "account_id": "two",
        "initialization_id": "peer", "opened_at": iso(clock[0]), "opening_cash": "1000"})
    start = request(contract, IncomePhase.ACCRUE, 1, AT, "accrue")
    with pytest.raises(ValueError, match="every initialized account"):
        apply(root, start)
    assert persistent_paper.read_paper_account(root, "one") == initial
    assert persistent_paper.read_paper_account(root, "two") == peer


@pytest.mark.parametrize("terminal", [IncomePhase.PAY, IncomePhase.WRITE_OFF])
def test_existing_income_closure_and_retry_survive_later_peer(income_account, terminal):
    root, clock, _, contract = income_account
    start = request(contract, IncomePhase.ACCRUE, 1, AT, "accrue")
    accrued = apply(root, start)
    clock[0] += timedelta(seconds=1)
    peer = persistent_paper.initialize_paper_account(root, {
        **opening(), "owner_id": "owner", "mandate_id": "mandate", "account_id": "two",
        "initialization_id": "peer", "opened_at": iso(clock[0]), "opening_cash": "1000"})
    assert apply(root, start) == accrued
    clock[0] = contract.due_at
    close = request(contract, terminal, 2, clock[0], "close")
    closed = apply(root, close)
    assert closed["revision"] == 3
    assert balances(closed).get(("USDT", "CLEARING_UNSETTLED", "investment-income:yield-1"), 0) == 0
    assert apply(root, close) == closed and apply(root, start) == accrued
    assert persistent_paper.read_paper_account(root, "two") == peer
