import sqlite3
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from gym.adapters.persistence.financial_store import (
    AdmissionsFrozenError,
    FinancialStore,
    IdempotencyConflictError,
    ObservedFactCommand,
    ProposalAdmissionCommand,
    StaleAdmissionError,
)
from gym.domain.accounting.double_entry_ledger import (
    AccountClass as C,
)
from gym.domain.accounting.double_entry_ledger import (
    AccountingInvariantError,
    AccountingTransaction,
    FinancialEnvironment,
    JournalPosting,
    LedgerAccount,
    LedgerScope,
    transfer,
)
from gym.domain.accounting.lot_projection import LotEvent, LotIdentity, LotMutation
from gym.domain.instruments.quanta import AssetScaleSpec

WALLEX = LedgerScope(FinancialEnvironment.PAPER, "wallex", "main")
NOBITEX = replace(WALLEX, venue_id="nobitex")
USDT, BTC = AssetScaleSpec("USDT", 6), AssetScaleSpec("BTC", 8)
QUOTE = LedgerAccount(USDT, C.ASSET_AVAILABLE)
HOLD = LedgerAccount(USDT, C.RESERVATION_HOLD, "order-1")
AT = datetime(2026, 11, 28, tzinfo=UTC)


def opening(scope, amount):
    return AccountingTransaction(
        scope, "opening", "OPENING",
        transfer(USDT, amount, C.EQUITY_OPENING, C.ASSET_AVAILABLE),
    )


def reserve(seq, amount=10, key="reserve"):
    tx = AccountingTransaction(
        WALLEX, key, "RESERVE_CREATE",
        transfer(USDT, amount, C.ASSET_AVAILABLE, C.RESERVATION_HOLD, destination_key="order-1"),
        decision_id="decision-1", origin_frame_id="frame-1",
    )
    return ProposalAdmissionCommand(tx, seq)


def test_exact_idempotent_admissions_across_concurrent_writers(tmp_path):
    path = tmp_path / "financial.db"
    store = FinancialStore(path)
    large = 2**80
    start = store.commit_transaction(opening(WALLEX, large), committed_at=AT)
    store.commit_transaction(opening(NOBITEX, 5), committed_at=AT)

    command = reserve(start.seq)
    with ThreadPoolExecutor(max_workers=3) as pool:
        receipts = list(pool.map(lambda _: FinancialStore(path).commit_transaction(command, committed_at=AT), range(3)))
    assert receipts[0] == receipts[1] == receipts[2]
    assert store.balance(WALLEX, QUOTE) == large - 10
    assert store.balance(WALLEX, HOLD) == 10
    assert store.balance(NOBITEX, QUOTE) == 5
    with pytest.raises(StaleAdmissionError):
        store.commit_transaction(reserve(start.seq, key="stale"), committed_at=AT)
    another = store.commit_transaction(reserve(receipts[0].seq, key="another"), committed_at=AT)
    assert another.seq > receipts[0].seq  # one decision may admit multiple economic events
    with pytest.raises(IdempotencyConflictError):
        store.commit_transaction(reserve(start.seq, amount=11), committed_at=AT)
    with pytest.raises(AdmissionsFrozenError):
        FinancialStore(path).commit_transaction(reserve(another.seq, key="frozen"), committed_at=AT)
    assert store.commit_transaction(command) == receipts[0]
    assert store.verify() == another
    with sqlite3.connect(path) as db, pytest.raises(sqlite3.IntegrityError, match="immutable"):
        db.execute("DELETE FROM ledger_transactions WHERE seq=?", (start.seq,))


def test_observations_ignore_old_frames_but_invalid_economics_freeze_only_the_account(tmp_path):
    path = tmp_path / "financial.db"
    store = FinancialStore(path)
    start = store.commit_transaction(opening(WALLEX, 100))
    store.commit_transaction(reserve(start.seq))
    fill = AccountingTransaction(
        WALLEX, "fill:1", "ORDER_FILL", (
            *transfer(USDT, 10, C.RESERVATION_HOLD, C.CLEARING_EXCHANGE_SWAP,
                      source_key="order-1", destination_key="fill-1"),
            *transfer(BTC, 20, C.CLEARING_EXCHANGE_SWAP, C.ASSET_AVAILABLE, source_key="fill-1"),
        ), origin_frame_id="older-frame",
    )
    command = ObservedFactCommand(fill, "observation-1", b"observed settled fill", AT)
    receipt = store.commit_transaction(command)
    assert store.commit_transaction(command) == receipt
    assert store.balance(WALLEX, HOLD) == 0
    assert store.balance(WALLEX, LedgerAccount(BTC, C.ASSET_AVAILABLE)) == 20

    impossible = replace(fill, idempotency_key="fill:2")
    raw = b"another observed fill without available hold"
    with pytest.raises(AccountingInvariantError, match="RESERVATION_HOLD"):
        store.commit_transaction(ObservedFactCommand(impossible, "observation-2", raw, AT))
    assert store.scope_sequence(WALLEX) == receipt.seq
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT payload FROM observed_venue_events WHERE obs_event_id='observation-2'").fetchone() == (raw,)
        assert db.execute("SELECT reason_code FROM reconciliation_breaks").fetchall() == [
            ("OBSERVED_FACT_INVARIANT_FAILED",),
        ]
    # The same observation under a different economic key cannot post twice.
    with pytest.raises(IdempotencyConflictError):
        store.commit_transaction(replace(command, transaction=impossible))
    assert store.commit_transaction(opening(NOBITEX, 100)).seq > receipt.seq
    store.verify()


def test_cross_commodity_imbalance_is_atomic(tmp_path):
    store = FinancialStore(tmp_path / "financial.db")
    tx = replace(opening(WALLEX, 1), postings=(
        JournalPosting(QUOTE, 1),
        JournalPosting(LedgerAccount(BTC, C.EQUITY_OPENING), -1),
    ))
    with pytest.raises(AccountingInvariantError, match="does not balance by commodity"):
        store.commit_transaction(tx)
    assert store.scope_sequence(WALLEX) == 0
    assert store.balance(WALLEX, QUOTE) == 0


def test_financial_audit_detects_projection_drift(tmp_path):
    path = tmp_path / "financial.db"
    store = FinancialStore(path)
    receipt = store.commit_transaction(opening(WALLEX, 100))
    assert store.verify() == receipt
    with sqlite3.connect(path) as db:
        db.execute("UPDATE ledger_balances SET balance_quanta='1' WHERE account_class='ASSET_AVAILABLE'")
    with pytest.raises(ValueError, match="balance projection disagrees"):
        store.verify()


def test_lots_follow_physical_asset_and_preserve_basis_across_thesis_cross(tmp_path):
    path = tmp_path / "financial.db"
    store = FinancialStore(path)
    lot = LotIdentity("lot-1", "strategy-1", "engine", "thesis-1", "BTC", "wallex:BTCTMN", "TMN")
    initial = AccountingTransaction(
        WALLEX, "external-asset", "EXTERNAL_DEPOSIT",
        transfer(BTC, 100, C.EQUITY_EXTERNAL_FLOW, C.ASSET_AVAILABLE),
        lot_events=(LotEvent(lot, LotMutation.OPEN, 90, 90, 13),),
    )
    store.commit_transaction(initial)
    next_lot = replace(lot, lot_id="lot-2", thesis_id="thesis-2", origin_instrument_id="wallex:BTCUSDT")
    cross = AccountingTransaction(WALLEX, "cross", "LOT_INTERNAL_TRANSFER", (), lot_events=(
        LotEvent(lot, LotMutation.INTERNAL_XFER_OUT, -30, 60, -4),
        LotEvent(next_lot, LotMutation.INTERNAL_XFER_IN, 30, 30, 4),
    ))
    result = store.commit_transaction(cross)
    assert store.commit_transaction(cross) == result
    reopened = FinancialStore(path)
    assert reopened.verify() == result
    assert [(row.open_quanta, row.cost_basis_quanta, row.realized_pnl_quanta) for row in reopened.lots(WALLEX)] == [
        (60, 9, 0), (30, 4, 0),
    ]
    assert reopened.balance(WALLEX, LedgerAccount(BTC, C.ASSET_AVAILABLE)) == 100
    disposal = AccountingTransaction(WALLEX, "withdraw", "EXTERNAL_WITHDRAWAL",
        transfer(BTC, 11, C.ASSET_AVAILABLE, C.EQUITY_EXTERNAL_FLOW))
    with pytest.raises(AccountingInvariantError, match="physical ownership"):
        store.commit_transaction(disposal)
    assert reopened.verify() == result
    with sqlite3.connect(path) as db:
        db.execute("UPDATE thesis_lots_projection SET holding_asset='ETH' WHERE lot_id='lot-1'")
    with pytest.raises(ValueError, match="lot projection"):
        reopened.verify()


def test_failure_while_publishing_lot_rolls_back_the_economic_transaction(tmp_path, monkeypatch):
    store = FinancialStore(tmp_path / "financial.db")
    lot = LotIdentity("lot", "strategy", "engine", "thesis", "BTC", "wallex:BTCUSDT", "USDT")
    tx = AccountingTransaction(
        WALLEX, "opening-asset", "OPENING",
        transfer(BTC, 10, C.EQUITY_OPENING, C.ASSET_AVAILABLE),
        lot_events=(LotEvent(lot, LotMutation.OPEN, 10, 10, 20),),
    )

    def interrupted(*args):
        raise OSError("publication interrupted")

    with monkeypatch.context() as fault:
        fault.setattr("gym.adapters.persistence.financial_store._write_lots", interrupted)
        with pytest.raises(OSError, match="publication interrupted"):
            store.commit_transaction(tx)
    assert store.verify().seq == 0 and not store.lots(WALLEX)
    assert store.balance(WALLEX, LedgerAccount(BTC, C.ASSET_AVAILABLE)) == 0
    assert store.commit_transaction(tx).seq == 1
