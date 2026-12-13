"""Recoverable read-only statement review over explicitly supplied XBRL bytes.

No source fetching, ledger writes, automatic evidence ingestion or trading
authority. Exact arithmetic does not authenticate a filing or an accountant.
"""
from collections import Counter
from datetime import UTC

from ..adapters.financial_statement_xbrl import parse_instance
from ..domain.financial_statement_review import (
    apply_adjustments,
    reconcile,
    statement_ratios,
)
from ..domain.financial_statements import FOOTNOTE_PROFILE, PROFILE
from ..domain.market_models import fields, instant
from ..domain.model import iso, parse_ts
from ..domain.strategy import digest
from .financial_statement_evidence import (
    evidence_candidates,
    footnote_candidates,
    footnote_review,
)
from .financial_statement_selection import (
    StatementUnavailable,
    consumption_time,
    document_request,
    entity_request,
    select_facts,
)

LIMITATIONS = [
    "Numeric standalone XBRL subset; no full DTS, Inline transformation, calculation-linkbase or footnote adjudication.",
    "Named FASB 2025 concepts and USD/EUR money units only; other taxonomies/currencies need explicit profile qualification.",
    "Source authenticity, actual entitlement and reviewer identity are declarations, not verified credentials.",
    "Calendar dates retain unspecified timezone; evidence export needs an explicit UTC surrogate declaration.",
    "A supplied revision chain is not authenticated; existing evidence ingestion validates its own predecessor observations.",
    "Normalized amounts are declared research scenarios, not reported facts or holder-distributable cash flow.",
    "Exact reconciliation cannot establish completeness, sector suitability or absence of omitted liabilities.",
]


def _result():
    return {"profile": PROFILE, "status": "UNAVAILABLE", "reason": None,
            "source_authenticity_verified": False, "rights_verified": False,
            "publication_time_verified": False, "document_revision_chain_verified": False,
            "accounting_review_verified": False, "document_semantics_fully_reviewed": False,
            "funded_authority": False, "order_submitted": False,
            "reported": {}, "normalized": {}, "adjustment_audit": [],
            "reported_checks": [], "normalized_checks": [], "limitations": list(LIMITATIONS)}


def _review(request, now, result):
    cutoff = instant(request["as_of"])
    document = document_request(request["document"], cutoff, now)
    entity = entity_request(request["entity"])
    include_footnotes = request["profile"] == FOOTNOTE_PROFILE
    parsed = parse_instance(request["xml"], include_footnotes=include_footnotes)
    if parsed["document_sha256"] != document["sha256"]:
        raise StatementUnavailable("DOCUMENT_DIGEST_MISMATCH")
    selected = select_facts(request["selections"], parsed, entity)
    publication_date = parse_ts(document["published_at"]).astimezone(UTC).date().isoformat()
    if any(row["context"]["end"] > publication_date for row in selected.values()):
        raise StatementUnavailable("REPORTING_PERIOD_AFTER_PUBLICATION")
    facts = {fact["id"]: fact for fact in parsed["facts"]}
    normalized, audit = apply_adjustments(request["adjustments"], selected, facts)
    reported_checks = reconcile(request["checks"], selected)
    normalized_checks = reconcile(request["checks"], normalized)
    unresolved = [row["id"] for row in audit if row["decision"] in ("PROPOSED", "DISPUTED")]
    status = "RECONCILED_REVIEW_REQUIRED" if reported_checks else "EXTRACTED_REVIEW_REQUIRED"
    if any(not row["exact"] for row in reported_checks + normalized_checks):
        status = "UNRECONCILED"
    if unresolved:
        status = "UNRESOLVED_ADJUSTMENTS"
    result.update(status=status, document=document, as_of=iso(cutoff), consumed_at=iso(now),
                  entity=entity, reported=selected, normalized=normalized, adjustment_audit=audit,
                  reported_checks=reported_checks, normalized_checks=normalized_checks,
                  all_reported_checks_exact=all(row["exact"] for row in reported_checks) if reported_checks else None,
                  all_normalized_checks_exact=all(row["exact"] for row in normalized_checks) if normalized_checks else None,
                  unresolved_adjustment_ids=unresolved,
                  document_revision_status="DECLARED_RESTATEMENT_UNVERIFIED" if document["revision"] else "DECLARED_INITIAL",
                  extraction={"fact_count": len(parsed["facts"]), "context_count": len(parsed["contexts"]),
                              "fact_status_counts": dict(Counter(row["status"] for row in parsed["facts"])),
                              "quarantined_contexts": [row for row in parsed["contexts"].values() if row["status"] != "SUPPORTED"],
                              "unreviewed_links": parsed["unreviewed_links"],
                              "schema_refs_not_loaded": parsed["schema_refs_not_loaded"],
                              "network_accessed": False, "dts_validated": False})
    if "ratios" in request:
        result["reported_ratios"] = statement_ratios(request["ratios"], selected)
        result["normalized_ratios"] = statement_ratios(request["ratios"], normalized)
    result["evidence_export"] = evidence_candidates(request["evidence_export"], selected, document)
    if include_footnotes:
        result["footnote_review"] = footnote_review(parsed, selected, document)
        result["footnote_evidence_export"] = footnote_candidates(request["footnote_export"], parsed, selected, document)


def review_financial_statements(request, *, now=None):
    """Validate a strict request, preserve disputes, and return a JSON-safe report.

    Malformed or structurally unsafe input raises ValueError. Evidence/context
    unavailability returns an explicit UNAVAILABLE result with its reason.
    The optional clock is for deterministic application/test injection, not a
    request-controlled way to assert historical installation knowledge.
    """
    profile = request.get("profile") if type(request) is dict else None
    if profile not in (PROFILE, FOOTNOTE_PROFILE):
        raise ValueError("unsupported financial-statement profile")
    names = "profile xml document entity as_of selections checks adjustments evidence_export"
    fields(request, names + (" footnote_export" if profile == FOOTNOTE_PROFILE else "")
           + (" ratios" if "ratios" in request else ""))
    result = _result()
    if profile == FOOTNOTE_PROFILE:
        result["profile"] = profile
        result["limitations"].append("Plain-text standard fact-footnote links only; links do not establish semantic scope, accounting treatment or completeness.")
    try:
        _review(request, consumption_time(now), result)
    except StatementUnavailable as error:
        result.update(status="UNAVAILABLE", reason=error.reason, refusal_details=error.details)
    result["report_sha256"] = digest(result)
    return result
