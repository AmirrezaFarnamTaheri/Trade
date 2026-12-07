"""C2/C3: one append contract per journal, and a restart that cannot write a slot twice."""

import json
import threading
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from gym.services.forward import leader_forward_journal
from gym.services.forward.io_utils import (
    CommitOutcome,
    commit_journal_record,
    read_journal_head,
    read_jsonl_records,
)


@dataclass(frozen=True)
class _Entry:
    as_of: str
    symbol: str


NOW = datetime(2026, 12, 6, tzinfo=UTC)


def lines(path: Path) -> int:
    return len(read_jsonl_records(path)[0])


def test_a_restart_after_append_does_not_write_the_slot_twice(tmp_path):
    """The restart case the register asks for before retiring an unlocked writer."""
    journal = tmp_path / "journal.jsonl"
    record = {"slot_key": "2026-12-06", "nets": {"BTCUSDT": "0.10"}}

    assert commit_journal_record(journal, record).outcome is CommitOutcome.APPENDED
    head_before = read_journal_head(journal)
    assert lines(journal) == 1

    # A fresh reader (a restart) replays the identical slot: no second effect.
    replay = commit_journal_record(journal, record)
    assert replay.outcome is CommitOutcome.IDENTICAL_REPLAY
    assert lines(journal) == 1
    assert read_journal_head(journal) == head_before

    # The same slot with a different payload is a conflict, not a silent overwrite.
    conflict = commit_journal_record(journal, {"slot_key": "2026-12-06", "nets": {"BTCUSDT": "0.99"}})
    assert conflict.outcome is CommitOutcome.CONFLICT_DIFFERENT_PAYLOAD
    assert conflict.conflict_slot_key == "2026-12-06"
    assert lines(journal) == 1

    # A successor that expected an obsolete head is told so instead of forking the journal.
    stale = commit_journal_record(journal, {"slot_key": "2026-12-07"}, expected_head="not-the-head")
    assert stale.outcome is CommitOutcome.STALE_PREDECESSOR
    assert lines(journal) == 1


def test_the_leader_entry_is_written_once_when_two_writers_race(tmp_path, monkeypatch):
    """The unlocked writer double-wrote in this window; the lock closes it."""
    journal = tmp_path / "mix-journal-v2.jsonl"
    entry = _Entry(as_of=FOURTH, symbol="BTCUSDT")

    def racy_append(path: Path, item) -> bool:
        payload = asdict(item)
        key = (str(payload["as_of"])[:10], payload["symbol"])
        if key in existing_keys(path):
            return False
        time.sleep(0.15)  # the decision-to-append window the unlocked version left open
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, sort_keys=True) + "\n")
        return True

    monkeypatch.setattr(leader_forward_journal, "append_mix_journal_v2", racy_append)
    results: list[bool] = []

    def run() -> None:
        results.append(leader_forward_journal.append_leader_entry(journal, entry))

    threads = [threading.Thread(target=run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(results) == [False, True], "exactly one writer wins the slot"
    assert lines(journal) == 1


def test_the_leader_append_still_skips_an_existing_day_symbol(tmp_path):
    journal = tmp_path / "mix-journal-v2.jsonl"
    first = _Entry(as_of=FOURTH, symbol="ETHUSDT")

    assert leader_forward_journal.append_leader_entry(journal, first) is True
    assert leader_forward_journal.append_leader_entry(journal, first) is False
    assert lines(journal) == 1


def test_the_champion_v1_journal_uses_the_one_commit_contract():
    """The retired writer must not be reachable from the module that used it."""
    from gym.services.forward import champion_forward_journal

    assert not hasattr(champion_forward_journal, "append_jsonl_locked")
    assert champion_forward_journal.commit_journal_record is commit_journal_record


def existing_keys(path: Path) -> set[tuple[str, str]]:
    if not path.is_file():
        return set()
    return {
        (str(item.get("as_of") or "")[:10], str(item.get("symbol") or ""))
        for item in (json.loads(raw) for raw in path.read_text(encoding="utf-8").splitlines() if raw.strip())
    }


FOURTH = "2026-12-06T00:00:00+00:00"
