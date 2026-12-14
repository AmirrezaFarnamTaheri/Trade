"""Exact local clearing custody and signed, bounded venue statement matching."""

import json
import re

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .accounting.double_entry_ledger import AccountClass as C
from .accounting.double_entry_ledger import LedgerAccount, transfer
from .decision_contracts import digest_ref, identifier
from .market_models import fields, instant
from .model import parse_observation_time
from .paper_treasury_transition import TreasuryPostingStep
from .strategy import digest

SCHEMA = "tradinggym-paper-clearing/1"
STATEMENT_SCHEMA = "tradinggym-paper-clearing-statement/1"
DISTRIBUTION_SCHEMA = "tradinggym-paper-clearing-statement/2"
PENDING = frozenset({"PENDING", "SUSPENSE", "DEFAULTED"})
LEGACY_TERMINAL = frozenset({"SETTLED", "RETURNED", "WRITTEN_OFF"})
TERMINAL = LEGACY_TERMINAL | {"RESOLVED"}
STATUSES = LEGACY_TERMINAL | {"UNMATCHED", "DEFAULTED"}
DISTRIBUTION_STATUSES = frozenset({"PARTIAL", "DEFAULTED", "RESOLVED"})
DISTRIBUTED_FIELDS = ("paid_quanta", "received_quanta", "returned_quanta", "written_off_quanta")
PREFIX = "paper-clearing:"


def statement_bytes(body):
    return json.dumps(body, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def _position_rows(rows, *, distribution=False):
    if type(rows) is not list or len(rows) > 8:
        raise ValueError("venue statement requires at most eight explicit positions")
    result = {}
    for row in rows:
        names = ("paid_quanta", "received_quanta", "fee_quanta") + (("returned_quanta", "written_off_quanta") if distribution else ())
        fields(row, "account_id " + " ".join(names))
        key = identifier(row["account_id"], "statement account")
        if key in result or any(type(row[name]) is not int or not 0 <= row[name] <= 32 * 10**30
                                for name in names):
            raise ValueError("statement requires unique accounts and bounded exact nonnegative quanta")
        result[key] = row
    return result


def _verify_statement(origin, body, signature, at, consumed, *, clock):
    fields(body, "schema statement_id clearing_sha256 venue_id asset observed_at known_at status positions")
    distribution = body["schema"] == DISTRIBUTION_SCHEMA
    statuses = DISTRIBUTION_STATUSES if distribution else STATUSES
    if (body["schema"] not in (STATEMENT_SCHEMA, DISTRIBUTION_SCHEMA) or body["clearing_sha256"] != digest(origin)
            or body["venue_id"] != origin["plan"]["clearing_venue_id"] or body["asset"] != origin["plan"]["asset"]
            or type(body["status"]) is not str or body["status"] not in statuses):
        raise ValueError("statement clearing identity, venue, denomination or status differs")
    identifier(body["statement_id"], "venue statement identity")
    observed, known = clock(body["observed_at"]), clock(body["known_at"])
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
    return _position_rows(body["positions"], distribution=distribution)


def match_statement(origin, before, prior, body, signature, at, consumed, *, prior_distribution=None, historical=False):
    """Never release cash from a partial, mismatched or untrusted venue claim."""
    if before not in PENDING:
        raise ValueError("clearing is already closed")
    clock = instant if historical else parse_observation_time
    actual = _verify_statement(origin, body, signature, at, consumed, clock=clock)
    if prior is not None and (instant(body["observed_at"]) < instant(prior["observed_at"])
                              or instant(body["known_at"]) <= instant(prior["known_at"])):
        raise ValueError("venue statement must advance the previous observation")
    status = body["status"]
    if status == "DEFAULTED" and instant(body["observed_at"]) < instant(origin["settlement_due_at"]):
        raise ValueError("default evidence precedes the settlement deadline")
    if body["schema"] == DISTRIBUTION_SCHEMA:
        return _match_distribution(origin, before, status, actual, prior_distribution)
    if prior_distribution is not None:
        raise ValueError("a cumulative distribution requires version 2 settlement evidence")
    if status == "WRITTEN_OFF" and before != "DEFAULTED":
        raise ValueError("write-off requires a recorded default")
    expected = {row["node_id"]: {"account_id": row["node_id"],
                "paid_quanta": 0 if status == "RETURNED" else row["net_payable_quanta"],
                "received_quanta": row["net_receivable_quanta"] if status == "SETTLED" else 0,
                "fee_quanta": row["fee_quanta"]} for row in origin["positions"]}
    differences = [{"account_id": key, "expected": expected.get(key), "observed": actual.get(key)}
                   for key in sorted(expected.keys() | actual.keys()) if expected.get(key) != actual.get(key)]
    matched = status in LEGACY_TERMINAL and not differences
    outcome = status if matched else "DEFAULTED" if status == "DEFAULTED" or before == "DEFAULTED" else "SUSPENSE"
    return {"status": outcome, "statement_matches": matched, "differences": differences,
            "venue_signature_verified": True, "external_settlement_verified": False}


def clearing_step(scale, position, identity, before, after, balances, *, prior_distribution=None, distribution=None):
    """Build one native leg; all debtors' principal stays unavailable until resolution."""
    digest_ref(identity, "clearing origin")
    if prior_distribution is not None or distribution is not None:
        return _distribution_step(scale, position, identity, before, after, balances, prior_distribution, distribution)
    if not ((before == "NEW" and after == "PENDING") or
            (before in PENDING and after in (LEGACY_TERMINAL | {"SUSPENSE", "DEFAULTED"}))):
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



def _disposed(row):
    return row["paid_quanta"] + row["returned_quanta"] + row["written_off_quanta"]


def _zero_distribution(key, fee):
    return {"account_id": key, "fee_quanta": fee, **dict.fromkeys(DISTRIBUTED_FIELDS, 0)}


def _distribution_row_errors(position, row, prior, *, defaulted, terminal):
    errors = []
    if row["fee_quanta"] != position["fee_quanta"]:
        errors.append("gross fee differs")
    if _disposed(row) > position["net_payable_quanta"] or row["received_quanta"] > position["net_receivable_quanta"]:
        errors.append("distribution exceeds original position")
    if any(row[key] < prior[key] for key in DISTRIBUTED_FIELDS):
        errors.append("cumulative distribution regressed")
    if row["written_off_quanta"] > prior["written_off_quanta"] and not defaulted:
        errors.append("write-off requires recorded default")
    if terminal and _disposed(row) != position["net_payable_quanta"]:
        errors.append("terminal distribution leaves outstanding principal")
    return errors


def _match_distribution(origin, before, status, actual, prior_distribution):
    positions = {row["node_id"]: row for row in origin["positions"]}
    prior = {row["account_id"]: row for row in prior_distribution or []}
    errors = []
    for key in sorted(positions.keys() | actual.keys()):
        position, row = positions.get(key), actual.get(key)
        if position is None or row is None:
            errors.append({"account_id": key, "errors": ["participant differs from original clearing"]})
            continue
        differences = _distribution_row_errors(position, row, prior.get(key, _zero_distribution(key, position["fee_quanta"])),
                                               defaulted=before == "DEFAULTED", terminal=status == "RESOLVED")
        if differences:
            errors.append({"account_id": key, "errors": differences})
    if sum(row["paid_quanta"] for row in actual.values()) != sum(row["received_quanta"] for row in actual.values()):
        errors.append({"account_id": None, "errors": ["paid and received principal do not conserve cash"]})
    matched = not errors
    outcome = "RESOLVED" if matched and status == "RESOLVED" else (
        "DEFAULTED" if before == "DEFAULTED" or matched and status == "DEFAULTED" else "SUSPENSE")
    return {"status": outcome, "statement_matches": matched, "differences": errors,
            "distribution": [actual[key] for key in sorted(actual)] if matched else prior_distribution,
            "venue_signature_verified": True, "external_settlement_verified": False}


def _distribution_step(scale, position, identity, before, after, balances, prior_distribution, distribution):
    """Record matched cumulative principal while keeping credits nonspendable until closure."""
    if before not in PENDING or after not in {"SUSPENSE", "DEFAULTED", "RESOLVED"} or distribution is None:
        raise ValueError("invalid cumulative clearing transition")
    key, node = PREFIX + identity, position["node_id"]
    prior = next((row for row in prior_distribution or [] if row["account_id"] == node),
                 _zero_distribution(node, position["fee_quanta"]))
    row = next(item for item in distribution if item["account_id"] == node)
    errors = _distribution_row_errors(position, row, prior, defaulted=before == "DEFAULTED", terminal=after == "RESOLVED")
    if errors:
        raise ValueError("invalid cumulative clearing amounts: " + "; ".join(errors))
    remaining = position["net_payable_quanta"] - _disposed(prior)
    held = prior["received_quanta"] + prior["returned_quanta"]
    transit, suspense, unsettled = C.ASSET_IN_TRANSIT, C.SUSPENSE_UNRECONCILED, C.CLEARING_UNSETTLED
    current = dict(balances)
    expected = {transit: remaining if before == "PENDING" else 0,
                suspense: 0 if before == "PENDING" else remaining, unsettled: held}
    if any(current.get(LedgerAccount(scale, cls, key), 0) != value for cls, value in expected.items()):
        raise ValueError("cumulative clearing custody differs from its outstanding principal or locked credits")
    source = transit if before == "PENDING" else suspense
    terminal = after == "RESOLVED"
    target = C.ASSET_AVAILABLE if terminal else unsettled
    target_key = "" if terminal else key
    paid, received, returned, loss = (row[name] - prior[name] for name in DISTRIBUTED_FIELDS)
    postings = ()
    if paid:
        postings += transfer(scale, paid, source, C.EQUITY_EXTERNAL_FLOW, source_key=key)
    if returned:
        postings += transfer(scale, returned, source, target, source_key=key, destination_key=target_key)
    if loss:
        postings += transfer(scale, loss, source, C.EXPENSE_WRITEOFF, source_key=key)
    if received:
        postings += transfer(scale, received, C.EQUITY_EXTERNAL_FLOW, target, destination_key=target_key)
    residual = remaining - paid - returned - loss
    if before == "PENDING" and residual:
        postings += transfer(scale, residual, transit, suspense, source_key=key, destination_key=key)
    if terminal and held:
        postings += transfer(scale, held, unsettled, C.ASSET_AVAILABLE, source_key=key)
    return [TreasuryPostingStep("MULTILATERAL_CLEARING_" + after, postings, acknowledged=True)] if postings else []
