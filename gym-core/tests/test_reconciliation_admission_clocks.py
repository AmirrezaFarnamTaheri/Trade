"""Signed resolution admission must respect the original evidence's receipt clock."""

import json
import sqlite3
from contextlib import closing
from hashlib import sha256

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from gym.adapters.persistence.reconciliation_resolutions import (
    resolution_key,
    resolution_transaction,
)
from gym.adapters.persistence.store_schema import _SCHEMA
from gym.domain.accounting.double_entry_ledger import (
    AccountClass,
    FinancialEnvironment,
    LedgerScope,
)
from gym.domain.accounting.reconciliation import (
    EXTERNAL_ACCOUNT_CHANGE,
    RECONCILIATION_RESOLUTION,
    reconciliation_key,
)

SCOPE = LedgerScope(FinancialEnvironment.PAPER, "wallex", "paper")
SCOPE_KEY = ("paper", "wallex", "paper")
AT = "2026-12-14T09:00:00.000000Z"
LATER = "2026-12-14T09:00:01.000000Z"
RAW = b"simulated hold evidence"
EVIDENCE = sha256(RAW).hexdigest()
SOURCE = "a" * 64
OBSERVATION = "hold"


def insert_transaction(db, seq, key, kind, clock, tx_sha256):
    db.execute("INSERT INTO ledger_transactions(seq,environment,venue_id,account_id,idempotency_key,"
               "command_class,event_kind,ts_committed,payload_json,payload_sha256,prev_tx_sha256,tx_sha256) "
               "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
               (seq, *SCOPE_KEY, key, kind if kind == RECONCILIATION_RESOLUTION else "OBSERVED_FACT",
                kind, clock, "{}", "b" * 64, "c" * 64, tx_sha256))


@pytest.fixture
def journal():
    # Construct only the recorded source evidence and postings needed by the
    # resolution transaction builder, using the production schema.
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(_SCHEMA)
        key = reconciliation_key(OBSERVATION)
        insert_transaction(db, 1, key, EXTERNAL_ACCOUNT_CHANGE, AT, SOURCE)
        db.execute("INSERT INTO observed_venue_events(environment,venue_id,account_id,obs_event_id,idempotency_key,"
                   "event_kind,ts_recv,payload,payload_sha256) VALUES (?,?,?,?,?,?,?,?,?)",
                   (*SCOPE_KEY, OBSERVATION, key, EXTERNAL_ACCOUNT_CHANGE, AT, RAW, EVIDENCE))
        db.execute("INSERT INTO reconciliation_breaks(environment,venue_id,account_id,detected_at,reason_code,"
                   "obs_event_id,payload_sha256,evidence) VALUES (?,?,?,?,?,?,?,?)",
                   (*SCOPE_KEY, AT, EXTERNAL_ACCOUNT_CHANGE, OBSERVATION, EVIDENCE, RAW))
        db.execute("INSERT INTO asset_scales VALUES ('USDT', 6)")
        db.executemany("INSERT INTO ledger_postings VALUES (?,?,?,?,?,?)", [
            (1, 0, "USDT", AccountClass.ASSET_AVAILABLE.value, "", "-3"),
            (1, 1, "USDT", AccountClass.RESERVATION_HOLD.value, key, "3"),
        ])
        yield db


def signed(stamp):
    signer = Ed25519PrivateKey.generate()
    body = {"schema": "simulated-reconciliation/1", "scope": list(SCOPE_KEY), "observation_id": OBSERVATION,
            "evidence_sha256": EVIDENCE, "source_tx_sha256": SOURCE, "disposition": "HOLD_RELEASE",
            "decided_at": stamp, "reason": "reviewed simulated hold"}
    raw = json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    trusted = signer.public_key().public_bytes_raw()
    return {"resolution": body, "public_key": trusted.hex(), "signature": signer.sign(raw).hex()}, trusted


def build(db, stamp, commit=AT, *, before_seq=None):
    envelope, trusted = signed(stamp)
    return resolution_transaction(db, SCOPE, SCOPE_KEY, envelope, commit, before_seq=before_seq, trusted_key=trusted)


def test_new_resolution_cannot_predate_original_evidence_receipt(journal):
    journal.execute("UPDATE observed_venue_events SET ts_recv=?", (LATER,))
    before = journal.total_changes
    with pytest.raises(ValueError, match="reconciliation decision"):
        build(journal, AT, LATER)
    assert journal.total_changes == before
    tx = build(journal, LATER, LATER)
    assert [(row.account.account_class, row.delta_quanta) for row in tx.postings] == [
        (AccountClass.RESERVATION_HOLD, -3), (AccountClass.ASSET_AVAILABLE, 3),
    ]


def test_new_resolution_cannot_predate_source_posting_in_legacy_record(journal):
    journal.execute("UPDATE ledger_transactions SET ts_committed=?", (LATER,))
    with pytest.raises(ValueError, match="reconciliation decision"):
        build(journal, AT, LATER)
    assert build(journal, LATER, LATER).event_kind == RECONCILIATION_RESOLUTION


@pytest.mark.parametrize("stamp", ["2026-12-14T09:00:00.0000001Z", "2026-12-14T10:00:00+00:60",
                                    "2026-12-14T09:00Z", "2026-12-14T09:00:01+00:00:01",
                                    "9999-12-31T23:59:59-00:01"])
def test_new_signed_decision_requires_exact_supported_clock(journal, stamp):
    with pytest.raises(ValueError):
        build(journal, stamp, LATER)


def test_exact_offset_and_inclusive_commit_boundary_are_preserved(journal):
    expected = build(journal, AT)
    assert build(journal, "2026-12-14T12:30:00.000000+03:30") == expected


def test_legacy_replay_and_retry_preserve_previously_accepted_receipt(journal):
    # Historical v1 evidence accepted a submicrosecond timestamp. Retain the
    # original replay contract and identical retry; never admit it as new work.
    stamp = "2026-12-14T09:00:00.0000001Z"
    insert_transaction(journal, 2, resolution_key(OBSERVATION), RECONCILIATION_RESOLUTION, AT, "d" * 64)
    envelope, trusted = signed(stamp)
    replay = resolution_transaction(journal, SCOPE, SCOPE_KEY, envelope, AT, before_seq=2, trusted_key=trusted)
    assert resolution_transaction(journal, SCOPE, SCOPE_KEY, envelope, LATER, trusted_key=trusted) == replay
    assert replay.event_kind == RECONCILIATION_RESOLUTION


def test_legacy_replay_preserves_original_receipt_clock_contract(journal):
    journal.execute("UPDATE observed_venue_events SET ts_recv=?", (LATER,))
    insert_transaction(journal, 2, resolution_key(OBSERVATION), RECONCILIATION_RESOLUTION, AT, "d" * 64)
    envelope, trusted = signed(AT)
    replay = resolution_transaction(journal, SCOPE, SCOPE_KEY, envelope, AT, before_seq=2, trusted_key=trusted)
    assert resolution_transaction(journal, SCOPE, SCOPE_KEY, envelope, LATER, trusted_key=trusted) == replay


def test_signed_decision_after_commit_is_rejected(journal):
    with pytest.raises(ValueError, match="reconciliation decision"):
        build(journal, LATER)
