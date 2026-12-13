"""Create new synthetic observations using actual receipt clocks and save exact results.

Run with the project's installed environment and a fresh output directory. This
does not query a data provider, restamp retained observations, or issue orders.
"""

import argparse
import hashlib
import json
import subprocess
from datetime import timedelta
from pathlib import Path

from gym.domain.model import iso, now_utc
from gym.domain.portfolio_evidence_review import SCHEMA
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.persistent_paper import initialize_paper_account, read_paper_account
from gym.services.portfolio_evidence_review import assess_portfolio_evidence
from gym.services.research_observations import REFERENCE_FIELDS, validate_evidence
from gym.services.research_protocol import ResearchProtocol


def write(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def observation(source, subject, kind, value, unit, concept, at):
    return {"source_id": source, "series": "synthetic-example", "subject": subject, "kind": kind,
        "unit": unit, "value": value, "published_at": iso(at), "revision_at": None,
        "evidence": {"reporting_context": {"taxonomy": "synthetic-example", "concept": concept,
            "period_start": iso(at), "period_end": iso(at), "basis": "INSTANT", "dimensions": {}},
            "measure": {"kind": "TEXT" if kind == "NEWS" else "RATIO", "currency": None, "scale": 0},
            "document": {"uri": "urn:tradinggym:synthetic:" + source,
                "sha256": hashlib.sha256(value.encode()).hexdigest(), "locator": "synthetic:value", "authority": "UNKNOWN"},
            "rights": {"status": "DECLARED_ALLOWED", "uses": ["RESEARCH_READ", "DERIVE", "STORE", "DISPLAY"],
                "basis": "New synthetic demonstration authored for this run, not a real market or issuer statement", "expires_at": None},
            "revision": 0, "supersedes": [], "status": "ACTIVE", "expires_at": iso(at + timedelta(hours=1))}}


def event(row, name, category, assets, rule, severity, horizon, at):
    return {"event_id": name, "category": category,
            "reference": {**{key: row[key] for key in REFERENCE_FIELDS}, "context_id": validate_evidence(row)[1]},
            "affected_assets": assets,
            "association": {"kind": "DECLARED_EXPOSURE_LINK" if category == "MACRO" else "DIRECT_SUBJECT",
                            "basis": "Explicit synthetic review association, with no causal or predictive claim"},
            "rule": rule, "severity": severity, "horizon_seconds": horizon,
            "review_due_at": iso(at + timedelta(hours=1))}


def run(output):
    output.mkdir()
    account, evidence = output / "account", output / "evidence"
    evidence.mkdir()
    at = now_utc()
    opening = {"schema": "tradinggym-persistent-paper-account/1", "initialization_id": "materiality-example-opening",
        "owner_id": "synthetic-owner", "mandate_id": "synthetic-mandate", "account_id": "review-example",
        "venue_id": "paper", "quote_asset": "USDT", "opened_at": iso(at), "opening_cash": "1500",
        "opening_positions": [{"symbol": "BTCUSDT", "quantity": "0.5", "cost_basis_quote": "40"},
                              {"symbol": "ETHUSDT", "quantity": "2", "cost_basis_quote": "80"}],
        "treasury": {"minimum_buffer": "100", "liabilities": [{"liability_id": "synthetic-due", "amount": "200",
            "due_at": iso(at + timedelta(days=2)), "priority": 0, "evidence_ref": "synthetic:obligation"}]}}
    initial = initialize_paper_account(account, opening)
    note = observation("synthetic-note", "paper:BTCUSDT", "NEWS", "Synthetic custody access is restricted.", "text", "CustodyRestriction", at)
    macro = observation("synthetic-macro", "scenario-inflation", "MACRO", "0.07", "dimensionless", "InflationScenario", at)
    with ResearchProtocol(evidence, store="demo") as protocol:
        ingested = protocol.ingest_observations({"observations": [note, macro]})
        sources_before = protocol.conn.execute("SELECT id,body,known_at,received_at FROM observations ORDER BY id").fetchall()
    cutoff = now_utc()
    events = [event(note, "custody-note", "FOOTNOTE", ["BTC"], {"operator": "CONTAINS_LITERAL", "threshold": "restricted"}, "URGENT", 3600, cutoff),
              event(macro, "macro-review", "MACRO", ["BTC", "ETH", "USDT"], {"operator": "GT", "threshold": "0.05"}, "REVIEW", 90 * 86400, cutoff)]
    missing = event(note, "missing-eth-event", "EVENT", ["ETH"], {"operator": "OBSERVED", "threshold": None}, "URGENT", 3600, cutoff)
    missing["reference"].update(subject="paper:ETHUSDT", series="unavailable-example")
    events.append(missing)
    request = {"schema": SCHEMA, "request_id": "materiality-example-review", "owner_id": opening["owner_id"],
        "mandate_id": opening["mandate_id"], "account_id": opening["account_id"], "expected_account_revision": 1,
        "as_of": iso(cutoff), "expires_at": iso(cutoff + timedelta(minutes=10)),
        "max_evidence_age_seconds": 3600, "max_mark_age_seconds": 120,
        "marks": [{"asset": asset, "bid_quote": price, "observed_at": iso(cutoff), "available_at": iso(cutoff),
                   "source_ref": "synthetic:declared-bid"} for asset, price in (("BTC", "100"), ("ETH", "50"))],
        "events": events, "minimum_exposure_share": "0.01",
        "routes": [{"route_id": "intraday-review", "min_horizon_seconds": 60, "max_horizon_seconds": 86400, "capacity": 1},
                   {"route_id": "strategic-review", "min_horizon_seconds": 86401, "max_horizon_seconds": 366 * 86400, "capacity": 1}]}
    result = assess_portfolio_evidence(account, request, evidence_root=evidence)
    retry = assess_portfolio_evidence(account, request, evidence_root=evidence)
    latest = read_paper_account(account, opening["account_id"])
    with ResearchProtocol(evidence, store="demo") as protocol:
        sources_after = protocol.conn.execute("SELECT id,body,known_at,received_at FROM observations ORDER BY id").fetchall()
    with ExperimentRegistry(account, store="demo") as registry:
        manifest = registry.read(result["record_id"])["source_identity"]
    assert result == retry and initial == latest and sources_before == sources_after
    assert result["report"]["gross_holding_value_quote"] == "1650"
    lanes = result["report"]["routing"]["routes"]
    assert lanes[0]["selected_event_ids"] == ["missing-eth-event"] and lanes[0]["waiting_event_ids"] == ["custody-note"]
    assert lanes[1]["selected_event_ids"] == ["macro-review"]
    for name, value in (("opening.json", opening), ("initial-account.json", initial), ("source-observations.json", [note, macro]),
                        ("source-receipts.json", sources_before), ("request.json", request), ("result.json", result),
                        ("runtime-manifest.json", manifest)):
        write(output / name, value)
    repo = Path(__file__).resolve().parents[5]
    receipt = {"schema": "portfolio-review-example-receipt/1", "captured_at": iso(now_utc()), "synthetic": True,
        "source_commit": subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip(),
        "source_tree": subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD^{tree}"], text=True).strip(),
        "source_observation_ids": ingested["imported_ids"], "record_id": result["record_id"], "report_sha256": result["report_sha256"],
        "native_receipt_clocks_used": True, "historical_source_restamped": False, "source_observations_unchanged": True,
        "canonical_account_unchanged": True, "exact_retry_identical": True,
        "source_manifest_sha256": manifest["manifest_sha256"],
        "files": {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(output.glob("*.json"))}}
    write(output / "receipt.json", receipt)
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for the synthetic account, sources and receipts")
    run(parser.parse_args().output)
