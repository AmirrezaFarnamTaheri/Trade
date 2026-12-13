"""Durable simulation risk mandates cannot be bypassed by choosing another order path."""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction

import pytest

from gym.adapters.persistence.financial_store import FinancialStore, StaleAdmissionError
from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import AccountingTransaction, transfer
from gym.domain.accounting.order_attempt import (
    OrderEvent,
    OrderEventKind,
    SpotOrderTerms,
)
from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
from gym.domain.spot_risk import SpotRiskDenied

from .test_scoped_risk import BTC, CASH, START, A, B, opening, portfolio_command, risk


def register(store):
    first = opening(store, A, 100)
    last = opening(store, B, 100)
    mandate = PortfolioRiskMandate("policy-one", (A, B), risk().policy, START,
                                  START + timedelta(minutes=5), "declared-marks", "declared-rights")
    initial = ((A, first.seq), (B, last.seq))
    registered = store.register_portfolio_risk(mandate, initial, committed_at=START)
    return mandate, registered, ((A, registered.seq), (B, last.seq))


def test_mandate_requires_full_group_and_exact_policy_on_all_admissions(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    mandate, registered, vector = register(store)
    command = portfolio_command(A, vector, "buy", 1)
    for invalid in (replace(command, portfolio_scope_revisions=(), spot_risk=None),
                    replace(command, portfolio_scope_revisions=vector[:1]),
                    replace(command, spot_risk=risk(Fraction(3, 4)))):
        with pytest.raises(SpotRiskDenied, match="mandate"):
            store.commit_transaction(invalid, committed_at=START)
        assert store.verify() == registered
    receipt = store.commit_transaction(command, committed_at=START)
    assert store.verify() == receipt
    assert store.commit_transaction(command, committed_at=START + timedelta(hours=1)) == receipt
    policy, revisions = store.portfolio_admission_context(A, receipt.seq)
    assert policy.body() == mandate.policy.body() and revisions == ((A, receipt.seq), vector[1])


def test_mandate_renewal_is_atomic_and_cannot_drop_members(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    mandate, registered, vector = register(store)
    with pytest.raises(ValueError, match="overlap|membership"):
        store.register_portfolio_risk(replace(mandate, mandate_id="changed", scopes=(B,), supersedes=mandate.mandate_id),
                                      (vector[1],), committed_at=START)
    later = START + timedelta(minutes=6)
    command = portfolio_command(A, vector, "buy", 1)
    with pytest.raises(SpotRiskDenied, match="expired"):
        store.commit_transaction(command, committed_at=later)
    successor = replace(mandate, mandate_id="policy-two", policy=risk(Fraction(2, 5)).policy,
                        valid_from=later, expires_at=later + timedelta(minutes=5), supersedes=mandate.mandate_id)
    with pytest.raises(StaleAdmissionError):
        store.register_portfolio_risk(successor, ((A, 1), vector[1]), committed_at=later)
    renewal = store.register_portfolio_risk(successor, vector, committed_at=later)
    assert store.register_portfolio_risk(successor, vector, committed_at=later) == renewal
    revisions = ((A, renewal.seq), vector[1])
    with pytest.raises(SpotRiskDenied, match="mandate"):
        store.commit_transaction(portfolio_command(A, revisions, "buy", 1), committed_at=later)
    admitted = store.commit_transaction(portfolio_command(A, revisions, "buy", 1, risk(Fraction(2, 5))),
                                        committed_at=later)
    assert store.verify() == admitted


def test_mandate_does_not_allow_untyped_policy_events(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    with pytest.raises(ValueError, match="mandate"):
        store.commit_transaction(AccountingTransaction(A, "portfolio-risk:fake", "PORTFOLIO_RISK_MANDATE", ()),
                                 committed_at=START)
    assert store.verify() == first


def test_mandate_oms_resolves_current_group_and_rechecks_before_send(tmp_path):
    from gym.domain.execution.feasibility import (
        FeasibilityBook,
        OrderFeasibilityRequest,
        OrderSide,
        PriceIntentMode,
        VenueInstrumentRules,
        evaluate_order_feasibility,
    )
    from gym.services.trading.workflow_oms import WorkflowOMS

    store = FinancialStore(tmp_path / "ledger.sqlite")
    _, registered, _ = register(store)
    rules = VenueInstrumentRules(A.venue_id, "alpha:BTCUSDT", "BTC", "USDT", 0, 0, 1, Decimal(1),
        1, None, Decimal(1), None, None, None, "quote", None, None, Decimal(0), Decimal(0), True)
    book = FeasibilityBook(((Decimal(9), Decimal(3)),), ((Decimal(10), Decimal(3)),), 0)
    envelope = evaluate_order_feasibility(OrderFeasibilityRequest(rules, A.account_id, OrderSide.BUY,
        PriceIntentMode.MARKETABLE_LIMIT_BOUNDED, Decimal(10), Decimal(1), book, 10,
        {(A.venue_id, A.account_id, "USDT"): 100}))
    oms = WorkflowOMS(store, A)
    admitted = oms.admit("buy", "frame", registered.seq, SpotOrderTerms(BTC, CASH, "BUY"),
                         envelope, {"USDT": CASH}, at=START)
    assert store.verify() == admitted
    assert oms.admit("buy", "frame", registered.seq, SpotOrderTerms(BTC, CASH, "BUY"),
                     envelope, {"USDT": CASH}, at=START) == admitted
    changed = store.commit_transaction(AccountingTransaction(B, "additional", "DEPOSIT", transfer(
        BTC, 50, C.EQUITY_EXTERNAL_FLOW, C.ASSET_AVAILABLE)), committed_at=START)
    with pytest.raises(SpotRiskDenied):
        oms.observe("send", OrderEvent("buy", OrderEventKind.BEGIN_SEND), at=START)
    assert store.verify() == changed
    assert oms.void_unsent("buy", {CASH: 10}, at=START + timedelta(hours=1)) == store.verify()


def test_mandate_allows_observed_fill_and_settlement_after_expiry(tmp_path):
    from gym.services.trading.workflow_oms import SpotFill, WorkflowOMS

    store = FinancialStore(tmp_path / "ledger.sqlite")
    _, _, vector = register(store)
    store.commit_transaction(portfolio_command(A, vector, "buy", 1), committed_at=START)
    oms = WorkflowOMS(store, A)
    sent = oms.observe("send", OrderEvent("buy", OrderEventKind.BEGIN_SEND), at=START)
    assert store.verify() == sent
    later = START + timedelta(minutes=10)
    oms.fill("buy", SpotFill("filled", 1, 10, CASH, 0), at=later)
    oms.observe("terminal", OrderEvent("buy", OrderEventKind.TERMINAL, 1), at=later)
    settled = oms.settle("settled", OrderEvent("buy", OrderEventKind.SETTLED, 1, "a" * 64, "b" * 64), {}, at=later)
    assert store.verify() == settled


def test_mandate_replay_rejects_rehashed_missing_admission_policy(tmp_path):
    import json
    import sqlite3
    from hashlib import sha256

    from gym.adapters.persistence.store_contracts import _encode

    store = FinancialStore(tmp_path / "ledger.sqlite")
    _, _, vector = register(store)
    receipt = store.commit_transaction(portfolio_command(A, vector, "buy", 1), committed_at=START)
    with sqlite3.connect(store.path) as db:
        raw, at, previous = db.execute("SELECT payload_json,ts_committed,prev_tx_sha256 FROM ledger_transactions "
                                      "WHERE seq=?", (receipt.seq,)).fetchone()
        body = json.loads(raw)
        del body["portfolio_scope_revisions"]
        del body["spot_risk"]
        forged = _encode(body)
        digest = sha256(forged.encode("ascii")).hexdigest()
        head = sha256(_encode([receipt.seq, at, digest, previous]).encode("ascii")).hexdigest()
        for (trigger,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND "
                                    "tbl_name='ledger_transactions'").fetchall():
            db.execute('DROP TRIGGER "' + trigger.replace('"', '""') + '"')
        db.execute("UPDATE ledger_transactions SET payload_json=?,payload_sha256=?,tx_sha256=? WHERE seq=?",
                   (forged, digest, head, receipt.seq))
    with pytest.raises(ValueError, match="mandate"):
        store.verify()


def test_mandate_admission_cannot_precede_another_member_clock(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    _, _, vector = register(store)
    future = store.commit_transaction(AccountingTransaction(B, "additional", "DEPOSIT", transfer(
        CASH, 50, C.EQUITY_EXTERNAL_FLOW, C.ASSET_AVAILABLE)), committed_at=START + timedelta(minutes=1))
    revisions = (vector[0], (B, future.seq))
    with pytest.raises(StaleAdmissionError, match="member clock"):
        store.commit_transaction(portfolio_command(A, revisions, "buy", 1), committed_at=START)
    assert store.verify() == future


def _misspelled_risk(coordinate):
    from gym.domain.risk_envelope import StressScenario

    base = risk()
    stresses = tuple(StressScenario(row.name, {coordinate: Fraction(1, 2)})
                     if row.name == "CRASH_GAP" else row for row in base.policy.stresses)
    return replace(base, policy=replace(base.policy, stresses=stresses))


@pytest.mark.parametrize("coordinate", ["holding:BTCC", "quote_cash:USD", "funding_cost", "scope:0:quote_cash"])
def test_unknown_stress_coordinates_refused_before_new_risk_publication(tmp_path, coordinate):
    from gym.services.trading.account_twin import parse_portfolio_policy

    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    last = opening(store, B, 100)
    revisions = ((A, first.seq), (B, last.seq))
    invalid = _misspelled_risk(coordinate)
    with pytest.raises(ValueError, match="stress.*coordinate"):
        parse_portfolio_policy(invalid.body())
    terms = SpotOrderTerms(BTC, CASH, "BUY")
    with pytest.raises(ValueError, match="stress.*coordinate"):
        store.assess_spot_risk(A, first.seq, invalid, terms, 1, 10)
    with pytest.raises(ValueError, match="stress.*coordinate"):
        store.assess_portfolio_spot_risk(store.path, dict(revisions), A, invalid, terms, 1, 10)
    with pytest.raises(ValueError, match="stress.*coordinate"):
        store.commit_transaction(portfolio_command(A, revisions, "invalid", 1, invalid), committed_at=START)
    mandate = PortfolioRiskMandate("invalid-policy", (A, B), invalid.policy, START,
                                  START + timedelta(minutes=5), "declared-marks", "declared-rights")
    with pytest.raises(ValueError, match="stress.*coordinate"):
        store.register_portfolio_risk(mandate, revisions, committed_at=START)
    assert store.verify() == last


def test_legacy_unknown_stress_policy_replays_but_cannot_authorize_new_risk(tmp_path, monkeypatch):
    from gym.domain.spot_risk import SpotGrossRiskPolicy
    from gym.services.trading.workflow_oms import WorkflowOMS

    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    last = opening(store, B, 100)
    invalid = _misspelled_risk("holding:BTCC")
    mandate = PortfolioRiskMandate("legacy-policy", (A, B), invalid.policy, START,
                                  START + timedelta(minutes=5), "declared-marks", "declared-rights")
    revisions = ((A, first.seq), (B, last.seq))
    with monkeypatch.context() as legacy:
        legacy.setattr(SpotGrossRiskPolicy, "validate_stress_coordinates", lambda self: None)
        registered = store.register_portfolio_risk(mandate, revisions, committed_at=START)
        vector = ((A, registered.seq), (B, last.seq))
        command = portfolio_command(A, vector, "legacy-buy", 1, invalid)
        admitted = store.commit_transaction(command, committed_at=START)
    assert store.verify() == admitted
    assert store.register_portfolio_risk(mandate, revisions, committed_at=START) == registered
    assert store.commit_transaction(command, committed_at=START) == admitted
    with pytest.raises(ValueError, match="stress.*coordinate"):
        WorkflowOMS(store, A).observe("send-legacy", OrderEvent("legacy-buy", OrderEventKind.BEGIN_SEND), at=START)
    with pytest.raises(ValueError, match="stress.*coordinate"):
        store.commit_transaction(portfolio_command(A, ((A, admitted.seq), (B, last.seq)), "new-buy", 1, invalid), committed_at=START)
    assert store.verify() == admitted
