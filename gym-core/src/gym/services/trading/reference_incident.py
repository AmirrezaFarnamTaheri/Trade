"""Shareable evidence derived from one simulated reference decision."""

import re
from collections import Counter
from dataclasses import asdict
from datetime import UTC, datetime, timedelta

from ...domain.model import iso
from ...domain.strategy import digest

_ORDER_STATES = frozenset({
    "SETTLED", "RISK_LIMIT_BREACH", "RISK_INPUT_UNAVAILABLE",
    "RULE_VINTAGE_UNKNOWN", "RULE_VINTAGE_INCOMPLETE", "RULE_VINTAGE_UNAVAILABLE",
    "MARKET_STATUS_HALTED", "MARKET_STATUS_UNKNOWN", "MARKET_STATUS_CLOSED",
    "DENOMINATION_EPOCH_CHANGE", "BAR_PRICE_BELOW_TICK", "BELOW_MIN_LOT_OR_NOTIONAL",
})
_RISK_STATES = frozenset({"WITHIN_LIMITS", "MONOTONE_BREACH_REDUCTION", "RISK_LIMIT_BREACH"})


def _classification(value, known):
    return value if isinstance(value, str) and value in known else "UNCLASSIFIED"


def reference_incident_bundle(frame, row):
    receipt = row["journal_head"]
    sequence, receipt_hash = receipt["seq"], receipt["tx_sha256"]
    if (type(sequence) is not int or sequence < frame.header.ledger_ref.version
            or not isinstance(receipt_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", receipt_hash)):
        raise ValueError("invalid reference ledger receipt")
    orders = Counter(_classification(intent["status"], _ORDER_STATES) for intent in row["intents"])
    risk = Counter(
        _classification(intent["risk"].get("reason"), _RISK_STATES)
        for intent in row["intents"] if isinstance(intent.get("risk"), dict)
    )
    at = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=frame.header.ts_decision_ns // 1000)
    components = {key: value for key, value in asdict(frame.header).items() if key.endswith("_ref")}
    body = {
        "schema": "simulated-reference-incident/1",
        "funded_authority": False,
        "decision": {
            "at": iso(at), "frame_id": frame.frame_id, "fidelity": frame.header.simulation_fidelity,
            "components": components, "scoped_versions": len(frame.scopes),
        },
        "journal_head": {"seq": sequence, "tx_sha256": receipt_hash},
        "order_outcomes": dict(orders),
        "risk_outcomes": dict(risk),
    }
    return {**body, "bundle_sha256": digest(body)}
