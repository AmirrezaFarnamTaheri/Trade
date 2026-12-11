"""Explicitly fictional claim fixtures; source availability is not authenticity."""

from datetime import UTC, datetime
from pathlib import Path

from gym.services.claims.io import load_claim_request

AT = datetime(2026, 12, 9, tzinfo=UTC)
FIXTURE = Path(__file__).resolve().parents[2] / "docs/research/2026-12-09-roadmap-implementation/workers/claim-dependencies/fixture.json"


def request():
    return load_claim_request(FIXTURE)


def document():
    return {
        "source_id": "fixture-source", "series": "fixture-claim-terms", "subject": "fixture-products",
        "kind": "NEWS", "unit": "text", "value": "Fictional declaration covering only the named test fixture.",
        "published_at": AT.isoformat(), "revision_at": None,
        "evidence": {
            "reporting_context": {"taxonomy": "fixture", "concept": "ClaimDependencyDeclaration",
                                  "period_start": AT.isoformat(), "period_end": AT.isoformat(),
                                  "basis": "INSTANT", "dimensions": {"owner": "fixture-owner", "account": "fixture-account"}},
            "measure": {"kind": "TEXT", "currency": None, "scale": 0},
            "document": {"uri": "urn:tradinggym:fixture:claim-dependencies", "sha256": "a" * 64,
                         "locator": "fictional-terms", "authority": "UNKNOWN"},
            "rights": {"status": "DECLARED_ALLOWED", "uses": ["RESEARCH_READ", "DERIVE"],
                       "basis": "Fictional test input only", "expires_at": None},
            "revision": 0, "supersedes": [], "status": "ACTIVE", "expires_at": "2027-02-09T00:00:00+00:00",
        },
    }


def add_document(protocol, body, row=None):
    row = document() if row is None else row
    key = protocol.ingest_observations({"observations": [row]})["imported_ids"][0]
    reference = {name: row[name] for name in ("source_id", "series", "subject", "kind", "unit")}
    observed = protocol.observation(reference, protocol.clock())
    body["registry"]["evidence"][0] = {"evidence_id": "fixture-document", **reference,
                                         "context_id": observed["context_id"], "observation_id": key,
                                         "document_sha256": row["evidence"]["document"]["sha256"]}
    return key
