"""Bounded declared facts for a read-only canonical PAPER treasury assessment."""

import json
from datetime import timedelta

from .decision_contracts import identifier
from .decision_workflow import integer
from .market_models import fields, instant
from .paper_instruments import cash_scale
from .persistent_paper import MAX_REVISIONS, treasury_reserve

SCHEMA = "tradinggym-paper-treasury-reassessment/1"
DENOMINATED_SCHEMA = "tradinggym-paper-treasury-reassessment/2"
MAX_ASSESSMENTS = 1024
STATUSES = ("ACTIVE", "WITHDRAWAL_HALTED", "FROZEN", "UNCONFIRMED_DEPOSIT")


def treasury_facts(facts):
    return {key: facts[key] for key in ("minimum_buffer", "liabilities")}


def validate_request(value):
    versioned = type(value) is dict and value.get("schema") == DENOMINATED_SCHEMA
    fields(value, "schema request_id owner_id mandate_id account_id expected_account_revision as_of expires_at "
           "max_fact_age_seconds facts" + (" quote_asset" if versioned else ""))
    scale = cash_scale(value.get("quote_asset", "USDT"))
    if versioned and scale.asset == "USDT":
        raise ValueError("versioned treasury reassessment requires a non-USDT quote denomination")
    if value["schema"] not in (SCHEMA, DENOMINATED_SCHEMA) or len(json.dumps(value, allow_nan=False).encode()) > 65536:
        raise ValueError("a bounded paper treasury reassessment request is required")
    for key in ("request_id", "owner_id", "mandate_id", "account_id"):
        identifier(value[key], key)
    integer(value["expected_account_revision"], "account revision", 1, MAX_REVISIONS)
    integer(value["max_fact_age_seconds"], "fact age", 1, 86400)
    at, expires = instant(value["as_of"]), instant(value["expires_at"])
    if not timedelta(0) < expires - at <= timedelta(days=1):
        raise ValueError("assessment expiry must follow its cutoff within one day")
    facts = value["facts"]
    fields(facts, "minimum_buffer liabilities status access_expires_at observed_at known_at evidence_ref")
    treasury_reserve({"treasury": treasury_facts(facts), "quote_asset": scale.asset})
    identifier(facts["evidence_ref"], "fact snapshot evidence reference")
    if facts["status"] not in STATUSES:
        raise ValueError("explicit supported account access status required")
    if facts["access_expires_at"] is not None:
        instant(facts["access_expires_at"])
    observed, known = instant(facts["observed_at"]), instant(facts["known_at"])
    if not observed <= known <= at or at - observed > timedelta(seconds=value["max_fact_age_seconds"]):
        raise ValueError("treasury facts are future, inverted or stale at the assessment")
    if any(instant(row["due_at"]) > at + timedelta(days=366) for row in facts["liabilities"]):
        raise ValueError("treasury reassessment liability horizon exceeds 366 days")


def validate_consumption(value, consumed_at):
    if not instant(value["as_of"]) <= consumed_at < instant(value["expires_at"]):
        raise ValueError("a new treasury assessment cannot be future or expired")
    if consumed_at - instant(value["facts"]["observed_at"]) > timedelta(seconds=value["max_fact_age_seconds"]):
        raise ValueError("treasury facts are stale at native consumption time")
