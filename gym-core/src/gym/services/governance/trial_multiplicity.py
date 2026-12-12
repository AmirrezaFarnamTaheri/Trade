"""Immutable preregistration and exact common-sample multiplicity evidence."""

import json
from dataclasses import asdict
from fractions import Fraction

from ...adapters.sqlite_migrations import execute_schema
from ...domain.model import iso, now_utc, parse_ts
from ...domain.strategy import digest
from .records import (
    PARTICIPATION_RATIO,
    MultiplicityAssessmentRecord,
    PreregistrationRecord,
)

GOVERNANCE_SCHEMA = """
CREATE TABLE trial_registrations (
    question_id TEXT PRIMARY KEY, contract_json TEXT NOT NULL, registered_at TEXT NOT NULL
);
CREATE TABLE trial_multiplicity_assessments (
    assessment_sha256 TEXT PRIMARY KEY, question_id TEXT NOT NULL, receipt_json TEXT NOT NULL, assessed_at TEXT NOT NULL
);
CREATE TRIGGER trial_registration_update BEFORE UPDATE ON trial_registrations
    BEGIN SELECT RAISE(ABORT, 'immutable trial preregistration'); END;
CREATE TRIGGER trial_registration_delete BEFORE DELETE ON trial_registrations
    BEGIN SELECT RAISE(ABORT, 'retain trial preregistration'); END;
CREATE TRIGGER trial_assessment_update BEFORE UPDATE ON trial_multiplicity_assessments
    BEGIN SELECT RAISE(ABORT, 'immutable trial assessment'); END;
CREATE TRIGGER trial_assessment_delete BEFORE DELETE ON trial_multiplicity_assessments
    BEGIN SELECT RAISE(ABORT, 'retain trial assessment'); END;
CREATE TRIGGER trial_registration_budget BEFORE INSERT ON trial_attempts
    WHEN EXISTS(SELECT 1 FROM trial_registrations WHERE question_id=NEW.question_id)
        AND NOT EXISTS(SELECT 1 FROM trial_attempts WHERE attempt_id=NEW.attempt_id)
        AND (SELECT count(*) FROM trial_attempts WHERE question_id=NEW.question_id) >= (
            SELECT json_extract(contract_json,'$.max_trial_budget') FROM trial_registrations
            WHERE question_id=NEW.question_id
        )
    BEGIN SELECT RAISE(ABORT, 'preregistered trial budget is exhausted'); END;
PRAGMA user_version=2;
"""
GOVERNANCE_TRIGGERS = {
    "trial_registration_update", "trial_registration_delete", "trial_assessment_update",
    "trial_assessment_delete", "trial_registration_budget",
}


def migrate_governance(conn):
    execute_schema(conn, GOVERNANCE_SCHEMA)


def _encode(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)


def preregister(conn, question_id, hypothesis, missing_rules_hash, regime_rules_hash, max_trials):
    record = PreregistrationRecord(question_id, hypothesis, missing_rules_hash, regime_rules_hash,
                                   max_trials, PARTICIPATION_RATIO)
    body = _encode(asdict(record))
    conn.execute("BEGIN IMMEDIATE")
    try:
        existing = conn.execute("SELECT contract_json FROM trial_registrations WHERE question_id=?", (question_id,)).fetchone()
        if existing is not None:
            if existing[0] != body:
                raise ValueError("preregistration cannot change")
        else:
            if conn.execute("SELECT 1 FROM trial_attempts WHERE question_id=?", (question_id,)).fetchone():
                raise ValueError("existing trial attempts prevent prospective preregistration")
            conn.execute("INSERT INTO trial_registrations(question_id,contract_json,registered_at) VALUES(?,?,?)",
                         (question_id, body, iso(now_utc())))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return record


def _centered(values, count):
    if len(values) != count or any(type(q) not in (int, Fraction) for q in values):
        raise ValueError("all trial returns must be exact and share the same timestamps")
    average = Fraction(sum(values), count)
    return tuple(Fraction(value) - average for value in values)


def effective_trial_count(ordered_returns, sample_size):
    """Trace-squared divided by squared Frobenius norm of the return correlation matrix."""
    centered = [_centered(values, sample_size) for values in ordered_returns if values is not None]
    variances = [sum(value * value for value in column) for column in centered]
    nonconstant = [(col, var) for col, var in zip(centered, variances, strict=True) if var]
    sum_squared = Fraction(len(ordered_returns))
    for i, (left, left_var) in enumerate(nonconstant):
        for right, right_var in nonconstant[i + 1:]:
            covariance = sum(a * b for a, b in zip(left, right, strict=True))
            sum_squared += 2 * covariance**2 / (left_var * right_var)
    return Fraction(len(ordered_returns)**2) / sum_squared


def assess_multiplicity(conn, question_id, timestamps, returns_by_attempt):
    canonical = tuple(iso(parse_ts(stamp)) for stamp in timestamps)
    if len(canonical) < 3 or canonical != tuple(sorted(set(canonical))):
        raise ValueError("multiplicity requires at least three unique, ordered common timestamps")
    conn.execute("BEGIN IMMEDIATE")
    try:
        registration = conn.execute("SELECT contract_json FROM trial_registrations WHERE question_id=?",
                                    (question_id,)).fetchone()
        if registration is None:
            raise ValueError("multiplicity requires prospective preregistration")
        attempts = tuple(attempt_id for (attempt_id,) in conn.execute(
            "SELECT attempt_id FROM trial_attempts WHERE question_id=? ORDER BY attempt_id", (question_id,),
        ))
        if not attempts or returns_by_attempt.keys() != set(attempts):
            raise ValueError("assessment must enumerate every committed trial attempt")
        returns = tuple(returns_by_attempt[key] for key in attempts)
        record = MultiplicityAssessmentRecord(
            PreregistrationRecord(**json.loads(registration[0])), attempts, digest(canonical),
            effective_trial_count(returns, len(canonical)),
        )
        receipt = {
            "schema": "multiplicity-assessment/1", "registration_sha256": digest(asdict(record.registration)),
            "attempt_ids": list(attempts), "total_trials": record.total_trials,
            "effective_trials": str(record.effective_trials), "returns_sha256": digest(returns),
            "common_sample_sha256": record.common_sample_sha256,
            "unobserved_attempts": [key for key in attempts if returns_by_attempt[key] is None],
        }
        identity = digest(receipt)
        conn.execute("INSERT INTO trial_multiplicity_assessments(assessment_sha256,question_id,receipt_json,assessed_at) "
                     "VALUES(?,?,?,?) ON CONFLICT(assessment_sha256) DO NOTHING",
                     (identity, question_id, _encode(receipt), iso(now_utc())))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return {**receipt, "assessment_sha256": identity}


def release_assessment(conn, question_id, assessment_sha256):
    """Resolve an assessment only while it still covers the complete committed trial set."""
    conn.execute("BEGIN")
    try:
        row = conn.execute("SELECT receipt_json FROM trial_multiplicity_assessments WHERE "
                           "question_id=? AND assessment_sha256=?", (question_id, assessment_sha256)).fetchone()
        if row is None:
            raise ValueError("unknown trial multiplicity assessment")
        receipt = json.loads(row[0])
        attempts = [key for (key,) in conn.execute("SELECT attempt_id FROM trial_attempts WHERE question_id=? "
                                                 "ORDER BY attempt_id", (question_id,))]
        if digest(receipt) != assessment_sha256 or receipt["attempt_ids"] != attempts:
            raise ValueError("multiplicity assessment is stale or invalid")
        return {**receipt, "assessment_sha256": assessment_sha256}
    finally:
        conn.rollback()
