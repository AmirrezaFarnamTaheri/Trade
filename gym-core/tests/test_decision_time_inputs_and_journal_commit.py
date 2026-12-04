"""Decision-time inputs (B1, B2) and journal commit outcomes (B3).

B1: a bar's scheduled close, the first archived receipt and the receipt of the selected revision are
three different clocks. B2: the model manifest decides whether a snapshot may drive a decision and
names the first unmet term. B3: one commit reports replay, conflict and stale-predecessor outcomes.
"""

import hashlib
import json
import threading
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from gym.adapters.candle_reader import (
    CandleObservation,
    load_candle_observations,
    observation_coverage,
)
from gym.adapters.store import MarketDB
from gym.domain.forecasts.model_manifest import (
    AdmissionReason,
    GapPolicy,
    ModelManifest,
    admissible_phase,
    admit_model_inputs,
)
from gym.domain.timeframe_panel import BarPoint, resample_hourly_to_bucket
from gym.services.forward.io_utils import (
    CommitOutcome,
    canonical_record_sha256,
    commit_journal_record,
    commit_journal_records,
    read_journal_head,
)
from tests.support import START

MODEL_BYTES = b'{"schema":"test-model/1"}'
SCHEMA = "b" * 64


def _candle(close: str, *, t: datetime | None = None, volume: str = "2") -> dict:
    stamp = START if t is None else t
    return {"t": stamp, **{k: Decimal(close) for k in "ohlc"}, "v": Decimal(volume)}


def _candle_db(tmp_path: Path, name: str) -> MarketDB:
    db = MarketDB(tmp_path / name)
    db.c.execute(
        "insert or replace into instruments(instrument_id,venue,symbol,base,quote,kind,names)"
        " values(?,?,?,?,?,?,?)",
        ("wallex:BTCUSDT", "wallex", "BTCUSDT", "BTC", "USDT", "SPOT", "{}"),
    )
    db.c.commit()
    return db


def _manifest(**overrides) -> ModelManifest:
    base = dict(
        model_sha256=hashlib.sha256(MODEL_BYTES).hexdigest(),
        feature_schema_sha256=SCHEMA,
        cadence_seconds=3_600,
        fit_cutoff_ts=START - timedelta(days=30),
        max_age_seconds=7_200,
        validity_interval_seconds=3_600,
    )
    return ModelManifest(**{**base, **overrides})


def test_a_late_first_receipt_is_not_earlier_knowledge(tmp_path):
    db = _candle_db(tmp_path, "late.db")
    try:
        db.upsert_candles("BTCUSDT", "1h", [_candle("100")], START + timedelta(hours=3))
        early = START + timedelta(hours=1, minutes=30)
        assert load_candle_observations(db.c, "BTCUSDT", "1h", decision_cut=early) == []

        (bar,) = load_candle_observations(db.c, "BTCUSDT", "1h", decision_cut=START + timedelta(hours=3))
        assert bar.ts_start == START
        assert bar.ts_avail == START + timedelta(hours=1), "availability stays the scheduled bar close"
        assert bar.first_received_at == START + timedelta(hours=3), "the first receipt is its own clock"
        assert bar.revision_received_at == START + timedelta(hours=3)
        assert bar.instrument_id == "wallex:BTCUSDT"
        assert bar.observable_at(early) is False
        assert bar.observable_at(START + timedelta(hours=3)) is True
    finally:
        db.c.close()


def test_a_later_correction_cannot_change_an_earlier_decision(tmp_path):
    db = _candle_db(tmp_path, "revise.db")
    try:
        db.upsert_candles("BTCUSDT", "1h", [_candle("101")], START + timedelta(hours=2))
        db.upsert_candles("BTCUSDT", "1h", [_candle("111")], START + timedelta(hours=4))
        at_three = load_candle_observations(db.c, "BTCUSDT", "1h", decision_cut=START + timedelta(hours=3))
        repeat = load_candle_observations(db.c, "BTCUSDT", "1h", decision_cut=START + timedelta(hours=3))

        assert at_three[0].close == Decimal("101")
        assert at_three[0].revision_received_at == START + timedelta(hours=2)
        assert at_three[0].revision_count == 1
        assert [(o.close, o.revision_received_at) for o in at_three] == [
            (o.close, o.revision_received_at) for o in repeat
        ], "the same cut is byte-equivalent on repeat"

        at_five = load_candle_observations(db.c, "BTCUSDT", "1h", decision_cut=START + timedelta(hours=5))
        assert at_five[0].close == Decimal("111"), "a later revision may serve a later eligible decision"
        assert at_five[0].revision_count == 2
        assert at_five[0].first_received_at == START + timedelta(hours=2)
    finally:
        db.c.close()


def _bar(stamp: datetime, volume: float = 1.0) -> BarPoint:
    return BarPoint(
        symbol="BTCUSDT",
        ts_start=stamp,
        ts_avail=stamp + timedelta(hours=1),
        open=1.0,
        high=1.0,
        low=1.0,
        close=1.0,
        volume=volume,
        bar_source="NATIVE_1H",
        clock_complete=True,
        nonzero_volume_fraction=1.0,
        last_trade_age_bars=0,
        entry_eligible=True,
        mark_status="FRESH",
    )


def test_duplicate_hourly_slots_do_not_complete_a_bucket():
    base = START - timedelta(hours=1)  # 08:00, the start of a 4h bucket
    bars = [
        _bar(base),
        _bar(base + timedelta(hours=1)),
        _bar(base + timedelta(hours=1)),
        _bar(base + timedelta(hours=3)),
    ]
    (bucket,) = resample_hourly_to_bucket(bars, 4)
    assert bucket.clock_complete is False, "hour 2 is missing even though four rows are present"


def test_coverage_counts_distinct_slots_and_flags_unknown_volume():
    def observation(**overrides) -> CandleObservation:
        base = dict(
            symbol="BTCUSDT",
            instrument_id="wallex:BTCUSDT",
            resolution="1h",
            ts_start=START,
            ts_avail=START + timedelta(hours=1),
            first_received_at=START + timedelta(hours=1),
            revision_received_at=START + timedelta(hours=1),
            revision_count=1,
            open=Decimal(1),
            high=Decimal(1),
            low=Decimal(1),
            close=Decimal(1),
            volume=Decimal(1),
        )
        return CandleObservation(**{**base, **overrides})

    duplicate = [observation(), observation()]
    second_slot = observation(ts_start=START + timedelta(hours=1), ts_avail=START + timedelta(hours=2))
    cut = START + timedelta(days=1)

    coverage = observation_coverage([*duplicate, second_slot], decision_cut=cut, expected_slots=2)
    assert coverage["rows"] == 3 and coverage["distinct_slots"] == 2 and coverage["complete"] is True
    assert coverage["revised_slots"] == 0 and coverage["unknown_volume_slots"] == 0

    gaps = observation_coverage(
        [second_slot, observation(volume=None, ts_start=START + timedelta(hours=2), ts_avail=START + timedelta(hours=3))],
        decision_cut=cut,
        expected_slots=2,
    )
    assert gaps["unknown_volume_slots"] == 1
    assert gaps["last_revision_received_at"] == START + timedelta(hours=1)


def _admission(**overrides):
    base = dict(
        model_bytes=MODEL_BYTES,
        feature_schema_sha256=SCHEMA,
        decision_at=START,
        bucket_start=START,
        slot_count=4,
        expected_slots=4,
        last_observation_ts=START,
    )
    return admit_model_inputs(_manifest(), **{**base, **overrides})


def test_a_complete_snapshot_is_admitted_and_recorded():
    admission = _admission()
    assert admission.admitted is True and admission.reason is None and admission.abstain is False
    assert admission.coverage == 1.0 and admission.age_seconds == 0.0
    record = admission.record()
    assert record["admitted"] is True and record["reason"] is None
    assert record["manifest_sha256"] == _manifest().manifest_sha256


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"model_bytes": b"other"}, AdmissionReason.MODEL_BYTES_UNBOUND),
        ({"feature_schema_sha256": "c" * 64}, AdmissionReason.FEATURE_SCHEMA_UNBOUND),
        ({"decision_at": START - timedelta(days=40), "bucket_start": START - timedelta(days=40),
          "last_observation_ts": START - timedelta(days=40)}, AdmissionReason.FIT_CUTOFF_VIOLATION),
        ({"bucket_start": START + timedelta(minutes=30)}, AdmissionReason.WRONG_PHASE),
        ({"last_observation_ts": START - timedelta(hours=3)}, AdmissionReason.STALE_INPUT),
        ({"last_observation_ts": None}, AdmissionReason.MISSING_OBSERVATION),
        ({"slot_count": 3}, AdmissionReason.INCOMPLETE_COVERAGE),
        ({"unknown_volume_slots": 1}, AdmissionReason.UNKNOWN_VOLUME_GAP),
    ],
)
def test_each_unmet_manifest_term_abstains_with_a_reason(changes, reason):
    admission = _admission(**changes)
    assert admission.admitted is False
    assert admission.reason is reason
    assert admission.record()["reason"] == reason.value


def test_an_explicit_hold_policy_tolerates_a_known_volume_gap():
    manifest = _manifest(gap_policy=GapPolicy.HOLD)
    admission = admit_model_inputs(
        manifest,
        model_bytes=MODEL_BYTES,
        feature_schema_sha256=SCHEMA,
        decision_at=START,
        bucket_start=START,
        slot_count=4,
        expected_slots=4,
        last_observation_ts=START,
        unknown_volume_slots=1,
    )
    assert admission.admitted is True and admission.reason is None
    assert admissible_phase(manifest, decision_at=START + timedelta(minutes=59)) == START


def test_manifest_rejects_unbounded_or_malformed_terms():
    for change in (
        {"model_sha256": "not-a-digest"},
        {"cadence_seconds": 0},
        {"coverage_floor": 1.5},
        {"gap_policy": "ABSTAIN"},
        {"fit_cutoff_ts": datetime(2026, 1, 1)},  # noqa: DTZ001 - the naive clock must be rejected
    ):
        with pytest.raises(ValueError):
            _manifest(**change)


def _record(slot: str, value: float = 1.0) -> dict:
    return {"slot_key": slot, "as_of": START.isoformat(), "value": value}


def test_commit_reports_append_replay_and_conflict_for_one_slot(tmp_path):
    journal = tmp_path / "journal.jsonl"
    record = _record("slot-1")

    first = commit_journal_record(journal, record)
    assert first.outcome is CommitOutcome.APPENDED and first.appended == 1
    assert first.predecessor_slot_key is None and first.head_slot_key == "slot-1"
    assert read_journal_head(journal) == "slot-1"

    replay = commit_journal_record(journal, record)
    assert replay.outcome is CommitOutcome.IDENTICAL_REPLAY and replay.appended == 0
    assert len(journal.read_text(encoding="utf-8").strip().splitlines()) == 1

    conflict = commit_journal_record(journal, _record("slot-1", 9.0))
    assert conflict.outcome is CommitOutcome.CONFLICT_DIFFERENT_PAYLOAD
    assert conflict.conflict_slot_key == "slot-1"
    assert len(journal.read_text(encoding="utf-8").strip().splitlines()) == 1


def test_a_successor_computed_from_a_stale_head_is_refused(tmp_path):
    journal = tmp_path / "journal.jsonl"
    commit_journal_record(journal, _record("slot-1"))
    stale_head = read_journal_head(journal)

    assert commit_journal_record(journal, _record("slot-2"), expected_head=stale_head).outcome is CommitOutcome.APPENDED
    refused = commit_journal_record(journal, _record("slot-3"), expected_head=stale_head)
    assert refused.outcome is CommitOutcome.STALE_PREDECESSOR
    assert refused.head_slot_key == "slot-2"

    recomputed = commit_journal_record(journal, _record("slot-3"), expected_head=refused.head_slot_key)
    assert recomputed.outcome is CommitOutcome.APPENDED
    assert read_journal_head(journal) == "slot-3"


def test_a_batch_commits_once_and_replays_as_identical(tmp_path):
    journal = tmp_path / "journal.jsonl"
    batch = [_record("slot-a"), _record("slot-b")]

    first = commit_journal_records(journal, batch)
    assert first.outcome is CommitOutcome.APPENDED and first.appended == 2
    assert first.head_slot_key == "slot-b"

    replay = commit_journal_records(journal, batch)
    assert replay.outcome is CommitOutcome.IDENTICAL_REPLAY and replay.appended == 0
    assert len(journal.read_text(encoding="utf-8").strip().splitlines()) == 2

    with pytest.raises(ValueError):
        commit_journal_records(journal, [])
    with pytest.raises(ValueError):
        commit_journal_records(journal, [_record("x"), _record("x")])


def test_two_writers_cannot_double_append_one_slot(tmp_path):
    journal = tmp_path / "journal.jsonl"
    record = _record("same-slot")
    barrier = threading.Barrier(2)
    outcomes: list[CommitOutcome] = []

    def writer() -> None:
        barrier.wait()
        outcomes.append(commit_journal_record(journal, record).outcome)

    threads = [threading.Thread(target=writer) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(o.value for o in outcomes) == ["APPENDED", "IDENTICAL_REPLAY"]
    assert len(journal.read_text(encoding="utf-8").strip().splitlines()) == 1
    assert canonical_record_sha256(record) == canonical_record_sha256(json.loads(journal.read_text(encoding="utf-8")))
