"""Independent lifecycle transitions, native source changes and recovery boundaries."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import timedelta
from hashlib import sha256

import pytest

from gym.services import experiment_registry
from gym.services import thesis_lifecycle as service
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.research_protocol import ResearchProtocol
from tests.support import START
from tests.test_evidence_semantics import add, revision
from tests.test_investment_thesis import example, ingest


def policy(**overrides):
    return {"policy_id": "declared-review-policy", "max_active_theses": 4, "max_pending_reviews": 8,
            "review_capacity_per_window": 8, "window_seconds": 86400,
            "review_interval_seconds": 3600, "max_evaluation_age_seconds": 60, **overrides}


def version(name=None, **overrides):
    _, thesis = example()
    thesis["as_of"] = None
    if name is not None:
        thesis["thesis_id"] = name
    return {"thesis_id": thesis["thesis_id"], "version_tag": "v1", "owner_id": "declared-owner",
            "mandate_id": "research-only", "materiality": {"priority": "HIGH", "basis": "Synthetic declared priority, not observed loss"},
            "thesis": thesis, **overrides}


class Harness:
    def __init__(self, root, monkeypatch):
        self.root, self.evidence, self.now, self.counter = root / "lifecycle", root / "evidence", START, 0
        monkeypatch.setattr(service, "now_utc", lambda: self.now)
        monkeypatch.setattr(experiment_registry, "now_utc", lambda: self.now)
        self.rows, _ = example()
        self.evidence.mkdir()
        with ResearchProtocol(self.evidence, store="demo", clock=lambda: self.now) as ledger:
            self.source_ids = ingest(ledger, self.rows)

    def call(self, action, *, request_id=None, evidence=True, store="demo", **body):
        self.counter += 1
        request = {"schema": service.SCHEMA, "action": action, **body}
        if action != "queue":
            request["request_id"] = request_id or f"operation-{self.counter}"
        self.last = request
        result = service.thesis_lifecycle_action(self.root, request, store=store,
            evidence_root=self.evidence if evidence and action == "evaluate" else None)
        return result.get("event", result)

    def setup(self, rules=None, declaration=None):
        self.policy = self.call("register_policy", policy=rules or policy())
        self.version = self.call("register_version", policy_id=self.policy["id"], version=declaration or version())
        return self

    def evaluate(self, **kwargs):
        self.evaluation = self.call("evaluate", version_id=self.version["id"], **kwargs)
        return self.evaluation

    def review(self, disposition="ACCEPT_FOR_RESEARCH", evaluation_id="latest", **kwargs):
        if evaluation_id == "latest":
            evaluation_id = self.evaluation["id"]
        return self.call("review", version_id=self.version["id"], evaluation_id=evaluation_id,
                         disposition=disposition, reviewer_id="declared-reviewer", reason="Recorded documentary review, no authority", **kwargs)

    def queue(self, **kwargs):
        return self.call("queue", policy_id=self.policy["id"], through=kwargs.get("through"), as_of=kwargs.get("as_of"))

    def revise(self, value="70"):
        self.now += timedelta(seconds=1)
        with ResearchProtocol(self.evidence, store="demo", clock=lambda: self.now) as ledger:
            add(ledger, revision(self.rows[0], self.source_ids[0], self.now, value=value))


@pytest.fixture
def h(tmp_path, monkeypatch):
    return Harness(tmp_path, monkeypatch)


def test_native_evaluation_review_then_fresh_use_has_no_financial_authority(h):
    h.setup()
    assert h.version["admitted"] and len(h.queue()["queue_items"]) == 1
    source = h.evidence / "research_protocol.sqlite3"
    original = sha256(source.read_bytes()).hexdigest()
    initial = h.evaluate()
    assert initial["report"]["status"] == "HYPOTHETICAL_REVIEW"
    assert initial["source_observation_ids"] == sorted(h.source_ids)
    assert not initial["reference_gate"]["eligible_for_research_reference"]
    review = h.review()
    assert review["performed"] and not review["reviewer_authenticated"]
    h.now += timedelta(seconds=1)
    fresh = h.evaluate()
    assert fresh["review_basis_sha256"] == initial["review_basis_sha256"]
    assert fresh["previous_evaluation_id"] == initial["id"]
    assert fresh["reference_gate"]["eligible_for_research_reference"]
    assert not fresh["report"]["funded_authority"] and not fresh["report"]["order_submitted"]
    assert not fresh["reference_gate"]["source_authenticity_verified"]
    queue = h.queue()
    assert queue["queue_items"] == [] and queue["process_liveness"] == "UNKNOWN"
    assert not queue["eligible_for_research_reference"]
    assert sha256(source.read_bytes()).hexdigest() == original


def test_new_native_revision_retains_old_review_and_reopens_queue(h):
    h.setup()
    initial = h.evaluate()
    accepted = h.review()
    h.revise("70")
    changed = h.evaluate()
    assert changed["transition"] == {"from": "HYPOTHETICAL_REVIEW", "to": "INVALIDATED"}
    assert changed["review_basis_sha256"] != initial["review_basis_sha256"]
    assert changed["report"]["invalidation"][0]["value"] == "70"
    assert not changed["reference_gate"]["eligible_for_research_reference"]
    assert h.queue()["queue_items"][0]["latest_review_id"] == accepted["id"]
    rejected = h.review()
    assert not rejected["performed"] and "THESIS_NOT_USABLE" in rejected["failures"]
    assert len(h.queue()["queue_items"]) == 1
    h.review("ACKNOWLEDGE")
    assert h.queue()["queue_items"] == []
    assert not h.evaluate()["reference_gate"]["eligible_for_research_reference"]


def test_old_evaluation_cannot_approve_current_changed_basis(h):
    h.setup()
    initial = h.evaluate()
    h.revise("110")
    changed = h.evaluate()
    refusal = h.review(evaluation_id=initial["id"])
    assert refusal["performed"] is False and "REVIEW_MUST_BIND_LATEST_EVALUATION" in refusal["failures"]
    assert h.queue()["queue_items"][0]["latest_evaluation_id"] == changed["id"]


def test_capacity_exhaustion_retains_existing_invalidation_and_denied_versions(h):
    h.setup(rules=policy(max_active_theses=1, max_pending_reviews=1, review_capacity_per_window=1))
    h.evaluate()
    h.review()
    assert h.queue()["capacity"]["remaining_reviews"] == 0
    assert h.evaluate()["reference_gate"]["eligible_for_research_reference"]
    h.revise()
    invalid = h.evaluate()
    assert invalid["pending_review"] and "REVIEW_CAPACITY_EXCEEDED" in invalid["reference_gate"]["reasons"]
    denied = h.call("register_version", policy_id=h.policy["id"], version=version(version_tag="v2"))
    assert not denied["admitted"] and denied["supersedes_version_id"] is None
    deferred = h.review("ACKNOWLEDGE")
    assert not deferred["performed"] and "REVIEW_CAPACITY_UNAVAILABLE" in deferred["failures"]
    queue = h.queue()
    assert queue["denied_registration_ids"] == [denied["id"]]
    assert len(queue["queue_items"]) == 1 and queue["versions"][0]["lifecycle"] == "ACTIVE"
    h.now = START + timedelta(days=1)
    assert h.review("ACKNOWLEDGE")["performed"]
    assert h.queue()["capacity"]["performed_reviews"] == 1


@pytest.mark.parametrize("capacity,reason", [(None, "REVIEW_CAPACITY_UNKNOWN"), (0, "REVIEW_CAPACITY_EXCEEDED")])
def test_unknown_or_zero_review_capacity_never_means_unlimited(h, capacity, reason):
    h.setup(rules=policy(review_capacity_per_window=capacity))
    assert not h.version["admitted"] and reason in h.version["admission_failures"]
    assert h.queue()["versions"] == []
    with pytest.raises(ValueError, match="denied version"):
        h.evaluate()


def test_concurrent_registration_cannot_overbook_one_active_slot(h):
    h.policy = h.call("register_policy", policy=policy(max_active_theses=1, max_pending_reviews=1))
    requests = [{"schema": service.SCHEMA, "action": "register_version", "request_id": f"concurrent-{i}",
                 "policy_id": h.policy["id"], "version": version(f"thesis-{i}")} for i in (1, 2)]
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(lambda request: service.thesis_lifecycle_action(h.root, request), requests))
    assert sum(result["event"]["admitted"] for result in results) == 1
    queue = h.queue()
    assert queue["capacity"]["active_theses"] == 1 and len(queue["denied_registration_ids"]) == 1


def test_supersession_and_retirement_never_drop_unreviewed_old_versions(h):
    h.setup()
    first = h.version
    h.version = h.call("register_version", policy_id=h.policy["id"], version=version(version_tag="v2"))
    assert h.version["supersedes_version_id"] == first["id"]
    h.call("retire", version_id=h.version["id"], reason="Explicit local retirement with unresolved evidence")
    queue = h.queue()
    assert {row["lifecycle"] for row in queue["queue_items"]} == {"SUPERSEDED", "RETIRED"}
    assert queue["capacity"]["active_theses"] == 0
    h.review("ACKNOWLEDGE", evaluation_id=None)
    assert len(h.queue()["queue_items"]) == 1
    with pytest.raises(ValueError, match="active version"):
        h.evaluate()
    with pytest.raises(ValueError, match="active version"):
        h.call("evaluate", version_id=first["id"])


@pytest.mark.parametrize("declaration,reason", [
    ({"owner_id": None}, "OWNER_OR_MANDATE_UNKNOWN"),
    ({"mandate_id": None}, "OWNER_OR_MANDATE_UNKNOWN"),
    ({"materiality": {"priority": "UNKNOWN", "basis": "No actual holding consequence supplied"}}, "MATERIALITY_UNKNOWN"),
])
def test_unknown_owner_mandate_and_materiality_remain_blocked_declarations(h, declaration, reason):
    h.setup(declaration=version(**declaration))
    report = h.evaluate()
    assert reason in report["reference_gate"]["reasons"]
    review = h.review()
    assert not review["performed"] and reason in review["failures"]
    assert h.queue()["queue_items"]


def test_expiry_stale_evaluation_and_review_deadline_never_invent_fresh_monitoring(h):
    h.setup()
    h.evaluate()
    h.now += timedelta(seconds=61)
    assert "MONITORING_MISSING_OR_STALE" in h.review()["failures"]
    h.evaluate()
    h.review()
    h.now += timedelta(seconds=3600)
    assert h.queue()["queue_items"]
    h.now = START + timedelta(days=1)
    expired = h.evaluate()
    assert expired["report"]["reason"] == "THESIS_EXPIRED" and not expired["source_observation_ids"]
    assert not expired["reference_gate"]["eligible_for_research_reference"]


def test_missing_evidence_is_retained_failure_without_initializing_evidence_root(h):
    h.setup()
    result = h.evaluate(evidence=False)
    assert result["report"]["reason"] == "EVIDENCE_JOURNAL_UNAVAILABLE"
    absent = h.evidence.parent / "absent"
    request = {"schema": service.SCHEMA, "action": "evaluate", "request_id": "missing-file", "version_id": h.version["id"]}
    failed = service.thesis_lifecycle_action(h.root, request, evidence_root=absent)["event"]
    assert failed["report"]["reason"] == "NATIVE_EVALUATION_FAILED" and not absent.exists()
    assert failed["previous_evaluation_id"] == result["id"]
    assert h.queue()["queue_items"]


def test_operation_retry_and_version_policy_identity_cannot_rewrite_history(h):
    h.setup()
    initial = h.evaluate(request_id="fixed-evaluation")
    retry = service.thesis_lifecycle_action(h.root, h.last, evidence_root=h.evidence)
    assert retry["idempotent"] and retry["event"] == initial
    with pytest.raises(ValueError, match="different immutable"):
        service.thesis_lifecycle_action(h.root, h.last, evidence_root=h.evidence.parent / "different-evidence")
    with pytest.raises(ValueError, match="redefine"):
        h.call("register_version", policy_id=h.policy["id"], version=version(owner_id="changed-owner"))
    other = h.call("register_policy", policy=policy(policy_id="renamed-policy"))
    with pytest.raises(ValueError, match="cannot move policies"):
        h.call("register_version", policy_id=other["id"], version=version(version_tag="v2"))
    assert len(h.queue()["versions"]) == 1


def test_interruption_before_commit_rolls_back_and_exact_retry_recovers(h, monkeypatch):
    h.setup()
    original = ExperimentRegistry.append
    def interrupted(registry, *args, **kwargs):
        original(registry, *args, **kwargs)
        raise KeyboardInterrupt("synthetic crash before transaction commit")
    monkeypatch.setattr(ExperimentRegistry, "append", interrupted)
    with pytest.raises(KeyboardInterrupt):
        h.evaluate(request_id="interrupted-evaluation")
    saved = deepcopy(h.last)
    assert h.queue()["versions"][0]["latest_evaluation_id"] is None
    monkeypatch.setattr(ExperimentRegistry, "append", original)
    result = service.thesis_lifecycle_action(h.root, saved, evidence_root=h.evidence)
    assert not result["idempotent"]
    repeated = service.thesis_lifecycle_action(h.root, saved, evidence_root=h.evidence)
    assert repeated["idempotent"] and repeated["event"]["id"] == result["event"]["id"]


def test_queue_snapshot_is_read_only_repeatable_and_chain_bound(h):
    h.setup()
    before = h.queue()
    snapshot_request = {"schema": service.SCHEMA, "action": "queue", "policy_id": h.policy["id"],
                        "through": before["through"], "as_of": before["as_of"]}
    path = h.root / "experiments.sqlite3"
    original = sha256(path.read_bytes()).hexdigest()
    assert service.thesis_lifecycle_action(h.root, snapshot_request) == before
    assert sha256(path.read_bytes()).hexdigest() == original
    h.now += timedelta(seconds=1)
    h.evaluate()
    assert service.thesis_lifecycle_action(h.root, snapshot_request) == before
    with pytest.raises(ValueError, match="precede"):
        h.queue(as_of=before["as_of"])
    with sqlite3.connect(path) as conn:
        conn.execute("DROP TRIGGER frozen_event")
        row = conn.execute("SELECT seq,body FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        changed = json.loads(row[1])
        changed["previous_event_sha256"] = "f" * 64
        conn.execute("UPDATE events SET body=? WHERE seq=?", (json.dumps(changed), row[0]))
        conn.execute("CREATE TRIGGER frozen_event BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'immutable event'); END")
    with pytest.raises(ValueError, match="digest, chain"):
        h.queue()


@pytest.mark.parametrize("kind", ["absent", "empty", "unrelated"])
def test_queue_never_initializes_or_migrates_missing_empty_or_wrong_journal(tmp_path, kind):
    root = tmp_path / "root"
    path = root / "experiments.sqlite3"
    if kind != "absent":
        root.mkdir()
        if kind == "empty":
            path.touch()
        else:
            with sqlite3.connect(path) as conn:
                conn.execute("CREATE TABLE foreign_data(value)")
        before = path.read_bytes()
    request = {"schema": service.SCHEMA, "action": "queue", "policy_id": "a" * 64, "through": None, "as_of": None}
    with pytest.raises(ValueError):
        service.thesis_lifecycle_action(root, request)
    if kind == "absent":
        assert not root.exists()
    else:
        assert path.read_bytes() == before and list(root.iterdir()) == [path]


@pytest.mark.parametrize("change", [
    {"review_capacity_per_window": True}, {"review_capacity_per_window": -1}, {"review_capacity_per_window": 129},
    {"max_active_theses": 0}, {"max_pending_reviews": 129}, {"window_seconds": 0},
    {"max_evaluation_age_seconds": 3601}, {"review_interval_seconds": "3600"},
])
def test_malformed_policy_has_no_implicit_capacity(h, change):
    with pytest.raises(ValueError):
        h.call("register_policy", policy=policy(**change))


@pytest.mark.parametrize("change", [{"owner_id": []}, {"materiality": {"priority": "VERIFIED", "basis": "x"}},
                                   {"version_tag": ""}])
def test_malformed_version_is_not_an_admitted_thesis(h, change):
    h.policy = h.call("register_policy", policy=policy())
    with pytest.raises(ValueError):
        h.call("register_version", policy_id=h.policy["id"], version=version(**change))
    assert h.queue()["versions"] == []


def test_caller_cannot_submit_report_status_clock_or_json_evidence_path(h):
    h.setup()
    for extra in ({"report": {"status": "HYPOTHETICAL_REVIEW"}}, {"as_of": START.isoformat()}, {"evidence_root": str(h.evidence)}):
        with pytest.raises(ValueError, match="fields"):
            h.call("evaluate", version_id=h.version["id"], **extra)
    with pytest.raises(ValueError, match="identity"):
        h.call("evaluate", store="live", version_id=h.version["id"])
    for value in (True, [], 12):
        with pytest.raises(ValueError):
            h.queue(as_of=value)


@pytest.mark.parametrize("transition", ["retire", "supersede"])
def test_terminal_transition_retains_overdue_previously_accepted_review(h, transition):
    h.setup()
    evaluation = h.evaluate()
    accepted = h.review()
    h.now += timedelta(seconds=policy()["review_interval_seconds"])
    assert h.queue()["queue_items"][0]["latest_review_id"] == accepted["id"]
    original = h.version["id"]
    if transition == "retire":
        retired = h.call("retire", version_id=original, reason="End monitoring after its review became overdue")
        assert retired["unresolved_review_retained"]
    else:
        replacement = h.call("register_version", policy_id=h.policy["id"], version=version(version_tag="v2"))
        assert replacement["admitted"] and replacement["supersedes_version_id"] == original
    item = next(row for row in h.queue()["versions"] if row["version_id"] == original)
    assert item["pending_review"], "An already overdue obligation must survive leaving ACTIVE"
    assert h.review("ACKNOWLEDGE", evaluation_id=evaluation["id"])["performed"]
    retry = service.thesis_lifecycle_action(h.root, h.last)
    assert retry["idempotent"]
    assert all(row["version_id"] != original for row in h.queue()["queue_items"])
    assert h.queue()["capacity"]["performed_reviews"] == 2
    h.now += timedelta(days=1)
    assert all(row["version_id"] != original for row in h.queue()["queue_items"])


@pytest.mark.parametrize("schema_change", ["missing-retention-trigger", "unrelated-table"])
def test_queue_refuses_unsupported_retention_or_schema_without_mutation(h, schema_change):
    h.setup()
    path = h.root / "experiments.sqlite3"
    with sqlite3.connect(path) as conn:
        if schema_change == "missing-retention-trigger":
            conn.execute("DROP TRIGGER retain_event")
        else:
            conn.execute("CREATE TABLE foreign_data(value)")
        conn.execute("PRAGMA journal_mode=DELETE")
    before = path.read_bytes()
    with pytest.raises(ValueError, match="schema|retention"):
        h.queue()
    assert path.read_bytes() == before


def test_replacement_cannot_admit_itself_by_erasing_an_overdue_review(h):
    h.setup(rules=policy(max_pending_reviews=1, review_capacity_per_window=2))
    h.evaluate()
    h.review()
    h.now += timedelta(seconds=policy()["review_interval_seconds"])
    assert h.queue()["capacity"]["pending_reviews"] == 1
    replacement = h.call("register_version", policy_id=h.policy["id"], version=version(version_tag="v2"))
    assert not replacement["admitted"]
    assert set(replacement["admission_failures"]) == {"REVIEW_CAPACITY_EXCEEDED", "REVIEW_BACKLOG_LIMIT_EXCEEDED"}
    queue = h.queue()
    assert queue["capacity"]["active_theses"] == 1
    assert queue["queue_items"][0]["version_id"] == h.version["id"]


@pytest.mark.parametrize("transition", ["retire", "supersede"])
def test_terminal_versions_do_not_acquire_new_periodic_deadlines(h, transition):
    h.setup()
    h.evaluate()
    h.review()
    original = h.version["id"]
    h.now += timedelta(seconds=1)
    if transition == "retire":
        h.call("retire", version_id=original, reason="End current monitoring before another review is due")
    else:
        h.call("register_version", policy_id=h.policy["id"], version=version(version_tag="v2"))
        h.now += timedelta(seconds=policy()["review_interval_seconds"])
        h.call("retire", version_id=original, reason="Retire an already superseded historical version")
    h.now += timedelta(days=1)
    assert all(row["version_id"] != original for row in h.queue()["queue_items"])


def test_supported_queue_retains_delete_journal_mode_and_reads_live_wal(h):
    h.setup()
    path = h.root / "experiments.sqlite3"
    with sqlite3.connect(path) as conn:
        assert conn.execute("PRAGMA journal_mode=DELETE").fetchone() == ("delete",)
    original = path.read_bytes()
    assert h.queue()["capacity"]["active_theses"] == 1
    assert path.read_bytes() == original
    with sqlite3.connect(path) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone() == ("delete",)
    with ExperimentRegistry(h.root, store="demo") as writer:
        writer.conn.execute("PRAGMA wal_autocheckpoint=0")
        h.call("retire", version_id=h.version["id"], reason="Committed while a WAL writer remains open")
        assert path.with_name(path.name + "-wal").stat().st_size > 0
        item = h.queue()["versions"][0]
        assert item["lifecycle"] == "RETIRED" and item["pending_review"]


def test_receipt_time_cannot_refresh_an_aged_native_evidence_evaluation(h, monkeypatch):
    h.setup()
    h.evaluate()
    h.review()
    evaluate = service.evaluate_thesis

    def slow_evaluation(reader, request):
        result = evaluate(reader, request)
        h.now += timedelta(seconds=61)
        return result

    monkeypatch.setattr(service, "evaluate_thesis", slow_evaluation)
    result = h.evaluate()
    assert result["recorded_at"] != result["report"]["consumed_at"]
    assert not result["reference_gate"]["eligible_for_research_reference"]
    assert "MONITORING_MISSING_OR_STALE" in result["reference_gate"]["reasons"]
    refused = h.review()
    assert not refused["performed"] and "MONITORING_MISSING_OR_STALE" in refused["failures"]


def test_clock_regression_during_native_evaluation_cannot_commit_a_backdated_receipt(h, monkeypatch):
    h.setup()
    before = h.queue()
    evaluate = service.evaluate_thesis

    def regressing_clock(reader, request):
        result = evaluate(reader, request)
        h.now -= timedelta(seconds=1)
        return result

    monkeypatch.setattr(service, "evaluate_thesis", regressing_clock)
    with pytest.raises(ValueError, match="clock"):
        h.evaluate(request_id="regressed-evaluation")
    h.now = START
    assert h.queue() == before


def test_backward_native_append_receipt_rolls_back_and_original_request_recovers(h, monkeypatch):
    h.setup()
    h.now += timedelta(seconds=1)
    before = h.queue()
    monkeypatch.setattr(experiment_registry, "now_utc", lambda: START)
    with pytest.raises(ValueError, match="receipt clock"):
        h.call("retire", version_id=h.version["id"], request_id="receipt-clock-retry", reason="Retain transaction boundary")
    request = deepcopy(h.last)
    assert h.queue() == before
    monkeypatch.setattr(experiment_registry, "now_utc", lambda: h.now)
    recovered = service.thesis_lifecycle_action(h.root, request)
    assert not recovered["idempotent"] and recovered["event"]["record_type"] == "RETIREMENT"
    assert service.thesis_lifecycle_action(h.root, request)["idempotent"]


def test_queue_refuses_backward_native_receipts_even_when_event_hashes_are_valid(h, monkeypatch):
    h.setup()
    monkeypatch.setattr(experiment_registry, "now_utc", lambda: START - timedelta(seconds=1))
    with ExperimentRegistry(h.root, store="demo") as writer:
        writer.append("RESEARCH_NOTES", h.version["id"], {
            "family": service.FAMILY, "record_type": "RETIREMENT", "operation_id": "old-clock-record",
            "request_sha256": "a" * 64, "previous_event_sha256": h.version["id"],
            "policy_id": h.policy["id"], "version_id": h.version["id"],
            "reason": "Synthetic native writer outside the lifecycle adapter", "previous_lifecycle": "ACTIVE",
            "unresolved_review_retained": True,
        })
    with pytest.raises(ValueError, match="clock regressed"):
        h.queue()


def monitor(h, *, max_evaluations=1, **overrides):
    request = {"schema": service.MONITOR_SCHEMA, "policy_id": h.policy["id"],
               "max_evaluations": max_evaluations, **overrides}
    return service.thesis_monitor_tick(h.root, request, evidence_root=h.evidence)


def test_lifecycle_record_limit_preserves_readable_history(h, monkeypatch):
    h.setup()
    monkeypatch.setattr(service, "MAX_RECORDS", 2)
    before = h.queue()
    with pytest.raises(ValueError, match="bounded journal"):
        h.evaluate()
    assert h.queue() == before
    result = monitor(h)
    assert result["due_count"] == result["deferred_count"] == 1
    assert result["processed_count"] == result["journal_capacity_remaining"] == 0
    assert h.queue() == before


def test_monitor_native_cadence_detects_revision_and_never_approves(h):
    h.setup()
    first = monitor(h)
    assert first["processed_count"] == 1
    initial = first["evaluations"][0]
    assert initial["report_status"] == "HYPOTHETICAL_REVIEW"
    assert initial["pending_review"]
    assert monitor(h)["processed_count"] == 0
    h.now += timedelta(seconds=59)
    assert monitor(h)["processed_count"] == 0
    h.revise("70")
    result = monitor(h)
    event = result["evaluations"][0]
    assert event["report_status"] == "INVALIDATED" and event["pending_review"]
    assert event["evaluation_id"] != initial["evaluation_id"]
    assert not result["funded_authority"] and not result["order_submitted"]
    assert not result["eligible_for_research_reference"] and not result["reviewer_authenticated"]
    assert result["delivery"] == "LOCAL_RECEIPT_ONLY"
    assert h.queue()["queue_items"][0]["latest_evaluation_id"] == event["evaluation_id"]


def test_monitor_budget_defers_due_versions_without_duplicate_effects(h):
    h.setup()
    other = h.call("register_version", policy_id=h.policy["id"], version=version("other-thesis"))
    assert other["admitted"]
    first = monitor(h)
    assert (first["due_count"], first["processed_count"], first["deferred_count"]) == (2, 1, 1)
    second = monitor(h)
    assert second["processed_count"] == 1 and second["deferred_count"] == 0
    assert {first["evaluations"][0]["version_id"], second["evaluations"][0]["version_id"]} == {
        h.version["id"], other["id"],
    }
    assert monitor(h)["processed_count"] == 0


def test_monitor_concurrent_ticks_share_native_due_state(h):
    h.setup()
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(lambda _: monitor(h), range(2)))
    assert sum(result["processed_count"] for result in results) == 1
    assert h.queue()["versions"][0]["latest_evaluation_id"]


def test_monitor_expired_and_retired_versions_are_not_repeated(h):
    h.setup()
    monitor(h)
    h.now = START + timedelta(days=1)
    expired = monitor(h)
    assert expired["evaluations"][0]["report_reason"] == "THESIS_EXPIRED"
    assert monitor(h)["processed_count"] == 0
    h.call("retire", version_id=h.version["id"], reason="Retain unresolved terminal obligation")
    assert monitor(h)["processed_count"] == 0
    assert h.queue()["queue_items"][0]["lifecycle"] == "RETIRED"


def test_monitor_interruption_rolls_back_whole_batch(h, monkeypatch):
    h.setup()
    before = h.queue()
    original = ExperimentRegistry.append

    def interrupted(registry, *args, **kwargs):
        original(registry, *args, **kwargs)
        raise KeyboardInterrupt("synthetic monitor interruption")

    monkeypatch.setattr(ExperimentRegistry, "append", interrupted)
    with pytest.raises(KeyboardInterrupt):
        monitor(h)
    assert h.queue() == before
    monkeypatch.setattr(ExperimentRegistry, "append", original)
    assert monitor(h)["processed_count"] == 1
    assert monitor(h)["processed_count"] == 0


@pytest.mark.parametrize("budget", [0, 33, True, 1.5])
def test_monitor_rejects_invalid_budget_without_writes(h, budget):
    h.setup()
    before = h.queue()
    with pytest.raises(ValueError, match="monitor evaluation budget"):
        monitor(h, max_evaluations=budget)
    assert h.queue() == before


def test_monitor_refuses_absent_registry_and_caller_supplied_clock(tmp_path):
    root = tmp_path / "absent"
    request = {"schema": service.MONITOR_SCHEMA, "policy_id": "a" * 64, "max_evaluations": 1}
    with pytest.raises(ValueError):
        service.thesis_monitor_tick(root, request)
    with pytest.raises(ValueError, match="fields"):
        service.thesis_monitor_tick(root, {**request, "as_of": START.isoformat()})
    assert not root.exists()
