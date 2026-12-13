"""Outbox recovery distinguishes attempts, HTTP acceptance and human reports."""

import copy
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest

from gym.domain.model import iso
from gym.domain.portfolio_notifications import AUTHORIZATION, endpoint_sha256
from gym.services import portfolio_notifications as notifications
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.persistent_paper import read_paper_account
from gym.services.portfolio_evidence_review import assess_portfolio_evidence
from tests.support import START
from tests.test_portfolio_evidence_review import setup as review_setup

ENDPOINT = "https://notifications.example.invalid/private-endpoint-token"


def setup(tmp_path, monkeypatch, *, attempts=3):
    root, evidence, initial, value, clock, _, _ = review_setup(tmp_path, monkeypatch)
    monkeypatch.setattr(notifications, "now_utc", lambda: clock["at"])
    review = assess_portfolio_evidence(root, value, evidence_root=evidence)
    request = {"schema": "tradinggym-portfolio-notification/1", "request_id": "queue-1", "notification_id": "risk-1",
        "owner_id": "declared-owner", "mandate_id": "research-mandate", "account_id": "case-1",
        "review_record_id": review["record_id"], "report_sha256": review["report_sha256"],
        "destination": {"destination_id": "operator", "endpoint_sha256": endpoint_sha256(ENDPOINT),
                        "transport": "HTTPS_WEBHOOK"},
        "as_of": iso(clock["at"]), "expires_at": review["report"]["expires_at"],
        "max_attempts": attempts, "retry_seconds": 5}
    queued = notifications.enqueue_portfolio_notification(root, request)
    return root, initial, clock, request, queued


def dispatch(clock, request_id="send-1"):
    return {"schema": "tradinggym-notification-dispatch/1", "request_id": request_id, "notification_id": "risk-1",
            "destination_id": "operator", "as_of": iso(clock["at"]), "authorization": AUTHORIZATION}


def resolve(clock, attempt, outcome="CONFIRMED_ACCEPTED"):
    return {"schema": "tradinggym-notification-reconciliation/1", "request_id": "resolve-1", "notification_id": "risk-1",
        "destination_id": "operator", "attempt_id": attempt["attempt_id"], "outcome": outcome,
        "observed_at": iso(clock["at"]), "known_at": iso(clock["at"]), "evidence_ref": "operator-receipt-1",
        "basis": "DECLARED_OPERATOR_RECONCILIATION"}


def ack(clock, queued):
    return {"schema": "tradinggym-notification-acknowledgement/1", "request_id": "ack-1", "notification_id": "risk-1",
        "destination_id": "operator", "payload_sha256": queued["payload_sha256"],
        "observed_at": iso(clock["at"]), "known_at": iso(clock["at"]), "evidence_ref": "human-ack-receipt",
        "basis": "DECLARED_HUMAN_ACKNOWLEDGEMENT"}


def rows(root):
    with ExperimentRegistry(root, store="demo") as registry:
        return registry.conn.execute("SELECT id,body FROM events ORDER BY seq").fetchall()


def accepted(*_args, **_kwargs):
    return {"status": "TRANSPORT_ACCEPTED", "http_status": 202}


def test_queue_transport_and_human_ack_are_distinct_and_retry_safe(tmp_path, monkeypatch):
    root, initial, clock, request, queued = setup(tmp_path, monkeypatch)
    assert queued["status"] == "QUEUED" and not queued["external_delivery_attempted"]
    calls = []

    def transport(endpoint, payload, key, **kwargs):
        calls.append((endpoint, payload, key, kwargs))
        return accepted()

    sent = notifications.dispatch_portfolio_notification(root, dispatch(clock), endpoint=ENDPOINT,
        bearer_token="never-persist-this-secret", transport=transport)
    assert sent["status"] == "TRANSPORT_ACCEPTED" and not sent["human_acknowledgement_reported"]
    assert notifications.dispatch_portfolio_notification(root, dispatch(clock), transport=transport) == sent
    assert len(calls) == 1
    body = json.loads(calls[0][1])
    assert body["review_record_id"] == request["review_record_id"] and body["selected_event_ids"] == ["risk-note"]
    saved = notifications.acknowledge_portfolio_notification(root, ack(clock, queued))
    assert saved["status"] == "HUMAN_ACKNOWLEDGEMENT_REPORTED" and not saved["human_identity_verified"]
    assert notifications.acknowledge_portfolio_notification(root, ack(clock, queued)) == saved
    status = notifications.read_portfolio_notification(root, "risk-1")
    assert status["status"] == "HUMAN_ACKNOWLEDGEMENT_REPORTED" and status["read_only"]
    assert notifications.enqueue_portfolio_notification(root, request) == queued
    assert read_paper_account(root, "case-1") == initial
    encoded = json.dumps(rows(root))
    assert ENDPOINT not in encoded and "never-persist-this-secret" not in encoded
    assert "Funds are restricted" not in json.dumps(body)


@pytest.mark.parametrize("failure", ["timeout", "process-death", "invalid-adapter-result"])
def test_uncertain_attempt_cannot_be_retried_until_explicit_reconciliation(tmp_path, monkeypatch, failure):
    root, _, clock, _, queued = setup(tmp_path, monkeypatch)

    def transport(*_args, **_kwargs):
        if failure == "timeout":
            raise TimeoutError("endpoint-or-secret-that-must-not-be-journaled")
        if failure == "process-death":
            raise KeyboardInterrupt()
        return {"status": "TRANSPORT_ACCEPTED", "http_status": None}

    if failure == "process-death":
        with pytest.raises(KeyboardInterrupt):
            notifications.dispatch_portfolio_notification(root, dispatch(clock), endpoint=ENDPOINT, transport=transport)
        sent = notifications.dispatch_portfolio_notification(root, dispatch(clock), transport=transport)
    else:
        sent = notifications.dispatch_portfolio_notification(root, dispatch(clock), endpoint=ENDPOINT, transport=transport)
    assert sent["status"] == "DELIVERY_OUTCOME_UNKNOWN"
    with pytest.raises(ValueError, match="reconciliation"):
        notifications.dispatch_portfolio_notification(root, dispatch(clock, "unsafe-resend"), endpoint=ENDPOINT,
            transport=lambda *_args, **_kwargs: pytest.fail("uncertain notification resent"))
    with pytest.raises(ValueError, match="accepted"):
        notifications.acknowledge_portfolio_notification(root, ack(clock, queued))
    receipt = notifications.reconcile_portfolio_notification(root, resolve(clock, sent))
    assert notifications.reconcile_portfolio_notification(root, resolve(clock, sent)) == receipt
    assert notifications.read_portfolio_notification(root, "risk-1")["status"] == "TRANSPORT_ACCEPTED"
    assert "endpoint-or-secret" not in json.dumps(rows(root))


def test_definite_unsent_and_reconciled_negative_retry_obey_delay_budget_and_fixed_key(tmp_path, monkeypatch):
    root, _, clock, _, _ = setup(tmp_path, monkeypatch, attempts=3)
    keys = []

    def unsent(_endpoint, _payload, key, **_kwargs):
        keys.append(key)
        return {"status": "DEFINITELY_NOT_SENT", "http_status": None}

    notifications.dispatch_portfolio_notification(root, dispatch(clock), endpoint=ENDPOINT, transport=unsent)
    with pytest.raises(ValueError, match="not due"):
        notifications.dispatch_portfolio_notification(root, dispatch(clock, "too-early"), endpoint=ENDPOINT, transport=unsent)
    clock["at"] += timedelta(seconds=5)
    unknown = notifications.dispatch_portfolio_notification(root, dispatch(clock, "send-2"), endpoint=ENDPOINT,
        transport=lambda *_args, **_kwargs: {"status": "DELIVERY_OUTCOME_UNKNOWN", "http_status": 503})
    notifications.reconcile_portfolio_notification(root, resolve(clock, unknown, "CONFIRMED_NOT_ACCEPTED"))
    clock["at"] += timedelta(seconds=5)
    notifications.dispatch_portfolio_notification(root, dispatch(clock, "send-3"), endpoint=ENDPOINT, transport=unsent)
    assert len(keys) == 2 and keys[0] == keys[1]
    clock["at"] += timedelta(seconds=5)
    with pytest.raises(ValueError, match="budget"):
        notifications.dispatch_portfolio_notification(root, dispatch(clock, "over-budget"), endpoint=ENDPOINT, transport=unsent)
    assert notifications.read_portfolio_notification(root, "risk-1")["attempts_remaining"] == 0


def test_lost_commit_ack_returns_saved_acceptance_without_second_send(tmp_path, monkeypatch):
    root, _, clock, _, _ = setup(tmp_path, monkeypatch)
    original = notifications._save_outcome

    def lose_ack(registry, *args):
        original(registry, *args)
        registry.conn.commit()
        raise OSError("simulated acknowledgement loss")

    monkeypatch.setattr(notifications, "_save_outcome", lose_ack)
    with pytest.raises(OSError):
        notifications.dispatch_portfolio_notification(root, dispatch(clock), endpoint=ENDPOINT, transport=accepted)
    result = notifications.dispatch_portfolio_notification(root, dispatch(clock),
        transport=lambda *_args, **_kwargs: pytest.fail("committed notification resent"))
    assert result["status"] == "TRANSPORT_ACCEPTED"


def test_concurrent_exact_dispatches_make_one_transport_call(tmp_path, monkeypatch):
    root, _, clock, _, _ = setup(tmp_path, monkeypatch)
    calls = []

    def transport(*_args, **_kwargs):
        calls.append(True)
        return accepted()

    def send(_):
        return notifications.dispatch_portfolio_notification(root, dispatch(clock), endpoint=ENDPOINT, transport=transport)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(send, range(2)))
    assert results[0] == results[1] and len(calls) == 1


@pytest.mark.parametrize("change", ["endpoint", "destination", "authorization", "future", "expired", "credential"])
def test_invalid_new_delivery_leaves_no_attempt(tmp_path, monkeypatch, change):
    root, _, clock, _, _ = setup(tmp_path, monkeypatch)
    value, endpoint, token = dispatch(clock), ENDPOINT, None
    if change == "endpoint":
        endpoint += "-changed"
    elif change == "destination":
        value["destination_id"] = "somebody-else"
    elif change == "authorization":
        value["authorization"] = "IMPLIED"
    elif change == "future":
        value["as_of"] = iso(clock["at"] + timedelta(seconds=1))
    elif change == "credential":
        token = "invalid\r\ncredential"
    else:
        clock["at"] = START + timedelta(days=1)
    before = rows(root)
    with pytest.raises(ValueError):
        notifications.dispatch_portfolio_notification(root, value, endpoint=endpoint, bearer_token=token,
            transport=lambda *_args, **_kwargs: pytest.fail("invalid notification delivered"))
    assert rows(root) == before


@pytest.mark.parametrize("change", ["owner_id", "report_sha256", "review_record_id", "expires_at"])
def test_queued_notification_must_match_verified_review(tmp_path, monkeypatch, change):
    root, _, _, request, _ = setup(tmp_path, monkeypatch)
    request = copy.deepcopy(request)
    request.update(notification_id="new-notification", request_id="new-queue")
    if change.endswith("sha256") or change == "review_record_id":
        request[change] = "0" * 64
    elif change == "expires_at":
        request[change] = iso(START + timedelta(days=1))
    else:
        request[change] = "different-owner"
    before = rows(root)
    with pytest.raises(ValueError):
        notifications.enqueue_portfolio_notification(root, request)
    assert rows(root) == before


def test_read_only_status_preserves_empty_journal_schema_and_does_not_create_missing_root(tmp_path):
    absent = tmp_path / "absent"
    with pytest.raises(ValueError):
        notifications.read_portfolio_notification(absent, "risk-1")
    assert not absent.exists()
    empty = tmp_path / "empty"
    empty.mkdir()
    path = empty / "experiments.sqlite3"
    sqlite3.connect(path).close()
    original = path.read_bytes()
    with pytest.raises(ValueError):
        notifications.read_portfolio_notification(empty, "risk-1")
    assert path.read_bytes() == original


def test_historical_retrieval_after_expiry_and_ack_rejects_changed_payload(tmp_path, monkeypatch):
    root, _, clock, request, queued = setup(tmp_path, monkeypatch)
    original = dispatch(clock)
    sent = notifications.dispatch_portfolio_notification(root, original, endpoint=ENDPOINT, transport=accepted)
    value = ack(clock, queued)
    value["payload_sha256"] = "0" * 64
    before = rows(root)
    with pytest.raises(ValueError, match="exact accepted"):
        notifications.acknowledge_portfolio_notification(root, value)
    assert rows(root) == before
    clock["at"] = START + timedelta(days=1)
    assert notifications.enqueue_portfolio_notification(root, request) == queued
    assert notifications.dispatch_portfolio_notification(root, original) == sent
    status = notifications.read_portfolio_notification(root, "risk-1")
    assert status["expired_at_read"] and status["status"] == "TRANSPORT_ACCEPTED"


def test_clock_rollback_after_send_preserves_uncertain_attempt_and_no_false_outcome(tmp_path, monkeypatch):
    root, _, clock, _, _ = setup(tmp_path, monkeypatch)
    original = dispatch(clock)

    def send_then_rewind(*_args, **_kwargs):
        clock["at"] -= timedelta(seconds=1)
        return accepted()

    with pytest.raises(ValueError, match="precedes"):
        notifications.dispatch_portfolio_notification(root, original, endpoint=ENDPOINT, transport=send_then_rewind)
    clock["at"] += timedelta(seconds=1)
    result = notifications.dispatch_portfolio_notification(root, original,
        transport=lambda *_args, **_kwargs: pytest.fail("uncertain delivery resent after rollback"))
    assert result["status"] == "DELIVERY_OUTCOME_UNKNOWN" and result["outcome_record_id"] is None


def test_new_operation_identity_cannot_modify_an_already_queued_notification(tmp_path, monkeypatch):
    root, _, _, request, queued = setup(tmp_path, monkeypatch)
    before = rows(root)
    for changes in ({"max_attempts": 10}, {"request_id": "a-new-name"}):
        with pytest.raises(ValueError, match="identity"):
            notifications.enqueue_portfolio_notification(root, {**request, **changes})
    assert rows(root) == before
    assert notifications.enqueue_portfolio_notification(root, request) == queued
