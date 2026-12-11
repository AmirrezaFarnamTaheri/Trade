"""Canonical simulated FX settlement: exact cash, causality, replay and custody."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from gym.adapters.persistence.financial_store import (
    AdmissionsFrozenError,
    FinancialStore,
    ProposalAdmissionCommand,
    StaleAdmissionError,
)
from gym.domain.accounting.cash_fx import CashFXEvent, CashFXPhase, CashFXTerms
from gym.domain.accounting.double_entry_ledger import (
    AccountClass as C,
)
from gym.domain.accounting.double_entry_ledger import (
    AccountingInvariantError,
    AccountingTransaction,
    FinancialEnvironment,
    LedgerAccount,
    LedgerScope,
    cash_fx_transaction,
    transfer,
)
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.services.treasury.liquidity_io import accounts_from_journal

AT = datetime(2026, 12, 10, tzinfo=UTC)
USD = AssetScaleSpec("USDT", 6)
TMN = AssetScaleSpec("TMN", 0)
ACCOUNT = LedgerScope(FinancialEnvironment.PAPER, "paper", "treasury")
OTHER = replace(ACCOUNT, account_id="other")


def terms(**changes):
    return replace(CashFXTerms(
        conversion_id="exchange-1", source_scale=USD, destination_scale=TMN,
        source_quanta=1_000_001, source_fee_quanta=10_000,
        rate_numerator=120_001, rate_denominator=1, destination_fee_quanta=100,
        max_source_quanta=1_100_000, quote_observed_at=AT - timedelta(hours=1),
        quote_known_at=AT - timedelta(minutes=30), quote_expires_at=AT + timedelta(hours=1),
        send_at=AT, arrive_at=AT + timedelta(hours=2), rights_expires_at=AT + timedelta(hours=1),
        quote_evidence_ref="finite-quote-1", rights_evidence_ref="synthetic-rights-1",
    ), **changes)


def open_account(store, scope=ACCOUNT, amount=1_500_001):
    return store.commit_transaction(AccountingTransaction(
        scope, "opening", "OPENING", transfer(USD, amount, C.EQUITY_OPENING, C.ASSET_AVAILABLE),
    ), committed_at=AT - timedelta(minutes=1))


def balance(store, scale, cls=C.ASSET_AVAILABLE, key="", scope=ACCOUNT):
    return store.balance(scope, LedgerAccount(scale, cls, key))


def execute(store, opening, quote=None, scope=ACCOUNT, at=AT):
    return store.execute_cash_fx(scope, terms() if quote is None else quote, opening.seq,
                                 origin_frame_id="fx-plan", committed_at=at)


def test_exact_per_commodity_cash_fx_and_delayed_settlement(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = open_account(store)
    quote = terms()
    executed = execute(store, first, quote)
    assert balance(store, USD) == 490_000
    assert balance(store, TMN) == 0
    assert balance(store, TMN, C.CLEARING_UNSETTLED, "cash-fx:exchange-1") == 119_901
    assert balance(store, USD, C.EXPENSE_FEE) == 10_000
    assert balance(store, TMN, C.EXPENSE_FEE) == 100
    nodes = {a.scale: a for a in accounts_from_journal(store.path, ACCOUNT, "owner")}
    assert nodes[TMN].available_quanta == 0
    assert nodes[TMN].receivable_quanta == 119_901
    assert store.verify() == executed
    with pytest.raises(ValueError, match="settlement"):
        store.settle_cash_fx(ACCOUNT, quote, committed_at=AT + timedelta(hours=1))
    settled = store.settle_cash_fx(ACCOUNT, quote, committed_at=quote.arrive_at)
    assert balance(store, TMN) == 119_901
    assert balance(store, TMN, C.CLEARING_UNSETTLED, "cash-fx:exchange-1") == 0
    assert store.verify() == settled
    assert execute(store, first, quote) == executed
    assert store.settle_cash_fx(ACCOUNT, quote, committed_at=quote.arrive_at + timedelta(hours=1)) == settled
    assert store.verify() == settled


@pytest.mark.parametrize("changes, match", [
    ({"quote_expires_at": AT}, "quote"),
    ({"quote_known_at": AT + timedelta(minutes=1)}, "quote"),
    ({"rights_expires_at": AT}, "rights"),
    ({"max_source_quanta": 1_000_000}, "capacity"),
    ({"source_fee_quanta": 1_000_000}, "ASSET_AVAILABLE"),
])
def test_rejected_quote_leaves_account_unchanged(tmp_path, changes, match):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = open_account(store)
    with pytest.raises(ValueError, match=match):
        execute(store, first, terms(**changes))
    assert store.verify() == first
    assert balance(store, USD) == 1_500_001
    assert balance(store, TMN) == 0


def test_quote_cannot_be_reused_across_accounts_on_same_venue(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    a = open_account(store)
    b = open_account(store, OTHER)
    executed = execute(store, a)
    with pytest.raises(ValueError, match="quote.*consumed"):
        execute(store, b, terms(conversion_id="another"), OTHER)
    assert balance(store, USD, scope=OTHER) == 1_500_001
    assert store.verify() == executed


def test_concurrent_exact_retries_use_one_cash_conversion(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = open_account(store)
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(lambda _: execute(FinancialStore(store.path), first), range(3)))
    assert rows[0] == rows[1] == rows[2] == store.verify()
    assert balance(store, USD) == 490_000


def test_stale_revision_and_noncausal_execution_are_denied(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = open_account(store)
    later = store.commit_transaction(AccountingTransaction(
        ACCOUNT, "later", "OPENING", transfer(USD, 1, C.EQUITY_OPENING, C.ASSET_AVAILABLE),
    ), committed_at=AT + timedelta(seconds=1))
    with pytest.raises(StaleAdmissionError):
        execute(store, first)
    with pytest.raises(ValueError, match="clock"):
        execute(store, later)
    with pytest.raises(ValueError, match="departure"):
        execute(store, later, at=AT + timedelta(minutes=1))
    assert store.verify() == later


def test_fx_cannot_spend_reservations_or_unexplained_suspense(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = open_account(store)
    hold = AccountingTransaction(ACCOUNT, "hold", "RESERVE", transfer(
        USD, 1_000_000, C.ASSET_AVAILABLE, C.RESERVATION_HOLD, destination_key="treasury"),
        origin_frame_id="reserve-plan")
    reserved = store.commit_transaction(ProposalAdmissionCommand(hold, first.seq), committed_at=AT)
    with pytest.raises(AccountingInvariantError, match="ASSET_AVAILABLE"):
        execute(store, reserved)
    suspense = store.commit_transaction(AccountingTransaction(
        ACCOUNT, "unknown", "UNKNOWN", transfer(USD, 1, C.SUSPENSE_UNRECONCILED, C.ASSET_AVAILABLE,
                                                   source_key="unexplained")), committed_at=AT)
    with pytest.raises(AdmissionsFrozenError, match="suspense"):
        execute(store, suspense, terms(source_quanta=1_000, source_fee_quanta=0,
                                      destination_fee_quanta=0))
    assert store.verify() == suspense


def test_only_matching_execution_can_settle_and_namespace_is_reserved(tmp_path):
    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = open_account(store)
    quote = terms()
    with pytest.raises(ValueError, match="earlier execution"):
        store.settle_cash_fx(ACCOUNT, quote, committed_at=quote.arrive_at)
    executed = execute(store, first)
    with pytest.raises(ValueError, match="matching execution"):
        store.settle_cash_fx(ACCOUNT, replace(quote, rights_evidence_ref="different"), committed_at=quote.arrive_at)
    with pytest.raises(ValueError, match="reserved"):
        AccountingTransaction(ACCOUNT, "bypass", "TRANSFER", transfer(
            TMN, 1, C.CLEARING_UNSETTLED, C.ASSET_AVAILABLE, source_key="cash-fx:exchange-1"))
    tx = cash_fx_transaction(ACCOUNT, CashFXEvent(CashFXPhase.EXECUTE, quote), "fx-plan")
    with pytest.raises(ValueError, match="FX postings"):
        replace(tx, postings=tx.postings[:-2])
    with pytest.raises(ValueError, match="proposal"):
        store.commit_transaction(tx, committed_at=AT)
    with pytest.raises(ValueError, match="simulation"):
        cash_fx_transaction(replace(ACCOUNT, environment=FinancialEnvironment.SHADOW), tx.fx_event, "frame")
    assert store.verify() == executed


def test_replay_rejects_rehashed_execution_with_false_terms(tmp_path):
    import json
    from hashlib import sha256

    store = FinancialStore(tmp_path / "ledger.sqlite")
    first = open_account(store)
    execute(store, first)
    # Rewrite a valid hash chain while changing the economics of the quote.
    # Semantic replay must compare the exact postings, not merely hashes.
    with sqlite3.connect(store.path) as db:
        triggers = db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='ledger_transactions'").fetchall()
        for (name,) in triggers:
            db.execute(f'DROP TRIGGER "{name}"')
        seq, stamp, raw, previous = db.execute(
            "SELECT seq,ts_committed,payload_json,prev_tx_sha256 FROM ledger_transactions ORDER BY seq DESC LIMIT 1").fetchone()
        body = json.loads(raw)
        body["fx_event"]["terms"]["rate_numerator"] = "130001"
        payload = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        digest = sha256(payload.encode("ascii")).hexdigest()
        head = sha256(json.dumps([seq, stamp, digest, previous], separators=(",", ":"), ensure_ascii=True).encode("ascii")).hexdigest()
        db.execute("UPDATE ledger_transactions SET payload_json=?,payload_sha256=?,tx_sha256=? WHERE seq=?", (payload, digest, head, seq))
    with pytest.raises(ValueError, match="FX postings"):
        store.verify()
