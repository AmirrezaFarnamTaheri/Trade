"""Revision-bound local FX and risk-policy instructions for canonical PAPER accounts."""

import json
from datetime import timedelta

from .accounting.cash_fx import CASH_FX_PREFIX, CashFXPhase, CashFXTerms
from .accounting.investment_income import PREFIX as INCOME_PREFIX
from .accounting.investment_income import IncomeEvent, IncomePhase
from .decision_contracts import identifier
from .decision_workflow import integer
from .market_models import fields, instant
from .model import parse_observation_time
from .paper_instruments import (
    CASH_SCALES,
    MULTI_QUOTE_ACCOUNT_SCHEMA,
    QUOTE,
    account_instruments,
    declared_quote,
)
from .paper_order_actions import validate_portfolio_guard
from .persistent_paper import MAX_REVISIONS
from .portfolio_risk_mandate import PortfolioRiskMandate

SCHEMA = "tradinggym-paper-financial-action/1"
REGISTER_RISK = "REGISTER_PORTFOLIO_RISK"


def pending_cash_fx(balances):
    return [row for row in balances if row["class"] == "CLEARING_UNSETTLED"
            and row["sub_key"].startswith(CASH_FX_PREFIX) and int(row["quanta"])]


def pending_income_claims(balances):
    return [row["sub_key"] for row in balances if row["class"] == "CLEARING_UNSETTLED"
            and row["sub_key"].startswith(INCOME_PREFIX) and int(row["quanta"])]


def validate_income_account(previous, event):
    """Only the account's existing primary cash sleeve and settled custody are supported."""
    from .paper_account_transfers import require_settled_account

    account = previous["report"]["account"]
    if event.terms.cash != declared_quote(previous["opening_declaration"]) or event.terms.security.asset in CASH_SCALES:
        raise ValueError("persistent income requires a noncash holding and the primary cash denomination")
    require_settled_account(previous)
    claims = pending_income_claims(account["balances"])
    expected = [] if event.phase == IncomePhase.ACCRUE else [event.clearing_key]
    if claims != expected:
        raise ValueError("persistent income requires exactly its original outstanding claim or no prior claim")


def validate_request(request):
    guarded = type(request) is dict and "portfolio_guard" in request
    fields(request, "schema request_id owner_id mandate_id account_id expected_account_revision as_of expires_at operation"
           + (" portfolio_guard" if guarded else ""))
    if request["schema"] != SCHEMA:
        raise ValueError("explicit paper financial action schema required")
    for key in ("request_id", "owner_id", "mandate_id", "account_id"):
        identifier(request[key], key)
    integer(request["expected_account_revision"], "account revision", 1, MAX_REVISIONS - 1)
    try:
        at, expires = instant(request["as_of"]), instant(request["expires_at"])
    except OverflowError as error:
        raise ValueError("financial instruction time is outside the UTC range") from error
    if not timedelta(0) < expires - at <= timedelta(hours=1):
        raise ValueError("financial instruction validity must be positive and no longer than one hour")
    if len(json.dumps(request, allow_nan=False).encode()) > 65536:
        raise ValueError("financial instruction exceeds 64 KiB")
    operation = request["operation"]
    fields(operation, "type terms")
    if guarded:
        if operation["type"] not in (CashFXPhase.EXECUTE.value, IncomePhase.ACCRUE.value):
            raise ValueError("portfolio guard is only valid for new FX execution or income accrual")
        validate_portfolio_guard(request["portfolio_guard"], request["account_id"])
    if operation["type"] == REGISTER_RISK:
        mandate = PortfolioRiskMandate.from_body(operation["terms"])
        if (mandate.body()["scopes"] != [["paper", "paper", request["account_id"]]]
                or mandate.policy.quote_asset not in CASH_SCALES or mandate.valid_from != at):
            raise ValueError("persistent risk registration requires its own PAPER scope and supported cash policy")
        return mandate
    if operation["type"] in tuple(IncomePhase):
        event = IncomeEvent.from_body(operation["terms"])
        if operation["type"] != event.phase.value or event.known_at > at:
            raise ValueError("income event phase or evidence clock differs from its instruction")
        if (event.phase == IncomePhase.ACCRUE and at != event.terms.record_at
                or event.phase != IncomePhase.ACCRUE and at < event.terms.due_at):
            raise ValueError("income instruction must follow the record or due date")
        return event
    phase = CashFXPhase(operation["type"])
    terms = CashFXTerms.from_body(operation["terms"])
    if any(CASH_SCALES.get(scale.asset) != scale.atomic_exponent for scale in (terms.source_scale, terms.destination_scale)):
        raise ValueError("persistent FX requires supported cash denominations and exact scales")
    if phase == CashFXPhase.EXECUTE:
        terms.validate_execution(at)
    elif at < terms.arrive_at:
        raise ValueError("FX settlement precedes its declared arrival")
    return terms


def validate_consumption(request, terms, consumed, *, historical=False):
    # Committed v1 instructions retain their original timestamp contract on replay.
    parse = instant if historical else parse_observation_time
    at, expires = parse(request["as_of"]), parse(request["expires_at"])
    if not at <= consumed < expires:
        raise ValueError("financial instruction is future or expired")
    if request["operation"]["type"] == CashFXPhase.EXECUTE.value and consumed >= min(
            terms.quote_expires_at, terms.rights_expires_at):
        raise ValueError("FX quote or declared rights expired at consumption")
    if request["operation"]["type"] == REGISTER_RISK and consumed >= terms.expires_at:
        raise ValueError("portfolio risk mandate expired at consumption")


def require_account_risk_policy(opening, policy):
    primary = declared_quote(opening) if opening else QUOTE
    if policy.quote_asset != primary.asset:
        raise ValueError("portfolio risk policy quote differs from the immutable account quote")
    if opening and opening.get("schema") == MULTI_QUOTE_ACCOUNT_SCHEMA:
        contracts = account_instruments(opening)
        bases = {bundle.base.asset for bundle in contracts.values()}
        quotes = {bundle.quote.asset for bundle in contracts.values()}
        if not quotes <= set(policy.cash_assets) or not set(policy.cash_assets) <= CASH_SCALES.keys():
            raise ValueError("multi-quote risk requires explicit cash marks for every declared quote")
        if not bases <= policy.marks.keys() or bases.intersection(policy.cash_assets):
            raise ValueError("multi-quote risk requires holding marks for every declared spot base")


def require_spot_financial_controls(account, opening, *clocks, markets=()):
    """Validate spot admission and return cash outside the declared trading sleeve."""
    quote = declared_quote(opening) if opening else QUOTE
    balances = account["balances"]
    if pending_cash_fx(balances):
        raise ValueError("unsettled FX requires settlement before spot trading")
    if pending_income_claims(balances):
        raise ValueError("outstanding income requires closure before spot trading")
    body = account.get("portfolio_risk_mandate")
    mandate = PortfolioRiskMandate.from_body(body) if body is not None else None
    multi = bool(opening and opening.get("schema") == MULTI_QUOTE_ACCOUNT_SCHEMA)
    if multi and mandate is None:
        raise ValueError("multi-quote spot orders require a current portfolio risk mandate")
    if mandate is not None:
        require_account_risk_policy(opening, mandate.policy)
    if mandate is not None and not all(mandate.valid_from <= at < mandate.expires_at for at in clocks):
        raise ValueError("portfolio risk mandate is expired or not yet valid")

    contracts = account_instruments(opening) if opening else {}
    declared_bases = {bundle.base.asset for bundle in contracts.values()}
    cash_marks = mandate.policy.cash_marks if mandate is not None else {}
    foreign_cash = {}
    owned = {"ASSET_AVAILABLE", "RESERVATION_HOLD", "CLEARING_UNSETTLED", "ASSET_IN_TRANSIT"}
    for row in balances:
        asset = row["asset"]
        if (multi and row["class"] in owned and int(row["quanta"]) and asset in CASH_SCALES
                and (asset not in mandate.policy.cash_assets or row["atomic_exponent"] != CASH_SCALES[asset]
                     or int(row["quanta"]) < 0)):
            raise ValueError("multi-quote cash requires explicit marks and canonical denomination")
        if (row["class"] != "ASSET_AVAILABLE" or not int(row["quanta"])
                or asset not in CASH_SCALES or asset == quote.asset or asset in declared_bases):
            continue
        if (asset not in cash_marks or row["atomic_exponent"] != CASH_SCALES[asset]
                or int(row["quanta"]) < 0):
            raise ValueError("foreign cash requires explicit cash marks in a current portfolio risk mandate")
        foreign_cash[asset] = {"atomic_exponent": row["atomic_exponent"], "quanta": row["quanta"],
                               "mark_quote": str(cash_marks[asset])}
    if mandate is not None:
        bases = ({contracts[row["symbol"]].base.asset for row in markets} if multi else
                 {row["symbol"].removesuffix(quote.asset) for row in markets})
        assets = bases | {row["asset"] for row in balances if int(row["quanta"])
                          and row["class"] in owned}
        cash = set(mandate.policy.cash_assets) if multi else foreign_cash.keys() | {quote.asset}
        if (bases | (assets - cash)).intersection(mandate.policy.cash_assets):
            raise ValueError("portfolio risk mandate cannot classify a traded base as cash")
        if assets - mandate.policy.marks.keys() - set(mandate.policy.cash_assets):
            raise ValueError("portfolio risk mark missing for a requested or held asset")
    return dict(sorted(foreign_cash.items()))
