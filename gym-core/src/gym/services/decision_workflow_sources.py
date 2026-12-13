"""Pin native evidence and temporal context for an isolated paper replay."""

from datetime import timedelta
from pathlib import Path

from ..domain.decision_contracts import (
    CLOCK_NAMES,
    DecisionContext,
    DecisionTiming,
    PlannedClock,
)
from ..domain.decision_workflow import SIMULATIONS
from ..domain.market_models import instant
from ..domain.model import iso
from ..domain.paper_instruments import declared_quote, instrument_set
from ..domain.strategy import digest
from .claims.sources import EvidenceJournalReader
from .research_observations import EvidenceUnavailable, require_usable


def capture_sources(request, evidence_root, store, consumed_at):
    at = instant(request["as_of"])
    if not at <= consumed_at < instant(request["expires_at"]):
        raise ValueError("a new paper decision cannot be future or expired")
    if "instruments" in request:
        instrument_set(request["instruments"], consumed_at, quote_scale=declared_quote(request))
    sources = []
    with EvidenceJournalReader(Path(evidence_root) / "research_protocol.sqlite3",
                               store=store, clock=lambda: consumed_at) as reader:
        for proposal in sorted(request["proposals"], key=lambda row: row["proposal_id"]):
            for reference in proposal["evidence"]:
                result = reader.resolve_observation(reference, at, consumed_at=consumed_at, usage="DERIVE")
                sources.append(_source(result, reference, proposal, request["mandate"], consumed_at))
    return {"consumed_at": iso(consumed_at), "availability": "ACTUAL_RECEIPT", "sources": sources}


def _source(result, reference, proposal, mandate, consumed_at):
    record = {"proposal_id": proposal["proposal_id"], "reference": reference,
              "status": result["status"], "reason": result["reason"],
              "related_ids": result["related_ids"], "observation": None}
    if result["observation"] is None:
        return record
    observation = result["observation"]
    try:
        if observation.get("received_at") is None:
            raise EvidenceUnavailable("RECEIPT_UNKNOWN")
        for usage in ("STORE", "DISPLAY"):
            require_usable(observation, at=consumed_at, usage=usage)
        if instant(observation["known_at"]) > instant(proposal["available_at"]):
            raise EvidenceUnavailable("PROPOSAL_PRECEDES_EVIDENCE")
        end = instant(observation["evidence"]["reporting_context"]["period_end"])
        if consumed_at - end > timedelta(seconds=mandate["max_evidence_age_seconds"]):
            raise EvidenceUnavailable("STALE_EVIDENCE")
    except EvidenceUnavailable as error:
        record.update(status="UNAVAILABLE", reason=error.reason, related_ids=[observation["observation_id"]])
    else:
        record["observation"] = observation
    return record


def decision_context(request, proposal, pinned, head, scope_seq):
    at = instant(request["as_of"])
    observations = [row["observation"] for row in pinned["sources"]
                    if row["proposal_id"] == proposal["proposal_id"]]
    if not observations or any(row is None for row in observations):
        raise ValueError("a paper proposal requires available native source snapshots")
    known = [instant(row["known_at"]) for row in observations]
    starts = [instant(row["evidence"]["reporting_context"]["period_start"]) for row in observations]
    ends = [instant(row["evidence"]["reporting_context"]["period_end"]) for row in observations]
    horizon = at + timedelta(seconds=proposal["horizon_seconds"])
    first_fill, settlement = (at + timedelta(seconds=value) for value in SIMULATIONS[request["simulation"]])
    ranges = ((min(ends), max(known)), (min(starts), max(ends)), (at, horizon), (at, at),
              (at, settlement), (first_fill, horizon), (settlement, settlement), (horizon, horizon))
    clocks = tuple(PlannedClock(name, "INTERVAL", start, end, "Declared bounded spot paper scenario")
                   for name, (start, end) in zip(CLOCK_NAMES, ranges, strict=True))
    timing = DecisionTiming(at, at, "ACTUAL_RECEIPT", "PAPER_CONTINUOUS", "1", clocks)
    timing.validate_availability([*known, instant(proposal["available_at"])])
    return DecisionContext(proposal["owner_id"], proposal["mandate_id"], proposal["purpose"],
                           proposal["venue_id"], proposal["account_id"], proposal["instrument_id"],
                           digest(request), scope_seq, head.tx_sha256,
                           tuple(sorted({row["observation_id"] for row in observations})), timing)
