"""Typed documentary evidence and conservative selection over the existing observation journal.

Source authority and rights are declarations, never credentials or verification.
"""
import re
from decimal import Decimal

from ..domain.market_models import fields
from ..domain.model import iso, parse_ts
from ..domain.research_arithmetic import research_decimal_context
from ..domain.strategy import digest
from .research_grounding import _number

REFERENCE_FIELDS = ("source_id", "series", "subject", "kind", "unit")
USES = ("RESEARCH_READ", "DERIVE", "STORE", "DISPLAY", "MODEL_TRAIN")


class EvidenceUnavailable(ValueError):
    def __init__(self, reason, observation_ids=()):
        super().__init__(reason)
        self.reason = reason
        self.observation_ids = tuple(sorted(observation_ids))


def identifier(value, name, maximum=96):
    if type(value) is not str or len(value) > maximum or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/%-]*", value):
        raise ValueError(f"{name} must be a bounded identifier")
    return value


def _text(value, name, maximum=512):
    if type(value) is not str or not value.strip() or len(value) > maximum or any(ord(c) < 32 for c in value):
        raise ValueError(f"invalid {name}")
    return value


def _hash(value):
    if type(value) is not str or not re.fullmatch(r"[a-f0-9]{64}", value):
        raise ValueError("evidence IDs and document hashes must be SHA-256 hex strings")
    return value


def _time(value, name, *, nullable=False, parse_time=None):
    if value is None and nullable:
        return None
    if type(value) is not str:
        raise ValueError(f"{name} requires a zoned timestamp")
    return (parse_ts if parse_time is None else parse_time)(value)


def validate_context(context, published):
    fields(context, "taxonomy concept period_start period_end basis dimensions")
    identifier(context["taxonomy"], "taxonomy")
    identifier(context["concept"], "concept")
    start, end = (_time(context[k], k) for k in ("period_start", "period_end"))
    if context["basis"] not in ("INSTANT", "DURATION") or end > published:
        raise ValueError("reporting period must end by publication with an explicit basis")
    if (context["basis"] == "INSTANT" and start != end) or (context["basis"] == "DURATION" and start >= end):
        raise ValueError("reporting period does not match its basis")
    dimensions = context["dimensions"]
    if type(dimensions) is not dict or len(dimensions) > 16:
        raise ValueError("reporting dimensions require at most 16 named values")
    for key, value in dimensions.items():
        identifier(key, "dimension name")
        identifier(value, "dimension value")
    return {**context, "period_start": iso(start), "period_end": iso(end)}


def validate_measure(measure, row):
    fields(measure, "kind currency scale")
    kind, currency, scale = (measure[k] for k in ("kind", "currency", "scale"))
    if kind not in ("MONEY", "SHARES", "RATIO", "COUNT", "TEXT"):
        raise ValueError("unsupported evidence measure")
    if type(scale) is not int or not -12 <= scale <= 12:
        raise ValueError("measure scale must be an integer power of ten from -12 through 12")
    if kind == "MONEY":
        if type(currency) is not str or not re.fullmatch(r"[A-Z]{3,8}", currency) or row["unit"] != currency:
            raise ValueError("money evidence needs the same explicit unit and currency")
    elif currency is not None or row["unit"] != {"SHARES": "shares", "RATIO": "dimensionless", "COUNT": "count", "TEXT": "text"}[kind]:
        raise ValueError("evidence unit or currency is dimensionally inconsistent")
    if (row["kind"] == "NEWS") != (kind == "TEXT") or (kind == "TEXT" and scale != 0):
        raise ValueError("text evidence requires NEWS and an unscaled text measure")
    return dict(measure)


def validate_rights(rights, *, parse_time=None):
    fields(rights, "status uses basis expires_at")
    if rights["status"] not in ("DECLARED_ALLOWED", "UNKNOWN", "DENIED"):
        raise ValueError("rights are declared allowed, unknown or denied; never implicitly verified")
    uses = rights["uses"]
    if type(uses) is not list or any(type(x) is not str or x not in USES for x in uses) or len(uses) != len(set(uses)):
        raise ValueError("rights uses must be distinct supported purposes")
    _text(rights["basis"], "rights basis")
    expiry = _time(rights["expires_at"], "rights expiry", nullable=True, parse_time=parse_time)
    return {**rights, "uses": sorted(uses), "expires_at": iso(expiry)}


def validate_evidence(row):
    item = row["evidence"]
    fields(item, "reporting_context measure document rights revision supersedes status expires_at")
    publication = parse_ts(row["published_at"])
    context = validate_context(item["reporting_context"], publication)
    if "measured_at" in row and iso(parse_ts(row["measured_at"])) != context["period_end"]:
        raise ValueError("measurement time must match the declared reporting period end")
    measure = validate_measure(item["measure"], row)
    document = item["document"]
    fields(document, "uri sha256 locator authority")
    _text(document["uri"], "document URI", 1024)
    if not document["uri"].startswith(("https://", "urn:")):
        raise ValueError("document reference must be HTTPS or an explicit URN; no local path or command")
    _hash(document["sha256"])
    _text(document["locator"], "document locator", 240)
    if document["authority"] not in ("ISSUER", "REGULATOR", "VENUE", "THIRD_PARTY", "UNKNOWN"):
        raise ValueError("unsupported declared document authority")
    revision, supersedes = item["revision"], item["supersedes"]
    if type(revision) is not int or not 0 <= revision <= 1000000:
        raise ValueError("revision must be a bounded nonnegative integer")
    if type(supersedes) is not list or len(supersedes) > 16:
        raise ValueError("supersession must list at most 16 observation IDs")
    for key in supersedes:
        _hash(key)
    if len(set(supersedes)) != len(supersedes) or bool(revision) != bool(supersedes):
        raise ValueError("initial revision is zero; later revisions require distinct explicit predecessors")
    if item["status"] not in ("ACTIVE", "WITHDRAWN") or (item["status"] == "WITHDRAWN" and not supersedes):
        raise ValueError("withdrawal requires an explicit superseded observation")
    expiry = _time(item["expires_at"], "evidence expiry", nullable=True)
    if expiry is not None and expiry <= parse_ts(row["revision_at"] or row["published_at"]):
        raise ValueError("evidence expiry must follow its publication/revision")
    evidence = {**item, "reporting_context": context, "measure": measure,
                "document": dict(document), "rights": validate_rights(item["rights"]),
                "supersedes": sorted(supersedes), "expires_at": iso(expiry)}
    return evidence, digest({"reporting_context": context, "measure": measure})


def validate_supersession(body, predecessors):
    evidence = body.get("evidence")
    if evidence is None:
        return
    for key in evidence["supersedes"]:
        parent = predecessors.get(key)
        if parent is None or "evidence" not in parent:
            raise ValueError("superseded evidence must already exist in this journal")
        if any(parent[k] != body[k] for k in (*REFERENCE_FIELDS, "store", "context_id")):
            raise ValueError("supersession cannot cross a source, claim, unit or reporting context")
        if parent["evidence"]["revision"] >= evidence["revision"]:
            raise ValueError("supersession must advance its source-scoped revision")
        if (body["revision_at"] or body["published_at"]) < (parent["revision_at"] or parent["published_at"]):
            raise ValueError("a restatement cannot precede its predecessor's publication")


def material_identity(row):
    with research_decimal_context(160):
        value = row["value"] if row["kind"] == "NEWS" else str(_number(row["value"]).normalize())
    evidence = row.get("evidence")
    return digest({"value": value, "unit_epoch": row.get("unit_epoch"), "components": row.get("components"),
                   "context_id": row.get("context_id"),
                   "status": evidence["status"] if evidence else "ACTIVE",
                   "rights": evidence["rights"] if evidence else None,
                   "expiry": evidence["expires_at"] if evidence else None})


def select_observation(rows):
    if not rows:
        return None
    contexts = {row.get("context_id") for row in rows}
    if len(contexts) != 1:
        raise EvidenceUnavailable("AMBIGUOUS_REPORTING_CONTEXT", [r["observation_id"] for r in rows])
    if rows[0].get("evidence") is not None:
        superseded = {key for row in rows for key in row["evidence"]["supersedes"]}
        candidates = [row for row in rows if row["observation_id"] not in superseded]
    else:
        def vintage(row):
            return (row.get("measured_at", row["published_at"]), row["published_at"],
                    row["revision_at"] or row["published_at"])
        latest = max(vintage(row) for row in rows)
        candidates = [row for row in rows if vintage(row) == latest]
    if len({material_identity(row) for row in candidates}) != 1:
        raise EvidenceUnavailable("CONFLICTING_EVIDENCE", [r["observation_id"] for r in candidates])
    # Equal material claims may retain different document locators. Selection is
    # deterministic for reproducibility; no hash can break a material conflict.
    selected = min(candidates, key=lambda row: row["observation_id"])
    if len(candidates) > 1:
        selected = {**selected, "corroborating_ids": sorted(row["observation_id"] for row in candidates)}
    return selected


def require_usable(row, *, at, usage):
    if usage not in USES:
        raise ValueError("unsupported evidence usage")
    evidence = row.get("evidence")
    if evidence is None:
        raise EvidenceUnavailable("EVIDENCE_CONTEXT_UNKNOWN", [row["observation_id"]])
    reason = None
    rights = evidence["rights"]
    if evidence["status"] != "ACTIVE":
        reason = "WITHDRAWN_EVIDENCE"
    elif evidence["expires_at"] is not None and at >= parse_ts(evidence["expires_at"]):
        reason = "EXPIRED_EVIDENCE"
    elif rights["status"] != "DECLARED_ALLOWED" or usage not in rights["uses"]:
        reason = "USAGE_RIGHTS_UNAVAILABLE"
    elif rights["expires_at"] is not None and at >= parse_ts(rights["expires_at"]):
        reason = "EXPIRED_USAGE_RIGHTS"
    if reason:
        raise EvidenceUnavailable(reason, [row["observation_id"]])


def scaled_value(row):
    evidence = row.get("evidence")
    if evidence is None or evidence["measure"]["kind"] == "TEXT":
        raise ValueError("scaled numeric value needs typed numeric evidence")
    with research_decimal_context(160):
        return _number(row["value"]) * (Decimal(10) ** evidence["measure"]["scale"])


def numeric_value(row):
    """Normalize typed units while preserving explicitly untyped legacy arithmetic."""
    return scaled_value(row) if "evidence" in row else _number(row["value"])


def reconcile_evidence(protocol, references, as_of, *, consumed_at=None, usage="RESEARCH_READ"):
    """Compare named source chains without inventing a trust rank or combining unlike contexts."""
    if type(references) is not list or not 1 <= len(references) <= 16:
        raise ValueError("reconciliation requires 1..16 exact source references")
    if any(type(ref) is not dict for ref in references):
        raise ValueError("reconciliation requires exact source references")
    source_ids = [identifier(ref.get("source_id"), "source id") for ref in references]
    if len(set(source_ids)) != len(source_ids):
        raise ValueError("reconciliation requires distinct declared sources")
    if protocol.conn.in_transaction:
        raise ValueError("evidence reconciliation requires its own read snapshot")
    protocol.conn.execute("BEGIN")
    try:
        # Freeze the decision clock as well as the database snapshot. Rights
        # expiry or supersession must not depend on source iteration order.
        consumed = protocol.clock() if consumed_at is None else consumed_at
        resolved = [protocol.resolve_observation(ref, as_of, consumed_at=consumed, usage=usage) for ref in references]
    finally:
        protocol.conn.rollback()
    result = {"status": "UNAVAILABLE", "reason": None, "sources": resolved, "value": None,
              "consumed_at": resolved[0]["consumed_at"], "source_count": len(source_ids),
              "document_count": None, "shared_document_detected": None,
              "source_authenticity_verified": False, "source_independence_verified": False,
              "rights_verified": False, "funded_authority": False, "order_submitted": False}
    if any(row["status"] != "AVAILABLE_DECLARED" for row in resolved):
        result["reason"] = "UNAVAILABLE_SOURCE_EVIDENCE"
        return result
    rows = [row["observation"] for row in resolved]
    documents = {row["evidence"]["document"]["sha256"] for row in rows}
    result.update(document_count=len(documents), shared_document_detected=len(documents) < len(rows))
    contexts = {digest({"subject": row["subject"], "series": row["series"], "kind": row["kind"],
                        "reporting_context": row["evidence"]["reporting_context"],
                        "measure_kind": row["evidence"]["measure"]["kind"],
                        "currency": row["evidence"]["measure"]["currency"]}) for row in rows}
    if len(contexts) != 1:
        result["reason"] = "INCOMPATIBLE_REPORTING_CONTEXT"
        return result
    values = {row["value"] if row["kind"] == "NEWS" else scaled_value(row) for row in rows}
    if len(values) != 1:
        result["reason"] = "CROSS_SOURCE_CONFLICT"
        return result
    value = next(iter(values))
    if rows[0]["kind"] != "NEWS":
        with research_decimal_context(160):
            value = format(value.normalize(), "f") if value else "0"
    agreement = ("SINGLE_DECLARED_SOURCE" if len(rows) == 1 else
                 "DECLARED_SOURCES_AGREE_AUTHENTICITY_UNVERIFIED")
    result.update(status="AVAILABLE_DECLARED", value=value, unit=rows[0]["unit"], agreement=agreement)
    return result
