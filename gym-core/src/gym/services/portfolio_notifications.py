"""Durable review-notification outbox with explicit reconciliation and acknowledgement.

No background dispatch occurs. A caller must explicitly authorize each attempt
and supply the pinned endpoint outside the journal. Network effects cannot be
rolled back: an interrupted attempt remains uncertain until reconciled.
"""

import copy
import json
from pathlib import Path

from ..adapters.notification_webhook import send_webhook
from ..domain.decision_contracts import identifier
from ..domain.market_models import instant
from ..domain.model import iso, now_utc
from ..domain.portfolio_notifications import (
    endpoint_sha256,
    validate_bearer_token,
    validate_outcome,
    validate_request,
)
from ..domain.strategy import digest
from ._journal_lock import journal_lock
from .experiment_registry import ExperimentRegistry
from .portfolio_notification_records import (
    FAMILY,
    _reduce,
    encode_payload,
    history,
    idempotency_key,
    matching_request,
    payload_for,
    request_identity,
    require_new_attempt,
    source_review,
)
from .readonly_experiment_registry import ReadOnlyExperimentRegistry

BOUNDARIES = {"financial_account_updated": False, "funded_authority": False,
              "human_identity_verified": False, "recipient_deduplication_verified": False,
              "delivery_semantics": "UNCERTAIN_ATTEMPTS_REQUIRE_OPERATOR_RECONCILIATION"}


def _root(root):
    root = Path(root)
    journal = root / "experiments.sqlite3"
    if journal.is_symlink() or not journal.is_file():
        raise ValueError("notifications require an existing regular experiment journal")
    return root


def _request(value, kind):
    value = json.loads(json.dumps(value, allow_nan=False))
    validate_request(value, kind)
    return value


def _body(request, kind, store, at):
    return {"family": FAMILY, "record_type": kind, "notification_id": request["notification_id"],
            "request_id": request["request_id"], "request": request,
            "request_sha256": request_identity(request, store), "consumed_at": iso(at)}


def _queue_response(record):
    return {"schema": record["request"]["schema"], "status": "QUEUED", "record_id": record["id"],
            "notification_id": record["notification_id"], "payload_sha256": record["payload_sha256"],
            "destination": record["request"]["destination"], "external_delivery_attempted": False, **BOUNDARIES}


def enqueue_portfolio_notification(root, request, *, store="demo"):
    """Bind a dated verified portfolio review to one declared destination."""
    request, root = _request(request, "QUEUE"), _root(root)
    with journal_lock(root / "notification-outbox"), ExperimentRegistry(root, store=store) as registry:
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            queue, _, records = history(registry, request["notification_id"])
            if queue is not None:
                saved = matching_request(records, request, "QUEUE", store)
                if saved is None:
                    raise ValueError("notification identity already belongs to another queued request")
                return _queue_response(saved)
            at = now_utc()
            review = source_review(registry, request)
            if not instant(request["as_of"]) <= at < instant(request["expires_at"]):
                raise ValueError("notification is future or expired")
            payload = payload_for(request, review)
            registry.conn.execute("CREATE INDEX IF NOT EXISTS notification_history_lookup ON events("
                "json_extract(body,'$.family'),json_extract(body,'$.store'),"
                "json_extract(body,'$.notification_id'),seq)")
            queue = registry.append("RESEARCH_NOTES", request["review_record_id"],
                {**_body(request, "QUEUE", store, at), "payload": payload, "payload_sha256": digest(payload)})
            history(registry, request["notification_id"])
            registry.conn.commit()
            return _queue_response(queue)
        finally:
            registry.conn.rollback()


def _attempt_response(attempt, state):
    item = next(row for row in state["attempts"] if row["record"]["id"] == attempt["id"])
    result = item["outcome"]
    return {"schema": "tradinggym-notification-attempt-result/1", "notification_id": attempt["notification_id"],
            "attempt_id": attempt["id"], "attempt_number": attempt["attempt_number"],
            "outcome_record_id": result["id"] if result else None,
            "status": result["outcome"]["status"] if result else "DELIVERY_OUTCOME_UNKNOWN",
            "http_status": result["outcome"]["http_status"] if result else None,
            "human_acknowledgement_reported": False, **BOUNDARIES}


def _start_attempt(registry, request, endpoint, bearer_token):
    queue, state, records = history(registry, request["notification_id"])
    if queue is None:
        raise ValueError("notification is not queued")
    existing = matching_request(records, request, "ATTEMPT", registry.store)
    if existing is not None:
        return queue, existing, _attempt_response(existing, state)
    validate_bearer_token(bearer_token)
    at = now_utc()
    require_new_attempt(queue, state, at)
    if endpoint_sha256(endpoint) != queue["request"]["destination"]["endpoint_sha256"]:
        raise ValueError("notification destination does not match its pinned endpoint")
    body = {**_body(request, "ATTEMPT", registry.store, at), "attempt_number": len(state["attempts"]) + 1,
            "payload_sha256": queue["payload_sha256"], "idempotency_key": idempotency_key(queue)}
    record = registry.append("RESEARCH_NOTES", queue["id"], body)
    _reduce(queue, copy.deepcopy(state), record, registry.store)
    return queue, record, None


def _save_outcome(registry, request, attempt, outcome):
    queue, state, _ = history(registry, request["notification_id"])
    record = registry.append("RESEARCH_NOTES", attempt["id"], {"family": FAMILY, "record_type": "OUTCOME",
        "notification_id": request["notification_id"], "outcome": outcome, "consumed_at": iso(now_utc())})
    _reduce(queue, state, record, registry.store)
    return _attempt_response(attempt, state)


def dispatch_portfolio_notification(root, request, *, endpoint=None, bearer_token=None, store="demo", transport=None):
    """Explicitly send one fresh attempt. Exact retries never send again."""
    request, root = _request(request, "ATTEMPT"), _root(root)
    with journal_lock(root / "notification-outbox"), ExperimentRegistry(root, store=store) as registry:
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            queue, attempt, saved = _start_attempt(registry, request, endpoint, bearer_token)
            registry.conn.commit()
        except BaseException:
            registry.conn.rollback()
            raise
        if saved is not None:
            return saved
        try:
            outcome = (transport or send_webhook)(endpoint, encode_payload(queue["payload"]),
                attempt["idempotency_key"], bearer_token=bearer_token, expires_at=queue["request"]["expires_at"])
            validate_outcome(outcome)
        except Exception:
            # An arbitrary adapter exception cannot establish whether bytes left
            # this process. Do not persist exception text, endpoint or secrets.
            outcome = {"status": "DELIVERY_OUTCOME_UNKNOWN", "http_status": None}
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            response = _save_outcome(registry, request, attempt, outcome)
            registry.conn.commit()
            return response
        finally:
            registry.conn.rollback()


def _observation_response(record):
    kind = record["record_type"]
    status = ("HUMAN_ACKNOWLEDGEMENT_REPORTED" if kind == "ACKNOWLEDGEMENT" else record["request"]["outcome"])
    return {"schema": record["request"]["schema"], "record_id": record["id"],
            "notification_id": record["notification_id"], "status": status,
            "evidence_authenticity_verified": False, **BOUNDARIES}


def _observe(root, request, kind, store):
    request, root = _request(request, kind), _root(root)
    with journal_lock(root / "notification-outbox"), ExperimentRegistry(root, store=store) as registry:
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            queue, state, records = history(registry, request["notification_id"])
            if queue is None:
                raise ValueError("notification is not queued")
            saved = matching_request(records, request, kind, store)
            if saved is not None:
                return _observation_response(saved)
            parent = request["attempt_id"] if kind == "RESOLUTION" else queue["id"]
            record = registry.append("RESEARCH_NOTES", parent, _body(request, kind, store, now_utc()))
            _reduce(queue, state, record, store)
            registry.conn.commit()
            return _observation_response(record)
        finally:
            registry.conn.rollback()


def reconcile_portfolio_notification(root, request, *, store="demo"):
    """Record explicit operator evidence about an uncertain attempt; never resend."""
    return _observe(root, request, "RESOLUTION", store)


def acknowledge_portfolio_notification(root, request, *, store="demo"):
    """Record reported human acknowledgement, without claiming authentication."""
    return _observe(root, request, "ACKNOWLEDGEMENT", store)


def read_portfolio_notification(root, notification_id, *, store="demo"):
    """Verify a delivery history through a read-only registry snapshot."""
    identifier(notification_id, "notification ID")
    with ReadOnlyExperimentRegistry(root, store=store) as registry:
        registry.conn.execute("BEGIN")
        try:
            queue, state, _ = history(registry, notification_id)
            if queue is None:
                raise ValueError("notification is not queued")
            at = now_utc()
            return {"schema": "tradinggym-notification-status/1", "notification_id": notification_id,
                "queue_id": queue["id"], "status": state["status"], "destination": queue["request"]["destination"],
                "payload_sha256": queue["payload_sha256"], "review_record_id": queue["request"]["review_record_id"],
                "payload": queue["payload"],
                "observed_at": iso(at), "expires_at": queue["request"]["expires_at"],
                "expired_at_read": at >= instant(queue["request"]["expires_at"]),
                "clock_before_history": at < instant(state["latest_at"]),
                "attempts": [_attempt_response(item["record"], state) for item in state["attempts"]],
                "attempts_remaining": queue["request"]["max_attempts"] - len(state["attempts"]),
                "next_attempt_at": state["next_attempt_at"], "acknowledgement_id": state["acknowledgement_id"],
                "human_acknowledgement_reported": state["acknowledgement_id"] is not None,
                "read_only": True, **BOUNDARIES}
        finally:
            registry.conn.rollback()
