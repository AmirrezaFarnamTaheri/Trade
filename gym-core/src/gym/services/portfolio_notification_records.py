"""Verified immutable delivery history over the existing experiment registry."""

import json
from datetime import timedelta

from ..domain.market_models import instant
from ..domain.model import iso
from ..domain.portfolio_notifications import validate_outcome, validate_request
from ..domain.strategy import digest
from .portfolio_evidence_review import FAMILY as REVIEW_FAMILY
from .portfolio_evidence_review import _response as review_response

FAMILY = "PORTFOLIO_NOTIFICATION_OUTBOX_V1"
MAX_EVENTS = 34


def request_identity(request, store):
    return digest({"request": request, "store": store})


def source_review(registry, request):
    row = registry.conn.execute("SELECT id,body FROM events WHERE id=?", (request["review_record_id"],)).fetchone()
    if row is None:
        raise ValueError("notification requires an existing verified portfolio review")
    record = registry.read_record(*row)
    if record.get("family") != REVIEW_FAMILY or record.get("record_type") != "REVIEW":
        raise ValueError("notification source must be a native portfolio evidence review")
    result = review_response(registry, record)
    account = result["report"]["source_account"]
    if (result["report_sha256"] != request["report_sha256"]
            or any(request[key] != account[key] for key in ("owner_id", "mandate_id", "account_id"))):
        raise ValueError("notification cannot cross its review, report or account scope")
    if (instant(request["as_of"]) < max(instant(record["recorded_at"]), instant(result["report"]["consumed_at"]))
            or instant(request["expires_at"]) > instant(result["report"]["expires_at"])):
        raise ValueError("notification validity must fit its published review")
    return result


def payload_for(request, review):
    report = review["report"]
    payload = {"schema": "tradinggym-portfolio-review-notification/1",
        **{key: request[key] for key in ("notification_id", "account_id", "owner_id", "mandate_id",
                                        "review_record_id", "report_sha256", "expires_at")},
        "destination_id": request["destination"]["destination_id"],
        "review_as_of": report["as_of"], "review_status": report["status"],
        "account_revision": report["source_account"]["revision"],
        "source_state_id": report["source_account"]["state_id"],
        "items": [{"event_id": item["event_id"], "status": item["status"]} for item in report["items"]],
        "selected_event_ids": sorted({key for route in report["routing"]["routes"] for key in route["selected_event_ids"]}),
        "scope": "DATED_REVIEW_RECEIPT_NOT_CURRENT_FINANCIAL_INSTRUCTION",
        "facts_authenticity_verified": False, "financial_account_updated": False, "funded_authority": False}
    if len(encode_payload(payload)) > 65536:
        raise ValueError("notification payload exceeds 64 KiB")
    return payload


def encode_payload(payload):
    return json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def history(registry, notification_id):
    rows = registry.conn.execute("SELECT id,body FROM events WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.store')=? AND json_extract(body,'$.notification_id')=? ORDER BY seq LIMIT ?",
        (FAMILY, registry.store, notification_id, MAX_EVENTS + 1)).fetchall()
    if len(rows) > MAX_EVENTS or sum(len(body.encode()) for _, body in rows) > 512 * 1024:
        raise ValueError("notification history exceeds its bounded scope")
    records = [registry.read_record(*row) for row in rows]
    if not records:
        return None, None, []
    identities = [record["request_id"] for record in records if "request_id" in record]
    if len(identities) != len(set(identities)) or any(record["kind"] != "RESEARCH_NOTES" for record in records):
        raise ValueError("notification history has duplicate requests or invalid event kinds")
    queue = records[0]
    _verify_queue(registry, queue)
    state = {"status": "QUEUED", "attempts": [], "next_attempt_at": queue["consumed_at"],
             "latest_at": queue["recorded_at"], "acknowledgement_id": None}
    for record in records[1:]:
        _reduce(queue, state, record, registry.store)
    return queue, state, records


def _verify_queue(registry, queue):
    if queue["record_type"] != "QUEUE":
        raise ValueError("notification history must start with its queued intent")
    request = queue["request"]
    validate_request(request, "QUEUE")
    review = source_review(registry, request)
    expected = payload_for(request, review)
    if (queue["parent"] != request["review_record_id"] or queue["notification_id"] != request["notification_id"]
            or queue["request_id"] != request["request_id"]
            or queue["request_sha256"] != request_identity(request, registry.store)
            or queue["payload"] != expected or queue["payload_sha256"] != digest(expected)
            or not instant(request["as_of"]) <= instant(queue["consumed_at"]) < instant(request["expires_at"])
            or instant(queue["consumed_at"]) > instant(queue["recorded_at"])):
        raise ValueError("queued notification differs from its verified review or request")


def require_new_attempt(queue, state, at):
    request = queue["request"]
    if state["status"] not in ("QUEUED", "RETRY_WAIT"):
        raise ValueError("notification is accepted, acknowledged or requires uncertain-outcome reconciliation")
    if len(state["attempts"]) >= request["max_attempts"]:
        raise ValueError("notification attempt budget exhausted")
    if not instant(state["next_attempt_at"]) <= at < instant(request["expires_at"]):
        raise ValueError("notification retry is not due or its review has expired")


def _verify_operation(queue, state, record, store):
    kind, request = record["record_type"], record["request"]
    validate_request(request, kind)
    if (record["request_id"] != request["request_id"] or request["notification_id"] != queue["notification_id"]
            or request["destination_id"] != queue["request"]["destination"]["destination_id"]
            or record["request_sha256"] != request_identity(request, store)):
        raise ValueError("notification operation differs from its pinned identity or destination")
    at = instant(record["consumed_at"])
    if not instant(state["latest_at"]) <= at <= instant(record["recorded_at"]):
        raise ValueError("notification operation precedes its immutable history")
    return at


def _reduce(queue, state, record, store):
    if record["notification_id"] != queue["notification_id"]:
        raise ValueError("notification event crosses its queue")
    kind = record["record_type"]
    if kind not in ("ATTEMPT", "OUTCOME", "RESOLUTION", "ACKNOWLEDGEMENT"):
        raise ValueError("unsupported notification history event")
    if kind == "OUTCOME":
        _outcome(queue, state, record)
    else:
        at = _verify_operation(queue, state, record, store)
        if kind == "ATTEMPT":
            _attempt(queue, state, record, at)
        elif kind == "RESOLUTION":
            _resolution(queue, state, record, at)
        elif kind == "ACKNOWLEDGEMENT":
            _acknowledgement(queue, state, record, at)
        else:
            raise ValueError("unsupported notification history event")
    state["latest_at"] = record["recorded_at"]


def idempotency_key(queue):
    return digest({"queue_id": queue["id"], "payload_sha256": queue["payload_sha256"]})


def _attempt(queue, state, record, at):
    require_new_attempt(queue, state, at)
    if (record["parent"] != queue["id"] or instant(record["request"]["as_of"]) > at
            or instant(record["request"]["as_of"]) < instant(state["latest_at"])
            or record["attempt_number"] != len(state["attempts"]) + 1
            or record["idempotency_key"] != idempotency_key(queue)
            or record["payload_sha256"] != queue["payload_sha256"]):
        raise ValueError("notification attempt differs from its fixed payload or sequence")
    state["attempts"].append({"record": record, "outcome": None, "resolution": None})
    state["status"], state["next_attempt_at"] = "DELIVERY_OUTCOME_UNKNOWN", None


def _last_attempt(state, parent):
    if not state["attempts"] or state["attempts"][-1]["record"]["id"] != parent:
        raise ValueError("notification result does not match its current attempt")
    return state["attempts"][-1]


def _retry(queue, state, at):
    state["status"] = "RETRY_WAIT"
    state["next_attempt_at"] = iso(at + timedelta(seconds=queue["request"]["retry_seconds"]))


def _outcome(queue, state, record):
    latest = _last_attempt(state, record["parent"])
    if latest["outcome"] is not None or latest["resolution"] is not None or state["status"] != "DELIVERY_OUTCOME_UNKNOWN":
        raise ValueError("notification attempt already has a terminal observation")
    validate_outcome(record["outcome"])
    at = instant(record["consumed_at"])
    if not instant(state["latest_at"]) <= at <= instant(record["recorded_at"]):
        raise ValueError("notification outcome precedes its attempt")
    latest["outcome"] = record
    state["status"] = record["outcome"]["status"]
    if state["status"] == "DEFINITELY_NOT_SENT":
        _retry(queue, state, at)


def _evidence_clocks(record, at, attempt):
    request = record["request"]
    if not instant(attempt["consumed_at"]) <= instant(request["observed_at"]) <= instant(request["known_at"]) <= at:
        raise ValueError("notification acknowledgement must follow the delivery attempt and be available")


def _resolution(queue, state, record, at):
    latest = _last_attempt(state, record["parent"])
    if (state["status"] != "DELIVERY_OUTCOME_UNKNOWN" or latest["resolution"] is not None
            or record["request"]["attempt_id"] != latest["record"]["id"]):
        raise ValueError("only the unresolved current notification attempt can be reconciled")
    _evidence_clocks(record, at, latest["record"])
    latest["resolution"] = record
    if record["request"]["outcome"] == "CONFIRMED_ACCEPTED":
        state["status"] = "TRANSPORT_ACCEPTED"
    else:
        _retry(queue, state, at)


def _acknowledgement(queue, state, record, at):
    if (state["status"] != "TRANSPORT_ACCEPTED" or record["parent"] != queue["id"]
            or record["request"]["payload_sha256"] != queue["payload_sha256"]):
        raise ValueError("human acknowledgement requires the exact accepted notification payload")
    _evidence_clocks(record, at, state["attempts"][-1]["record"])
    state["status"] = "HUMAN_ACKNOWLEDGEMENT_REPORTED"
    state["acknowledgement_id"] = record["id"]


def matching_request(records, request, kind, store):
    found = [row for row in records if row.get("request_id") == request["request_id"]]
    if not found:
        return None
    if (len(found) != 1 or found[0]["record_type"] != kind
            or found[0]["request_sha256"] != request_identity(request, store)):
        raise ValueError("notification request identity is bound to different inputs")
    return found[0]
