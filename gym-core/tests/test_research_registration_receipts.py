"""Recoverable registration receipts (C1): pending, finalized and reconciled crash states."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from gym.services.research_receipts import (
    ReceiptState,
    begin_registration,
    fail_registration,
    finalize_registration,
    iter_receipts,
    pending_receipts,
    read_receipt,
    receipt_path,
    reconcile_receipt,
    reconcile_receipts,
)

AT = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
KEY = "a" * 64


def test_a_receipt_opens_pending_and_finalizes_with_the_counted_attempt(tmp_path: Path):
    opened = begin_registration(tmp_path, KEY, at=AT)
    assert opened.state is ReceiptState.PENDING and opened.attempts_recorded == 0
    assert receipt_path(tmp_path, KEY).is_file()
    assert pending_receipts(tmp_path) == (opened,)

    final = finalize_registration(tmp_path, KEY, attempts=1, at=AT)
    assert final.state is ReceiptState.FINALIZED and final.attempts_recorded == 1
    assert final.registered_at == opened.registered_at
    assert pending_receipts(tmp_path) == ()
    assert read_receipt(tmp_path, KEY) == final


def test_begin_is_idempotent_so_a_retry_never_resets_the_receipt(tmp_path: Path):
    begin_registration(tmp_path, KEY, at=AT)
    finalize_registration(tmp_path, KEY, attempts=1, at=AT)

    again = begin_registration(tmp_path, KEY, at=AT)
    assert again.state is ReceiptState.FINALIZED and again.attempts_recorded == 1


def test_a_crash_after_the_registration_write_recovers_the_missing_attempt(tmp_path: Path):
    begin_registration(tmp_path, KEY, at=AT)
    recorded: list[str] = []

    reconciled = reconcile_receipt(
        tmp_path,
        read_receipt(tmp_path, KEY),
        has_registration=lambda key: True,
        has_attempt=lambda key: False,
        record_attempt=recorded.append,
    )

    assert recorded == [KEY]
    assert reconciled.state is ReceiptState.FINALIZED and reconciled.attempts_recorded == 1


def test_a_pending_receipt_without_its_registration_is_a_visible_failure(tmp_path: Path):
    begin_registration(tmp_path, KEY, at=AT)

    reconciled = reconcile_receipts(
        tmp_path,
        has_registration=lambda key: False,
        has_attempt=lambda key: False,
        record_attempt=lambda key: pytest.fail("an attempt cannot be recorded without a registration"),
    )

    assert len(reconciled) == 1
    assert reconciled[0].state is ReceiptState.FAILED
    assert reconciled[0].reason == "DANGLING_ATTEMPT_WITHOUT_REGISTRATION"


def test_a_failing_attempt_write_is_recorded_rather_than_retried_forever(tmp_path: Path):
    begin_registration(tmp_path, KEY, at=AT)

    def explode(key: str) -> None:
        raise RuntimeError("ledger unavailable")

    reconciled = reconcile_receipt(
        tmp_path,
        read_receipt(tmp_path, KEY),
        has_registration=lambda key: True,
        has_attempt=lambda key: False,
        record_attempt=explode,
    )
    assert reconciled.state is ReceiptState.FAILED
    assert reconciled.reason == "ATTEMPT_RECORD_FAILED:RuntimeError"


def test_receipts_survive_a_second_open_and_reject_unusable_ids(tmp_path: Path):
    begin_registration(tmp_path, KEY, at=AT)
    finalize_registration(tmp_path, KEY, attempts=2, at=AT)
    assert [r.evaluation_id for r in iter_receipts(tmp_path)] == [KEY]

    with pytest.raises(ValueError):
        receipt_path(tmp_path, "../escape")
    with pytest.raises(ValueError):
        finalize_registration(tmp_path, "b" * 64, attempts=1, at=AT)

    failed = fail_registration(tmp_path, "c" * 64, "BUDGET_EXCEEDED", at=AT)
    assert failed.state is ReceiptState.FAILED and failed.reason == "BUDGET_EXCEEDED"
