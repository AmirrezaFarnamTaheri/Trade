"""Independent multi-account risk and treasury observations against real journals."""

from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from fractions import Fraction

import pytest

from gym.adapters.persistence.financial_store import (
    FinancialStore,
    ProposalAdmissionCommand,
    StaleAdmissionError,
)
from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import (
    AccountingTransaction,
    FinancialEnvironment,
    LedgerScope,
    transfer,
)
from gym.domain.accounting.order_attempt import (
    OrderEvent,
    OrderEventKind,
    SpotOrderTerms,
)
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.domain.spot_risk import (
    SpotAdmissionRisk,
    SpotGrossRiskPolicy,
    SpotRiskInputsUnavailable,
    illustrative_spot_stresses,
)
from gym.services.treasury.liquidity_io import accounts_from_journal_scopes
from gym.services.treasury.treasury_service import VenueOperationalStatus

START = datetime(2026, 12, 9, tzinfo=UTC)

CASH = AssetScaleSpec("USDT", 0)
BTC = AssetScaleSpec("BTC", 0)
A = LedgerScope(FinancialEnvironment.PAPER, "alpha", "one")
B = LedgerScope(FinancialEnvironment.PAPER, "beta", "two")


def opening(store, scope, cash, bitcoin=0):
    postings = transfer(CASH, cash, C.EQUITY_OPENING, C.ASSET_AVAILABLE)
    if bitcoin:
        postings += transfer(BTC, bitcoin, C.EQUITY_OPENING, C.ASSET_AVAILABLE)
    return store.commit_transaction(AccountingTransaction(scope, "opening", "OPENING", postings), committed_at=START)


def risk(cap=Fraction(1, 2)):
    marks = {"BTC": Fraction(10)}
    return SpotAdmissionRisk(SpotGrossRiskPolicy("USDT", marks, cap, illustrative_spot_stresses(marks, "USDT")), 0)


def test_scopes_are_rebuilt_from_one_head_without_writing(tmp_path):
    path = tmp_path / "ledger.sqlite"
    store = FinancialStore(path)
    first = opening(store, A, 10)
    last = opening(store, B, 100)
    snapshots = FinancialStore.scopes_snapshot(path, (A, B))
    assert tuple(snapshots) == (A, B)
    assert snapshots[A].head == snapshots[B].head == last
    assert snapshots[A].scope_seq == first.seq
    assert snapshots[B].scope_seq == last.seq
    assert store.verify() == last
    with pytest.raises(ValueError, match="unique"):
        FinancialStore.scopes_snapshot(path, (A, A))
    with pytest.raises(ValueError, match="environment"):
        FinancialStore.scopes_snapshot(path, (A, replace(B, environment=FinancialEnvironment.SHADOW)))


def test_portfolio_gross_bound_counts_other_venue_holdings_and_stress(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    last = opening(store, B, 10, bitcoin=15)
    policy = risk()
    terms = SpotOrderTerms(BTC, CASH, "BUY")
    assert store.assess_spot_risk(A, first.seq, policy, terms, 1, 10).allowed
    observed = FinancialStore.assess_portfolio_spot_risk(store.path, {A: first.seq, B: last.seq}, A, policy, terms, 1, 10)
    assert observed.head == last
    assert not observed.risk.allowed
    assert observed.risk.reason == "RISK_LIMIT_BREACH"
    assert not observed.funded_authority
    assert store.verify() == last


def test_portfolio_cannot_spend_another_venue_cash(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 5)
    last = opening(store, B, 1000)
    terms = SpotOrderTerms(BTC, CASH, "BUY")
    result = FinancialStore.assess_portfolio_spot_risk(store.path, {A: first.seq, B: last.seq}, A, risk(), terms, 1, 10)
    assert not result.risk.allowed
    assert any(row.custody and row.worst > 0 for row in result.risk.bounds)
    assert store.verify() == last
    with pytest.raises(StaleAdmissionError):
        FinancialStore.assess_portfolio_spot_risk(store.path, {A: 0, B: last.seq}, A, risk(), terms, 1, 10)


def test_scope_projection_freezes_unexplained_suspense_and_keeps_gross_debt(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    opening(store, A, 100)
    opening(store, B, 20)
    store.commit_transaction(AccountingTransaction(B, "loan", "LOAN", transfer(
        CASH, 30, C.LIABILITY_PRINCIPAL, C.ASSET_AVAILABLE, source_key="loan")), committed_at=START)
    last = store.commit_transaction(AccountingTransaction(B, "unknown", "UNKNOWN", transfer(
        CASH, 5, C.SUSPENSE_UNRECONCILED, C.ASSET_AVAILABLE, source_key="unexplained")), committed_at=START)
    accounts = accounts_from_journal_scopes(store.path, {A: "owner", B: "owner"})
    a, b = accounts
    assert a.available_quanta == 100 and a.status == VenueOperationalStatus.ACTIVE
    assert b.available_quanta == 55 and b.gross_debt_quanta == 30
    assert b.status == VenueOperationalStatus.FROZEN
    assert a.evidence_ref == b.evidence_ref == f"financial-journal:{last.tx_sha256}"
    assert store.verify() == last


def reserve(store, scope, seq, key, amount, order=None):
    tx = AccountingTransaction(scope, key, "RESERVE_CREATE", transfer(
        CASH, amount, C.ASSET_AVAILABLE, C.RESERVATION_HOLD,
        destination_key=order.order_id if order else key), origin_frame_id="frame", order_event=order)
    return store.commit_transaction(ProposalAdmissionCommand(tx, seq), committed_at=START)


def test_protected_quote_hold_does_not_fund_a_new_buy(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    last_a = reserve(store, A, first.seq, "protected-treasury", 95)
    last_b = opening(store, B, 1000)
    result = FinancialStore.assess_portfolio_spot_risk(store.path, {A: last_a.seq, B: last_b.seq}, A,
        risk(), SpotOrderTerms(BTC, CASH, "BUY"), 1, 10)
    assert not result.risk.allowed
    assert next(row for row in result.risk.bounds if row.scenario == "HARD" and row.custody).worst == 5
    assert store.verify() == last_b


def test_working_buy_on_other_scope_counts_as_independent_fill(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    second = opening(store, B, 100)
    terms = SpotOrderTerms(BTC, CASH, "BUY")
    order = OrderEvent("working", OrderEventKind.ADMIT, 8, terms=terms)
    committed = reserve(store, B, second.seq, "admit:working", 80, order)
    result = FinancialStore.assess_portfolio_spot_risk(store.path, {A: first.seq, B: committed.seq}, A,
        risk(), terms, 3, 30)
    hard = next(row for row in result.risk.bounds if row.scenario == "HARD" and not row.custody)
    assert hard.previous == Fraction(-1, 10) and hard.worst == Fraction(1, 20)
    assert not result.risk.allowed
    assert store.verify() == committed


def test_reject_impossible_sell_proceeds_and_inventory(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100, bitcoin=10)
    second = opening(store, B, 100)
    terms = SpotOrderTerms(BTC, CASH, "SELL", limit_price=Decimal("10"))
    with pytest.raises(ValueError, match="proceeds exceed"):
        FinancialStore.assess_portfolio_spot_risk(store.path, {A: first.seq, B: second.seq}, A,
            replace(risk(), minimum_quote_proceeds=101), terms, 10, 0)
    with pytest.raises(SpotRiskInputsUnavailable, match="available inventory"):
        FinancialStore.assess_portfolio_spot_risk(store.path, {A: first.seq, B: second.seq}, A,
            risk(), terms, 11, 0)
    assert store.verify() == second


@pytest.mark.parametrize("reverse", [False, True])
def test_scoped_risk_rejects_caller_supplied_internal_scope_coordinates(tmp_path, reverse):
    from gym.domain.risk_envelope import StressScenario

    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 1000)
    last = opening(store, B, 10)
    revisions = [(A, first.seq), (B, last.seq)]
    if reverse:
        revisions.reverse()
    base = risk()
    # This ordinal is generated by the risk oracle, not a durable account identity.
    stresses = tuple(StressScenario(row.name, {"scope:0:quote_cash": 0})
                     if row.name == "WITHDRAWAL_FREEZE" else row for row in base.policy.stresses)
    injected = replace(base, policy=replace(base.policy, stresses=stresses))
    terms = SpotOrderTerms(BTC, CASH, "BUY")
    with pytest.raises(ValueError, match="internal scope coordinates"):
        FinancialStore.assess_portfolio_spot_risk(store.path, dict(revisions), A, injected, terms, 6, 60)
    assert FinancialStore.assess_portfolio_spot_risk(store.path, dict(revisions), A, base, terms, 6, 60).risk.allowed
    assert store.verify() == last


def test_portfolio_risk_report_is_bound_to_exact_request_and_scope_vector(tmp_path):
    from gym.domain.strategy import digest
    from gym.services.trading.account_twin import portfolio_risk_report

    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    last = opening(store, B, 100)
    request = {
        "schema": "portfolio-spot-risk/1",
        "scope_revisions": [{"venue_id": A.venue_id, "account_id": A.account_id, "scope_seq": first.seq},
                            {"venue_id": B.venue_id, "account_id": B.account_id, "scope_seq": last.seq}],
        "risk": risk().body(),
        "terms": {"base": {"asset": "BTC", "atomic_exponent": 0},
                  "quote": {"asset": "USDT", "atomic_exponent": 0}, "side": "BUY",
                  "limit_price": None, "proceeds_on_settlement": False},
        "quantity_quanta": 1, "quote_reserve_quanta": 10,
    }
    report = portfolio_risk_report(store.path, A, request)
    assert report["request_sha256"] == digest({"proposal_scope": {"environment": "paper", "venue_id": "alpha",
                                                                 "account_id": "one"}, "request": request})
    assert report["head"]["tx_sha256"] == last.tx_sha256
    assert report["scope_revisions"] == request["scope_revisions"]
    assert report["allowed"] and not report["funded_authority"] and not report["atomic_admission"]
    assert all(type(row["worst"]) is str for row in report["bounds"])
    with pytest.raises(ValueError, match="duplicate"):
        portfolio_risk_report(store.path, A, {**request, "scope_revisions": request["scope_revisions"] * 2})
    assert store.verify() == last


def test_multi_scope_snapshot_retains_old_head_during_concurrent_write(tmp_path, monkeypatch):
    import gym.adapters.persistence.financial_store as module

    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    last = opening(store, B, 200)
    original = module.pending_reconciliations
    receipts = []

    def interleave(db, scope):
        if not receipts:
            receipts.append(store.commit_transaction(AccountingTransaction(B, "additional", "DEPOSIT", transfer(
                CASH, 50, C.EQUITY_EXTERNAL_FLOW, C.ASSET_AVAILABLE)), committed_at=START))
        return original(db, scope)

    monkeypatch.setattr(module, "pending_reconciliations", interleave)
    snapshots = FinancialStore.scopes_snapshot(store.path, (A, B))
    assert snapshots[A].head == snapshots[B].head == last
    assert snapshots[A].scope_seq == first.seq and snapshots[B].scope_seq == last.seq
    assert store.verify() == receipts[0]
    assert FinancialStore.scope_snapshot(store.path, B).scope_seq == receipts[0].seq


def portfolio_command(scope, revisions, order_id, quantity, policy=None):
    terms = SpotOrderTerms(BTC, CASH, "BUY", limit_price=Decimal("10"))
    order = OrderEvent(order_id, OrderEventKind.ADMIT, quantity, terms=terms)
    tx = AccountingTransaction(scope, "admit:" + order_id, "RESERVE_CREATE", transfer(
        CASH, 10 * quantity, C.ASSET_AVAILABLE, C.RESERVATION_HOLD, destination_key=order_id),
        origin_frame_id="portfolio-frame", order_event=order)
    return ProposalAdmissionCommand(tx, dict(revisions)[scope], policy or risk(), portfolio_scope_revisions=revisions)


def test_atomic_portfolio_gate_refuses_stale_other_account_and_keeps_journal_unchanged(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    second = opening(store, B, 100)
    command = portfolio_command(A, ((A, first.seq), (B, second.seq)), "buy", 1)
    changed = store.commit_transaction(AccountingTransaction(B, "additional", "DEPOSIT", transfer(
        CASH, 10, C.EQUITY_EXTERNAL_FLOW, C.ASSET_AVAILABLE)), committed_at=START)
    with pytest.raises(StaleAdmissionError, match="portfolio scope"):
        store.commit_transaction(command, committed_at=START)
    assert store.verify() == changed and store.attempt(A, "buy") is None


def test_atomic_portfolio_gate_denies_aggregate_breach_even_when_local_allows(tmp_path):
    from gym.domain.spot_risk import SpotRiskDenied

    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    last = opening(store, B, 10, bitcoin=15)
    command = portfolio_command(A, ((A, first.seq), (B, last.seq)), "buy", 1)
    assert store.assess_spot_risk(A, first.seq, risk(), command.transaction.order_event.terms, 1, 10).allowed
    with pytest.raises(SpotRiskDenied):
        store.commit_transaction(command, committed_at=START)
    assert store.verify() == last and store.attempt(A, "buy") is None


def test_atomic_portfolio_gate_persists_revision_vector_and_historical_retry(tmp_path):
    import json
    import sqlite3

    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    second = opening(store, B, 100)
    command = portfolio_command(A, ((A, first.seq), (B, second.seq)), "buy", 1)
    admitted = store.commit_transaction(command, committed_at=START)
    with sqlite3.connect(store.path) as db:
        raw, = db.execute("SELECT payload_json FROM ledger_transactions WHERE seq=?", (admitted.seq,)).fetchone()
    assert json.loads(raw)["portfolio_scope_revisions"] == [["paper", "alpha", "one", first.seq],
                                                            ["paper", "beta", "two", second.seq]]
    changed = store.commit_transaction(AccountingTransaction(B, "additional", "DEPOSIT", transfer(
        CASH, 10, C.EQUITY_EXTERNAL_FLOW, C.ASSET_AVAILABLE)), committed_at=START)
    assert store.commit_transaction(command, committed_at=START) == admitted
    assert store.verify() == changed


def test_atomic_gate_fails_closed_on_nonlocal_untranslated_observation(tmp_path):
    from gym.adapters.persistence.financial_store import (
        AdmissionsFrozenError,
        ObservedFactCommand,
    )

    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    second = opening(store, B, 100)
    command = portfolio_command(A, ((A, first.seq), (B, second.seq)), "buy", 1)
    store.quarantine_observation(ObservedFactCommand(AccountingTransaction(B, "unknown", "UNKNOWN", ()),
        "unknown", b"untranslated simulated evidence", START))
    assert store.scope_sequence(B) == second.seq
    with pytest.raises(AdmissionsFrozenError, match="portfolio scope frozen"):
        store.commit_transaction(command, committed_at=START)
    assert store.verify() == second and store.attempt(A, "buy") is None


def test_atomic_gate_replay_rejects_rehashed_invalid_historical_vector(tmp_path):
    import json
    import sqlite3
    from hashlib import sha256

    from gym.adapters.persistence.store_contracts import _encode

    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    second = opening(store, B, 100)
    receipt = store.commit_transaction(portfolio_command(A, ((A, first.seq), (B, second.seq)), "buy", 1),
                                       committed_at=START)
    # The adversarial fixture recomputes the last hash, so replay must check the
    # semantic revision against the previous journal prefix, not just its hash.
    with sqlite3.connect(store.path) as db:
        raw, at, previous = db.execute("SELECT payload_json,ts_committed,prev_tx_sha256 FROM ledger_transactions "
                                      "WHERE seq=?", (receipt.seq,)).fetchone()
        body = json.loads(raw)
        body["portfolio_scope_revisions"][1][3] = first.seq
        forged = _encode(body)
        digest = sha256(forged.encode("ascii")).hexdigest()
        head = sha256(_encode([receipt.seq, at, digest, previous]).encode("ascii")).hexdigest()
        for (trigger,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND "
                                    "tbl_name='ledger_transactions'").fetchall():
            db.execute('DROP TRIGGER "' + trigger.replace('"', '""') + '"')
        db.execute("UPDATE ledger_transactions SET payload_json=?,payload_sha256=?,tx_sha256=? WHERE seq=?",
                   (forged, digest, head, receipt.seq))
    with pytest.raises(ValueError, match="historical journal prefix"):
        store.verify()


def test_optional_portfolio_admission_cannot_consume_future_member_balance(tmp_path):
    from datetime import timedelta

    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    opening(store, B, 100)
    future = store.commit_transaction(AccountingTransaction(B, "future", "DEPOSIT", transfer(
        CASH, 50, C.EQUITY_EXTERNAL_FLOW, C.ASSET_AVAILABLE)), committed_at=START + timedelta(minutes=1))
    command = portfolio_command(A, ((A, first.seq), (B, future.seq)), "buy", 1)
    with pytest.raises(StaleAdmissionError, match="member clock"):
        store.commit_transaction(command, committed_at=START)
    assert store.verify() == future and store.attempt(A, "buy") is None


@pytest.mark.parametrize("change", ["exposure", "quarantine", "future_clock", "smaller_mandate"])
def test_optional_portfolio_gate_rechecks_original_members_before_send(tmp_path, change):
    from datetime import timedelta

    from gym.adapters.persistence.financial_store import (
        AdmissionsFrozenError,
        ObservedFactCommand,
    )
    from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
    from gym.domain.spot_risk import SpotRiskDenied
    from gym.services.trading.workflow_oms import WorkflowOMS

    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    second = opening(store, B, 100)
    command = portfolio_command(A, ((A, first.seq), (B, second.seq)), "buy", 1)
    admitted = store.commit_transaction(command, committed_at=START)
    at = START + timedelta(minutes=1)
    if change == "exposure":
        store.commit_transaction(AccountingTransaction(B, "additional", "DEPOSIT", transfer(
            BTC, 50, C.EQUITY_EXTERNAL_FLOW, C.ASSET_AVAILABLE)), committed_at=START)
        error, message = SpotRiskDenied, "RISK_LIMIT_BREACH"
    elif change == "quarantine":
        store.quarantine_observation(ObservedFactCommand(AccountingTransaction(B, "unknown", "UNKNOWN", ()),
            "unknown", b"untranslated simulated evidence", START))
        error, message = AdmissionsFrozenError, "portfolio.*reconciliation"
    elif change == "future_clock":
        store.commit_transaction(AccountingTransaction(B, "future", "DEPOSIT", transfer(
            CASH, 50, C.EQUITY_EXTERNAL_FLOW, C.ASSET_AVAILABLE)), committed_at=at)
        error, message = StaleAdmissionError, "member clock"
    else:
        mandate = PortfolioRiskMandate("smaller", (A,), risk().policy, START,
                                      START + timedelta(minutes=5), "marks", "rights")
        store.register_portfolio_risk(mandate, ((A, admitted.seq),), committed_at=START)
        error, message = SpotRiskDenied, "portfolio.*membership"
    before = store.verify()
    oms = WorkflowOMS(store, A)
    event = OrderEvent("buy", OrderEventKind.BEGIN_SEND)
    with pytest.raises(error, match=message):
        oms.observe("send", event, at=START)
    assert store.verify() == before
    assert store.reservations(A, "buy") == {CASH: 10}
    if change == "future_clock":
        sent = oms.observe("send", event, at=at)
        assert store.verify() == sent
        assert oms.observe("send", event, at=at) == sent
    else:
        assert oms.void_unsent("buy", {CASH: 10}, at=at) == store.verify()


def test_optional_portfolio_send_uses_order_identity_and_preserves_exact_retry(tmp_path):
    from gym.domain.spot_risk import SpotRiskDenied
    from gym.services.trading.workflow_oms import WorkflowOMS

    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    second = opening(store, B, 100)
    command = portfolio_command(A, ((A, first.seq), (B, second.seq)), "buy", 1)
    command = replace(command, transaction=replace(command.transaction, idempotency_key="custom-admission"))
    store.commit_transaction(command, committed_at=START)
    deposit = store.commit_transaction(AccountingTransaction(B, "additional", "DEPOSIT", transfer(
        BTC, 50, C.EQUITY_EXTERNAL_FLOW, C.ASSET_AVAILABLE)), committed_at=START)
    oms = WorkflowOMS(store, A)
    with pytest.raises(SpotRiskDenied, match="RISK_LIMIT_BREACH"):
        oms.observe("send", OrderEvent("buy", OrderEventKind.BEGIN_SEND), at=START)
    assert store.verify() == deposit
    store.commit_transaction(AccountingTransaction(B, "withdraw", "WITHDRAWAL", transfer(
        BTC, 50, C.ASSET_AVAILABLE, C.EQUITY_EXTERNAL_FLOW)), committed_at=START)
    sent = oms.observe("send", OrderEvent("buy", OrderEventKind.BEGIN_SEND), at=START)
    changed = store.commit_transaction(AccountingTransaction(B, "new-deposit", "DEPOSIT", transfer(
        BTC, 50, C.EQUITY_EXTERNAL_FLOW, C.ASSET_AVAILABLE)), committed_at=START)
    assert oms.observe("send", OrderEvent("buy", OrderEventKind.BEGIN_SEND), at=START) == sent
    assert store.verify() == changed


def test_legacy_optional_portfolio_send_history_is_not_rewritten(tmp_path, monkeypatch):
    from gym.adapters.persistence import store_replay
    from gym.services.trading.workflow_oms import WorkflowOMS

    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    second = opening(store, B, 100)
    command = portfolio_command(A, ((A, first.seq), (B, second.seq)), "buy", 1)
    store.commit_transaction(command, committed_at=START)
    store.commit_transaction(AccountingTransaction(B, "additional", "DEPOSIT", transfer(
        BTC, 50, C.EQUITY_EXTERNAL_FLOW, C.ASSET_AVAILABLE)), committed_at=START)
    oms = WorkflowOMS(store, A)
    event = OrderEvent("buy", OrderEventKind.BEGIN_SEND)
    with monkeypatch.context() as legacy:
        legacy.setattr(store_replay, "_check_new_send_risk", lambda *args: None)
        sent = oms.observe("legacy-send", event, at=START)
    assert store.verify() == sent
    assert oms.observe("legacy-send", event, at=START) == sent
