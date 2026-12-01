"""Append-only research-question trial attempts, independent of frozen run artifacts.

Each invocation is a selection attempt, not an independent return observation.
Market records and paper run identities remain unchanged by this ledger.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from ..domain.model import iso, parse_ts
from ..domain.strategy import digest
from .governance.trial_multiplicity import GOVERNANCE_TRIGGERS, migrate_governance

_ALLOWED_SOURCES = frozenset(("paper", "portfolio", "compare", "validate", "experiment", "walk-forward", "prospective",
                              "model-fit"))  # Every model fit counts as a trial


def _stamp(value: datetime | str) -> str:
    """Canonicalize aware instants so equivalent UTC offsets share a question."""
    if isinstance(value, datetime):
        value = iso(value)
    if type(value) is not str:
        raise ValueError("trial bounds must be zoned timestamps")
    return iso(parse_ts(value))


def _question(symbol: str, start: datetime | str, end: datetime | str, hypothesis: str) -> str:
    """Identify one symbol, frozen window and stated research hypothesis exactly."""
    if type(symbol) is not str or not re.fullmatch(r"[A-Z0-9]{2,24}(?:,[A-Z0-9]{2,24})*", symbol):
        raise ValueError("trial question requires observed uppercase symbols")
    if type(hypothesis) is not str or not 1 <= len(hypothesis.strip()) <= 500:
        raise ValueError("trial question requires a bounded hypothesis")
    first, last = _stamp(start), _stamp(end)
    if not first < last:
        raise ValueError("trial window must be positive")
    return digest({"schema": "research-question/1", "symbol": symbol, "from": first,
                   "to": last, "hypothesis": hypothesis.strip()})


class TrialLedger:
    """Persist attempts separately from immutable market and strategy run records."""

    def __init__(self, root: Path | str):
        """Open or atomically initialize the immutable, concurrent attempt ledger."""
        root = Path(root)
        if root.is_symlink():
            raise ValueError("trial ledger root must not be a symlink")
        root.mkdir(parents=True, exist_ok=True)
        path = root / "trial_ledger.sqlite3"
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError("trial ledger requires a regular file")
        self.conn = sqlite3.connect(path, isolation_level=None, timeout=5)
        try:
            self.conn.execute("PRAGMA busy_timeout=5000")
            # Two first-open workers can collide while converting a fresh SQLite
            # database to WAL. This PRAGMA may return SQLITE_BUSY immediately
            # despite busy_timeout, so retry only transient lock conflicts.
            for retry in range(20):
                try:
                    self.conn.execute("PRAGMA journal_mode=WAL")
                    break
                except sqlite3.OperationalError as error:
                    if "locked" not in str(error).lower() or retry == 19:
                        raise
                    time.sleep(0.05)
            self.conn.execute("PRAGMA synchronous=FULL")
            # Acquire the DDL lock before inspecting the version and tables.
            self.conn.execute("BEGIN IMMEDIATE")
            version = self.conn.execute("PRAGMA user_version").fetchone()[0]
            tables = {r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if version not in (0, 1, 2) or version == 0 and tables:
                raise ValueError("unsupported or unversioned trial ledger")
            if not version:
                statements = (
                    ("CREATE TABLE trial_attempts("
                     "attempt_id TEXT PRIMARY KEY, question_id TEXT NOT NULL, "
                     "source TEXT NOT NULL, config_hash TEXT NOT NULL, recorded_at TEXT NOT NULL)"),
                    "CREATE INDEX trial_question ON trial_attempts(question_id)",
                    ("CREATE TRIGGER trial_no_update BEFORE UPDATE ON trial_attempts "
                     "BEGIN SELECT RAISE(ABORT, 'immutable trial attempt'); END"),
                    ("CREATE TRIGGER trial_no_delete BEFORE DELETE ON trial_attempts "
                     "BEGIN SELECT RAISE(ABORT, 'retain trial attempt'); END"),
                    "PRAGMA user_version=1",
                )
                for statement in statements:
                    self.conn.execute(statement)
            if version < 2:
                migrate_governance(self.conn)
            names = {r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
            if names != {"trial_no_update", "trial_no_delete", *GOVERNANCE_TRIGGERS}:
                raise ValueError("trial ledger integrity guards are absent")
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            self.conn.close()
            raise

    def __enter__(self):
        """Support deterministic close/flush of a local trial ledger."""
        return self

    def __exit__(self, *_):
        """Close the SQLite handle on both success and failure."""
        self.conn.close()

    def record(self, *, symbol: str, start: datetime | str, end: datetime | str,
               hypothesis: str, source: str, config_hash: str, attempt_id: str | None = None) -> dict:
        """Register a durable attempt before reading the evaluation data."""
        result, = self.record_group(symbol=symbol, start=start, end=end, hypothesis=hypothesis,
                                    attempts=((source, config_hash, attempt_id),))
        return result

    def record_group(self, *, symbol, start, end, hypothesis, attempts):
        """Register the full set of attempts from one comparison in a single transaction."""
        question = _question(symbol, start, end, hypothesis)
        if type(attempts) is not tuple or not 1 <= len(attempts) <= 64:
            raise ValueError("trial group must contain one to 64 attempts")
        normalized = []
        for source, config_hash, attempt_id in attempts:
            if source not in _ALLOWED_SOURCES:
                raise ValueError("invalid trial source")
            if type(config_hash) is not str or not 1 <= len(config_hash) <= 128:
                raise ValueError("invalid trial configuration hash")
            if attempt_id is None:
                attempt_id = uuid4().hex
            if type(attempt_id) is not str or not re.fullmatch(r"[A-Za-z0-9_./:-]{1,128}", attempt_id):
                raise ValueError("invalid attempt identifier")
            normalized.append((attempt_id, source, config_hash))
        if len({row[0] for row in normalized}) != len(normalized):
            raise ValueError("trial group attempt identities must be unique")
        from ..domain.model import now_utc

        self.conn.execute("BEGIN IMMEDIATE")
        try:
            recorded_at = iso(now_utc())
            for attempt_id, source, config_hash in normalized:
                earlier = self.conn.execute(
                    "SELECT question_id, source, config_hash FROM trial_attempts WHERE attempt_id=?", (attempt_id,)
                ).fetchone()
                if earlier is None:
                    self.conn.execute(
                        "INSERT INTO trial_attempts(attempt_id, question_id, source, config_hash, recorded_at) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (attempt_id, question, source, config_hash, recorded_at),
                    )
                elif earlier != (question, source, config_hash):
                    raise ValueError("attempt identifier already belongs to a different trial")
            trials = self.conn.execute("SELECT count(*) FROM trial_attempts WHERE question_id=?", (question,)).fetchone()[0]
            self.conn.commit()
        except BaseException:
            self.conn.rollback()
            raise
        return tuple({"attempt_id": key, "question_id": question, "trials": trials,
                      "authority": "PAPER_ONLY", "funded_authority": False} for key, _, _ in normalized)

    def count(self, *, symbol: str, start: datetime | str, end: datetime | str, hypothesis: str) -> int:
        """Read the complete durable selection count for one research question."""
        question = _question(symbol, start, end, hypothesis)
        return self.conn.execute("SELECT count(*) FROM trial_attempts WHERE question_id=?", (question,)).fetchone()[0]

    def preregister(self, *, symbol, start, end, hypothesis, missing_rules_hash, regime_rules_hash, max_trials):
        from .governance.trial_multiplicity import preregister

        question = _question(symbol, start, end, hypothesis)
        return preregister(self.conn, question, hypothesis.strip(), missing_rules_hash, regime_rules_hash, max_trials)

    def multiplicity(self, *, symbol, start, end, hypothesis, timestamps, returns_by_attempt):
        from .governance.trial_multiplicity import assess_multiplicity

        question = _question(symbol, start, end, hypothesis)
        return assess_multiplicity(self.conn, question, timestamps, returns_by_attempt)

    def release_assessment(self, question_id, assessment_sha256):
        from .governance.trial_multiplicity import release_assessment

        return release_assessment(self.conn, question_id, assessment_sha256)

    def question_snapshot(self, *, symbol, start, end, hypothesis):
        question = _question(symbol, start, end, hypothesis)
        self.conn.execute("BEGIN")
        try:
            registration = self.conn.execute("SELECT contract_json FROM trial_registrations WHERE question_id=?",
                                             (question,)).fetchone()
            if registration is None:
                raise ValueError("release requires an immutable trial registration")
            attempts = dict(self.conn.execute("SELECT attempt_id, config_hash FROM trial_attempts "
                                              "WHERE question_id=? ORDER BY attempt_id", (question,)))
            return question, json.loads(registration[0]), attempts
        finally:
            self.conn.rollback()
