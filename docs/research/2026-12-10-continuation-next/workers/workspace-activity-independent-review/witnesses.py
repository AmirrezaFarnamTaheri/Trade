"""Independent workspace integration witnesses against native, immutable records.

No author test helpers are imported. Mutated receipts are appended through the
native registry with their actual hashes, so readback must check semantic scope.
"""

import copy
import json
from datetime import UTC, datetime, timedelta

import pytest
from gym.domain.model import iso
from gym.domain.paper_controller import INPUT_SCHEMA
from gym.domain.paper_controller import SCHEMA as CONTROLLER_SCHEMA
from gym.domain.persistent_paper import ACCOUNT_SCHEMA
from gym.domain.persistent_paper import SCHEMA as DECISION_SCHEMA
from gym.domain.portfolio_evidence_review import SCHEMA as REVIEW_SCHEMA
from gym.domain.strategy import digest
from gym.services import experiment_registry
from gym.services import paper_controller_cycle as cycles
from gym.services import paper_controller_records as controllers
from gym.services import paper_workspace as desk
from gym.services import persistent_paper as accounts
from gym.services import portfolio_evidence_review as reviews
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.paper_controller_inputs import (
    acquire_controller_input,
    publish_controller_input,
)
from gym.services.research_protocol import ResearchProtocol

START = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
OWNER, MANDATE, ACCOUNT = "review-owner", "review-mandate", "review-account"


def workspace_request():
    return {"owner_id": OWNER, "mandate_id": MANDATE, "account_ids": [ACCOUNT], "history_limit": 2}


def opening(account_id=ACCOUNT):
    return {"schema": ACCOUNT_SCHEMA, "initialization_id": "opening-" + account_id,
        "owner_id": OWNER, "mandate_id": MANDATE, "account_id": account_id,
        "venue_id": "paper", "quote_asset": "USDT", "opened_at": iso(START),
        "opening_cash": "200", "opening_positions": [
            {"symbol": "BTCUSDT", "quantity": "2", "cost_basis_quote": "30"}]}


def decision():
    return {"schema": DECISION_SCHEMA, "environment": "paper", "simulation": "FULL_FILL_AT_SUPPLIED_BOOK",
        "as_of": iso(START), "expires_at": iso(START + timedelta(minutes=5)),
        "mandate": {"owner_id": OWNER, "mandate_id": MANDATE, "account_id": ACCOUNT,
            "venue_id": "paper", "quote_asset": "USDT", "max_gross_weight": "0.5",
            "max_order_quote": "50", "max_total_notional": "100", "max_evidence_age_seconds": 3600,
            "max_quote_age_seconds": 60, "allowed_purposes": ["TACTICAL"],
            "min_horizon_seconds": 60, "max_horizon_seconds": 86400},
        "markets": [{"symbol": "BTCUSDT", "bid": "19", "ask": "20", "bid_size": "100", "ask_size": "100",
            "observed_at": iso(START), "available_at": iso(START), "fee_rate": "0"}], "proposals": []}


def plan(controller_id="review-controller", account_id=ACCOUNT):
    return {"schema": CONTROLLER_SCHEMA, "controller_id": controller_id, "producer_id": "review-producer",
        "owner_id": OWNER, "mandate_id": MANDATE, "account_id": account_id,
        "execution_policy": "DECLARED_POLICY_TARGETS_V1", "max_cycles": 2, "max_new_cycles": 1,
        "wall_seconds": 1, "worker_seconds": 20, "poll_seconds": 1, "source_max_age_seconds": 60,
        "rolling": {"window_seconds": 3600, "max_notional_quote": "100", "max_decisions": 2}}


def fixture(tmp_path, monkeypatch):
    clock = [START]
    for module in (experiment_registry, accounts, cycles, controllers, reviews, desk):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    root, evidence = tmp_path / "account", tmp_path / "evidence"
    initial = accounts.initialize_paper_account(root, opening())
    evidence.mkdir()
    with ResearchProtocol(evidence, store="demo", clock=lambda: clock[0]):
        pass
    return root, evidence, initial, clock


def register(root, evidence, tmp_path, value=None, store="demo"):
    return controllers.register_plan(root, value or plan(), {
        "inbox_root": str(tmp_path / "inbox"), "evidence_root": str(evidence),
        "delivery_root": str(tmp_path / "delivery")}, store)


def acquire(root, evidence, tmp_path):
    registered = register(root, evidence, tmp_path)
    source = {"schema": INPUT_SCHEMA, "producer_id": "review-producer", "sequence": 1,
        "produced_at": iso(START), "decision": decision(), "signals": [],
        "rights": {"basis": "synthetic-independent-witness", "allowed_uses": [
            "RESEARCH_READ", "DERIVE", "STORE", "DISPLAY"], "expires_at": iso(START + timedelta(hours=1))}}
    publish_controller_input(tmp_path / "inbox", source)
    cycle = controllers.acquire_cycle(root, registered,
        acquire_controller_input(tmp_path / "inbox", 1), "demo")
    return registered, cycle


def event_rows(root):
    with ExperimentRegistry(root, store="demo") as registry:
        return registry.conn.execute("SELECT seq,id,kind,parent,body FROM events ORDER BY seq").fetchall()


def review_request():
    return {"schema": REVIEW_SCHEMA, "request_id": "saved-review", "owner_id": OWNER,
        "mandate_id": MANDATE, "account_id": ACCOUNT, "expected_account_revision": 1,
        "as_of": iso(START), "expires_at": iso(START + timedelta(minutes=2)),
        "max_evidence_age_seconds": 60, "max_mark_age_seconds": 60,
        "marks": [{"asset": "BTC", "bid_quote": "50", "observed_at": iso(START),
            "available_at": iso(START), "source_ref": "synthetic-mark"}], "minimum_exposure_share": "0.1",
        "events": [{"event_id": "missing-note", "category": "FOOTNOTE", "reference": {
            "source_id": "absent-source", "series": "note", "subject": "paper:BTCUSDT",
            "kind": "NEWS", "unit": "text", "context_id": "d" * 64}, "affected_assets": ["BTC"],
            "association": {"kind": "DIRECT_SUBJECT", "basis": "Exact synthetic holding subject"},
            "rule": {"operator": "OBSERVED", "threshold": None}, "severity": "URGENT",
            "horizon_seconds": 1800, "review_due_at": iso(START + timedelta(hours=1))}],
        "routes": [{"route_id": "review-only", "min_horizon_seconds": 60,
            "max_horizon_seconds": 3600, "capacity": 0}]}


def test_newest_four_plans_are_bounded_and_other_account_store_are_excluded(tmp_path, monkeypatch):
    root, evidence, _, _ = fixture(tmp_path, monkeypatch)
    accounts.initialize_paper_account(root, opening("other-account"))
    accounts.initialize_paper_account(root, opening(), store="live")
    for number in range(6):
        register(root, evidence, tmp_path, plan("controller-" + str(number)))
    register(root, evidence, tmp_path, plan("foreign-account", "other-account"))
    register(root, evidence, tmp_path, plan("foreign-store"), store="live")
    before = event_rows(root)
    value = desk.paper_workspace(root, workspace_request())["accounts"][0]["controller_activity"]
    assert [row["controller_id"] for row in value["controllers"]] == [
        "controller-5", "controller-4", "controller-3", "controller-2"]
    assert value["older_controllers_omitted"] and value["limit"] == 4
    assert event_rows(root) == before
    with pytest.raises(ValueError, match="owners or mandates"):
        desk.paper_workspace(root, {**workspace_request(), "owner_id": "different-owner"})


def test_unresolved_cycle_is_visible_without_recovery_or_liveness_inference(tmp_path, monkeypatch):
    root, evidence, initial, _ = fixture(tmp_path, monkeypatch)
    _, cycle = acquire(root, evidence, tmp_path)
    before = event_rows(root)
    monkeypatch.setattr(cycles, "execute_controller_cycle", lambda *_args, **_kwargs: pytest.fail("read started worker"))
    value = desk.paper_workspace(root, workspace_request())["accounts"][0]["controller_activity"]["controllers"][0]
    assert value["latest_cycle"] == {"sequence": 1, "cycle_id": cycle["id"],
        "state": "PENDING_RECOVERY", "input_sha256": cycle["input_sha256"]}
    assert value["process_liveness"] == "NOT_INFERRED_FROM_RECEIPTS"
    assert event_rows(root) == before and accounts.read_paper_account(root, ACCOUNT) == initial


@pytest.mark.parametrize("field,value", [
    ("native_request_id", "unrelated-operation"), ("native_revision", 99), ("native_status", "SIMULATED")])
def test_completed_cycle_must_match_native_operation_fields(tmp_path, monkeypatch, field, value):
    root, evidence, _, _ = fixture(tmp_path, monkeypatch)
    _, cycle = acquire(root, evidence, tmp_path)
    original = cycles._finish

    def altered(registry, registered, acquired, report):
        assert report["state"] == "COMPLETED" and report[field] != value
        return original(registry, registered, acquired, {**report, field: value})

    with monkeypatch.context() as change:
        change.setattr(cycles, "_finish", altered)
        cycles.execute_controller_cycle(root, cycle["id"])
    native = accounts.read_paper_account(root, ACCOUNT)
    assert native["revision"] == 2 and native["report"]["status"] == "NO_ACTION"
    before = event_rows(root)
    with pytest.raises(ValueError):
        desk.paper_workspace(root, workspace_request())
    assert event_rows(root) == before


def test_completed_receipt_without_native_identity_cannot_bypass_verification(tmp_path, monkeypatch):
    root, evidence, _, _ = fixture(tmp_path, monkeypatch)
    registered, cycle = acquire(root, evidence, tmp_path)
    with ExperimentRegistry(root, store="demo") as registry:
        report = {"state": "COMPLETED", "funded_authority": False}
        controllers.append(registry, registered, "RESULT", {
            "report": report, "report_sha256": digest(report)}, parent=cycle["id"])
    with pytest.raises(ValueError):
        desk.paper_workspace(root, workspace_request())


@pytest.mark.parametrize("field", ["controller_id", "account_id"])
def test_receipt_identity_cannot_cross_its_cycle_scope(tmp_path, monkeypatch, field):
    root, evidence, _, _ = fixture(tmp_path, monkeypatch)
    registered, cycle = acquire(root, evidence, tmp_path)
    with ExperimentRegistry(root, store="demo") as registry:
        report = {"state": "REFUSED_NO_NATIVE_EFFECT", "reason": "synthetic refusal"}
        registry.append("RESEARCH_NOTES", cycle["id"], {"family": controllers.FAMILY,
            "record_type": "RESULT", "controller_id": registered["controller_id"],
            "account_id": registered["account_id"], field: "foreign-identity",
            "report": report, "report_sha256": digest(report)})
    with pytest.raises(ValueError):
        desk.paper_workspace(root, workspace_request())


def test_expired_review_remains_exact_historical_projection_without_payload_or_mutation(tmp_path, monkeypatch):
    root, evidence, initial, clock = fixture(tmp_path, monkeypatch)
    saved = reviews.assess_portfolio_evidence(root, review_request(), evidence_root=evidence)
    clock[0] += timedelta(days=8)
    monkeypatch.setattr(reviews, "capture_review_sources", lambda *_args: pytest.fail("workspace refreshed evidence"))
    before = event_rows(root)
    value = desk.paper_workspace(root, workspace_request())["accounts"][0]["latest_portfolio_review"]
    assert value["record_id"] == saved["record_id"] and value["account_revision"] == 1
    assert value["matches_current_revision"] is True
    assert value["scope"] == "RECORDED_REVIEW_SUMMARY_NOT_A_CURRENT_EVIDENCE_ASSESSMENT"
    assert value["source_rechecked_at_workspace_read"] is value["review_performed"] is False
    assert value["gross_holding_value_quote"] == "300"
    assert value["items"][0]["gross_exposure_share"] == "1/3"
    assert value["routing"]["routes"][0]["waiting_event_ids"] == ["missing-note"]
    assert "source_account" not in value and "observation" not in value["items"][0]
    assert "financial_journal_snapshot" not in json.dumps(value) and len(json.dumps(value)) < 8000
    assert event_rows(root) == before and accounts.read_paper_account(root, ACCOUNT) == initial


@pytest.mark.parametrize("field", ["owner_id", "mandate_id", "account_id"])
def test_latest_review_request_scope_matches_canonical_opening(tmp_path, monkeypatch, field):
    root, evidence, _, _ = fixture(tmp_path, monkeypatch)
    saved = reviews.assess_portfolio_evidence(root, review_request(), evidence_root=evidence)
    with ExperimentRegistry(root, store="demo") as registry:
        original = registry.read(saved["record_id"])
        value = {key: copy.deepcopy(item) for key, item in original.items()
            if key not in {"id", "kind", "parent", "store", "recorded_at", "events"}}
        value["request"][field] = "foreign-identity"
        value["request"]["request_id"] = value["request_id"] = "foreign-review"
        value["request_sha256"] = digest({"request": value["request"],
            "evidence_root": value["evidence_root"], "store": "demo"})
        registry.append("RESEARCH_NOTES", original["parent"], value)
    with pytest.raises(ValueError):
        desk.paper_workspace(root, workspace_request())
