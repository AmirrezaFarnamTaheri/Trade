"""Run the retained synthetic allocation against separate, fresh synthetic inputs.

Usage from gym-core with the locked runtime:
    .venv/bin/python ../docs/research/2026-12-10-continuation/workers/\
persistent-accounts/bridge-example/run.py AUTONOMOUS_ROOT RESULT_ID OUTPUT_ROOT

The selected native artifact must be the documented synthetic demonstration.
Nothing in this script obtains authentic venue data or submits external orders.
The original target timestamp stays fixed. Its explicit 31-day age policy
eventually refuses new decisions; prepare a separately dated synthetic source
study for a later demonstration instead of restamping historical inputs or
relaxing that policy. New receipts record the source/runtime manifest returned
by the actual canonical decision; the archived receipt retains its original pin.
"""

import argparse
import json
from datetime import timedelta
from pathlib import Path

from gym.domain.autonomous_paper_bridge import (
    EXECUTION_POLICY,
    SCHEMA,
    TARGET_SEMANTICS,
)
from gym.domain.model import iso, now_utc
from gym.domain.persistent_paper import ACCOUNT_SCHEMA
from gym.domain.strategy import digest
from gym.services.autonomous_paper_bridge import autonomous_paper_account_bridge
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.persistent_paper import initialize_paper_account, read_paper_account
from gym.services.research_protocol import ResearchProtocol


def observation(symbol, published, series):
    subject = "paper:" + symbol
    return {
        "source_id": "synthetic-allocation-bridge-example", "series": series,
        "subject": subject, "kind": "FUNDAMENTAL", "unit": "dimensionless", "value": "0.4",
        "published_at": iso(published), "revision_at": None, "measured_at": iso(published),
        "evidence": {
            "reporting_context": {"taxonomy": "synthetic-paper-example", "concept": "DeclaredAllocationSupport",
                "period_start": iso(published), "period_end": iso(published), "basis": "INSTANT",
                "dimensions": {"instrument": subject}},
            "measure": {"kind": "RATIO", "currency": None, "scale": 0},
            "document": {"uri": "urn:tradinggym:synthetic:allocation-bridge:" + symbol,
                "sha256": digest("synthetic allocation support " + symbol), "locator": "fixture:allocation",
                "authority": "UNKNOWN"},
            "rights": {"status": "DECLARED_ALLOWED", "uses": ["RESEARCH_READ", "DERIVE", "STORE", "DISPLAY"],
                "basis": "New agent-created synthetic scenario; no real source entitlement asserted", "expires_at": None},
            "revision": 0, "supersedes": [], "status": "ACTIVE", "expires_at": iso(published + timedelta(days=1))}}


def write(directory, name, value):
    (directory / name).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def run(autonomous_root, result_id, output_root):
    if not (autonomous_root / "experiments.sqlite3").is_file():
        raise ValueError("an existing autonomous research journal is required")
    with ExperimentRegistry(autonomous_root, store="demo") as registry:
        selected = registry.conn.execute("SELECT id,body FROM events WHERE id=?", (result_id,)).fetchone()
        if selected is None:
            raise ValueError("the selected retained synthetic result is missing")
        result = registry.read_record(*selected)
        source = registry.read_record(*registry.conn.execute("SELECT id,body FROM events WHERE id=?", (result["parent"],)).fetchone())
    if source["request"]["request_id"] != "autonomous-minute-demo-v1":
        raise ValueError("this demonstration only supports the documented synthetic autonomous example")
    account = source["request"]["accounts"][0]
    if (account["account_id"], account["venue"], account["quote_asset"]) != ("paper-1", "wallex", "USDT"):
        raise ValueError("the retained synthetic account scope does not match this example")
    target = [row for row in result["report"]["accounts"][0]["targets"] if row["status"] == "READY"][-1]
    output_root.mkdir(parents=True, exist_ok=False)
    (output_root / "evidence").mkdir()
    published = now_utc()
    series = "bridge-example-" + digest(iso(published))[:16]
    observations = [observation(symbol, published, series) for symbol in sorted(target["weights"])]
    with ResearchProtocol(output_root / "evidence", store="demo") as protocol:
        imported = protocol.ingest_observations({"observations": observations})
    at = now_utc()
    identity = {**source["request"]["mandate"], "account_id": account["account_id"], "venue_id": "paper", "quote_asset": "USDT"}
    opening = {"schema": ACCOUNT_SCHEMA, "initialization_id": series + "-opening", **identity,
        "opened_at": iso(at), "opening_cash": "1500",
        "opening_positions": [{"symbol": "BTCUSDT", "quantity": "0.5", "cost_basis_quote": "40"}],
        "treasury": {key: account[key] for key in ("minimum_buffer", "liabilities")}}
    request = {"schema": SCHEMA, "request_id": series, "environment": "paper", "simulation": "FULL_FILL_AT_SUPPLIED_BOOK",
        "as_of": iso(at), "expires_at": iso(at + timedelta(minutes=5)), "expected_account_revision": 1,
        "mandate": {**identity, "max_gross_weight": "1", "max_order_quote": "1000", "max_total_notional": "2000",
            "max_evidence_age_seconds": 3600, "max_quote_age_seconds": 60,
            "allowed_purposes": ["STRATEGIC", "TACTICAL"], "min_horizon_seconds": 60, "max_horizon_seconds": 86400},
        "markets": [{"symbol": symbol, "bid": bid, "ask": ask, "bid_size": "100", "ask_size": "100",
            "observed_at": iso(at), "available_at": iso(at), "fee_rate": "0.001"}
            for symbol, bid, ask in (("BTCUSDT", "99", "100"), ("ETHUSDT", "49", "50"))],
        "source": {"registration_id": source["id"], "result_id": result["id"], "report_sha256": result["report_sha256"],
            "account_id": account["account_id"], "venue_id": account["venue"], "target_at": target["at"],
            "max_target_age_seconds": 31 * 86400},
        "mapping": {"source_venue_id": "wallex", "target_venue_id": "paper", "execution_policy": EXECUTION_POLICY,
            "target_semantics": TARGET_SEMANTICS},
        "proposal": {"purpose": "STRATEGIC", "horizon_seconds": 3600, "priority": 1,
            "evidence": [{"symbol": row["subject"].split(":")[1],
                "references": [{key: row[key] for key in ("source_id", "series", "subject", "kind", "unit")}]}
                for row in observations]}}
    write(output_root, "initialization.json", opening)
    write(output_root, "bridge-request.json", request)
    write(output_root, "fresh-synthetic-evidence.json", {"observations": observations, "receipt": imported})
    initial = initialize_paper_account(output_root / "account", opening)
    final = autonomous_paper_account_bridge(output_root / "account", request,
        autonomous_root=autonomous_root, evidence_root=output_root / "evidence")
    replay = autonomous_paper_account_bridge(output_root / "account", request,
        autonomous_root=autonomous_root, evidence_root=output_root / "evidence")
    readback = read_paper_account(output_root / "account", account["account_id"])
    assert replay == final == readback
    assert final["report"]["status"] == "SIMULATED"
    assert final["report"]["treasury_reserve_quanta"] == 300000000
    assert final["report"]["treasury_payments_executed"] is False
    write(output_root, "initial-state.json", initial)
    write(output_root, "bridge-result.json", final)
    receipt = {"kind": "ACTUAL_NATIVE_CLOCK_EXECUTION_OF_EXPLICIT_SYNTHETIC_SCENARIO",
        "runtime_manifest_sha256": final["report"]["source_manifest_sha256"], "execution_at": iso(now_utc()),
        "original_autonomous_root": str(autonomous_root.resolve()), "result_id": result["id"],
        "selected_target": target, "selected_target_sha256": digest(target),
        "autonomous_source_cash": account["opening_cash"], "canonical_declared_cash": opening["opening_cash"],
        "canonical_declared_btc": "0.5", "protected_quote_quanta": 300000000,
        "opening_nav": final["report"]["attribution"]["opening_nav"],
        "investable_equity_at_supplied_mids": "1249.75", "source_balances_or_fills_imported": False,
        "initial_revision": initial["revision"], "final_revision": final["revision"],
        "initial_financial_head": initial["report"]["financial_head"], "final_financial_head": final["report"]["financial_head"],
        "exact_retry_equal": replay == final, "verified_readback_equal": readback == final,
        "orders": len(final["report"]["orders"]), "funded_authority": False, "order_submitted": False,
        "treasury_payments_executed": False, "strategy_entry_signal_continuity_claimed": False,
        "native_clock_monkeypatching": False, "historical_quotes_retimestamped": False,
        "source_quality": "Historical synthetic autonomous artifact; newly created synthetic paper books and evidence"}
    write(output_root, "receipt.json", receipt)
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("autonomous_root", type=Path)
    parser.add_argument("result_id")
    parser.add_argument("output_root", type=Path)
    arguments = parser.parse_args()
    run(arguments.autonomous_root, arguments.result_id, arguments.output_root)
