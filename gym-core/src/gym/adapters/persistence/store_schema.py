"""The versioned financial SQLite schema and its only migration owner."""

from ..sqlite_migrations import execute_schema, owned_schema_version

_TRANSACTION_TABLE = """
CREATE TABLE {name} (
    seq INTEGER PRIMARY KEY, environment TEXT NOT NULL, venue_id TEXT NOT NULL, account_id TEXT NOT NULL,
    idempotency_key TEXT NOT NULL, decision_id TEXT, origin_frame_id TEXT,
    command_class TEXT NOT NULL CHECK (command_class IN ('PROPOSAL_ADMISSION', 'OBSERVED_FACT', 'RECONCILIATION_RESOLUTION')),
    event_kind TEXT NOT NULL, ts_committed TEXT NOT NULL, payload_json TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL, prev_tx_sha256 TEXT NOT NULL, tx_sha256 TEXT NOT NULL UNIQUE,
    UNIQUE (environment, venue_id, account_id, idempotency_key)
);
"""
_TX_DECISION_INDEX = "CREATE INDEX idx_ledger_tx_decision ON ledger_transactions(decision_id);"
_SCHEMA = """
CREATE TABLE asset_scales (
    asset TEXT PRIMARY KEY,
    atomic_exponent INTEGER NOT NULL CHECK (atomic_exponent >= 0)
);
CREATE TABLE observed_venue_events (
    environment TEXT NOT NULL, venue_id TEXT NOT NULL, account_id TEXT NOT NULL,
    obs_event_id TEXT NOT NULL, idempotency_key TEXT NOT NULL, event_kind TEXT NOT NULL, origin_frame_id TEXT,
    ts_recv TEXT NOT NULL, payload BLOB NOT NULL, payload_sha256 TEXT NOT NULL,
    PRIMARY KEY (environment, venue_id, account_id, obs_event_id)
);
""" + _TRANSACTION_TABLE.format(name="ledger_transactions") + _TX_DECISION_INDEX + """
CREATE TABLE ledger_postings (
    tx_seq INTEGER NOT NULL REFERENCES ledger_transactions(seq),
    idx INTEGER NOT NULL, asset TEXT NOT NULL REFERENCES asset_scales(asset),
    account_class TEXT NOT NULL, sub_key TEXT NOT NULL, delta_quanta TEXT NOT NULL,
    PRIMARY KEY (tx_seq, idx)
);
CREATE TABLE ledger_balances (
    environment TEXT NOT NULL, venue_id TEXT NOT NULL, account_id TEXT NOT NULL,
    asset TEXT NOT NULL REFERENCES asset_scales(asset), account_class TEXT NOT NULL,
    sub_key TEXT NOT NULL, balance_quanta TEXT NOT NULL,
    PRIMARY KEY (environment, venue_id, account_id, asset, account_class, sub_key)
);
CREATE TABLE reconciliation_breaks (
    seq INTEGER PRIMARY KEY, environment TEXT NOT NULL, venue_id TEXT NOT NULL, account_id TEXT NOT NULL,
    detected_at TEXT NOT NULL, reason_code TEXT NOT NULL, obs_event_id TEXT,
    payload_sha256 TEXT NOT NULL, evidence BLOB NOT NULL
);
CREATE UNIQUE INDEX idx_reconciliation_event ON reconciliation_breaks(
    environment, venue_id, account_id, reason_code, coalesce(obs_event_id, ''), payload_sha256
);
PRAGMA user_version=1;
"""
_IMMUTABLE = ("asset_scales", "observed_venue_events", "ledger_transactions", "ledger_postings", "reconciliation_breaks")
_LOT_SCHEMA = """
CREATE TABLE ledger_lot_events (
    tx_seq INTEGER NOT NULL REFERENCES ledger_transactions(seq),
    lot_event_idx INTEGER NOT NULL, lot_id TEXT NOT NULL, event_json TEXT NOT NULL,
    PRIMARY KEY (tx_seq, lot_event_idx)
);
CREATE TRIGGER immutable_lot_event_update BEFORE UPDATE ON ledger_lot_events
    BEGIN SELECT RAISE(ABORT, 'immutable lot event'); END;
CREATE TRIGGER immutable_lot_event_delete BEFORE DELETE ON ledger_lot_events
    BEGIN SELECT RAISE(ABORT, 'immutable lot event'); END;
CREATE TABLE thesis_lots_projection (
    environment TEXT NOT NULL, venue_id TEXT NOT NULL, account_id TEXT NOT NULL,
    lot_id TEXT NOT NULL, holding_asset TEXT NOT NULL, lot_json TEXT NOT NULL,
    PRIMARY KEY (environment, venue_id, account_id, lot_id)
);
CREATE INDEX idx_thesis_lots_asset ON thesis_lots_projection(environment, venue_id, account_id, holding_asset);
PRAGMA user_version=2;
"""
_ORDER_INDEX = """
CREATE INDEX idx_ledger_order_history ON ledger_transactions(
    environment,venue_id,account_id,json_extract(payload_json,'$.order_event.order_id'),seq
);
"""


def _lock_evidence_rows(db, table):
    for operation in ("UPDATE", "DELETE"):
        db.execute(f"CREATE TRIGGER {table}_{operation.lower()} BEFORE {operation} ON {table} "
                   "BEGIN SELECT RAISE(ABORT, 'immutable financial evidence'); END")


def _migrate_transaction_class(db):
    # The journal tables referencing this table retain the same parent name after the swap.
    # Connection-level FK enforcement resumes for every regular write.
    db.execute(_TRANSACTION_TABLE.format(name="ledger_transactions_upgrade"))
    db.execute("INSERT INTO ledger_transactions_upgrade SELECT * FROM ledger_transactions")
    db.execute("DROP TABLE ledger_transactions")
    db.execute("ALTER TABLE ledger_transactions_upgrade RENAME TO ledger_transactions")
    db.execute(_TX_DECISION_INDEX)
    _lock_evidence_rows(db, "ledger_transactions")
    if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise ValueError("financial journal migration found inconsistent transaction references")


def financial_schema_version(db):
    """Recognize legacy/current owned layouts without mutating them."""
    base = {"asset_scales", "observed_venue_events", "ledger_transactions", "ledger_postings",
            "ledger_balances", "reconciliation_breaks"}
    lots = base | {"ledger_lot_events", "thesis_lots_projection"}
    return owned_schema_version(db, {0: set(), 1: base, 2: lots, 3: lots, 4: lots},
                                ValueError("unsupported financial journal schema"), exact=False)


def migrate_financial_schema(db):
    """Apply supported DDL inside the caller's existing immediate transaction."""
    version = financial_schema_version(db)
    if version == 4:
        return
    if not version:
        execute_schema(db, _SCHEMA)
        for table in _IMMUTABLE:
            _lock_evidence_rows(db, table)
    if version < 2:
        execute_schema(db, _LOT_SCHEMA)
    if version:
        _migrate_transaction_class(db)
    db.execute(_ORDER_INDEX)
    db.execute("PRAGMA user_version=4")
