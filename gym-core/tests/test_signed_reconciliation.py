import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from hashlib import sha256

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from gym.adapters.persistence import financial_store
from gym.adapters.persistence.financial_store import (
    AdmissionsFrozenError,
    FinancialStore,
)
from gym.adapters.sqlite_migrations import execute_schema
from gym.cli import main
from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import (
    AccountingInvariantError,
    AccountingTransaction,
    LedgerAccount,
    transfer,
)
from gym.domain.accounting.order_attempt import OrderEvent, OrderEventKind
from gym.domain.accounting.reconciliation import (
    ReconciliationResolution,
    reconciliation_key,
)
from gym.domain.model import iso, now_utc
from tests.support import START
from tests.test_workflow_oms import AVAILABLE, HELD, SCOPE, USDT, admitted, step


def signed(key, body, scope=SCOPE):
    return {"resolution": body.body(scope), "public_key": key.public_key().public_bytes_raw().hex(),
            "signature": key.sign(body.signing_bytes(scope)).hex()}


def resolution(observation, raw, source, disposition="EXTERNAL_FLOW"):
    return ReconciliationResolution(observation, sha256(raw).hexdigest(), source.tx_sha256,
                                    disposition, iso(START), "independently reviewed cash evidence")


def test_cli_resolves_one_break_and_releases_only_its_hold(tmp_path, capsys):
    journal = tmp_path / "financial.db"
    oms = admitted(journal)
    raw = b"independent simulated deposit evidence"
    before = oms.store.record_external_account_change(SCOPE, "deposit", raw, USDT, 100, 100, received_at=START)
    cli = ["account-reconcile", str(journal), "--environment", "paper", "--venue", "wallex", "--account", "paper"]
    assert main(cli) == 0
    pending = json.loads(capsys.readouterr().out)
    row, = pending["breaks"]
    assert row["source_tx_sha256"] == before.tx_sha256
    assert row["evidence_sha256"] == sha256(raw).hexdigest()
    assert pending["funded_authority"] is False
    signer = Ed25519PrivateKey.generate()
    trusted = signer.public_key().public_bytes_raw()
    body = resolution("deposit", raw, before)
    envelope = signed(signer, body)
    with pytest.raises(ValueError, match="trusted operator"):
        oms.store.resolve_reconciliation(SCOPE, envelope, bytes(32), committed_at=START)
    with pytest.raises(ValueError, match="scope or schema"):
        oms.store.resolve_reconciliation(replace(SCOPE, account_id="another"), envelope, trusted, committed_at=START)
    with pytest.raises(ValueError, match="exact evidence"):
        wrong = signed(signer, replace(body, source_tx_sha256="0" * 64))
        oms.store.resolve_reconciliation(SCOPE, wrong, trusted, committed_at=START)
    assert oms.store.verify() == before
    with pytest.raises(AdmissionsFrozenError):
        step(oms, OrderEventKind.BEGIN_SEND)

    payload, pin = tmp_path / "resolution.json", tmp_path / "operator.pub"
    payload.write_text(json.dumps(envelope), encoding="utf-8")
    pin.write_bytes(trusted)
    args = [*cli, "--resolution", str(payload), "--trusted-public-key", str(pin)]
    assert main(args) == 0
    recorded = json.loads(capsys.readouterr().out)
    assert recorded["status"] == "RESOLUTION_RECORDED"
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out) == recorded
    snapshot = FinancialStore.scope_snapshot(journal, SCOPE)
    assert snapshot.head.tx_sha256 == recorded["receipt"]["tx_sha256"]
    assert snapshot.reconciliation_breaks == 0
    assert oms.store.balance(SCOPE, AVAILABLE) == 132
    assert oms.store.balance(SCOPE, HELD) == 9968
    assert not oms.store.reservations(SCOPE, reconciliation_key("deposit"))
    assert oms.store.balance(SCOPE, LedgerAccount(USDT, C.SUSPENSE_UNRECONCILED, reconciliation_key("deposit"))) == 0
    assert oms.store.balance(SCOPE, LedgerAccount(USDT, C.EQUITY_EXTERNAL_FLOW)) == -100
    oms.observe("send-after-reconciliation", OrderEvent("order-1", OrderEventKind.BEGIN_SEND), at=now_utc())
    assert main(cli) == 0
    assert json.loads(capsys.readouterr().out)["breaks"] == []


def test_signed_writeoff_keeps_an_invariant_failed_observation_frozen(tmp_path):
    oms = admitted(tmp_path / "financial.db")
    with pytest.raises(AccountingInvariantError):
        oms.store.record_external_account_change(SCOPE, "unposted", b"unposted debit", USDT, -100, 0, received_at=START)
    raw = b"posted debit and review hold"
    before = oms.store.record_external_account_change(SCOPE, "writeoff", raw, USDT, -25, 5, received_at=START)
    key = Ed25519PrivateKey.generate()
    trusted = key.public_key().public_bytes_raw()
    envelope = signed(key, resolution("writeoff", raw, before, "WRITE_OFF"))
    receipt = oms.store.resolve_reconciliation(SCOPE, envelope, trusted, committed_at=START)
    assert oms.store.verify() == receipt
    assert oms.store.balance(SCOPE, AVAILABLE) == 7
    assert oms.store.balance(SCOPE, HELD) == 9968
    assert oms.store.balance(SCOPE, LedgerAccount(USDT, C.EXPENSE_WRITEOFF)) == 25
    snapshot = FinancialStore.scope_snapshot(oms.store.path, SCOPE)
    assert snapshot.reconciliation_breaks == 1
    orphan, = snapshot.pending_reconciliations
    assert orphan.observation_id == "unposted"
    assert orphan.source_tx_sha256 is None
    with pytest.raises(AdmissionsFrozenError):
        step(oms, OrderEventKind.BEGIN_SEND)


def test_rebuilt_journal_checks_the_operator_signature_beyond_hash_consistency(tmp_path):
    store = admitted(tmp_path / "financial.db").store
    raw = b"standalone unknown hold"
    source = store.record_external_account_change(SCOPE, "hold", raw, USDT, 0, 3, received_at=START)
    key = Ed25519PrivateKey.generate()
    envelope = signed(key, resolution("hold", raw, source, "HOLD_RELEASE"))
    receipt = store.resolve_reconciliation(SCOPE, envelope, key.public_key().public_bytes_raw(), committed_at=START)
    assert store.balance(SCOPE, AVAILABLE) == 32
    assert store.verify() == receipt
    with closing(sqlite3.connect(store.path)) as db, db:
        seq, stamp, raw, previous = db.execute(
            "SELECT seq,ts_committed,payload_json,prev_tx_sha256 FROM ledger_transactions WHERE seq=?", (receipt.seq,),
        ).fetchone()
        payload = json.loads(raw)
        payload["reconciliation_resolution"]["signature"] = "0" * 128
        text = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        digest = sha256(text.encode("ascii")).hexdigest()
        head = sha256(json.dumps([seq, stamp, digest, previous], separators=(",", ":")).encode("ascii")).hexdigest()
        db.execute("DROP TRIGGER ledger_transactions_update")
        db.execute("UPDATE ledger_transactions SET payload_json=?,payload_sha256=?,tx_sha256=? WHERE seq=?",
                   (text, digest, head, seq))
    with pytest.raises(ValueError, match="invalid reconciliation signature"):
        store.verify()


def test_existing_journal_migrates_without_changing_its_head_or_child_postings(tmp_path):
    path = tmp_path / "legacy.db"
    with closing(sqlite3.connect(path)) as db, db:
        legacy_schema = financial_store._SCHEMA.replace(", 'RECONCILIATION_RESOLUTION'", "")
        execute_schema(db, legacy_schema)
        execute_schema(db, financial_store._LOT_SCHEMA)
        db.execute(financial_store._ORDER_INDEX)
        db.execute("PRAGMA user_version=3")
        for table in financial_store._IMMUTABLE:
            financial_store._lock_evidence_rows(db, table)
    legacy = object.__new__(FinancialStore)
    legacy.path = path
    legacy.commit_transaction(AccountingTransaction(SCOPE, "opening", "OPENING",
                              transfer(USDT, 100, C.EQUITY_OPENING, C.ASSET_AVAILABLE)), committed_at=START)
    raw = b"legacy cash observation"
    head = legacy.record_external_account_change(SCOPE, "legacy", raw, USDT, -25, 5, received_at=START)
    assert FinancialStore.scope_snapshot(path, SCOPE).head == head
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (3,)
    store = FinancialStore(path)
    assert store.verify() == head
    assert store.balance(SCOPE, AVAILABLE) == 70
    key = Ed25519PrivateKey.generate()
    envelope = signed(key, resolution("legacy", raw, head, "WRITE_OFF"))
    receipt = store.resolve_reconciliation(SCOPE, envelope, key.public_key().public_bytes_raw(), committed_at=START)
    assert store.verify() == receipt
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (4,)
        assert db.execute("PRAGMA foreign_key_check").fetchone() is None
        assert db.execute("SELECT command_class FROM ledger_transactions WHERE seq=?", (receipt.seq,)).fetchone() == (
            "RECONCILIATION_RESOLUTION",)
        with pytest.raises(sqlite3.IntegrityError, match="immutable financial evidence"):
            db.execute("UPDATE ledger_transactions SET event_kind='TAMPER' WHERE seq=?", (head.seq,))
