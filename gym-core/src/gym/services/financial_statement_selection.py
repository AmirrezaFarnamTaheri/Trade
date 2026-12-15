"""Strict documentary selection; source/rights assertions remain declarations."""
import re
from datetime import UTC, datetime

from ..domain.financial_statements import (
    concept_contract,
    context_request,
    number,
    text,
    token,
)
from ..domain.market_models import fields
from ..domain.model import iso, parse_observation_time
from .research_observations import validate_rights


class StatementUnavailable(ValueError):
    def __init__(self, reason, details=None):
        super().__init__(reason)
        self.reason, self.details = reason, details or {}


def hash_value(value):
    if type(value) is not str or not re.fullmatch("[a-f0-9]{64}", value):
        raise ValueError("document hash requires SHA-256 lowercase hex")
    return value


def entity_request(value):
    fields(value, "scheme identifier")
    return {key: text(value[key], "entity " + key) for key in ("scheme", "identifier")}


def document_request(value, as_of, now):
    fields(value, "uri sha256 authority published_at revision supersedes_sha256 rights")
    uri = text(value["uri"], "document URI", 1024)
    if not uri.startswith(("https://", "urn:")):
        raise ValueError("document URI requires HTTPS or an explicit URN")
    hash_value(value["sha256"])
    if value["authority"] not in ("ISSUER", "REGULATOR", "VENUE", "THIRD_PARTY", "UNKNOWN"):
        raise ValueError("unknown declared document authority")
    published = parse_observation_time(value["published_at"])
    if published > as_of or as_of > now:
        raise StatementUnavailable("DOCUMENT_NOT_AVAILABLE_AT_DECLARED_CUTOFF")
    revision, predecessors = value["revision"], value["supersedes_sha256"]
    if type(revision) is not int or not 0 <= revision <= 1000000:
        raise ValueError("document revision must be a bounded integer")
    if type(predecessors) is not list or len(predecessors) > 16:
        raise ValueError("document supersession needs at most 16 predecessor hashes")
    for predecessor in predecessors:
        hash_value(predecessor)
    if len(set(predecessors)) != len(predecessors) or bool(revision) != bool(predecessors) or value["sha256"] in predecessors:
        raise ValueError("later revisions need distinct explicit predecessor documents; no self-supersession")
    rights = validate_rights(value["rights"], parse_time=parse_observation_time)
    if rights["status"] != "DECLARED_ALLOWED" or not {"RESEARCH_READ", "DERIVE"} <= set(rights["uses"]):
        raise StatementUnavailable("USAGE_RIGHTS_UNAVAILABLE")
    if rights["expires_at"] is not None and now >= parse_observation_time(rights["expires_at"]):
        raise StatementUnavailable("EXPIRED_USAGE_RIGHTS")
    return {**value, "published_at": iso(published), "rights": rights,
            "supersedes_sha256": sorted(predecessors)}


def consumption_time(now):
    if now is None:
        return datetime.now(UTC)
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("injected clock must be a zoned datetime")
    return now.astimezone(UTC)


def _matching_context(context, requested, entity):
    return context.get("status") == "SUPPORTED" and context["entity"] == entity and all(
        context[key] == requested[key] for key in ("basis", "start", "end", "dimensions"))


def _select_one(request, parsed, entity):
    fields(request, "label concept context unit")
    label = token(request["label"], "selection label")
    try:
        period_type, measure_kind = concept_contract(request["concept"])
    except ValueError as error:
        raise StatementUnavailable("UNREVIEWED_CONCEPT", {"label": label, "detail": str(error)}) from None
    context = context_request(request["context"])
    unit = text(request["unit"], "requested unit", 16)
    if period_type != context["basis"]:
        raise StatementUnavailable("CONCEPT_PERIOD_MISMATCH", {"label": label})
    contexts = {key for key, value in parsed["contexts"].items() if _matching_context(value, context, entity)}
    candidates = [fact for fact in parsed["facts"] if fact["concept"] == request["concept"] and fact["context_id"] in contexts]
    if any(row["status"] != "NUMERIC" for row in candidates):
        raise StatementUnavailable("UNAVAILABLE_OR_UNSUPPORTED_SELECTED_FACT", {"label": label})
    if any(row["measure"]["kind"] != measure_kind for row in candidates):
        raise StatementUnavailable("CONCEPT_UNIT_MISMATCH", {"label": label})
    candidates = [row for row in candidates if row["measure"]["unit"] == unit]
    if not candidates:
        raise StatementUnavailable("EXACT_FACT_CONTEXT_OR_UNIT_NOT_FOUND", {"label": label})
    identities = {(number(row["value"]), row["decimals"]) for row in candidates}
    if len(identities) != 1:
        raise StatementUnavailable("CONFLICTING_DUPLICATE_FACTS", {"label": label, "fact_ids": [row["id"] for row in candidates]})
    row = candidates[0]
    return {"label": label, "concept": row["concept"], "value": row["value"], "decimals": row["decimals"],
            "scale": 0, "unit": unit, "measure_kind": measure_kind,
            "context": dict(parsed["contexts"][row["context_id"]]),
            "fact_ids": [candidate["id"] for candidate in candidates],
            "locators": [candidate["locator"] for candidate in candidates]}


def select_facts(requests, parsed, entity):
    if type(requests) is not list or not 1 <= len(requests) <= 64:
        raise ValueError("select 1..64 exact, explicitly scoped facts")
    result, identities = {}, set()
    for request in requests:
        selected = _select_one(request, parsed, entity)
        if selected["label"] in result:
            raise ValueError("duplicate selection label")
        identity = (selected["concept"], selected["context"]["semantic_id"], selected["unit"])
        if identity in identities:
            raise ValueError("different labels cannot duplicate one selected accounting fact")
        identities.add(identity)
        result[selected["label"]] = selected
    return result
