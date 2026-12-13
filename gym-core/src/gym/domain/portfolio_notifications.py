"""Explicit, bounded notification intent; recipient acknowledgement is declared."""

import hashlib
import json
from datetime import timedelta
from urllib.parse import urlsplit

from .decision_contracts import digest_ref, identifier
from .decision_workflow import integer
from .market_models import fields, instant

QUEUE_SCHEMA = "tradinggym-portfolio-notification/1"
DISPATCH_SCHEMA = "tradinggym-notification-dispatch/1"
RESOLVE_SCHEMA = "tradinggym-notification-reconciliation/1"
ACK_SCHEMA = "tradinggym-notification-acknowledgement/1"
AUTHORIZATION = "DELIVER_THIS_NOTIFICATION_TO_PINNED_DESTINATION"
OUTCOMES = frozenset({"TRANSPORT_ACCEPTED", "DEFINITELY_NOT_SENT", "DELIVERY_OUTCOME_UNKNOWN"})


def validate_request(value, kind):
    names = "schema request_id notification_id destination_id"
    if kind == "QUEUE":
        names = ("schema request_id notification_id owner_id mandate_id account_id review_record_id report_sha256 "
                 "destination as_of expires_at max_attempts retry_seconds")
    elif kind == "ATTEMPT":
        names += " as_of authorization"
    elif kind == "RESOLUTION":
        names += " attempt_id outcome observed_at known_at evidence_ref basis"
    elif kind == "ACKNOWLEDGEMENT":
        names += " payload_sha256 observed_at known_at evidence_ref basis"
    else:
        raise ValueError("unsupported notification operation")
    fields(value, names)
    schemas = {"QUEUE": QUEUE_SCHEMA, "ATTEMPT": DISPATCH_SCHEMA,
               "RESOLUTION": RESOLVE_SCHEMA, "ACKNOWLEDGEMENT": ACK_SCHEMA}
    if value["schema"] != schemas[kind] or len(json.dumps(value, allow_nan=False).encode()) > 16384:
        raise ValueError("bounded notification operation schema required")
    for key in names.split():
        if key.endswith("_id") and key not in ("attempt_id", "review_record_id"):
            identifier(value[key], key)
    if kind == "QUEUE":
        _queue(value)
    elif kind == "ATTEMPT":
        instant(value["as_of"])
        if value["authorization"] != AUTHORIZATION:
            raise ValueError("explicit delivery authorization for the pinned destination required")
    else:
        _acknowledgement(value, kind)


def _queue(value):
    digest_ref(value["review_record_id"], "review record")
    digest_ref(value["report_sha256"], "review report")
    fields(value["destination"], "destination_id endpoint_sha256 transport")
    identifier(value["destination"]["destination_id"], "destination ID")
    digest_ref(value["destination"]["endpoint_sha256"], "endpoint pin")
    if value["destination"]["transport"] != "HTTPS_WEBHOOK":
        raise ValueError("explicit HTTPS webhook notification transport required")
    at, expires = instant(value["as_of"]), instant(value["expires_at"])
    if not timedelta(0) < expires - at <= timedelta(days=7):
        raise ValueError("notification validity must be positive and within seven days")
    integer(value["max_attempts"], "notification attempt budget", 1, 10)
    integer(value["retry_seconds"], "notification retry interval", 1, 3600)


def _acknowledgement(value, kind):
    identifier(value["evidence_ref"], "acknowledgement evidence reference")
    if instant(value["observed_at"]) > instant(value["known_at"]):
        raise ValueError("notification acknowledgement clocks must be causal")
    if kind == "RESOLUTION":
        digest_ref(value["attempt_id"], "attempt ID")
        if (value["basis"] != "DECLARED_OPERATOR_RECONCILIATION"
                or value["outcome"] not in ("CONFIRMED_ACCEPTED", "CONFIRMED_NOT_ACCEPTED")):
            raise ValueError("explicit declared reconciliation outcome required")
    else:
        digest_ref(value["payload_sha256"], "acknowledged payload")
        if value["basis"] != "DECLARED_HUMAN_ACKNOWLEDGEMENT":
            raise ValueError("explicit declared human acknowledgement required")


def validate_outcome(value):
    fields(value, "status http_status")
    if type(value["status"]) is not str or value["status"] not in OUTCOMES:
        raise ValueError("unsupported notification transport outcome")
    status = value["http_status"]
    if status is not None:
        integer(status, "HTTP response status", 100, 599)
    if (value["status"] == "TRANSPORT_ACCEPTED") != (status is not None and 200 <= status < 300):
        raise ValueError("transport acceptance requires a successful HTTP response")
    if value["status"] == "DEFINITELY_NOT_SENT" and status is not None:
        raise ValueError("unsent outcome cannot contain an HTTP response")


def endpoint_parts(endpoint):
    if (type(endpoint) is not str or not 1 <= len(endpoint) <= 2048
            or any(ord(character) <= 32 or ord(character) >= 127 for character in endpoint)):
        raise ValueError("a bounded ASCII HTTPS endpoint without control characters is required")
    try:
        value = urlsplit(endpoint)
        if (value.scheme != "https" or not value.hostname or value.username is not None
                or value.password is not None or value.fragment or value.port not in (None, 443)):
            raise ValueError("invalid HTTPS destination")
    except ValueError:
        raise ValueError("HTTPS destination must use port 443 without user information or fragment") from None
    return value.hostname, (value.path or "/") + ("?" + value.query if value.query else "")


def endpoint_sha256(endpoint):
    endpoint_parts(endpoint)
    return hashlib.sha256(endpoint.encode("ascii")).hexdigest()


def validate_bearer_token(value):
    if value is not None and (type(value) is not str or not 1 <= len(value) <= 4096
            or any(ord(character) <= 32 or ord(character) >= 127 for character in value)):
        raise ValueError("invalid notification bearer credential")
