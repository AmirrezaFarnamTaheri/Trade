"""New clearing clocks must be exact; immutable historical receipts keep v1 semantics."""

from datetime import UTC, datetime, timedelta

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from gym.domain.paper_account_transfers import (
    CLEARING_PLAN_SCHEMA,
    validate_clearing_plan,
)
from gym.domain.paper_clearing_lifecycle import (
    DISTRIBUTION_SCHEMA,
    STATEMENT_SCHEMA,
    match_statement,
    statement_bytes,
)
from gym.domain.strategy import digest
from gym.services.paper_clearing import _phase, _validate_deadline

AT = datetime(2026, 12, 13, tzinfo=UTC)
CUT = AT + timedelta(seconds=61)


def plan():
    start, end = AT.isoformat(), (AT + timedelta(minutes=5)).isoformat()
    return {"schema": CLEARING_PLAN_SCHEMA, "request_id": "start", "clearing_id": "cycle",
            "clearing_venue_id": "venue", "owner_id": "owner", "mandate_id": "mandate", "asset": "USDT",
            "as_of": start, "expires_at": end, "max_fact_age_seconds": 60,
            "agreement": {"observed_at": start, "known_at": start, "expires_at": end, "evidence_ref": "agreement"},
            "participants": [{"account_id": key, "expected_account_revision": 1, "expected_state_id": key * 64,
                              "facts": {"status": "ACTIVE", "access_expires_at": end, "observed_at": start,
                                        "known_at": start, "evidence_ref": "access"}} for key in "abc"],
            "obligations": [{"transfer_id": a + b, "source_account_id": a, "destination_account_id": b,
                             "amount": amount, "fee": "0.000002"}
                            for a, b, amount in (("a", "b", "0.0001"), ("b", "c", "0.00008"), ("c", "a", "0.00007"))]}


def signed_case(distribution=False):
    key = Ed25519PrivateKey.generate()
    origin = {"plan": plan(), "initiated_at": AT.isoformat(),
              "settlement_due_at": (AT + timedelta(minutes=1)).isoformat(),
              "venue_public_key": key.public_key().public_bytes_raw().hex(),
              "positions": [{"node_id": name, "net_payable_quanta": paid, "net_receivable_quanta": received,
                             "fee_quanta": 2} for name, paid, received in (("a", 30, 0), ("b", 0, 20), ("c", 0, 10))]}
    body = {"schema": DISTRIBUTION_SCHEMA if distribution else STATEMENT_SCHEMA, "statement_id": "evidence",
            "clearing_sha256": digest(origin), "venue_id": "venue", "asset": "USDT", "observed_at": CUT.isoformat(),
            "known_at": CUT.isoformat(), "status": "RESOLVED" if distribution else "SETTLED",
            "positions": [{"account_id": row["node_id"], "paid_quanta": row["net_payable_quanta"],
                           "received_quanta": row["net_receivable_quanta"], "fee_quanta": 2,
                           **({"returned_quanta": 0, "written_off_quanta": 0} if distribution else {})}
                          for row in origin["positions"]]}
    prior = {"status": "PENDING", "packet": {"operation": "INITIATE"}, "reconciliation": None,
             "consumed_at": AT.isoformat()}
    packet = {"operation": "RECONCILE", "as_of": CUT.isoformat(),
              "expires_at": (CUT + timedelta(minutes=1)).isoformat(), "statement": body}
    packet["signature"] = key.sign(statement_bytes(body)).hex()
    return key, origin, prior, packet


def alias(stamp):
    return stamp.replace("+00:00", ".0000001+00:00")


@pytest.mark.parametrize("path", [
    ("as_of",), ("expires_at",), ("agreement", "observed_at"), ("agreement", "known_at"),
    ("agreement", "expires_at"), ("participants", 0, "facts", "observed_at"),
    ("participants", 0, "facts", "known_at"), ("participants", 0, "facts", "access_expires_at"),
])
def test_new_clearing_plan_rejects_aliased_clocks(path):
    request = plan()
    node = request
    for part in path[:-1]:
        node = node[part]
    node[path[-1]] = alias(node[path[-1]])
    with pytest.raises(ValueError, match="observation time"):
        validate_clearing_plan(request, consumed_at=AT)


@pytest.mark.parametrize("field, stamp", [
    ("as_of", "2026-12-13T00:00:00.0000001Z"),
    ("as_of", "2026-12-13T01:00:00+00:60"),
    ("expires_at", "9999-12-31T23:59:59-00:01"),
])
def test_new_plan_rejects_malformed_or_unrepresentable_time(field, stamp):
    request = plan()
    request[field] = stamp
    with pytest.raises(ValueError, match="observation time"):
        validate_clearing_plan(request, consumed_at=AT)


@pytest.mark.parametrize("distribution", [False, True])
@pytest.mark.parametrize("field, stamp", [
    ("known_at", "2026-12-13T00:01:01.0000001Z"),
    ("observed_at", "2026-12-13T01:01:01+00:60"),
    ("known_at", "9999-12-31T23:59:59-00:01"),
])
def test_valid_signature_cannot_authorize_inexact_statement_time(distribution, field, stamp):
    key, origin, _, packet = signed_case(distribution)
    body = packet["statement"]
    body[field] = stamp
    signature = key.sign(statement_bytes(body)).hex()
    with pytest.raises(ValueError, match="observation time"):
        match_statement(origin, "PENDING", None, body, signature, CUT, CUT)


@pytest.mark.parametrize("field", ["as_of", "expires_at"])
def test_recovery_rejects_aliased_instruction_clocks(field):
    _, origin, prior, packet = signed_case()
    packet[field] = alias(packet[field])
    with pytest.raises(ValueError, match="observation time"):
        _phase(origin, prior, packet, CUT)


def test_recovery_cutoff_must_not_precede_prior_commit():
    _, origin, prior, packet = signed_case()
    prior["consumed_at"] = (CUT + timedelta(seconds=1)).isoformat()
    with pytest.raises(ValueError, match="preceding clearing receipt"):
        _phase(origin, prior, packet, CUT + timedelta(seconds=2))


def test_new_settlement_deadline_is_exact():
    _, origin, _, _ = signed_case()
    origin["settlement_due_at"] = alias(origin["settlement_due_at"])
    with pytest.raises(ValueError, match="observation time"):
        _validate_deadline(origin, AT)


def test_exact_offset_spelling_and_signatures_remain_valid():
    key, origin, prior, packet = signed_case()
    request = origin["plan"]
    request["as_of"] = "2026-12-13T03:30:00+03:30"
    _, positions, _, at = validate_clearing_plan(request, consumed_at=AT)
    assert at == AT and sum(row.net_payable_quanta for row in positions) == 30
    packet["statement"]["clearing_sha256"] = digest(origin)
    packet["statement"]["known_at"] = "2026-12-13T03:31:01+03:30"
    packet["signature"] = key.sign(statement_bytes(packet["statement"])).hex()
    _validate_deadline(origin, AT)
    result = _phase(origin, prior, packet, CUT)
    assert result["status"] == "SETTLED" and result["venue_signature_verified"]
    assert not result["external_settlement_verified"]


def test_legacy_plan_and_deadline_keep_original_receipt_interpretation():
    _, origin, _, _ = signed_case()
    request = origin["plan"]
    request["as_of"] = alias(request["as_of"])
    request["agreement"]["known_at"] = alias(request["agreement"]["known_at"])
    request["participants"][0]["facts"]["observed_at"] = alias(request["participants"][0]["facts"]["observed_at"])
    origin["settlement_due_at"] = alias(origin["settlement_due_at"])
    _, positions, _, at = validate_clearing_plan(request, consumed_at=AT, historical=True)
    assert at == AT and sum(row.net_payable_quanta for row in positions) == 30
    _validate_deadline(origin, AT, historical=True)


@pytest.mark.parametrize("distribution", [False, True])
def test_legacy_signed_statement_replays_without_rewriting_identity(distribution):
    key, origin, prior, packet = signed_case(distribution)
    packet["as_of"] = alias(packet["as_of"])
    packet["statement"]["known_at"] = alias(packet["statement"]["known_at"])
    packet["signature"] = key.sign(statement_bytes(packet["statement"])).hex()
    identity = digest(packet)
    result = _phase(origin, prior, packet, CUT, historical=True)
    assert result["status"] == ("RESOLVED" if distribution else "SETTLED")
    assert result["venue_signature_verified"] and digest(packet) == identity
    with pytest.raises(ValueError, match="observation time"):
        _phase(origin, prior, packet, CUT)


def test_new_recovery_accepts_historically_aliased_origin_and_prior_statement():
    key, origin, prior, packet = signed_case()
    origin["settlement_due_at"] = alias(origin["settlement_due_at"])
    prior["status"] = "SUSPENSE"
    prior["packet"] = {"operation": "RECONCILE", "statement": {
        "observed_at": alias(AT.isoformat()), "known_at": alias(AT.isoformat())}}
    packet["statement"]["clearing_sha256"] = digest(origin)
    packet["signature"] = key.sign(statement_bytes(packet["statement"])).hex()
    assert _phase(origin, prior, packet, CUT)["status"] == "SETTLED"
