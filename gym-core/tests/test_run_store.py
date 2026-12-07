"""Run artifacts are atomic, immutable and confined to validated filenames."""
import json
import os

import pytest

from gym.adapters.run_store import (
    list_runs,
    load_run,
    load_verified_run,
    read_run_bytes,
    run_path,
    save_run,
)
from gym.domain.strategy import digest
from scripts.compress_saved_runs import migrate

RUN_ID = "0123456789abcdef"


def test_compressed_store_migration_preserves_exact_bytes_and_normal_entry_points(tmp_path):
    inputs = {"store": "live", "symbol": "BTCUSDT"}
    outputs = {"result": {"end": {"net": "1.00"}}, "baselines": {}, "ranking": [], "fx": None}
    key = digest(inputs)[:16]
    record = {"run_id": key, "inputs": inputs, **outputs, "outputs_digest": digest(outputs)[:16]}
    legacy = save_run(record, tmp_path)
    original = legacy.read_bytes()
    before = list_runs(tmp_path, symbol="BTCUSDT")
    (tmp_path / (key + ".evidence.json")).write_text('{"status":"tested"}', encoding="utf-8")
    assert migrate(tmp_path)["converted"] == 1
    packed = run_path(tmp_path, key)
    assert not legacy.exists()
    assert packed.name == key + ".json.zst"
    assert read_run_bytes(packed) == original
    assert read_run_bytes(legacy) == original
    assert list_runs(tmp_path, symbol="BTCUSDT") == before
    assert load_verified_run(tmp_path, key, store="live") == record
    assert load_run(tmp_path, key)["evidence"] == {"status": "tested"}
    assert save_run(record, tmp_path) == packed
    another = {"run_id": RUN_ID, "inputs": {}, "result": {"end": {}}}
    assert save_run(another, tmp_path).name == RUN_ID + ".json.zst"
    assert migrate(tmp_path)["converted"] == 0


def test_save_is_idempotent_and_refuses_different_results(tmp_path):
    record = {"run_id": RUN_ID, "inputs": {}, "result": {"end": {"net": "1"}}}
    path = save_run(record, tmp_path)
    assert save_run(record, tmp_path) == path
    with pytest.raises(ValueError, match="different results"):
        save_run({**record, "result": {"end": {"net": "2"}}}, tmp_path)
    assert json.loads(path.read_text("utf-8")) == record
    assert len(list(tmp_path.iterdir())) == 1
    assert list_runs(tmp_path) == [{"run_id": RUN_ID, "inputs": {}, "end": {"net": "1"}}]
    assert load_run(tmp_path, RUN_ID)["capital_decisions"] == []


def test_competing_save_never_overwrites_a_run(tmp_path, monkeypatch):
    record = {"run_id": RUN_ID, "result": "first"}
    competitor = {"run_id": RUN_ID, "result": "second"}
    link = os.link

    def competing_link(source, destination):
        destination.write_text(json.dumps(competitor), "utf-8")
        link(source, destination)

    monkeypatch.setattr(os, "link", competing_link)
    with pytest.raises(ValueError, match="different results"):
        save_run(record, tmp_path)
    assert json.loads(run_path(tmp_path, RUN_ID).read_text("utf-8")) == competitor
    assert len(list(tmp_path.iterdir())) == 1


def test_idempotent_save_ignores_object_key_order_and_preserves_ordered_fills(tmp_path):
    record = {"run_id": RUN_ID, "inputs": {"fast": 2, "slow": 3}, "result": {"orders": ["buy", "sell"]}}
    path = save_run(record, tmp_path)
    original = path.read_bytes()
    reordered = {"result": record["result"], "inputs": {"slow": 3, "fast": 2}, "run_id": RUN_ID}
    assert save_run(reordered, tmp_path) == path
    assert path.read_bytes() == original
    with pytest.raises(ValueError, match="different results"):
        save_run({**reordered, "result": {"orders": ["sell", "buy"]}}, tmp_path)
    path.write_text('{"run_id":"' + RUN_ID + '","inputs":{},"inputs":{"fast":2,"slow":3},"result":{"orders":["buy","sell"]}}', "utf-8")
    with pytest.raises(ValueError, match="different results"):
        save_run(reordered, tmp_path)


@pytest.mark.parametrize("run_id", ["../escape", "ABCDEF0123456789", "0123456789abcde", "0123456789abcdef.json"])
def test_invalid_run_ids_are_rejected(tmp_path, run_id):
    with pytest.raises(ValueError, match="16 lowercase hex"):
        run_path(tmp_path, run_id)


def test_run_list_pages_and_filters_newest_first(tmp_path):
    for i in range(5):
        record = {"run_id": f"{i:016x}", "inputs": {"symbol": "BTCTMN" if i % 2 else "ETHTMN", "strategy": "ema-trend"},
                  "result": {"end": {"net": str(i)}}}
        os.utime(save_run(record, tmp_path), ns=(i * 10**9, i * 10**9))
    def ids(rows):
        return [int(row["run_id"], 16) for row in rows]
    assert ids(list_runs(tmp_path, limit=2)) == [4, 3]
    assert ids(list_runs(tmp_path, limit=2, offset=2)) == [2, 1]
    assert ids(list_runs(tmp_path, symbol="BTCTMN")) == [3, 1]
    assert ids(list_runs(tmp_path, limit=1, offset=1, symbol="ETHTMN")) == [2]
    assert list_runs(tmp_path, strategy="sma-reversion") == []


def test_catalog_filters_apply_to_recorded_metadata_before_pagination(tmp_path):
    for i in range(3):
        record = {
            "run_id": f"{i:016x}",
            "inputs": {"from": f"2026-11-0{i + 1}T00:00:00Z", "strategy": "ema-trend",
                       "cost": {"fee_rate": "0.0010"}, "params": {"position_model": "inventory/2"}},
            "result": {"end": {"valuation_status": "STALE_VALUATION"}},
            "evidence": {"data_gap_status": "GAPPED"},
            "baselines": {"cash": {}},
        }
        os.utime(save_run(record, tmp_path), ns=(i * 10**9, i * 10**9))
    filters = {"date_from": "2026-11-02", "date_to": "2026-11-03", "model": "inventory/2",
               "fee_rate": "0.001", "evidence_stage": "UNKNOWN", "benchmark": "cash",
               "data_gaps": "gapped", "status": "STALE_VALUATION"}
    [row] = list_runs(tmp_path, limit=1, offset=1, strategy="ema-trend", filters=filters)
    assert row["run_id"] == "0000000000000001"
    assert list_runs(tmp_path, filters={**filters, "evidence_stage": "INDEPENDENTLY_RELEASED"}) == []
    assert list_runs(tmp_path, filters={**filters, "fee_rate": "UNKNOWN"}) == []
