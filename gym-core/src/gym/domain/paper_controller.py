"""Finite recurring PAPER control with explicit source and rolling-risk contracts."""

import copy
import json
from datetime import timedelta

from .decision_contracts import identifier
from .decision_workflow import amount, integer
from .market_models import fields, instant
from .paper_instruments import cash_scale
from .paper_market_producer import SOURCE_USES
from .paper_market_producer import validate_source_rights as _rights
from .persistent_paper import MAX_REVISIONS, validate_decision
from .portfolio_risk_mandate import PortfolioRiskMandate
from .research_arithmetic import research_decimal_context

SCHEMA = "tradinggym-paper-controller/1"
NATIVE_SCHEMA = "tradinggym-paper-controller/2"
MANAGED_SCHEMA = "tradinggym-paper-controller/3"
MANAGED_NATIVE_SCHEMA = "tradinggym-paper-controller/4"
NATIVE_SCHEMAS = (NATIVE_SCHEMA, MANAGED_NATIVE_SCHEMA)
MANAGED_SCHEMAS = (MANAGED_SCHEMA, MANAGED_NATIVE_SCHEMA)
INPUT_SCHEMA = "tradinggym-paper-controller-input/1"
POLICIES = ("DECLARED_POLICY_TARGETS_V1", "DECLARED_ENTRY_EXIT_V1")
USES = SOURCE_USES
MAX_INPUT_BYTES = 256 * 1024


def validate_plan(value, store):
    value = json.loads(json.dumps(value, allow_nan=False))
    native = type(value) is dict and value.get("schema") in NATIVE_SCHEMAS
    managed = type(value) is dict and value.get("schema") in MANAGED_SCHEMAS
    fields(value, "schema controller_id producer_id owner_id mandate_id account_id execution_policy max_cycles "
           "max_new_cycles wall_seconds worker_seconds poll_seconds source_max_age_seconds rolling"
           + (" native_producer max_source_attempts" if native else "")
           + (" risk_schedule" if managed else "")
           + (" risk_numeraire" if managed and "risk_numeraire" in value else "")
           + (" quote_asset" if type(value) is dict and "quote_asset" in value else ""))
    if value["schema"] not in (SCHEMA, NATIVE_SCHEMA, MANAGED_SCHEMA, MANAGED_NATIVE_SCHEMA) or store not in ("demo", "live"):
        raise ValueError("unsupported PAPER controller schema/store")
    for key in ("controller_id", "producer_id", "owner_id", "mandate_id", "account_id"):
        identifier(value[key], key)
    if type(value["execution_policy"]) is not str or value["execution_policy"] not in POLICIES:
        raise ValueError("an explicit declared execution policy is required")
    integer(value["max_cycles"], "total controller cycles", 1, MAX_REVISIONS - 1)
    integer(value["max_new_cycles"], "invocation cycles", 1, 16)
    for key, maximum in (("wall_seconds", 3600), ("worker_seconds", 600), ("poll_seconds", 60),
                         ("source_max_age_seconds", 3600)):
        integer(value[key], key, 1, maximum)
    rolling = value["rolling"]
    aggregate = managed and type(rolling) is dict and "max_notional_numeraire" in rolling
    fields(rolling, "window_seconds max_notional_quote max_decisions" + (" max_notional_numeraire" if aggregate else ""))
    integer(value["rolling"]["window_seconds"], "rolling window", 1, 31 * 86400)
    integer(value["rolling"]["max_decisions"], "rolling decisions", 1, MAX_REVISIONS - 1)
    quote = cash_scale(value.get("quote_asset", "USDT"))
    with research_decimal_context(160):
        quote.quanta(amount(rolling["max_notional_quote"], "rolling principal notional", positive=True))
        if aggregate:
            numeraire = cash_scale(value.get("risk_numeraire", quote.asset))
            numeraire.quanta(amount(rolling["max_notional_numeraire"], "aggregate rolling principal", positive=True))
    if native:
        _native_plan(value)
    if managed:
        risk_schedule(value)
    return value


def risk_schedule(plan):
    """An explicit immutable chain of at most 32 single-account policy windows."""
    bodies = plan["risk_schedule"]
    if (type(bodies) is not list or not 1 <= len(bodies) <= 32
            or len(json.dumps(bodies, allow_nan=False).encode()) > MAX_INPUT_BYTES):
        raise ValueError("a bounded nonempty controller risk schedule is required")
    result = []
    seen = set()
    numeraire = cash_scale(plan.get("risk_numeraire", plan.get("quote_asset", "USDT"))).asset
    for body in bodies:
        mandate = PortfolioRiskMandate.from_body(body)
        if (len(json.dumps(body, allow_nan=False).encode()) > 32 * 1024
                or mandate.body()["scopes"] != [["paper", "paper", plan["account_id"]]]
                or mandate.policy.quote_asset != numeraire or mandate.mandate_id in seen):
            raise ValueError("controller risk schedule requires unique bounded policies for its own PAPER scope")
        if result:
            previous = result[-1]
            if (mandate.supersedes != previous.mandate_id or mandate.valid_from < previous.expires_at
                    or mandate.expires_at <= previous.expires_at):
                raise ValueError("controller risk schedule must retain its ordered predecessor chain and non-overlapping validity")
        seen.add(mandate.mandate_id)
        result.append(mandate)
    if result[0].supersedes in seen:
        raise ValueError("controller risk schedule cannot refer to a future predecessor")
    return tuple(result)


def scheduled_risk_at(plan, at):
    """Latest declared window only; do not extend stale marks or skip a predecessor."""
    if plan["schema"] not in MANAGED_SCHEMAS:
        return None
    eligible = [row for row in risk_schedule(plan) if row.valid_from <= at]
    return eligible[-1] if eligible and at < eligible[-1].expires_at else None


def require_scheduled_risk(plan, account, decision_at, consumed_at):
    if plan["schema"] not in MANAGED_SCHEMAS:
        return
    mandate = scheduled_risk_at(plan, consumed_at)
    decision_policy = scheduled_risk_at(plan, decision_at)
    if (mandate is None or decision_policy != mandate
            or account.get("portfolio_risk_mandate") != mandate.body()):
        raise ValueError("controller requires the exact scheduled risk policy at decision and consumption")


def _native_plan(value):
    from .paper_market_producer import validate_request
    seed = validate_request(value["native_producer"])
    integer(value["max_source_attempts"], "native source attempts per invocation", 1, 128)
    if (seed["sequence"] != 1 or seed["producer_id"] != value["producer_id"]
            or value["execution_policy"] != "DECLARED_ENTRY_EXIT_V1"
            or seed["mandate"]["quote_asset"] != value.get("quote_asset", "USDT")
            or any(seed["mandate"][key] != value[key] for key in ("owner_id", "mandate_id", "account_id"))):
        raise ValueError("native controller requires sequence-one producer seed and matching declared entry/exit scope")


def validate_input(value):
    value = json.loads(json.dumps(value, allow_nan=False))
    from .paper_market_producer import (
        INPUT_SCHEMA_V2,
        INPUT_SCHEMA_V3,
        validate_source_context,
    )
    native = type(value) is dict and value.get("schema") in (INPUT_SCHEMA_V2, INPUT_SCHEMA_V3)
    fields(value, "schema producer_id sequence produced_at rights decision signals" + (" source_context" if native else ""))
    if value["schema"] not in (INPUT_SCHEMA, INPUT_SCHEMA_V2, INPUT_SCHEMA_V3) or len(json.dumps(value).encode()) > MAX_INPUT_BYTES:
        raise ValueError("a bounded controller input schema is required")
    identifier(value["producer_id"], "producer ID")
    integer(value["sequence"], "producer sequence", 1, MAX_REVISIONS - 1)
    produced = instant(value["produced_at"])
    _rights(value["rights"], produced)
    if type(value["decision"]) is not dict:
        raise ValueError("controller decision must be a strict native request object")
    decision = copy.deepcopy(value["decision"])
    if "request_id" in decision or "expected_account_revision" in decision:
        raise ValueError("the controller owns native operation IDs and expected revisions")
    decision.update(request_id="controller-validation", expected_account_revision=1)
    with research_decimal_context(160):
        validate_decision(decision)
    if native and ("instruments" in decision) != (value["schema"] == INPUT_SCHEMA_V3):
        raise ValueError("native controller input version must match its pinned instrument decision")
    if instant(decision["as_of"]) > produced:
        raise ValueError("producer cannot publish a future decision")
    _signals(value["signals"], value["decision"])
    if native:
        validate_source_context(value["source_context"])
    return value


def _signals(rows, decision):
    maximum = min(8, len(decision["instruments"])) if "instruments" in decision else 2
    if type(rows) is not list or len(rows) > maximum:
        raise ValueError("declared spot signals must fit the bounded instrument set")
    seen, identities = set(), set()
    for row in rows:
        fields(row, "signal_id instrument_id action available_at")
        identifier(row["signal_id"], "signal ID")
        if row["signal_id"] in identities:
            raise ValueError("signal identities must be distinct")
        identities.add(row["signal_id"])
        instrument = row["instrument_id"]
        identifier(instrument, "signal instrument")
        if instrument not in {"paper:" + market["symbol"] for market in decision["markets"]} or instrument in seen:
            raise ValueError("signal requires a distinct supported quoted instrument")
        if row["action"] not in ("ENTRY", "EXIT", "HOLD") or instant(row["available_at"]) > instant(decision["as_of"]):
            raise ValueError("signal action and causal availability required")
        seen.add(instrument)


def require_fresh_input(value, plan, consumed_at):
    if value["producer_id"] != plan["producer_id"]:
        raise ValueError("controller producer differs from its immutable plan")
    produced = instant(value["produced_at"])
    if not produced <= consumed_at < instant(value["rights"]["expires_at"]):
        raise ValueError("controller source is future or its declared rights expired")
    if consumed_at - produced > timedelta(seconds=plan["source_max_age_seconds"]):
        raise ValueError("controller source is stale at consumption")
    if any(consumed_at - instant(signal["available_at"]) > timedelta(seconds=plan["source_max_age_seconds"])
           for signal in value["signals"]):
        raise ValueError("controller signal is stale at consumption")
    if "source_context" in value:
        source = value["source_context"]
        if not timedelta(0) <= consumed_at - instant(source["bar_available_at"]) <= timedelta(seconds=source["max_bar_age_seconds"]):
            raise ValueError("original native closed bar is stale or future at controller consumption")
    mandate = value["decision"]["mandate"]
    if (any(mandate[key] != plan[key] for key in ("owner_id", "mandate_id", "account_id"))
            or mandate["quote_asset"] != plan.get("quote_asset", "USDT")):
        raise ValueError("controller input crosses its immutable account scope")
