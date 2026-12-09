"""Claim causality and age must follow elapsed UTC time, including a DST fold."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from gym.domain.accounting.double_entry_ledger import FinancialEnvironment, LedgerScope
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.services.claims.assessment import assess_claim_exposure
from gym.services.claims.contracts import (
    ClaimRegistry,
    DependencyNode,
    Holding,
    RecordValidity,
    VersionRef,
)
from gym.services.claims.registry import validity_issues, version_issues

ZONE = ZoneInfo("Europe/Amsterdam")
FIRST = datetime(2026, 10, 25, 2, 30, tzinfo=ZONE, fold=0)
SECOND = datetime(2026, 10, 25, 2, 30, tzinfo=ZONE, fold=1)
BEFORE = FIRST.astimezone(UTC) - timedelta(hours=1)
AFTER = SECOND.astimezone(UTC) + timedelta(hours=1)
SCOPE = LedgerScope(FinancialEnvironment.PAPER, "venue", "account")
REGISTRY = ClaimRegistry("registry", 1, "owner", SCOPE, (), (), (), (), ())


def assess(observed, as_of, consumed_at):
    holding = Holding("holding", "economic", "owner", SCOPE, None, AssetScaleSpec("USD", 0), 100,
                      None, None, observed, "snapshot")
    return assess_claim_exposure(REGISTRY, (holding,), (), as_of=as_of, consumed_at=consumed_at,
                                 max_balance_age_seconds=1800)


def test_valid_window_spanning_repeated_hour():
    row = RecordValidity(BEFORE, FIRST, SECOND, AFTER, "evidence")
    assert row.effective_until - row.effective_from == timedelta(hours=1)


def test_future_record_is_not_known_or_effective_at_first_fold():
    row = RecordValidity(SECOND, SECOND, AFTER, AFTER, "evidence")
    reasons = validity_issues(row, {"evidence": None}, as_of=FIRST, consumed_at=FIRST)
    assert {"RECORD_NOT_KNOWN_AT_CUTOFF", "RECORD_NOT_YET_EFFECTIVE"} <= reasons


def test_record_does_not_expire_until_actual_second_fold():
    row = RecordValidity(BEFORE, BEFORE, SECOND, SECOND, "evidence")
    assert validity_issues(row, {"evidence": None}, as_of=FIRST, consumed_at=FIRST) == set()


def test_cutoff_cannot_follow_consumption_even_at_same_wall_time():
    with pytest.raises(ValueError, match="cutoff"):
        assess(FIRST, SECOND, FIRST)


def test_future_version_does_not_create_spurious_concurrent_version():
    old = DependencyNode(VersionRef("dep", 1), "ISSUER", "DECLARED_COMPLETE", (),
                         RecordValidity(BEFORE, BEFORE, AFTER, AFTER, "evidence"))
    new = DependencyNode(VersionRef("dep", 2), "ISSUER", "DECLARED_COMPLETE", (),
                         RecordValidity(SECOND, SECOND, AFTER, AFTER, "evidence"))
    assert version_issues(old, {old.ref: old, new.ref: new}, as_of=FIRST, consumed_at=FIRST) == set()


def test_balance_age_counts_elapsed_hour_not_repeated_wall_time():
    assert "BALANCE_STALE_AT_CONSUMPTION" in assess(FIRST, SECOND, SECOND)["holdings"][0]["issues"]


def test_future_balance_cannot_enter_earlier_cutoff():
    assert "BALANCE_NOT_KNOWN_AT_CUTOFF" in assess(SECOND, FIRST, FIRST)["holdings"][0]["issues"]
