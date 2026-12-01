"""Version eight storage for independently sourced market clocks."""

MARKET_SCHEMA_V8 = """
ALTER TABLE book_top ADD COLUMN ts_pub TEXT;
ALTER TABLE book_top ADD COLUMN ts_recv TEXT;
ALTER TABLE book_top ADD COLUMN provider_seq INTEGER;
ALTER TABLE book_top ADD COLUMN connection_epoch INTEGER;
ALTER TABLE book_top ADD COLUMN clock_status TEXT NOT NULL DEFAULT 'EVENT_CLOCK_UNPROVEN';
ALTER TABLE book_top ADD COLUMN clock_skew_bound_ms INTEGER;

ALTER TABLE trades ADD COLUMN trade_id TEXT;
ALTER TABLE trades ADD COLUMN ts_pub TEXT;
ALTER TABLE trades ADD COLUMN ts_recv TEXT;
ALTER TABLE trades ADD COLUMN provider_seq INTEGER;
ALTER TABLE trades ADD COLUMN connection_epoch INTEGER;
ALTER TABLE trades ADD COLUMN clock_status TEXT NOT NULL DEFAULT 'EVENT_CLOCK_UNPROVEN';
ALTER TABLE trades ADD COLUMN clock_skew_bound_ms INTEGER;
CREATE UNIQUE INDEX idx_trades_dedup ON trades(instrument_id, trade_id) WHERE trade_id IS NOT NULL;

ALTER TABLE quality_events ADD COLUMN detected_at TEXT;
ALTER TABLE quality_events ADD COLUMN window_start TEXT;
ALTER TABLE quality_events ADD COLUMN window_end TEXT;

CREATE TABLE instrument_reality_vintages (
    vintage_id TEXT PRIMARY KEY, instrument_id TEXT NOT NULL, account_tier TEXT NOT NULL,
    market_status TEXT NOT NULL, denomination_epoch TEXT NOT NULL,
    effective_from TEXT NOT NULL, effective_to TEXT, known_from TEXT NOT NULL, superseded_known_at TEXT,
    bundle_json TEXT NOT NULL, bundle_sha256 TEXT NOT NULL, source_ref TEXT NOT NULL
);
CREATE INDEX idx_reality_bitemporal
    ON instrument_reality_vintages(instrument_id, account_tier, known_from, effective_from);

CREATE TABLE global_reference_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    venue TEXT NOT NULL, market TEXT NOT NULL, symbol TEXT NOT NULL, field_group TEXT NOT NULL
        CHECK(field_group IN ('QUOTE_L1','MARK_INDEX','FUNDING','OPEN_INTEREST')),
    ts_event TEXT, ts_pub TEXT, ts_recv TEXT NOT NULL, ts_avail TEXT NOT NULL,
    provider_seq INTEGER, connection_epoch INTEGER,
    clock_status TEXT NOT NULL DEFAULT 'EVENT_CLOCK_UNPROVEN', clock_skew_bound_ms INTEGER,
    payload_json TEXT NOT NULL, seg_ref TEXT NOT NULL
);
CREATE INDEX idx_global_ref_group_avail
    ON global_reference_observations(symbol, market, field_group, ts_avail);

ALTER TABLE segments ADD COLUMN state TEXT NOT NULL DEFAULT 'SEALED';
ALTER TABLE segments ADD COLUMN pinned_count INTEGER NOT NULL DEFAULT 0 CHECK(pinned_count>=0);
ALTER TABLE segments ADD COLUMN sealed_relpath TEXT;
UPDATE segments SET state = CASE WHEN sha256 IS NULL THEN 'OPEN_OR_UNCLOSED' ELSE 'SEALED' END;
CREATE TABLE archive_roots (root TEXT PRIMARY KEY);
CREATE TABLE segment_dataset_pins (
    dataset_id TEXT NOT NULL, seg_id TEXT NOT NULL REFERENCES segments(seg_id), sha256 TEXT NOT NULL,
    PRIMARY KEY(dataset_id, seg_id)
);
CREATE TABLE segment_quarantine (
    table_name TEXT NOT NULL, old_rowid INTEGER NOT NULL, segment_id TEXT NOT NULL,
    recorded_at TEXT NOT NULL, payload_json TEXT NOT NULL
);
"""
