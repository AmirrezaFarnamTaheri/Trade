"""Explicit native-market strategy production, without provider or execution authority."""

import copy
import json
from datetime import timedelta
from decimal import Decimal

from .bars import FIXED_RESOLUTIONS, BarSpec
from .decision_contracts import digest_ref, identifier
from .decision_workflow import SIMULATIONS, amount, integer, validate_mandate
from .market_models import fields, instant
from .paper_instruments import declared_quote, execution_rules, instrument_set
from .persistent_paper import MAX_REVISIONS
from .registry import create_strategy
from .research_arithmetic import research_decimal_context

SCHEMA = "tradinggym-paper-market-producer/1"
INSTRUMENT_SCHEMA = "tradinggym-paper-market-producer/2"
INPUT_SCHEMA_V2 = "tradinggym-paper-controller-input/2"
INPUT_SCHEMA_V3 = "tradinggym-paper-controller-input/3"
SOURCE_KIND = "NATIVE_MARKET_STRATEGY_V1"
SOURCE_USES = {"RESEARCH_READ", "DERIVE", "STORE", "DISPLAY"}


class NoNewNativeBar(ValueError):
    """The available source cut contains no new closed bar for this producer."""


def validate_request(value):
    value = json.loads(json.dumps(value, allow_nan=False))
    versioned = type(value) is dict and value.get("schema") == INSTRUMENT_SCHEMA
    fields(value, "schema request_id producer_id sequence expected_account_revision expected_account_state_id "
           "venue symbols strategy resolution lookback_bars max_bar_age_seconds publication_max_age_seconds "
           "clock_policy rights mandate purpose horizon_seconds target_weight fee_rate expires_seconds simulation"
           + (" instruments" if versioned else ""))
    if value["schema"] not in (SCHEMA, INSTRUMENT_SCHEMA) or len(json.dumps(value).encode()) > 65536:
        raise ValueError("a bounded native-market producer contract is required")
    for key in ("request_id", "producer_id"):
        identifier(value[key], key)
    integer(value["sequence"], "producer sequence", 1, MAX_REVISIONS - 1)
    integer(value["expected_account_revision"], "producer account revision", 1, MAX_REVISIONS - 1)
    digest_ref(value["expected_account_state_id"], "producer account state")
    if value["venue"] not in ("wallex", "nobitex"):
        raise ValueError("producer requires an explicit Wallex or Nobitex market archive")
    symbols = value["symbols"]
    supported = instrument_set(value["instruments"], quote_scale=declared_quote(value)) if versioned else {"BTCUSDT", "ETHUSDT"}
    if (type(symbols) is not list or not 1 <= len(symbols) <= min(8, len(supported))
            or any(type(symbol) is not str or symbol not in supported for symbol in symbols)
            or len(set(symbols)) != len(symbols)):
        raise ValueError("distinct canonical spot instruments within the declared producer bound required")
    fields(value["strategy"], "id params")
    if value["strategy"]["id"] not in ("ema-trend", "sma-cross"):
        raise ValueError("producer supports explicit native EMA trend or SMA crossover")
    fields(value["strategy"]["params"], "fast slow")
    strategy = create_strategy(value["strategy"]["id"], value["strategy"]["params"])
    if value["resolution"] not in FIXED_RESOLUTIONS:
        raise ValueError("producer requires a native fixed closed-bar resolution")
    spec = BarSpec(value["resolution"])
    integer(value["lookback_bars"], "lookback bars", strategy.params["slow"] + 1, 1000)
    if spec.step * value["lookback_bars"] > timedelta(days=31):
        raise ValueError("producer warmup window exceeds 31 days")
    integer(value["max_bar_age_seconds"], "original closed-bar age", 1, 31 * 86400)
    integer(value["publication_max_age_seconds"], "collector publication age", 1, 3600)
    integer(value["expires_seconds"], "input expiry interval", 6, 86400)
    if value["clock_policy"] not in ("REQUIRE_EVENT_CLOCK_PROVEN", "ALLOW_STORED_AVAILABILITY_PROXY"):
        raise ValueError("explicit quote observation clock policy required")
    fields(value["rights"], "basis allowed_uses expires_at")
    validate_source_rights(value["rights"], instant(value["rights"]["expires_at"]) - timedelta(microseconds=1))
    mandate = copy.deepcopy(value["mandate"])
    if type(mandate) is not dict or "opening_cash" in mandate:
        raise ValueError("producer mandate cannot initialize capital")
    with research_decimal_context(160):
        validate_mandate({**mandate, "opening_cash": "1"}, versioned=versioned)
        amount(value["target_weight"], "declared strategy target", positive=True, ceiling="1")
        amount(value["fee_rate"], "explicit canonical paper fee", ceiling="0.1")
    if value["purpose"] not in mandate["allowed_purposes"]:
        raise ValueError("producer purpose exceeds the account mandate")
    integer(value["horizon_seconds"], "producer horizon", mandate["min_horizon_seconds"], mandate["max_horizon_seconds"])
    if value["simulation"] not in ("FULL_FILL_AT_SUPPLIED_BOOK", "UNKNOWN_DELIVERY_LATE_FILL"):
        raise ValueError("explicit native paper simulation required")
    return value


def validate_source_rights(value, produced):
    fields(value, "basis allowed_uses expires_at")
    identifier(value["basis"], "declared rights basis")
    uses = value["allowed_uses"]
    if (type(uses) is not list or len(uses) != len(SOURCE_USES)
            or any(type(use) is not str for use in uses) or set(uses) != SOURCE_USES):
        raise ValueError("source permission must declare each required use exactly once")
    if instant(value["expires_at"]) <= produced:
        raise ValueError("producer rights must outlast publication")


def require_instruments(request, at):
    if "instruments" not in request:
        return
    # A new publication must have valid declared terms throughout its input's
    # lifetime, including the immediate synthetic settlement interval.
    instrument_set(request["instruments"], at + timedelta(seconds=request["expires_seconds"]),
                   quote_scale=declared_quote(request))
    for symbol in request["symbols"]:
        execution_rules(request, symbol, at, Decimal(request["fee_rate"]), SIMULATIONS[request["simulation"]][0])


def validate_source_context(value):
    fields(value, "kind producer_record_id account_state_id account_revision market_snapshot_sha256 "
           "bar_available_at max_bar_age_seconds")
    if value["kind"] != SOURCE_KIND:
        raise ValueError("unsupported controller producer binding")
    for key in ("producer_record_id", "account_state_id", "market_snapshot_sha256"):
        digest_ref(value[key], key)
    integer(value["account_revision"], "source account revision", 1, MAX_REVISIONS - 1)
    instant(value["bar_available_at"])
    integer(value["max_bar_age_seconds"], "source original closed-bar age", 1, 31 * 86400)
