"""Resolve exact native observation contexts without fetching or rewriting sources."""

from datetime import timedelta
from pathlib import Path

from ..domain.market_models import instant
from .claims.sources import EvidenceJournalReader
from .research_observations import EvidenceUnavailable, require_usable


def _source(result, reference, consumed_at, freshness):
    value = {"reference": reference, "status": result["status"], "reason": result["reason"],
             "related_ids": result["related_ids"], "observation": None}
    observation = result["observation"]
    if observation is None:
        return value
    try:
        if observation.get("received_at") is None:
            raise EvidenceUnavailable("RECEIPT_UNKNOWN")
        for usage in ("RESEARCH_READ", "STORE", "DISPLAY"):
            require_usable(observation, at=consumed_at, usage=usage)
        end = instant(observation["evidence"]["reporting_context"]["period_end"])
        if not timedelta(0) <= consumed_at - end <= timedelta(seconds=freshness):
            raise EvidenceUnavailable("STALE_EVIDENCE")
    except EvidenceUnavailable as error:
        value.update(status="UNAVAILABLE", reason=error.reason, related_ids=[observation["observation_id"]])
    else:
        value["observation"] = observation
    return value


def capture_review_sources(request, evidence_root, store, consumed_at):
    result = {}
    with EvidenceJournalReader(Path(evidence_root) / "research_protocol.sqlite3",
                               store=store, clock=lambda: consumed_at) as reader:
        for event in sorted(request["events"], key=lambda row: row["event_id"]):
            resolved = reader.resolve_observation(event["reference"], instant(request["as_of"]),
                                                  consumed_at=consumed_at, usage="DERIVE")
            result[event["event_id"]] = _source(resolved, event["reference"], consumed_at,
                                                request["max_evidence_age_seconds"])
    return result
