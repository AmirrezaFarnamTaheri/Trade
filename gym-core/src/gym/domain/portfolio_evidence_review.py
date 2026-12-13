"""Bounded documentary review requests; no forecast or trading authority."""

import json
import re
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction

from .decision_contracts import identifier
from .decision_workflow import amount, integer
from .market_models import fields, instant
from .persistent_paper import MAX_REVISIONS

SCHEMA = "tradinggym-portfolio-evidence-review/1"
MAX_REVIEWS = 1024
SEVERITY = {"INFORMATION": 0, "REVIEW": 1, "URGENT": 2}
ASSET_CLASSES = frozenset({"ASSET_AVAILABLE", "RESERVATION_HOLD", "ASSET_IN_TRANSIT", "CLEARING_UNSETTLED"})


def _text(value, label, maximum=512):
    if type(value) is not str or not value.strip() or len(value) > maximum or any(ord(c) < 32 for c in value):
        raise ValueError(f"{label} requires bounded descriptive text")


def _asset(value):
    if type(value) is not str or re.fullmatch(r"[A-Z][A-Z0-9]{0,23}", value) is None:
        raise ValueError("asset requires a bounded uppercase identifier")


def _rows(rows, maximum, label, *, minimum=0):
    if type(rows) is not list or not minimum <= len(rows) <= maximum:
        raise ValueError(f"{label} requires {minimum}..{maximum} rows")


def _unique(rows, key):
    if len({row[key] for row in rows}) != len(rows):
        raise ValueError(f"duplicate {key}")


def signed_number(value):
    if type(value) is not str or len(value) > 64 or re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", value) is None:
        raise ValueError("rule threshold requires a plain finite decimal string")
    return Fraction(Decimal(value))


def _rule(rule, reference):
    fields(rule, "operator threshold")
    operator, threshold = rule["operator"], rule["threshold"]
    if operator == "OBSERVED":
        if threshold is not None:
            raise ValueError("observation-only rule has no threshold")
    elif operator == "CONTAINS_LITERAL":
        _text(threshold, "literal threshold", 240)
        if (reference["kind"], reference["unit"]) != ("NEWS", "text"):
            raise ValueError("literal matching requires typed documentary text")
    elif operator in ("LT", "LE", "GT", "GE", "EQ", "NE"):
        signed_number(threshold)
        if reference["kind"] == "NEWS":
            raise ValueError("numeric comparison cannot interpret text")
    else:
        raise ValueError("unsupported explicit evidence rule")


def _event(event, at):
    fields(event, "event_id category reference affected_assets association rule severity horizon_seconds review_due_at")
    identifier(event["event_id"], "event ID")
    if (event["category"] not in ("EVENT", "MACRO", "FOOTNOTE") or type(event["severity"]) is not str
            or event["severity"] not in SEVERITY):
        raise ValueError("unsupported event category or declared severity")
    reference = event["reference"]
    fields(reference, "source_id series subject kind unit context_id")
    for key, value in reference.items():
        identifier(value, key)
    if reference["kind"] not in ("FUNDAMENTAL", "MACRO", "NEWS"):
        raise ValueError("typed fundamental, macro or documentary observation required")
    _rows(event["affected_assets"], 16, "affected assets", minimum=1)
    for asset in event["affected_assets"]:
        _asset(asset)
    if len(set(event["affected_assets"])) != len(event["affected_assets"]):
        raise ValueError("duplicate affected asset")
    association = event["association"]
    fields(association, "kind basis")
    if association["kind"] not in ("DIRECT_SUBJECT", "DECLARED_EXPOSURE_LINK"):
        raise ValueError("association must be an explicit subject match or exposure declaration")
    _text(association["basis"], "association basis")
    if association["kind"] == "DIRECT_SUBJECT" and any(
            reference["subject"] != "paper:" + asset + "USDT" for asset in event["affected_assets"]):
        raise ValueError("direct association must exactly name its single instrument subject")
    _rule(event["rule"], reference)
    integer(event["horizon_seconds"], "review horizon", 60, 366 * 86400)
    if not at <= instant(event["review_due_at"]) <= at + timedelta(days=366):
        raise ValueError("review deadline must be at or after the cutoff and within 366 days")


def _marks(rows, at, max_age):
    _rows(rows, 16, "marks")
    for row in rows:
        fields(row, "asset bid_quote observed_at available_at source_ref")
        _asset(row["asset"])
        if row["asset"] == "USDT":
            raise ValueError("quote cash cannot be revalued by a supplied mark")
        amount(row["bid_quote"], "bid mark", positive=True, ceiling="1000000000")
        _text(row["source_ref"], "mark provenance")
        observed, available = instant(row["observed_at"]), instant(row["available_at"])
        if not observed <= available <= at or at - observed > timedelta(seconds=max_age):
            raise ValueError("mark is future, inverted or stale at the review cutoff")
    _unique(rows, "asset")


def _routes(rows):
    _rows(rows, 8, "routes", minimum=1)
    ranges = []
    for row in rows:
        fields(row, "route_id min_horizon_seconds max_horizon_seconds capacity")
        identifier(row["route_id"], "route ID")
        minimum = integer(row["min_horizon_seconds"], "minimum horizon", 60, 366 * 86400)
        maximum = integer(row["max_horizon_seconds"], "maximum horizon", minimum, 366 * 86400)
        integer(row["capacity"], "review capacity", 0, 64)
        ranges.append((minimum, maximum))
    _unique(rows, "route_id")
    ordered = sorted(ranges)
    if any(left[1] >= right[0] for left, right in zip(ordered, ordered[1:])):
        raise ValueError("review horizon routes cannot overlap")


def validate_request(request):
    fields(request, "schema request_id owner_id mandate_id account_id expected_account_revision as_of expires_at "
           "max_evidence_age_seconds max_mark_age_seconds marks events routes minimum_exposure_share")
    if request["schema"] != SCHEMA or len(json.dumps(request, allow_nan=False).encode()) > 128 * 1024:
        raise ValueError("unsupported or oversized portfolio evidence review")
    for key in ("request_id", "owner_id", "mandate_id", "account_id"):
        identifier(request[key], key)
    integer(request["expected_account_revision"], "account revision", 1, MAX_REVISIONS)
    integer(request["max_evidence_age_seconds"], "evidence age", 1, 366 * 86400)
    age = integer(request["max_mark_age_seconds"], "mark age", 1, 86400)
    at, expires = instant(request["as_of"]), instant(request["expires_at"])
    if not timedelta(0) < expires - at <= timedelta(days=1):
        raise ValueError("review expiry must follow the cutoff within one day")
    amount(request["minimum_exposure_share"], "minimum exposure", ceiling="1")
    _marks(request["marks"], at, age)
    _rows(request["events"], 64, "events")
    for event in request["events"]:
        _event(event, at)
    _unique(request["events"], "event_id")
    _routes(request["routes"])
    return at, expires


def validate_consumption(request, at):
    if not instant(request["as_of"]) <= at < instant(request["expires_at"]):
        raise ValueError("new review cannot be future or expired")
    if any(at - instant(row["observed_at"]) > timedelta(seconds=request["max_mark_age_seconds"])
           for row in request["marks"]):
        raise ValueError("supplied mark is stale at actual consumption")
