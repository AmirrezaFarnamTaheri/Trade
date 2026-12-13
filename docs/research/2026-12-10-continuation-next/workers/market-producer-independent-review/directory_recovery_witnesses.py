"""Historical delivery may outlive its original mutable source directory."""

import shutil
from datetime import timedelta

import pytest
from gym.services import paper_market_producer as producer
from integration_witnesses import produce, setup


def test_saved_result_redelivery_survives_absent_original_market_directory(tmp_path, monkeypatch):
    root, _, value, clock = setup(tmp_path, monkeypatch)
    with monkeypatch.context() as failure:
        failure.setattr(producer, "publish_controller_input", lambda *_args: (_ for _ in ()).throw(OSError("delivery unavailable")))
        with pytest.raises(OSError, match="delivery unavailable"):
            produce(root, value, tmp_path)
    recorded = producer.read_paper_market_producer(root, value["producer_id"])["records"][0]["result"]
    shutil.rmtree(tmp_path / "market")
    clock[0] += timedelta(days=2)
    monkeypatch.setattr(producer, "freeze_source", lambda *_args: pytest.fail("saved result reacquired vanished source"))
    recovered = produce(root, value, tmp_path)
    assert {key: recovered[key] for key in recorded} == recorded


def test_first_acquisition_still_requires_a_real_market_directory(tmp_path, monkeypatch):
    root, _, value, _ = setup(tmp_path, monkeypatch)
    shutil.rmtree(tmp_path / "market")
    with pytest.raises(ValueError):
        produce(root, value, tmp_path)
    assert producer.read_paper_market_producer(root, value["producer_id"])["records"] == []
