"""Receipt-aware holdings review, retained abstentions and immutable recovery."""

import copy
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest

from gym.domain.model import iso
from gym.services import experiment_registry
from gym.services import persistent_paper as accounts
from gym.services import portfolio_evidence_review as review
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.research_observations import validate_evidence
from gym.services.research_protocol import ResearchProtocol
from tests.support import START
from tests.test_evidence_semantics import fact, reference, revision
from tests.test_persistent_paper import decision, opening
from tests.test_persistent_paper_treasury import treasury
from tests.test_portfolio_evidence_contract import request


def documentary_fact(**changes):
    row = fact("Funds are restricted.", source="filing", series="note", subject="paper:BTCUSDT", kind="NEWS", unit="text")
    del row["measured_at"]
    row["evidence"]["measure"] = {"kind": "TEXT", "currency": None, "scale": 0}
    row["evidence"]["reporting_context"].update(period_start=iso(START), basis="INSTANT", concept="RestrictedFunds")
    row["evidence"]["rights"]["uses"] = ["RESEARCH_READ", "DERIVE", "STORE", "DISPLAY"]
    row.update(changes)
    return row


def setup(tmp_path, monkeypatch, *, source=None, positions=True):
    clock = {"at": START}
    monkeypatch.setattr(accounts, "now_utc", lambda: clock["at"])
    monkeypatch.setattr(experiment_registry, "now_utc", lambda: clock["at"])
    monkeypatch.setattr(review, "now_utc", lambda: clock["at"])
    root, evidence = tmp_path / "account", tmp_path / "evidence"
    initial = accounts.initialize_paper_account(root, {**opening(), "treasury": treasury(),
        "opening_positions": [{"symbol": "BTCUSDT", "quantity": "1", "cost_basis_quote": "75"}] if positions else []})
    row = documentary_fact() if source is None else source
    evidence.mkdir()
    with ResearchProtocol(evidence, store="demo", clock=lambda: clock["at"]) as protocol:
        source_id = protocol.ingest_observations({"observations": [row]})["imported_ids"][0]
    value = request()
    value["events"][0]["reference"] = {**reference(row), "context_id": validate_evidence(row)[1]}
    clock["at"] += timedelta(seconds=1)
    value["as_of"] = iso(clock["at"])
    return root, evidence, initial, value, clock, row, source_id


def count(root):
    with ExperimentRegistry(root, store="demo") as registry:
        return registry.conn.execute("SELECT count(*) FROM events WHERE json_extract(body,'$.family')=?", (review.FAMILY,)).fetchone()[0]


def test_native_source_holding_and_runtime_are_retained_without_account_effect(tmp_path, monkeypatch):
    root, evidence, initial, value, _, _, source_id = setup(tmp_path, monkeypatch)
    result = review.assess_portfolio_evidence(root, value, evidence_root=evidence)
    report = result["report"]
    assert report["status"] == "REVIEW_REQUIRED" and report["gross_holding_value_quote"] == "1100"
    item, = report["items"]
    assert item["gross_exposure_share"] == "1/11" and item["affected_gross_quote"] == "100"
    assert item["source"]["observation"]["observation_id"] == source_id
    assert item["source"]["observation"]["received_at"] == iso(START)
    assert report["source_account"]["state_id"] == initial["state_id"]
    assert report["source_account"]["financial_head"] == initial["report"]["financial_head"]
    assert len(report["source_manifest_sha256"]) == 64
    assert report["strategy_qualification_granted"] is report["financial_account_updated"] is report["order_submitted"] is False
    assert accounts.read_paper_account(root, "case-1") == initial
    assert review.assess_portfolio_evidence(root, value, evidence_root=evidence) == result
    assert count(root) == 1


@pytest.mark.parametrize("field, changed", [
    ("owner_id", "foreign-owner"), ("mandate_id", "foreign-mandate"), ("account_id", "foreign-account"),
    ("revision", 99), ("recorded_at", "2020-01-01T00:00:00Z"),
    ("decision_as_of", "2020-01-01T00:00:00Z"), ("financial_journal_sha256", "0" * 64),
])
def test_saved_review_rejects_rehashed_noncanonical_source_projection(tmp_path, monkeypatch, field, changed):
    from gym.domain.strategy import digest

    root, evidence, initial, value, _, _, _ = setup(tmp_path, monkeypatch)
    saved = review.assess_portfolio_evidence(root, value, evidence_root=evidence)
    with ExperimentRegistry(root, store="demo") as registry:
        original = registry.read(saved["record_id"])
        body = {key: copy.deepcopy(item) for key, item in original.items()
                if key not in {"id", "kind", "parent", "store", "recorded_at", "events"}}
        body["request_id"] = body["request"]["request_id"] = "forged-review"
        body["request_sha256"] = digest({"request": body["request"], "evidence_root": body["evidence_root"], "store": "demo"})
        body["report"]["source_account"][field] = changed
        body["report_sha256"] = digest(body["report"])
        registry.append("RESEARCH_NOTES", original["parent"], body)
    with pytest.raises(ValueError, match="canonical source"):
        review.assess_portfolio_evidence(root, body["request"], evidence_root=evidence)
    assert accounts.read_paper_account(root, "case-1") == initial


@pytest.mark.parametrize("missing_use", ["RESEARCH_READ", "DERIVE", "STORE", "DISPLAY"])
def test_unpermitted_payload_is_withheld_but_material_evidence_gap_remains_in_queue(tmp_path, monkeypatch, missing_use):
    row = documentary_fact()
    row["evidence"]["rights"]["uses"].remove(missing_use)
    root, evidence, _, value, _, _, source_id = setup(tmp_path, monkeypatch, source=row)
    result = review.assess_portfolio_evidence(root, value, evidence_root=evidence)["report"]
    item = result["items"][0]
    assert item["triggered"] is None and item["status"] == "REVIEW_EVIDENCE_GAP"
    assert item["source"]["observation"] is None and item["source"]["reason"] == "USAGE_RIGHTS_UNAVAILABLE"
    assert source_id in item["source"]["related_ids"]
    assert "Funds are restricted" not in json.dumps(result)
    assert result["routing"]["routes"][0]["selected_event_ids"] == ["risk-note"]


def test_exact_old_retry_survives_expiry_and_later_financial_revision(tmp_path, monkeypatch):
    root, evidence, initial, value, clock, _, _ = setup(tmp_path, monkeypatch)
    result = review.assess_portfolio_evidence(root, value, evidence_root=evidence)
    clock["at"] = START + timedelta(seconds=20)
    continuation = decision()
    continuation.update(as_of=iso(clock["at"]))
    continuation["markets"][0].update(observed_at=iso(clock["at"]), available_at=iso(clock["at"]))
    latest = accounts.persistent_paper_decision(root, continuation, evidence_root=evidence)
    assert latest["revision"] == initial["revision"] + 1
    clock["at"] = START + timedelta(days=31)
    assert review.assess_portfolio_evidence(root, value, evidence_root=evidence) == result
    assert accounts.read_paper_account(root, "case-1") == latest


@pytest.mark.parametrize("change, message", [
    ({"owner_id": "other"}, "mandate"), ({"mandate_id": "other"}, "mandate"),
    ({"expected_account_revision": 2}, "revision"), ({"as_of": iso(START - timedelta(seconds=1))}, "precedes"),
])
def test_review_cannot_borrow_ownership_revision_or_account_history(tmp_path, monkeypatch, change, message):
    root, evidence, initial, value, _, _, _ = setup(tmp_path, monkeypatch)
    value.update(change)
    if "as_of" in change:
        value["marks"][0].update(observed_at=change["as_of"], available_at=change["as_of"])
    with pytest.raises(ValueError, match=message):
        review.assess_portfolio_evidence(root, value, evidence_root=evidence)
    assert count(root) == 0 and accounts.read_paper_account(root, "case-1") == initial


def test_late_receipt_is_not_backdated_into_declared_review_cutoff(tmp_path, monkeypatch):
    root, evidence, _, value, clock, row, _ = setup(tmp_path, monkeypatch)
    row.update(series="late-note")
    value["events"][0]["reference"]["series"] = "late-note"
    clock["at"] += timedelta(seconds=2)
    with ResearchProtocol(evidence, store="demo", clock=lambda: clock["at"]) as protocol:
        protocol.ingest_observations({"observations": [row]})
    item = review.assess_portfolio_evidence(root, value, evidence_root=evidence)["report"]["items"][0]
    assert item["source"]["reason"] == "MISSING_EVIDENCE" and item["triggered"] is None


def test_withdrawal_after_cutoff_is_rechecked_at_consumption(tmp_path, monkeypatch):
    root, evidence, _, value, clock, row, source_id = setup(tmp_path, monkeypatch)
    clock["at"] += timedelta(seconds=1)
    withdrawn = revision(row, source_id, clock["at"])
    withdrawn["evidence"]["status"] = "WITHDRAWN"
    with ResearchProtocol(evidence, store="demo", clock=lambda: clock["at"]) as protocol:
        protocol.ingest_observations({"observations": [withdrawn]})
    item = review.assess_portfolio_evidence(root, value, evidence_root=evidence)["report"]["items"][0]
    assert item["source"]["reason"] == "WITHDRAWN_EVIDENCE" and item["source"]["observation"] is None


def test_conflicting_native_evidence_is_not_broken_by_hash_order(tmp_path, monkeypatch):
    root, evidence, _, value, clock, row, _ = setup(tmp_path, monkeypatch)
    row["value"] = "Funds are unrestricted."
    with ResearchProtocol(evidence, store="demo", clock=lambda: clock["at"]) as protocol:
        protocol.ingest_observations({"observations": [row]})
    item = review.assess_portfolio_evidence(root, value, evidence_root=evidence)["report"]["items"][0]
    assert item["source"]["reason"] == "CONFLICTING_EVIDENCE" and item["status"] == "REVIEW_EVIDENCE_GAP"


def test_source_and_quote_freshness_have_independent_actual_consumption_checks(tmp_path, monkeypatch):
    root, evidence, _, value, clock, _, _ = setup(tmp_path, monkeypatch)
    value["max_evidence_age_seconds"] = 1
    clock["at"] = START + timedelta(seconds=2)
    item = review.assess_portfolio_evidence(root, value, evidence_root=evidence)["report"]["items"][0]
    assert item["source"]["reason"] == "STALE_EVIDENCE"
    value["request_id"] = "mark-stale"
    value["as_of"] = iso(START + timedelta(seconds=2))
    clock["at"] = START + timedelta(seconds=61)
    with pytest.raises(ValueError, match="stale at actual"):
        review.assess_portfolio_evidence(root, value, evidence_root=evidence)
    assert count(root) == 1


def test_review_identity_binds_content_and_source_location(tmp_path, monkeypatch):
    root, evidence, _, value, _, _, _ = setup(tmp_path, monkeypatch)
    review.assess_portfolio_evidence(root, value, evidence_root=evidence)
    changed = copy.deepcopy(value)
    changed["events"][0]["severity"] = "INFORMATION"
    for request_value, location in ((changed, evidence), (value, tmp_path / "different")):
        with pytest.raises(ValueError, match="bound to different"):
            review.assess_portfolio_evidence(root, request_value, evidence_root=location)
    assert count(root) == 1


def test_account_advance_during_source_resolution_cannot_publish_stale_current_review(tmp_path, monkeypatch):
    root, evidence, _, value, clock, _, _ = setup(tmp_path, monkeypatch)
    original = review.capture_review_sources

    def raced(*args):
        sources = original(*args)
        continuation = decision()
        continuation["as_of"] = iso(clock["at"])
        accounts.persistent_paper_decision(root, continuation, evidence_root=evidence)
        return sources

    monkeypatch.setattr(review, "capture_review_sources", raced)
    with pytest.raises(ValueError, match="changed before review publication"):
        review.assess_portfolio_evidence(root, value, evidence_root=evidence)
    assert count(root) == 0 and accounts.read_paper_account(root, "case-1")["revision"] == 2


def test_consumption_history_cannot_be_rewound_by_later_request(tmp_path, monkeypatch):
    root, evidence, _, value, clock, _, _ = setup(tmp_path, monkeypatch)
    clock["at"] = START + timedelta(seconds=10)
    review.assess_portfolio_evidence(root, value, evidence_root=evidence)
    value.update(request_id="rewind", as_of=iso(START + timedelta(seconds=5)))
    with pytest.raises(ValueError, match="prior review history"):
        review.assess_portfolio_evidence(root, value, evidence_root=evidence)
    assert count(root) == 1


def test_concurrent_exact_retries_save_one_receipt(tmp_path, monkeypatch):
    root, evidence, _, value, _, _, _ = setup(tmp_path, monkeypatch)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: review.assess_portfolio_evidence(root, value, evidence_root=evidence), range(2)))
    assert results[0] == results[1] and count(root) == 1


def test_missing_account_or_evidence_is_not_initialized_as_a_side_effect(tmp_path, monkeypatch):
    absent = tmp_path / "absent-account"
    with pytest.raises(ValueError, match="existing regular"):
        review.assess_portfolio_evidence(absent, request(), evidence_root=tmp_path / "absent-evidence")
    assert not absent.exists()
    root, _, _, value, _, _, _ = setup(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="existing regular evidence"):
        review.assess_portfolio_evidence(root, value, evidence_root=tmp_path / "absent-evidence")
    assert count(root) == 0 and not (tmp_path / "absent-evidence").exists()


def test_review_budget_stops_new_work_but_keeps_exact_receipt_available(tmp_path, monkeypatch):
    root, evidence, _, value, _, _, _ = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(review, "MAX_REVIEWS", 1)
    result = review.assess_portfolio_evidence(root, value, evidence_root=evidence)
    assert review.assess_portfolio_evidence(root, value, evidence_root=evidence) == result
    with pytest.raises(ValueError, match="budget exhausted"):
        review.assess_portfolio_evidence(root, {**value, "request_id": "new-review"}, evidence_root=evidence)
    assert count(root) == 1


def test_publication_failure_rolls_back_receipt_without_changing_canonical_account(tmp_path, monkeypatch):
    root, evidence, initial, value, _, _, _ = setup(tmp_path, monkeypatch)
    original = ExperimentRegistry.append

    def failed(self, kind, parent, body):
        result = original(self, kind, parent, body)
        if body.get("family") == review.FAMILY:
            raise OSError("synthetic publication failure after insert")
        return result

    with monkeypatch.context() as scoped:
        scoped.setattr(ExperimentRegistry, "append", failed)
        with pytest.raises(OSError, match="publication failure"):
            review.assess_portfolio_evidence(root, value, evidence_root=evidence)
    assert count(root) == 0 and accounts.read_paper_account(root, "case-1") == initial
    assert review.assess_portfolio_evidence(root, value, evidence_root=evidence)["report"]["status"] == "REVIEW_REQUIRED"
