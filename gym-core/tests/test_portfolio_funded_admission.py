"""Portfolio gates must price the exact reserved funding across order lifecycles."""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction

import pytest

from gym.adapters.persistence.financial_store import (
    FinancialStore,
    ProposalAdmissionCommand,
    StaleAdmissionError,
)
from gym.domain.accounting.capital import LeaseEvent, LeaseEventKind, LeaseGrant
from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import (
    AccountingTransaction,
    LedgerAccount,
    transfer,
)
from gym.domain.accounting.order_attempt import (
    MakerOrderTerms,
    OrderEvent,
    OrderEventKind,
    SpotOrderTerms,
    maker_order_ids,
)
from gym.domain.spot_risk import SpotRiskDenied

from .test_scoped_risk import BTC, CASH, START, A, B, opening, risk


def grant(store, scope, revision, amount, scale=CASH):
    event = LeaseEvent("budget", LeaseEventKind.GRANT,
                       LeaseGrant("engine", "pool", 5, scale, amount, START + timedelta(minutes=5)))
    tx = AccountingTransaction(scope, f"lease:{event.kind.value}:budget", event.kind.value,
                               transfer(scale, amount, C.ASSET_AVAILABLE, C.RESERVATION_HOLD,
                                        destination_key="capital:budget"), origin_frame_id="frame", lease_event=event)
    return store.commit_transaction(ProposalAdmissionCommand(tx, revision), committed_at=START)


def funded_order(revisions, order_id, quantity, *, side="BUY", maker=None, price=10, policy=None, lease="budget"):
    terms = SpotOrderTerms(BTC, CASH, side, Decimal(price), maker=maker, proceeds_on_settlement=side == "SELL")
    scale, reserve = (CASH, quantity * price) if side == "BUY" else (BTC, quantity)
    postings = transfer(scale, reserve, C.RESERVATION_HOLD, C.RESERVATION_HOLD,
                        source_key="capital:" + lease, destination_key=order_id)
    event = OrderEvent(order_id, OrderEventKind.ADMIT, quantity, terms=terms)
    tx = AccountingTransaction(A, "admit:" + order_id, "RESERVE_CREATE", postings,
                               decision_id="decision", origin_frame_id="frame", order_event=event,
                               capital_lease_id=lease)
    return ProposalAdmissionCommand(tx, dict(revisions)[A], policy or risk(), revisions)


def test_lease_funded_buy_reclassifies_only_consumed_lease_cash(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    last = opening(store, B, 100)
    funded = grant(store, A, first.seq, 100)
    revisions = ((A, funded.seq), (B, last.seq))
    command = funded_order(revisions, "buy", 2)
    admitted = store.commit_transaction(command, committed_at=START)
    assert store.reservations(A, "capital:budget") == {CASH: 80}
    assert store.reservations(A, "buy") == {CASH: 20}
    assert store.balance(A, LedgerAccount(CASH, C.ASSET_AVAILABLE)) == 0
    assert store.commit_transaction(command, committed_at=START) == admitted
    assert store.verify() == admitted


def test_lease_funded_buy_does_not_ignore_other_scope_gross_risk(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    last = opening(store, B, 10, bitcoin=15)
    funded = grant(store, A, first.seq, 100)
    command = funded_order(((A, funded.seq), (B, last.seq)), "buy", 1)
    with pytest.raises(SpotRiskDenied):
        store.commit_transaction(command, committed_at=START)
    assert store.verify() == funded
    assert store.reservations(A, "capital:budget") == {CASH: 100}


def test_lease_funded_sale_can_reserve_base_without_unencumbering_cash(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100, bitcoin=2)
    last = opening(store, B, 100)
    funded = grant(store, A, first.seq, 2, BTC)
    command = funded_order(((A, funded.seq), (B, last.seq)), "sell", 2, side="SELL",
                           policy=replace(risk(), minimum_quote_proceeds=20))
    receipt = store.commit_transaction(command, committed_at=START)
    assert store.reservations(A, "sell") == {BTC: 2}
    assert store.balance(A, LedgerAccount(BTC, C.ASSET_AVAILABLE)) == 0
    assert store.verify() == receipt


def maker_commands(revisions, quantity, policy=None):
    maker = MakerOrderTerms("ladder", 250, Decimal("5"))
    return tuple(funded_order(revisions, order_id, quantity, maker=maker, price=price, policy=policy)
                 for order_id, price in zip(maker_order_ids("ladder")[:2], (10, 9), strict=True))


def test_maker_ladder_rebases_all_scope_revisions_and_retries(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    last = opening(store, B, 100)
    funded = grant(store, A, first.seq, 100)
    commands = maker_commands(((A, funded.seq), (B, last.seq)), 2)
    receipts = store.commit_maker_ladder(commands, committed_at=START)
    assert len(receipts) == 2 and receipts[-1] == store.verify()
    assert store.reservations(A, "capital:budget") == {CASH: 62}
    assert store.commit_maker_ladder(commands, committed_at=START) == receipts


def test_maker_ladder_rolls_back_first_rung_when_second_exceeds_aggregate_risk(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 200)
    last = opening(store, B, 10, bitcoin=10)
    funded = grant(store, A, first.seq, 100)
    commands = maker_commands(((A, funded.seq), (B, last.seq)), 2, risk(Fraction(12, 25)))
    with pytest.raises(SpotRiskDenied):
        store.commit_maker_ladder(commands, committed_at=START)
    assert store.verify() == funded
    assert all(store.attempt(A, c.transaction.order_event.order_id) is None for c in commands)
    # The first order is individually admissible at the same original revision.
    assert store.commit_maker_ladder(commands[:1], committed_at=START)[0] == store.verify()


def test_maker_ladder_refuses_mixed_or_stale_scope_vectors(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = opening(store, A, 100)
    last = opening(store, B, 100)
    funded = grant(store, A, first.seq, 100)
    commands = maker_commands(((A, funded.seq), (B, last.seq)), 2)
    with pytest.raises(ValueError, match="group.*portfolio"):
        store.commit_maker_ladder((commands[0], replace(commands[1], portfolio_scope_revisions=())), committed_at=START)
    changed = store.commit_transaction(AccountingTransaction(B, "add", "DEPOSIT", transfer(
        CASH, 10, C.EQUITY_EXTERNAL_FLOW, C.ASSET_AVAILABLE)), committed_at=START)
    with pytest.raises(StaleAdmissionError, match="portfolio scope"):
        store.commit_maker_ladder(commands, committed_at=START)
    assert store.verify() == changed
