"""Exact local clearing custody and signed, bounded venue statement matching."""

import json
import re

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .accounting.double_entry_ledger import AccountClass as C
from .accounting.double_entry_ledger import LedgerAccount, transfer
from .decision_contracts import digest_ref, identifier
from .market_models import fields, instant
from .paper_treasury_transition import TreasuryPostingStep
from .strategy import digest

SCHEMA = "tradinggym-paper-clearing/1"
STATEMENT_SCHEMA = "tradinggym-paper-clearing-statement/1"
PENDING = frozenset({"PENDING", "SUSPENSE", "DEFAULTED"})
TERMINAL = frozenset({"SETTLED", "RETURNED", "WRITTEN_OFF"})
STATUSES = TERMINAL | {"UNMATCHED", "DEFAULTED"}
PREFIX = "paper-clearing:"


def statement_bytes(body):
    return json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def _position_rows(rows):
    if type(rows) is not list or len(rows) > 8:
        raise ValueError("venue statement requires at most eight explicit positions")
    result = {}
    for row in rows:
        fields(row, "account_id paid_quanta received_quanta fee_quanta")
        key = identifier(row["account_id"], "statement account")
        if key in result or any(type(row[name]) is not int or not 0 <= row[name] <= 32 * 10**30
                                for name in ("paid_quanta", "received_quanta", "fee_quanta")):
            raise ValueError("statement requires unique accounts and bounded exact nonnegative quanta")
        result[key] = row
    return result


def _verify_statement(origin, body, signature, at, consumed):
    fields(body, "schema statement_id clearing_sha256 venue_id asset observed_at known_at status positions")
    if (body["schema"] != STATEMENT_SCHEMA or body["clearing_sha256"] != digest(origin)
            or body["venue_id"] != origin["plan"]["clearing_venue_id"] or body["asset"] != origin["plan"]["asset"]
            or type(body["status"]) is not str or body["status"] not in STATUSES):
        raise ValueError("statement clearing identity, venue, denomination or status differs")
    identifier(body["statement_id"], "venue statement identity")
    observed, known = instant(body["observed_at"]), instant(body["known_at"])
    if not instant(origin["initiated_at"]) <= observed <= known <= at <= consumed:
        raise ValueError("statement chronology differs from clearing initiation or observation cutoff")
    if (type(signature) is not str or re.fullmatch(r"[0-9a-f]{128}", signature) is None
            or re.fullmatch(r"[0-9a-f]{64}", origin["venue_public_key"]) is None):
        raise ValueError("venue evidence requires a pinned Ed25519 key and signature")
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(origin["venue_public_key"])).verify(
            bytes.fromhex(signature), statement_bytes(body))
    except InvalidSignature as error:
        raise ValueError("venue statement signature does not match the pinned key") from error
    return _position_rows(body["positions"])


def match_statement(origin, before, prior, body, signature, at, consumed):
    """Never release cash from a partial, mismatched or untrusted venue claim."""
    if before not in PENDING:
        raise ValueError("clearing is already closed")
    actual = _verify_statement(origin, body, signature, at, consumed)
    if prior is not None and (instant(body["observed_at"]) < instant(prior["observed_at"])
                              or instant(body["known_at"]) <= instant(prior["known_at"])):
        raise ValueError("venue statement must advance the previous observation")
    status = body["status"]
    if status == "DEFAULTED" and instant(body["observed_at"]) < instant(origin["settlement_due_at"]):
        raise ValueError("default evidence precedes the settlement deadline")
    if status == "WRITTEN_OFF" and before != "DEFAULTED":
        raise ValueError("write-off requires a recorded default")
    expected = {row["node_id"]: {"account_id": row["node_id"],
                "paid_quanta": 0 if status == "RETURNED" else row["net_payable_quanta"],
                "received_quanta": row["net_receivable_quanta"] if status == "SETTLED" else 0,
                "fee_quanta": row["fee_quanta"]} for row in origin["positions"]}
    differences = [{"account_id": key, "expected": expected.get(key), "observed": actual.get(key)}
                   for key in sorted(expected.keys() | actual.keys()) if expected.get(key) != actual.get(key)]
    matched = status in TERMINAL and not differences
    outcome = status if matched else "DEFAULTED" if status == "DEFAULTED" or before == "DEFAULTED" else "SUSPENSE"
    return {"status": outcome, "statement_matches": matched, "differences": differences,
            "venue_signature_verified": True, "external_settlement_verified": False}


def clearing_step(scale, position, identity, before, after, balances):
    """Build one native leg; all debtors' principal stays unavailable until resolution."""
    digest_ref(identity, "clearing origin")
    if not ((before == "NEW" and after == "PENDING") or
            (before in PENDING and after in (TERMINAL | {"SUSPENSE", "DEFAULTED"}))):
        raise ValueError("invalid clearing lifecycle transition")
    if after == "WRITTEN_OFF" and before != "DEFAULTED":
        raise ValueError("write-off requires recorded default")
    pay, receive, fee = (position[name] for name in ("net_payable_quanta", "net_receivable_quanta", "fee_quanta"))
    if any(type(value) is not int or not 0 <= value <= 32 * 10**30 for value in (pay, receive, fee)) or pay and receive:
        raise ValueError("invalid exact net clearing position")
    key = PREFIX + identity
    transit = C.ASSET_IN_TRANSIT
    suspense = C.SUSPENSE_UNRECONCILED
    current = dict(balances)
    expected_transit = pay if before == "PENDING" else 0
    expected_suspense = pay if before in ("SUSPENSE", "DEFAULTED") else 0
    if (current.get(LedgerAccount(scale, transit, key), 0) != expected_transit
            or current.get(LedgerAccount(scale, suspense, key), 0) != expected_suspense):
        raise ValueError("clearing custody differs from its outstanding principal")
    postings = ()
    if before == "NEW":
        if current.get(LedgerAccount(scale, C.ASSET_AVAILABLE), 0) < pay + fee:
            raise ValueError("available cash cannot prefund net principal and gross fee")
        if pay:
            postings += transfer(scale, pay, C.ASSET_AVAILABLE, transit, destination_key=key)
        if fee:
            postings += transfer(scale, fee, C.ASSET_AVAILABLE, C.EXPENSE_TRANSFER)
    elif after in ("SUSPENSE", "DEFAULTED"):
        if before == "PENDING" and pay:
            postings += transfer(scale, pay, transit, suspense, source_key=key, destination_key=key)
    else:
        source = transit if before == "PENDING" else suspense
        target = {"SETTLED": C.EQUITY_EXTERNAL_FLOW, "RETURNED": C.ASSET_AVAILABLE,
                  "WRITTEN_OFF": C.EXPENSE_WRITEOFF}[after]
        if pay:
            postings += transfer(scale, pay, source, target, source_key=key)
        if after == "SETTLED" and receive:
            postings += transfer(scale, receive, C.EQUITY_EXTERNAL_FLOW, C.ASSET_AVAILABLE)
    return [TreasuryPostingStep("MULTILATERAL_CLEARING_" + after, postings, acknowledged=before != "NEW")] if postings else []
