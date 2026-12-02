import sqlite3
from datetime import timedelta

import pytest

from gym.domain.model import iso
from gym.services.trial_governance import build_release_bundle
from gym.services.trial_ledger import TrialLedger
from tests.support import START


def question():
    return dict(symbol="BTCUSDT", start=START, end=START + timedelta(days=5), hypothesis="Prospective exact falsification")


def test_trial_group_rolls_back_on_budget_exhaustion_and_retries_cleanly(tmp_path):
    with TrialLedger(tmp_path) as ledger:
        ledger.preregister(**question(), missing_rules_hash="a" * 64, regime_rules_hash="b" * 64, max_trials=2)
        ledger.record(**question(), source="compare", config_hash="first", attempt_id="already-recorded")
        with pytest.raises(sqlite3.IntegrityError, match="trial budget"):
            ledger.record_group(**question(), attempts=(("prospective", "second", "candidate-1"),
                                                        ("prospective", "third", "candidate-2")))
        assert ledger.count(**question()) == 1
        remaining = (("prospective", "replacement", "candidate-1"),)
        receipt, = ledger.record_group(**question(), attempts=remaining)
        assert receipt["trials"] == 2
        assert ledger.record_group(**question(), attempts=remaining) == (receipt,)


def test_preregistration_multiplicity_and_release_binds_all_attempts(tmp_path):
    with TrialLedger(tmp_path) as ledger:
        options = dict(missing_rules_hash="a" * 64, regime_rules_hash="b" * 64, max_trials=3)
        registration = ledger.preregister(**question(), **options)
        assert ledger.preregister(**question(), **options) == registration
        with pytest.raises(ValueError, match="cannot change"):
            ledger.preregister(**question(), **{**options, "max_trials": 4})
        for attempt in ("a", "b", "failed"):
            ledger.record(**question(), source="experiment", config_hash=attempt, attempt_id=attempt)
        assert ledger.count(**question()) == 3
        with pytest.raises(sqlite3.IntegrityError, match="budget"):
            ledger.record(**question(), source="experiment", config_hash="next", attempt_id="next")
        dates = [iso(START + timedelta(days=offset)) for offset in range(3)]
        observations = {"a": [1, 2, 3], "b": [-1, -2, -3], "failed": None}
        with pytest.raises(ValueError, match="every committed trial"):
            ledger.multiplicity(**question(), timestamps=dates, returns_by_attempt={"a": observations["a"]})
        receipt = ledger.multiplicity(**question(), timestamps=dates, returns_by_attempt=observations)
        assert receipt["effective_trials"] == "9/5"
        assert receipt["unobserved_attempts"] == ["failed"]
        assert receipt["total_trials"] == 3
        bound = ledger.release_assessment(registration.question_id, receipt["assessment_sha256"])
        assert bound == receipt
        bundle = build_release_bundle(
            evaluation_id="eval", family_id="family", code_commit_sha="code", engine_digest="engine",
            data_digest="data", family_attempts_total=3, sample_count=3, missing_count=1, pass_criterion={},
            verdict="NOT_ESTABLISHED", custodian="operator", independent_custody=False,
            multiplicity_receipt=bound, released_at=START,
        )
        assert bundle["multiplicity_assessment_sha256"] == receipt["assessment_sha256"]
        assert not bundle["funded_authority"]
    with TrialLedger(tmp_path) as reopened:
        assert reopened.release_assessment(registration.question_id, receipt["assessment_sha256"]) == receipt


def test_legacy_attempts_cannot_be_backdated_as_preregistered(tmp_path):
    with TrialLedger(tmp_path) as ledger:
        ledger.record(**question(), source="paper", config_hash="known", attempt_id="original")
        ledger.conn.execute("DROP TABLE trial_multiplicity_assessments")
        ledger.conn.execute("DROP TRIGGER trial_registration_budget")
        ledger.conn.execute("DROP TABLE trial_registrations")
        ledger.conn.execute("PRAGMA user_version=1")
    with TrialLedger(tmp_path) as migrated:
        assert migrated.count(**question()) == 1
        with pytest.raises(ValueError, match="existing trial attempts"):
            migrated.preregister(**question(), missing_rules_hash="a" * 64, regime_rules_hash="b" * 64, max_trials=5)
