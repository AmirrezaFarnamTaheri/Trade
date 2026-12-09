"""Verified synthetic source clocks, dated costs and native autonomous replay."""

import copy
import csv
import json
from datetime import timedelta
from hashlib import sha256
from pathlib import Path

import pytest

from gym.domain.market_models import instant
from gym.services import autonomous_paper as coordinator
from gym.services.autonomous_paper_sources import frozen_market
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.local_data_adaptation import adapt_local_data
from gym.services.local_data_adaptation_example import create_local_data_example
from tests.test_autonomous_paper import request

STUDY = Path(__file__).resolve().parents[2] / "evidence/studies/execution-and-venues/venue-execution-cost.json"


def adapted_request():
    value = request()
    value.update(request_id="adapted-autonomous-1", **{"from": "2026-11-30T00:00:00Z",
        "to": "2026-11-30T00:31:00Z", "resolution": "1min"})
    value["accounts"][0]["liabilities"][0]["due_at"] = "2026-11-30T00:15:00Z"
    value["accounts"][0]["cost"].update(fee_rate="0.0013", latency_ms=0, max_participation="1")
    return value


def adapted_fixture(tmp_path, change=None, *, hourly=False):
    inputs = create_local_data_example(tmp_path / "inputs", study_path=STUDY)["request"]
    if not hourly:
        for dataset in inputs["datasets"]:
            path = Path(dataset["path"])
            with path.open(newline="") as handle:
                rows = list(csv.DictReader(handle))
            start = instant(rows[0]["start"])
            for index, row in enumerate(rows):
                row["start"] = (start + timedelta(minutes=index)).isoformat()
            with path.open("w", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)
            dataset.update(sha256=sha256(path.read_bytes()).hexdigest(), period_seconds=60)
    if change:
        change(inputs)
    return adapt_local_data(inputs, output_root=tmp_path / "adapted")


def run(tmp_path, receipt, value=None):
    return coordinator.autonomous_paper_research(tmp_path / "runs", value or adapted_request(),
        adapted_manifest=receipt["manifest_path"], adapted_manifest_sha256=receipt["manifest_sha256"])


def test_verified_adaptation_generates_native_targets_with_honest_clocks_and_received_asset_fees(tmp_path):
    receipt = adapted_fixture(tmp_path)
    result = run(tmp_path, receipt)
    report, root = result["report"], tmp_path / "runs"
    assert report["status"] == "REPLAYED"
    source = report["source"]
    assert source["location"]["manifest_sha256"] == receipt["manifest_sha256"]
    assert source["quote_model"] == "SYNTHETIC_ONE_LEVEL_CAPACITY_ENVELOPE"
    assert source["feature_price_basis"] == "SYNTHETIC_QUOTE_MID_BARS"
    assert source["observed_event_or_quote_receipt_clock"] is source["observed_execution_evidence"] is False
    assert source["fee_convention"] == "RECEIVED_ASSET"
    with frozen_market(root, source) as database:
        retained, = database.c.execute("SELECT body FROM autonomous_adapted_bundle").fetchone()
        assert sha256(retained).hexdigest() == receipt["manifest_sha256"]
        assert len(json.loads(retained)["bars"]) == 60
        rows = database.c.execute("SELECT ts_event,ts_recv,clock_status,flags FROM book_top").fetchall()
        assert len(rows) == 60
        assert all(row[:3] == (None, None, "EVENT_CLOCK_UNPROVEN") and "SYNTHETIC_SCENARIO" in row[3] for row in rows)
    account, = report["accounts"]
    assert account["targets"] and account["generated_intents"]
    assert account["conservation"]["status"] == "EXACT"
    for symbol, market in account["portfolio"]["markets"].items():
        buys = [row for row in market["orders"] if row["side"] == "BUY" and row["status"] == "FILLED"]
        assert buys and all(row["fee_ccy"] == symbol[:-4] for row in buys)
    Path(receipt["manifest_path"]).unlink()
    assert run(tmp_path, receipt) == result


@pytest.mark.parametrize("mode,message", [("retrospective", "explicit causal"), ("ambiguous", "ambiguous adapted")])
def test_retrospective_or_ambiguous_adaptation_cannot_enter_native_tape(tmp_path, mode, message):
    def change(value):
        if mode == "retrospective":
            value["calibration_application"] = "RETROSPECTIVE_SCENARIO"
        else:
            duplicate = copy.deepcopy(value["scenarios"][0])
            duplicate["scenario_id"] = "competing-stress"
            duplicate["spread_multiplier"] = "3"
            value["scenarios"].append(duplicate)
    receipt = adapted_fixture(tmp_path, change)
    with pytest.raises(ValueError, match=message):
        run(tmp_path, receipt)
    with ExperimentRegistry(tmp_path / "runs", store="demo") as registry:
        assert registry.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0


def test_adapted_fee_mismatch_refuses_before_registration_without_mutating_declared_cost(tmp_path):
    receipt = adapted_fixture(tmp_path)
    value = adapted_request()
    value["accounts"][0]["cost"]["fee_rate"] = "0.0001"
    original = copy.deepcopy(value)
    with pytest.raises(ValueError, match="fee rate must match"):
        run(tmp_path, receipt, value)
    assert value == original
    with ExperimentRegistry(tmp_path / "runs", store="demo") as registry:
        assert registry.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0


def test_native_freshness_rejects_late_source_prices_even_if_scenario_accepts_them(tmp_path):
    def delay(value):
        for dataset in value["datasets"]:
            dataset["availability"]["lag_seconds"] = 180
        for scenario in value["scenarios"]:
            scenario["max_price_age_seconds"] = 3600
    receipt = adapted_fixture(tmp_path, delay)
    report = run(tmp_path, receipt)["report"]
    assert report["status"] == "NO_TRADE"
    assert report["source"]["source_price_stale_quotes"] == 60
    assert report["accounts"][0]["reason"] == "NO_QUALIFIED_MARKET_OBSERVATIONS"
    assert report["accounts"][0]["generated_intents"] == []
    assert report["accounts"][0]["conservation"]["status"] == "EXACT"


def test_sparse_hourly_scenarios_retain_targets_but_explain_no_fresh_decision_quote(tmp_path):
    receipt = adapted_fixture(tmp_path, hourly=True)
    value = adapted_request()
    value.update(resolution="1h", to="2026-12-01T07:00:00Z")
    report = run(tmp_path, receipt, value)["report"]
    account, = report["accounts"]
    assert report["status"] == "NO_TRADE" and account["reason"] == "NO_FRESH_PRIOR_QUOTE_AT_BAR_CLOSE"
    assert account["targets"] and account["generated_intents"] == []
    assert all(row["fresh_prior_quotes_at_bar_close"] == 0 for row in account["source_preflight"]["markets"])


def test_changed_prices_after_cutoff_cannot_change_prior_targets_or_postings(tmp_path):
    value = adapted_request()
    value["to"] = "2026-11-30T00:12:00Z"
    value["accounts"][0]["liabilities"][0]["due_at"] = "2026-11-30T00:10:00Z"
    first = run(tmp_path / "first", adapted_fixture(tmp_path / "first"), value)

    def future_change(inputs):
        for dataset in inputs["datasets"]:
            path = Path(dataset["path"])
            with path.open(newline="") as handle:
                rows = list(csv.DictReader(handle))
            for row in rows[12:]:
                for key in ("open", "high", "low", "close"):
                    row[key] = "1" + row[key]
            with path.open("w", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)
            dataset["sha256"] = sha256(path.read_bytes()).hexdigest()

    second = run(tmp_path / "second", adapted_fixture(tmp_path / "second", future_change), value)
    left, right = first["report"]["accounts"][0], second["report"]["accounts"][0]
    assert left["status"] == right["status"] == "REPLAYED"
    assert left["portfolio"] == right["portfolio"]
    assert left["generated_intents"] == right["generated_intents"]
    assert left["conservation"] == right["conservation"]
