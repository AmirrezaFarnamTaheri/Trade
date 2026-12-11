"""Create explicitly synthetic evidence for the runnable paper-workflow example."""

from datetime import timedelta
from pathlib import Path

from ..domain.decision_workflow import SCHEMA
from ..domain.model import iso, now_utc
from ..domain.strategy import digest
from .research_protocol import ResearchProtocol


def create_paper_workflow_example(evidence_root):
    """Write a demo observation using native receipt time and return its bounded request.

    Prices, cash, target and source text are fixtures. This explicit example
    operation never initializes a live evidence store or a financial account.
    """
    root = Path(evidence_root)
    root.mkdir(parents=True, exist_ok=True)
    published = now_utc()
    series = "paper-example-" + digest(iso(published))[:16]
    observation = {
        "source_id": "paper-workflow-example", "series": series, "subject": "paper:BTCUSDT",
        "kind": "FUNDAMENTAL", "unit": "dimensionless", "value": "0.4",
        "published_at": iso(published), "revision_at": None, "measured_at": iso(published),
        "evidence": {
            "reporting_context": {"taxonomy": "synthetic-paper-example", "concept": "DeclaredTargetSupport",
                "period_start": iso(published), "period_end": iso(published), "basis": "INSTANT",
                "dimensions": {"instrument": "paper:BTCUSDT"}},
            "measure": {"kind": "RATIO", "currency": None, "scale": 0},
            "document": {"uri": "urn:tradinggym:synthetic:paper-target", "sha256": digest("synthetic target example"),
                         "locator": "fixture:target", "authority": "UNKNOWN"},
            "rights": {"status": "DECLARED_ALLOWED", "uses": ["RESEARCH_READ", "DERIVE", "STORE", "DISPLAY"],
                       "basis": "Agent-created synthetic example; no real source entitlement asserted", "expires_at": None},
            "revision": 0, "supersedes": [], "status": "ACTIVE", "expires_at": iso(published + timedelta(days=1))}}
    with ResearchProtocol(root, store="demo") as protocol:
        receipt = protocol.ingest_observations({"observations": [observation]})
    at = now_utc()
    reference = {key: observation[key] for key in ("source_id", "series", "subject", "kind", "unit")}
    return {
        "schema": SCHEMA, "request_id": "example-" + digest(receipt["imported_ids"])[:16], "environment": "paper",
        "simulation": "FULL_FILL_AT_SUPPLIED_BOOK", "as_of": iso(at), "expires_at": iso(at + timedelta(minutes=5)),
        "mandate": {"owner_id": "synthetic-owner", "mandate_id": "synthetic-research", "account_id": "paper-example",
            "venue_id": "paper", "quote_asset": "USDT", "opening_cash": "1000", "max_gross_weight": "0.5",
            "max_order_quote": "500", "max_total_notional": "700", "max_evidence_age_seconds": 3600,
            "max_quote_age_seconds": 60, "allowed_purposes": ["STRATEGIC", "TACTICAL"],
            "min_horizon_seconds": 60, "max_horizon_seconds": 86400},
        "markets": [{"symbol": "BTCUSDT", "bid": "99", "ask": "100", "bid_size": "100", "ask_size": "100",
                     "observed_at": iso(at), "available_at": iso(at), "fee_rate": "0.001"}],
        "proposals": [{"proposal_id": "example-target", "owner_id": "synthetic-owner", "mandate_id": "synthetic-research",
            "account_id": "paper-example", "venue_id": "paper", "instrument_id": "paper:BTCUSDT", "purpose": "STRATEGIC",
            "available_at": iso(at), "horizon_seconds": 3600, "target_weight": "0.4", "priority": 1, "evidence": [reference]}]}
