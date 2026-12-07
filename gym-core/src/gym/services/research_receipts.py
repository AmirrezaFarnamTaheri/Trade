"""Durable registration receipts linking a registry entry to its counted attempts (C1).

A single evaluation commits its registration before it records the attempt. A crash between the two
stores would otherwise leave a registered evaluation with no counted attempt (an under-counted
denominator) or an attempt with no registration. The receipt is written first, finalized last, and a
restart reconciles anything left pending.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from ..adapters.atomic_text import write_text as write_text_atomic


class ReceiptState(StrEnum):
    PENDING = "PENDING"
    FINALIZED = "FINALIZED"
    FAILED = "FAILED"


# A single evaluation and a matched comparison count their attempts in different stores. A receipt
# reconciled against the wrong store would report a healthy registration as a dangling attempt, so
# every receipt names the flow that opened it.
RECEIPT_KINDS = ("evaluation", "comparison")


def _kind(value: object) -> str:
    if value not in RECEIPT_KINDS:
        raise ValueError(f"unsupported receipt kind {value!r}")
    return str(value)


@dataclass(frozen=True, slots=True)
class RegistrationReceipt:
    evaluation_id: str
    state: ReceiptState
    registered_at: str
    attempts_recorded: int
    updated_at: str
    reason: str | None = None
    kind: str = "evaluation"

    def __post_init__(self) -> None:
        _kind(self.kind)

    def to_json(self) -> dict:
        return {
            "schema": "research-registration-receipt/1",
            "evaluation_id": self.evaluation_id,
            "kind": self.kind,
            "state": self.state.value,
            "registered_at": self.registered_at,
            "attempts_recorded": self.attempts_recorded,
            "updated_at": self.updated_at,
            "reason": self.reason,
        }

    @classmethod
    def from_json(cls, body: dict) -> RegistrationReceipt:
        return cls(
            evaluation_id=str(body["evaluation_id"]),
            state=ReceiptState(body["state"]),
            registered_at=str(body["registered_at"]),
            attempts_recorded=int(body["attempts_recorded"]),
            updated_at=str(body["updated_at"]),
            reason=body.get("reason"),
            kind=_kind(body.get("kind", "evaluation")),
        )

def _receipt_dir(root: Path) -> Path:
    return Path(root) / "research-receipts"


def receipt_path(root: Path, evaluation_id: str) -> Path:
    if not evaluation_id or "/" in evaluation_id or "\\" in evaluation_id:
        raise ValueError("invalid evaluation id for a receipt path")
    return _receipt_dir(root) / f"{evaluation_id}.json"


def write_receipt(root: Path, receipt: RegistrationReceipt) -> Path:
    path = receipt_path(root, receipt.evaluation_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, json.dumps(receipt.to_json(), indent=2, sort_keys=True) + "\n")
    return path


def read_receipt(root: Path, evaluation_id: str) -> RegistrationReceipt | None:
    path = receipt_path(root, evaluation_id)
    if not path.is_file():
        return None
    return RegistrationReceipt.from_json(json.loads(path.read_text(encoding="utf-8")))


def pending_receipts(root: Path, *, kind: str | None = None) -> tuple[RegistrationReceipt, ...]:
    directory = _receipt_dir(root)
    if not directory.is_dir():
        return ()
    wanted = None if kind is None else _kind(kind)
    out: list[RegistrationReceipt] = []
    for path in sorted(directory.glob("*.json")):
        try:
            receipt = RegistrationReceipt.from_json(json.loads(path.read_text(encoding="utf-8")))
        except (ValueError, KeyError, json.JSONDecodeError):
            continue
        if wanted is not None and receipt.kind != wanted:
            continue
        if receipt.state is ReceiptState.PENDING:
            out.append(receipt)
    return tuple(out)


def begin_registration(root: Path, evaluation_id: str, *, at: datetime | None = None,
                       kind: str = "evaluation") -> RegistrationReceipt:
    """Open a pending receipt before the registration or attempt writes begin (idempotent on retry)."""
    kind = _kind(kind)
    existing = read_receipt(root, evaluation_id)
    if existing is not None:
        if existing.kind != kind:
            raise ValueError("a receipt cannot change the flow that opened it")
        return existing
    stamp = (at or datetime.now(UTC)).isoformat()
    receipt = RegistrationReceipt(
        evaluation_id=evaluation_id,
        state=ReceiptState.PENDING,
        registered_at=stamp,
        attempts_recorded=0,
        updated_at=stamp,
        kind=kind,
    )
    write_receipt(root, receipt)
    return receipt


def finalize_registration(
    root: Path,
    evaluation_id: str,
    *,
    attempts: int,
    at: datetime | None = None,
) -> RegistrationReceipt:
    stamp = (at or datetime.now(UTC)).isoformat()
    prior = read_receipt(root, evaluation_id)
    if prior is None:
        raise ValueError("a receipt must be opened before it can be finalized")
    receipt = RegistrationReceipt(
        evaluation_id=evaluation_id,
        state=ReceiptState.FINALIZED,
        registered_at=prior.registered_at,
        attempts_recorded=attempts,
        updated_at=stamp,
        reason=None,
        kind=prior.kind,
    )
    write_receipt(root, receipt)
    return receipt


def fail_registration(root: Path, evaluation_id: str, reason: str, *, at: datetime | None = None) -> RegistrationReceipt:
    stamp = (at or datetime.now(UTC)).isoformat()
    prior = read_receipt(root, evaluation_id)
    receipt = RegistrationReceipt(
        evaluation_id=evaluation_id,
        state=ReceiptState.FAILED,
        registered_at=prior.registered_at if prior else stamp,
        attempts_recorded=prior.attempts_recorded if prior else 0,
        updated_at=stamp,
        reason=reason,
        kind=prior.kind if prior else "evaluation",
    )
    write_receipt(root, receipt)
    return receipt


def reconcile_receipt(
    root: Path,
    receipt: RegistrationReceipt,
    *,
    has_registration: Callable[[str], bool],
    has_attempt: Callable[[str], bool],
    record_attempt: Callable[[str], None],
    attempts: int = 1,
) -> RegistrationReceipt:
    """Converge one pending receipt to a finalized or failed state after a restart.

    A registration without its attempt re-records the attempt (the ledger is idempotent by attempt
    id). An attempt without its registration cannot be attributed and is reported as failed.
    """
    if receipt.state is not ReceiptState.PENDING:
        return receipt
    evaluation_id = receipt.evaluation_id
    if not has_registration(evaluation_id):
        return fail_registration(root, evaluation_id, "DANGLING_ATTEMPT_WITHOUT_REGISTRATION")
    if not has_attempt(evaluation_id):
        try:
            record_attempt(evaluation_id)
        except Exception as error:  # noqa: BLE001 - the receipt records the operational failure
            return fail_registration(root, evaluation_id, f"ATTEMPT_RECORD_FAILED:{type(error).__name__}")
    return finalize_registration(root, evaluation_id, attempts=attempts)


def reconcile_receipts(
    root: Path,
    *,
    has_registration: Callable[[str], bool],
    has_attempt: Callable[[str], bool],
    record_attempt: Callable[[str], None],
    attempts: int = 1,
    evaluation_id: str | None = None,
    kind: str | None = None,
) -> tuple[RegistrationReceipt, ...]:
    """Reconcile all pending receipts or inspect and reconcile one named receipt.

    A ``kind`` restricts the pass to one flow. Both flows share one receipt directory, so without
    it a comparison receipt would be converged against the single-evaluation attempt store.
    """
    if evaluation_id is None:
        receipts = pending_receipts(root, kind=kind)
    else:
        receipt = read_receipt(root, evaluation_id)
        wanted = None if kind is None else _kind(kind)
        receipts = (receipt,) if receipt is not None and (wanted is None or receipt.kind == wanted) else ()
    return tuple(
        reconcile_receipt(
            root,
            receipt,
            has_registration=has_registration,
            has_attempt=has_attempt,
            record_attempt=record_attempt,
            attempts=attempts,
        )
        for receipt in receipts
    )


def iter_receipts(root: Path) -> Iterator[RegistrationReceipt]:
    directory = _receipt_dir(root)
    if not directory.is_dir():
        return
    for path in sorted(directory.glob("*.json")):
        try:
            yield RegistrationReceipt.from_json(json.loads(path.read_text(encoding="utf-8")))
        except (ValueError, KeyError, json.JSONDecodeError):
            continue
