"""Shared atomic file, JSONL, and SQLite snapshot IO utilities for experiment and journal runners."""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from ...adapters.snapshot_io import read_jsonl_records as read_jsonl_records
from ...adapters.snapshot_io import readonly_snapshot as readonly_snapshot
from .._journal_lock import append_jsonl, journal_lock

_SEMANTIC_OPERATIONAL_FILES = (
    "services/forward/admm_helpers.py",
    "services/forward/champion_forward_journal.py",
    "services/forward/champion_forward_scorer.py",
    "services/forward/champion_v2_journal.py",
    "services/forward/gru_engine.py",
    "services/forward/io_utils.py",
    "services/forward/leader_forward_journal.py",
)


def semantic_engine_digest() -> str:
    """Hash only domain/ and operational execution-journal files so unrelated UI/script edits do not cause cohort drift."""
    root = Path(__file__).resolve().parents[2]
    h = hashlib.sha256()
    paths = sorted(p for p in (root / "domain").rglob("*.py") if "__pycache__" not in p.parts)
    for rel in _SEMANTIC_OPERATIONAL_FILES:
        p = root / rel
        if p.is_file():
            paths.append(p)
    for p in paths:
        h.update(p.relative_to(root).as_posix().encode("utf-8"))
        h.update(b"\0")
        h.update(p.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def write_text_atomic(path: Path, text: str) -> None:
    """Atomically write UTF-8 text via temp file + fsync + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
    with tmp.open("w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def write_json_atomic(path: Path, payload: dict) -> None:
    """Atomically write pretty-printed JSON so readers never see partial writes."""
    write_text_atomic(path, json.dumps(payload, indent=2, sort_keys=True) + "\n")




def append_jsonl_locked(journal_path: Path, record: dict, *, timeout_s: float = 15.0) -> bool:
    """Append one JSONL record under an OS-released lock with atomic slot_key deduplication.

    Returns True if appended, False if an identical slot_key already existed in the journal.
    """
    with journal_lock(journal_path, timeout=timeout_s):
        slot_key = record.get("slot_key")
        if slot_key is not None and journal_path.is_file():
            existing, _ = read_jsonl_records(journal_path)
            if any(r.get("slot_key") == slot_key for r in existing):
                return False
        if journal_path.is_file() and journal_path.stat().st_size > 0:
            with journal_path.open("rb+") as fh:
                fh.seek(-1, os.SEEK_END)
                if fh.read(1) != b"\n":
                    fh.seek(0, os.SEEK_END)
                    fh.write(b"\n")
                    fh.flush()
                    os.fsync(fh.fileno())
        append_jsonl(journal_path, json.dumps(record, sort_keys=True))
        return True


class CommitOutcome(StrEnum):
    """Explicit outcome of one journal commit attempt (never inferred from absence of an exception)."""

    APPENDED = "APPENDED"
    IDENTICAL_REPLAY = "IDENTICAL_REPLAY"
    CONFLICT_DIFFERENT_PAYLOAD = "CONFLICT_DIFFERENT_PAYLOAD"
    STALE_PREDECESSOR = "STALE_PREDECESSOR"
    LOCK_TIMEOUT = "LOCK_TIMEOUT"


@dataclass(frozen=True, slots=True)
class CommitReceipt:
    outcome: CommitOutcome
    slot_key: str
    head_slot_key: str | None
    predecessor_slot_key: str | None
    record_sha256: str
    appended: int = 0
    conflict_slot_key: str | None = None


def canonical_record_sha256(record: dict) -> str:
    """Digest one record's canonical payload so a replay is distinguishable from a different write."""
    return hashlib.sha256(
        json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def read_journal_head(journal_path: Path) -> str | None:
    """Current predecessor slot key for an expected-head commit, or None for an empty journal."""
    if not journal_path.is_file():
        return None
    rows, _ = read_jsonl_records(journal_path)
    for row in reversed(rows):
        if row.get("slot_key"):
            return str(row["slot_key"])
    return None


def _append_records(journal_path: Path, records: list[dict]) -> None:
    if journal_path.is_file() and journal_path.stat().st_size > 0:
        with journal_path.open("rb+") as fh:
            fh.seek(-1, os.SEEK_END)
            if fh.read(1) != b"\n":
                fh.seek(0, os.SEEK_END)
                fh.write(b"\n")
                fh.flush()
                os.fsync(fh.fileno())
    for record in records:
        append_jsonl(journal_path, json.dumps(record, sort_keys=True))


_ANY_HEAD = object()


def commit_journal_records(
    journal_path: Path,
    records: list[dict] | tuple[dict, ...],
    *,
    expected_head: str | None | object = _ANY_HEAD,
    timeout_s: float = 15.0,
) -> CommitReceipt:
    """Commit logically related records once, reporting replay, conflict and stale-head outcomes.

    One lock covers the whole read-decide-append cycle. An identical replay of an already committed
    slot returns ``IDENTICAL_REPLAY`` without a second effect; a different payload in an occupied
    slot returns ``CONFLICT_DIFFERENT_PAYLOAD``; a successor computed from an obsolete predecessor
    returns ``STALE_PREDECESSOR`` so the caller recomputes from the new head.
    """
    batch = list(records)
    if not batch:
        raise ValueError("a journal commit requires at least one record")
    slots = [record.get("slot_key") for record in batch]
    if any(not isinstance(slot, str) or not slot for slot in slots):
        raise ValueError("every committed record requires a slot_key")
    if len(set(slots)) != len(slots):
        raise ValueError("a single commit cannot repeat a slot_key")
    first_slot = str(slots[0])
    last_slot = str(slots[-1])
    digest = canonical_record_sha256(batch[-1])
    try:
        with journal_lock(journal_path, timeout=timeout_s):
            rows, _ = read_jsonl_records(journal_path) if journal_path.is_file() else ([], 0)
            ordered_slots = [str(row["slot_key"]) for row in rows if row.get("slot_key")]
            head = ordered_slots[-1] if ordered_slots else None
            existing = {
                str(row["slot_key"]): canonical_record_sha256(row)
                for row in rows
                if row.get("slot_key")
            }
            for record, slot in zip(batch, slots, strict=True):
                if slot in existing and existing[slot] != canonical_record_sha256(record):
                    return CommitReceipt(
                        outcome=CommitOutcome.CONFLICT_DIFFERENT_PAYLOAD,
                        slot_key=first_slot,
                        head_slot_key=head,
                        predecessor_slot_key=head,
                        record_sha256=digest,
                        conflict_slot_key=slot,
                    )
            committed = sum(slot in existing for slot in slots)
            if committed == len(batch):
                start = ordered_slots.index(first_slot)
                if ordered_slots[start:start + committed] != slots:
                    return CommitReceipt(
                        CommitOutcome.CONFLICT_DIFFERENT_PAYLOAD, first_slot, head, head, digest,
                        conflict_slot_key=first_slot,
                    )
                return CommitReceipt(CommitOutcome.IDENTICAL_REPLAY, last_slot, head, head, digest)
            # A crash can leave a matching prefix at the head. Only that prefix can be resumed.
            if committed and ordered_slots[-committed:] != slots[:committed]:
                return CommitReceipt(
                    CommitOutcome.CONFLICT_DIFFERENT_PAYLOAD, first_slot, head, head, digest,
                    conflict_slot_key=next(slot for slot in slots if slot in existing),
                )
            predecessor = ordered_slots[-committed - 1] if len(ordered_slots) > committed else None
            if expected_head is not _ANY_HEAD and expected_head != predecessor:
                return CommitReceipt(
                    outcome=CommitOutcome.STALE_PREDECESSOR,
                    slot_key=first_slot,
                    head_slot_key=head,
                    predecessor_slot_key=head,
                    record_sha256=digest,
                    conflict_slot_key=first_slot,
                )
            _append_records(journal_path, batch[committed:])
            return CommitReceipt(
                outcome=CommitOutcome.APPENDED,
                slot_key=last_slot,
                head_slot_key=last_slot,
                predecessor_slot_key=predecessor,
                record_sha256=digest,
                appended=len(batch) - committed,
            )
    except TimeoutError:
        return CommitReceipt(
            outcome=CommitOutcome.LOCK_TIMEOUT,
            slot_key=first_slot,
            head_slot_key=None,
            predecessor_slot_key=None,
            record_sha256=digest,
        )


def commit_journal_record(
    journal_path: Path,
    record: dict,
    *,
    expected_head: str | None | object = _ANY_HEAD,
    timeout_s: float = 15.0,
) -> CommitReceipt:
    """Commit one record with an expected predecessor and an explicit outcome."""
    return commit_journal_records(
        journal_path, [record], expected_head=expected_head, timeout_s=timeout_s
    )
