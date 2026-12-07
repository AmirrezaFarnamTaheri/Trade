"""C2: one durable slot result and one published generation, from every entry point.

The defect A1 recorded: the CLI stored `{slot: payload}` and published `latest.json`, while
`scripts/build_pilot_receipt.py --run` wrote a bare payload and published nothing — so a slot the
builder produced was invisible to the desk and not resumable by the CLI. These tests pin the single
writer, the monotonic publish guard and the desk read path.
"""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime

import scripts.build_pilot_receipt as builder
from gym.api.desk import _paper_operations
from gym.commands.paper_pilot import (
    _demo,
    publish_latest,
    run_receipt,
    store_slot_result,
)
from gym.services.scheduled_job_gate import JobResults

AT = datetime(2026, 12, 4, tzinfo=UTC)
SLOT = "2026-12-04"
LATER = "2026-12-05"


def cohort(tmp_path):
    return tmp_path / "data" / "paper-pilot"


def runs(tmp_path):
    return tmp_path / "data" / "live" / "runs"


def result_for(root, slot=SLOT):
    return run_receipt(root, _demo(slot, AT), AT)


def test_the_stored_envelope_is_what_the_cli_resumes(tmp_path):
    root = cohort(tmp_path) / "slots" / SLOT
    stored = store_slot_result(root, SLOT, result_for(root))
    on_disk = json.loads((root / "result.json").read_text(encoding="utf-8"))
    assert list(on_disk) == [SLOT], "the envelope is {slot: result}, not a bare payload"
    assert on_disk[SLOT] == stored

    def boom():
        raise AssertionError("a committed result must not be recomputed")

    assert JobResults(root / "result.json").deliver(SLOT, boom)[0] == stored


def test_a_conflicting_result_for_the_same_slot_does_not_replace_the_committed_one(tmp_path):
    root = cohort(tmp_path) / "slots" / SLOT
    first = store_slot_result(root, SLOT, result_for(root))
    before = (root / "result.json").read_bytes()
    conflicting = {**first, "status": "SOMETHING_ELSE"}
    assert store_slot_result(root, SLOT, conflicting) == first
    assert (root / "result.json").read_bytes() == before


def test_a_slot_produced_by_the_receipt_builder_is_visible_to_the_desk(tmp_path, monkeypatch):
    """This is the end-to-end form of the A1 defect."""
    payload = _demo(SLOT, AT)
    monkeypatch.setattr(builder, "build", lambda *args, **kwargs: payload)
    journal = tmp_path / "market.db"
    journal.touch()

    assert builder.main(["--db", str(journal), "--slot", SLOT,
                         "--data", str(tmp_path / "data"), "--fill-policy", "DETERMINISTIC_FIXTURE", "--run"]) == 0

    published = json.loads((cohort(tmp_path) / "latest.json").read_text(encoding="utf-8"))
    assert published["slot"] == SLOT
    assert published["statement"]["reconciliation_state"] == "RECONCILED"
    assert published["fill_policy_sha256"]

    projection = _paper_operations(runs(tmp_path))
    assert projection["state"] == "LIVE", "the desk must see the published generation"
    assert projection["slot"] == SLOT
    assert projection["job_status"] == "RECONCILED"
    assert projection["statement"]["nav_marked"] == published["statement"]["nav_marked"]
    assert projection["generation_published_at"] == published["statement"]["as_of"]


def test_the_cli_and_the_receipt_builder_publish_the_same_envelope(tmp_path, monkeypatch):
    payload = _demo(SLOT, AT)
    monkeypatch.setattr(builder, "build", lambda *args, **kwargs: payload)
    journal = tmp_path / "market.db"
    journal.touch()
    assert builder.main(["--db", str(journal), "--slot", SLOT,
                         "--data", str(tmp_path / "data"), "--fill-policy", "DETERMINISTIC_FIXTURE", "--run"]) == 0
    built = json.loads((cohort(tmp_path) / "latest.json").read_text(encoding="utf-8"))

    cli_root = tmp_path / "cli" / "slots" / SLOT
    cli = store_slot_result(cli_root, SLOT, run_receipt(cli_root, payload, AT))
    assert sorted(built) == sorted({**cli, "slot": SLOT}), "both entry points write the same fields"


def test_an_older_slot_never_overwrites_a_newer_publication(tmp_path):
    place = cohort(tmp_path)
    older = {"status": "RECONCILED", "statement": {"as_of": "2026-12-04T00:00:00Z"}}
    newer = {"status": "RECONCILED", "statement": {"as_of": "2026-12-05T00:00:00Z"}}
    publish_latest(place, SLOT, older)
    publish_latest(place, LATER, newer)
    prior = publish_latest(place, SLOT, older)
    assert prior["slot"] == LATER, "a late rerun of an older slot must not regress the desk"
    on_disk = json.loads((place / "latest.json").read_text(encoding="utf-8"))
    assert on_disk["slot"] == LATER


def test_republishing_the_same_generation_leaves_the_file_untouched(tmp_path):
    place = cohort(tmp_path)
    result = {"status": "RECONCILED", "statement": {"as_of": "2026-12-04T00:00:00Z"}}
    publish_latest(place, SLOT, result)
    before = (place / "latest.json").read_bytes()
    publish_latest(place, SLOT, result)
    assert (place / "latest.json").read_bytes() == before


def test_the_desk_labels_a_missed_slot_without_inventing_a_generation(tmp_path):
    place = cohort(tmp_path)
    place.mkdir(parents=True)
    missed = {"state": "MISSED", "reason": "REQUIRED_INPUT_NOT_RECEIVED_BY_CUTOFF", "slot_key": SLOT}
    publish_latest(place, SLOT, missed)
    projection = _paper_operations(runs(tmp_path))
    assert projection["slot"] == SLOT
    assert projection["job_status"] == "MISSED"
    assert projection["statement"] is None, "a missed slot publishes no valuation"
def test_the_desk_reports_an_empty_paper_block_when_nothing_was_published(tmp_path):
    projection = _paper_operations(runs(tmp_path))
    assert projection["state"] == "NO_MARKET_GENERATION"
    assert projection["slot"] is None
    assert projection["job_status"] is None


def test_a_published_fill_reason_is_carried_through_to_the_desk(tmp_path, monkeypatch):
    payload = _demo(SLOT, AT)
    monkeypatch.setattr(builder, "build", lambda *args, **kwargs: payload)
    journal = tmp_path / "market.db"
    journal.touch()
    assert builder.main(["--db", str(journal), "--slot", SLOT,
                         "--data", str(tmp_path / "data"), "--fill-policy", "DETERMINISTIC_FIXTURE", "--run"]) == 0
    published = json.loads((cohort(tmp_path) / "latest.json").read_text(encoding="utf-8"))
    assert published["orders"][0]["unfilled_quanta"] == 100_000_000
    assert published["statement"]["liquidation_state"] in {"COMPLETE", "PARTIAL"}
    with closing(sqlite3.connect(cohort(tmp_path) / "slots" / SLOT / "ledger.sqlite3")) as con:
        (count,) = con.execute("SELECT count(*) FROM ledger_transactions").fetchone()
    assert count >= 3, "the published generation rests on committed ledger transactions"
