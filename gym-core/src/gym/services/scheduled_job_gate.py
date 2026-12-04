"""Scheduler contract for the paper cohort (C4).

An external trigger (Windows Scheduler) only starts the job. What the job owes is a decision about its
inputs: wait for the required receipt until the declared cutoff, then either decide or record a missed
slot with a reason. An interrupted job resumes from its durable command identity, and a rule edit must
name the revision it was computed against.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from .forward.io_utils import journal_lock, write_json_atomic

STALE_RULE_VERSION = "STALE_RULE_VERSION"
INPUT_UNAVAILABLE = "REQUIRED_INPUT_NOT_RECEIVED_BY_CUTOFF"


class SlotState(StrEnum):
    READY = "READY"
    WAITING = "WAITING"
    MISSED = "MISSED"
    BLOCKED = "BLOCKED"


@dataclass(frozen=True, slots=True)
class InputReceipt:
    slot_key: str
    received_at: datetime
    digest: str


@dataclass(frozen=True, slots=True)
class SlotOutcome:
    slot_key: str
    state: SlotState
    decided_at: datetime
    waited_seconds: float
    reason: str | None = None
    receipt: InputReceipt | None = None

    @property
    def may_decide(self) -> bool:
        return self.state is SlotState.READY

    def record(self) -> dict:
        return {
            "slot_key": self.slot_key,
            "state": self.state.value,
            "decided_at": self.decided_at.isoformat(),
            "waited_seconds": self.waited_seconds,
            "reason": self.reason,
            "receipt_sha256": None if self.receipt is None else self.receipt.digest,
        }


def await_required_input(
    *,
    slot_key: str,
    cutoff: datetime,
    poll: Callable[[], InputReceipt | None],
    clock: Callable[[], datetime],
    sleeper: Callable[[float], None] = lambda _seconds: None,
    interval_seconds: float = 30.0,
    max_wait_seconds: float = 1_800.0,
) -> SlotOutcome:
    """Wait for the required input until the cutoff, then decide or record a missed slot."""
    started = clock()
    waited = 0.0
    while True:
        receipt = poll()
        now = clock()
        waited = (now - started).total_seconds()
        if receipt is not None:
            if receipt.slot_key != slot_key:
                return SlotOutcome(slot_key, SlotState.BLOCKED, now, waited, "RECEIPT_SLOT_MISMATCH")
            if receipt.received_at <= cutoff:
                if receipt.received_at > now:
                    return SlotOutcome(slot_key, SlotState.BLOCKED, now, waited, "RECEIPT_IN_FUTURE")
                return SlotOutcome(slot_key, SlotState.READY, now, waited, None, receipt)
            return SlotOutcome(slot_key, SlotState.MISSED, now, waited, INPUT_UNAVAILABLE, receipt)
        if now >= cutoff:
            return SlotOutcome(slot_key, SlotState.MISSED, now, waited, INPUT_UNAVAILABLE)
        if waited >= max_wait_seconds:
            return SlotOutcome(slot_key, SlotState.BLOCKED, now, waited, "WAIT_BUDGET_EXHAUSTED")
        sleeper(min(interval_seconds, max(0.0, (cutoff - now).total_seconds())))
        if clock() <= now:
            # A sleeper that does not advance the clock would spin forever; fail closed instead.
            return SlotOutcome(slot_key, SlotState.BLOCKED, now, waited, "CLOCK_DID_NOT_ADVANCE")


@dataclass(frozen=True, slots=True)
class RuleChange:
    policy_id: str
    expected_version: int
    next_version: int


def apply_rule_change(*, current_version: int, change: RuleChange) -> int:
    """Apply a rule edit only when it names the revision it was computed against."""
    if change.expected_version != current_version:
        raise ValueError(f"{STALE_RULE_VERSION}:{change.expected_version}!={current_version}")
    if change.next_version <= current_version:
        raise ValueError("a rule change must advance the revision")
    return change.next_version


def delivery_digest(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


class JobResults:
    """Persist completed results when a path is supplied. Callbacks must resume by effect ID."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self._results: dict[str, dict] = {}

    def _read(self) -> dict[str, dict]:
        if self.path is None:
            return self._results
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}

    def _deliver(self, command_id: str, run: Callable[[], dict]) -> tuple[dict, bool]:
        results = self._read()
        existing = results.get(command_id)
        if existing is not None:
            return json.loads(json.dumps(existing)), False
        payload = json.loads(json.dumps(run(), allow_nan=False))
        results[command_id] = payload
        if self.path is not None:
            write_json_atomic(self.path, results)
        else:
            self._results = results
        return json.loads(json.dumps(payload)), True

    def deliver(self, command_id: str, run: Callable[[], dict]) -> tuple[dict, bool]:
        """Return the stored result or resume an interrupted command and record its result."""
        if self.path is None:
            return self._deliver(command_id, run)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with journal_lock(self.path):
            return self._deliver(command_id, run)

    def result_digest(self, command_id: str) -> str | None:
        stored = self._read().get(command_id)
        return None if stored is None else delivery_digest(stored)

    def reconcile(self, command_id: str) -> str | None:
        """Which state a restart observes: 'UNRESOLVED' when nothing was committed under the id."""
        return "UNRESOLVED" if command_id not in self._read() else "DELIVERED"
