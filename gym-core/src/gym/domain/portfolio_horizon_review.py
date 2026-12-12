"""Strict, unprivileged resource scenarios for declared portfolio horizons."""

import json
import re
from datetime import timedelta

from .accounting.capital import validate_lease_id
from .decision_contracts import PURPOSES, identifier
from .decision_workflow import amount, integer
from .market_models import fields, instant
from .paper_instruments import (
    MULTI_QUOTE_ACCOUNT_SCHEMA,
    account_instruments,
    cash_scale,
)
from .persistent_paper import MAX_REVISIONS
from .portfolio_evidence_review import signed_number

SCHEMA = "tradinggym-portfolio-horizon-review/1"
DENOMINATED_SCHEMA = "tradinggym-portfolio-horizon-review/2"
MULTI_QUOTE_SCHEMA = "tradinggym-portfolio-horizon-review/3"
MAX_REVIEWS = 1024
MAX_QUANTA = 10**30


def _asset(value, quote):
    if type(value) is not str or re.fullmatch(r"[A-Z][A-Z0-9]{0,23}", value) is None or value == quote.asset:
        raise ValueError("a noncash uppercase asset identity is required")


def _rows(rows, key, minimum, maximum):
    if type(rows) is not list or not minimum <= len(rows) <= maximum:
        raise ValueError(f"{key} requires {minimum}..{maximum} rows")
    if any(type(row) is not dict or key not in row for row in rows):
        raise ValueError(f"every row requires {key}")
    identities = [row[key] for row in rows]
    if any(type(value) is not str for value in identities) or len(set(identities)) != len(rows):
        raise ValueError(f"duplicate or invalid {key}")


def _availability(row, at):
    observed, available = instant(row["observed_at"]), instant(row["available_at"])
    if not observed <= available <= at:
        raise ValueError("scenario inputs must be available by the declared cutoff")


def _marks(rows, at, age, quote, *, maximum=16):
    _rows(rows, "asset", 0, maximum)
    for row in rows:
        fields(row, "asset bid_quote ask_quote observed_at available_at source_ref")
        _asset(row["asset"], quote)
        bid, ask = (amount(row[key], key, positive=True, ceiling="1000000000")
                    for key in ("bid_quote", "ask_quote"))
        if bid > ask:
            raise ValueError("scenario quotes cannot cross")
        quote.quanta(bid)
        quote.quanta(ask)
        identifier(row["source_ref"], "mark source")
        _availability(row, at)
        if at - instant(row["observed_at"]) > timedelta(seconds=age):
            raise ValueError("scenario mark is stale at the cutoff")


def _objectives(rows):
    _rows(rows, "objective_id", 1, 8)
    for row in rows:
        fields(row, "objective_id purpose min_horizon_seconds max_horizon_seconds priority_rank max_entry_quote_quanta")
        validate_lease_id(row["objective_id"])
        if type(row["purpose"]) is not str or row["purpose"] not in PURPOSES:
            raise ValueError("explicit supported purpose is required")
        low = integer(row["min_horizon_seconds"], "minimum horizon", 60, 366 * 86400)
        integer(row["max_horizon_seconds"], "maximum horizon", low, 366 * 86400)
        integer(row["priority_rank"], "declared priority", 1, 6)
        integer(row["max_entry_quote_quanta"], "objective entry budget", 0, MAX_QUANTA)


def _proposals(rows, objectives, at, quote):
    _rows(rows, "proposal_id", 0, 64)
    for row in rows:
        fields(row, "proposal_id strategy_id objective_id asset signal quantity_quanta fee_quote_quanta "
               "horizon_seconds expected_net_wealth_quote observed_at available_at basis")
        validate_lease_id(row["proposal_id"])
        identifier(row["strategy_id"], "strategy")
        if row["objective_id"] not in objectives:
            raise ValueError("proposal requires a declared objective")
        _asset(row["asset"], quote)
        if row["signal"] not in ("ENTRY", "HOLD", "EXIT"):
            raise ValueError("explicit ENTRY, HOLD or EXIT intent required")
        integer(row["quantity_quanta"], "native quantity", 0 if row["signal"] == "HOLD" else 1, MAX_QUANTA)
        integer(row["fee_quote_quanta"], "declared quote fee", 0, MAX_QUANTA)
        if row["signal"] == "HOLD" and (row["quantity_quanta"] or row["fee_quote_quanta"]):
            raise ValueError("HOLD cannot request new quantity or fees")
        integer(row["horizon_seconds"], "proposal horizon", 60, 366 * 86400)
        signed_number(row["expected_net_wealth_quote"])
        identifier(row["basis"], "declared proposal basis")
        _availability(row, at)


def validate_request(request):
    version = request.get("schema") if type(request) is dict else None
    versioned = version in (DENOMINATED_SCHEMA, MULTI_QUOTE_SCHEMA)
    fields(request, "schema request_id owner_id mandate_id account_id expected_account_revision as_of expires_at "
           "max_mark_age_seconds max_proposal_age_seconds minimum_cash_quanta max_entry_quote_quanta "
           "max_gross_exposure_quote_quanta marks objectives proposals" + (" quote_asset" if versioned else ""))
    quote = cash_scale(request.get("quote_asset", "USDT"))
    if version == DENOMINATED_SCHEMA and quote.asset == "USDT":
        raise ValueError("versioned horizon review requires a non-USDT quote denomination")
    if request["schema"] not in (SCHEMA, DENOMINATED_SCHEMA, MULTI_QUOTE_SCHEMA) or len(json.dumps(request, allow_nan=False).encode()) > 128 * 1024:
        raise ValueError("unsupported or oversized portfolio horizon review")
    for key in ("request_id", "owner_id", "mandate_id", "account_id"):
        identifier(request[key], key)
    integer(request["expected_account_revision"], "account revision", 1, MAX_REVISIONS)
    age = integer(request["max_mark_age_seconds"], "mark age", 1, 86400)
    integer(request["max_proposal_age_seconds"], "proposal age", 1, 366 * 86400)
    for key in ("minimum_cash_quanta", "max_entry_quote_quanta", "max_gross_exposure_quote_quanta"):
        integer(request[key], key, 0, MAX_QUANTA)
    at, expires = instant(request["as_of"]), instant(request["expires_at"])
    if not timedelta(0) < expires - at <= timedelta(days=1):
        raise ValueError("review expiry must follow the cutoff within one day")
    _marks(request["marks"], at, age, quote, maximum=20 if version == MULTI_QUOTE_SCHEMA else 16)
    _objectives(request["objectives"])
    _proposals(request["proposals"], {row["objective_id"] for row in request["objectives"]}, at, quote)


def validate_consumption(request, at):
    if not instant(request["as_of"]) <= at < instant(request["expires_at"]):
        raise ValueError("new horizon review cannot be future or expired")
    if any(at - instant(row["observed_at"]) > timedelta(seconds=request["max_mark_age_seconds"])
           for row in request["marks"]):
        raise ValueError("scenario mark is stale at actual consumption")


def review_quote(request, account):
    """Keep the old single-currency contracts and explicitly bind a multi-quote sleeve."""
    quote = cash_scale(request.get("quote_asset", "USDT"))
    multi = account.get("schema") == MULTI_QUOTE_ACCOUNT_SCHEMA
    if request["schema"] == MULTI_QUOTE_SCHEMA:
        if not multi or quote not in {bundle.quote for bundle in account_instruments(account).values()}:
            raise ValueError("multi-quote horizon review requires a declared quote sleeve")
    elif multi or quote.asset != account.get("quote_asset", "USDT"):
        raise ValueError("horizon review quote differs from canonical account denomination; multi-quote requires /3")
    return quote
