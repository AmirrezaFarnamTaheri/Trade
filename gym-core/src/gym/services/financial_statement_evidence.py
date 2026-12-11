"""Explicit draft observations; ingestion and its native receipt clock stay separate."""
from ..domain.market_models import fields
from ..domain.strategy import digest
from .financial_statement_selection import StatementUnavailable, hash_value
from .research_grounding import _number
from .research_observations import identifier, validate_evidence


def _dimensions(context):
    result = {"entity_sha256": digest(context["entity"]),
              "calendar_boundary_convention": "UTC_SURROGATE_DECLARED",
              "original_start_date": context["start"], "original_end_date": context["end"]}
    for axis, member in context["dimensions"].items():
        result["axis_" + digest(axis)] = "member_" + digest(member)
    if len(result) > 16:
        raise StatementUnavailable("EVIDENCE_DIMENSION_CAPACITY_EXCEEDED")
    return result


def _predecessors(value, selected, document):
    if type(value) is not dict or set(value) != set(selected):
        raise ValueError("supersedes_by_label must explicitly cover every selected fact")
    for predecessors in value.values():
        if type(predecessors) is not list or len(predecessors) > 16:
            raise ValueError("at most 16 evidence predecessor IDs per selection")
        for key in predecessors:
            hash_value(key)
        if bool(predecessors) != bool(document["revision"]) or len(predecessors) != len(set(predecessors)):
            raise ValueError("every restated candidate needs distinct existing observation predecessors")


def _candidate(label, row, request, document):
    namespace, concept = row["concept"][1:].split("}", 1)
    # The existing evidence contract bounds concepts to 96 characters. Hashing
    # only overlong names preserves identity; the report includes the mapping.
    evidence_concept = concept if len(concept) <= 96 else "xbrl_" + digest(row["concept"])
    context = row["context"]
    candidate = {
        "source_id": request["source_id"], "series": "statement-" + digest(row["concept"]),
        "subject": request["subject"], "kind": "FUNDAMENTAL", "unit": row["unit"],
        "value": row["value"], "published_at": document["published_at"],
        "revision_at": document["published_at"] if document["revision"] else None,
        "measured_at": context["end_boundary"] + "+00:00",
        "evidence": {
            "reporting_context": {"taxonomy": namespace, "concept": evidence_concept,
                                  "period_start": context["start_boundary"] + "+00:00",
                                  "period_end": context["end_boundary"] + "+00:00",
                                  "basis": context["basis"], "dimensions": _dimensions(context)},
            "measure": {"kind": row["measure_kind"], "currency": row["unit"] if row["measure_kind"] == "MONEY" else None, "scale": 0},
            "document": {"uri": document["uri"], "sha256": document["sha256"],
                         "locator": row["locators"][0], "authority": document["authority"]},
            "rights": document["rights"], "revision": document["revision"],
            "supersedes": request["supersedes_by_label"][label], "status": "ACTIVE", "expires_at": None,
        },
    }
    _number(candidate["value"])
    validate_evidence(candidate)
    return candidate, evidence_concept


def evidence_candidates(request, selected, document):
    if request is None:
        return {"status": "NOT_REQUESTED", "observations": [], "ingested": False}
    fields(request, "source_id subject calendar_boundary_convention supersedes_by_label")
    identifier(request["source_id"], "source id")
    identifier(request["subject"], "subject")
    if request["calendar_boundary_convention"] != "UTC_SURROGATE_DECLARED":
        raise ValueError("date-only periods require explicit UTC surrogate convention; factual timezone is unknown")
    if "STORE" not in document["rights"]["uses"]:
        raise StatementUnavailable("EVIDENCE_STORAGE_RIGHTS_UNAVAILABLE")
    _predecessors(request["supersedes_by_label"], selected, document)
    candidates, mapping = [], {}
    for label, row in selected.items():
        candidate, concept = _candidate(label, row, request, document)
        candidates.append(candidate)
        mapping[concept] = row["concept"]
    return {"status": "DRAFT_DECLARED", "observations": candidates, "concept_mapping": mapping,
            "ingested": False, "historical_installation_knowledge_established": False,
            "calendar_timezone_verified": False, "normalized_adjustments_exported": False}
