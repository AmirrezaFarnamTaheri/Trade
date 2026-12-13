"""Producer registration, evidence receipt and input delivery are separate durable steps."""

from datetime import timedelta

import pytest

from gym.domain.model import iso
from gym.services import paper_controller_cycle as cycles
from gym.services import paper_market_producer as producer
from gym.services import persistent_paper
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.research_protocol import ResearchProtocol
from tests.test_paper_market_producer import produce, run, setup


@pytest.mark.parametrize("expiry", ["SOURCE_AGE", "RIGHTS"])
def test_unpublished_registration_cannot_renew_expired_source_on_retry(tmp_path, monkeypatch, expiry):
    root, initial, value, _, clock = setup(tmp_path, monkeypatch)
    if expiry == "SOURCE_AGE":
        value["max_bar_age_seconds"] = 1
    else:
        value["rights"]["expires_at"] = iso(clock[0] + timedelta(seconds=1))
    with monkeypatch.context() as failure:
        failure.setattr(producer, "_publish", lambda *_args: (_ for _ in ()).throw(OSError("before publication")))
        with pytest.raises(OSError):
            produce(root, value, tmp_path)
    clock[0] += timedelta(seconds=2)
    with pytest.raises(ValueError, match="permission expiry|source clocks are stale"):
        produce(root, value, tmp_path)
    status = producer.read_paper_market_producer(root, value["producer_id"])
    assert status["records"][0]["state"] == "PENDING_PUBLICATION"
    assert persistent_paper.read_paper_account(root, "case-1") == initial
    assert not (tmp_path / "inbox").exists() or list((tmp_path / "inbox").iterdir()) == []


def test_lost_publication_reuses_original_evidence_receipt_and_requires_exact_resume(tmp_path, monkeypatch):
    root, initial, value, _, clock = setup(tmp_path, monkeypatch)
    receipt_at = iso(clock[0])
    append = ExperimentRegistry.append

    def unavailable(self, kind, parent, body):
        if body.get("record_type") == "PRODUCER_RESULT":
            raise OSError("producer result publication unavailable")
        return append(self, kind, parent, body)

    with monkeypatch.context() as failure:
        failure.setattr(ExperimentRegistry, "append", unavailable)
        with pytest.raises(OSError):
            produce(root, value, tmp_path)
    with pytest.raises(ValueError, match="unfinished producer"):
        produce(root, {**value, "request_id": "skip-incomplete", "sequence": 2}, tmp_path)
    clock[0] += timedelta(seconds=2)
    response = produce(root, value, tmp_path)
    assert response["computed_at"] == receipt_at
    assert response["published_at"] == iso(clock[0])
    with ResearchProtocol(tmp_path / "evidence", clock=lambda: clock[0]) as protocol:
        observations = protocol.conn.execute("SELECT id,known_at,received_at FROM observations").fetchall()
    assert observations == [(response["observation_ids"][0], receipt_at, receipt_at)]
    assert persistent_paper.read_paper_account(root, "case-1") == initial


def test_saved_output_survives_delivery_failure_without_refreezing_or_new_clocks(tmp_path, monkeypatch):
    root, initial, value, controls, clock = setup(tmp_path, monkeypatch)
    with monkeypatch.context() as failure:
        failure.setattr(producer, "publish_controller_input", lambda *_args: (_ for _ in ()).throw(OSError("inbox unavailable")))
        with pytest.raises(OSError):
            produce(root, value, tmp_path)
    original = producer.read_paper_market_producer(root, value["producer_id"])["records"][0]["result"]
    assert original["published_at"] == iso(clock[0])
    clock[0] += timedelta(seconds=61)
    monkeypatch.setattr(producer, "freeze_source", lambda *_args: pytest.fail("re-read source on saved-result recovery"))
    recovered = produce(root, value, tmp_path)
    assert {key: recovered[key] for key in original} == original
    controls["max_cycles"] = 1
    assert run(root, controls, tmp_path)["cycles"][0]["state"] == "REFUSED_NO_NATIVE_EFFECT"
    assert persistent_paper.read_paper_account(root, "case-1") == initial


def test_prepared_native_input_revalidates_its_source_before_first_registration(tmp_path, monkeypatch):
    root, initial, value, controls, _ = setup(tmp_path, monkeypatch)
    produced = produce(root, value, tmp_path)
    controls["max_cycles"] = 1
    with monkeypatch.context() as failure:
        failure.setattr(cycles, "persistent_paper_decision", lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("not registered")))
        assert run(root, controls, tmp_path)["state"] == "RUN_FAILED"
    (root / "autonomous-inputs" / (produced["source_snapshot_sha256"] + ".sqlite3")).write_bytes(b"corrupt")
    assert run(root, controls, tmp_path)["cycles"][0]["state"] == "REFUSED_NO_NATIVE_EFFECT"
    assert persistent_paper.read_paper_account(root, "case-1") == initial


def test_committed_native_effect_recovers_receipt_after_source_expiry(tmp_path, monkeypatch):
    root, _, value, controls, clock = setup(tmp_path, monkeypatch)
    produced = produce(root, value, tmp_path)
    controls["max_cycles"] = 1
    with monkeypatch.context() as failure:
        failure.setattr(cycles, "_published", lambda *_args: (_ for _ in ()).throw(OSError("controller receipt lost")))
        assert run(root, controls, tmp_path)["state"] == "RUN_FAILED"
    committed = persistent_paper.read_paper_account(root, "case-1")
    clock[0] += timedelta(days=2)
    (root / "autonomous-inputs" / (produced["source_snapshot_sha256"] + ".sqlite3")).write_bytes(b"unavailable")
    monkeypatch.setattr(cycles, "persistent_paper_decision", lambda *_args, **_kwargs: pytest.fail("repeated committed effect"))
    assert run(root, controls, tmp_path)["state"] == "COMPLETED"
    assert persistent_paper.read_paper_account(root, "case-1") == committed


def test_account_change_during_output_construction_is_rechecked_under_publication_lock(tmp_path, monkeypatch):
    from tests.test_persistent_paper import decision

    root, _, value, _, clock = setup(tmp_path, monkeypatch)
    envelope = producer._envelope
    advanced = []

    def race(record, observations, published):
        output = envelope(record, observations, published)
        manual = decision()
        manual.update(as_of=iso(clock[0]), expires_at=iso(clock[0] + timedelta(minutes=5)))
        manual["markets"][0].update(observed_at=iso(clock[0]), available_at=iso(clock[0]))
        advanced.append(persistent_paper.persistent_paper_decision(root, manual, evidence_root=tmp_path / "evidence"))
        return output

    monkeypatch.setattr(producer, "_envelope", race)
    with pytest.raises(ValueError, match="expected account state or revision is stale"):
        produce(root, value, tmp_path)
    status = producer.read_paper_market_producer(root, value["producer_id"])
    assert status["records"][0]["state"] == "PENDING_PUBLICATION"
    assert status["delivery_inspected"] is False and status["delivery_availability"] == "NOT_INSPECTED"
    assert persistent_paper.read_paper_account(root, "case-1") == advanced[0]
