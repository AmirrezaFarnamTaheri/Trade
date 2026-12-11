"""Frozen, bounded strategy/treasury inputs for native portfolio research."""

import json
import re
from datetime import timedelta

from .bars import BarSpec
from .decision_contracts import identifier
from .decision_workflow import amount, integer
from .instruments.quanta import AssetScaleSpec
from .market_models import fields, instant
from .opening_inventory import validate_opening_inventory
from .portfolio_policy import PortfolioPolicy
from .registry import create_strategy
from .sim import CostModel

SCHEMA = "tradinggym-autonomous-paper-research/1"
SCHEMA_V2 = "tradinggym-autonomous-paper-research/2"
MAX_BOOK_ROWS = 200_000
MAX_SNAPSHOT_BYTES = 512 * 1024 * 1024
STRATEGIES = frozenset({"ema-trend", "sma-cross", "sma-reversion", "donchian-breakout", "slow-s1-trend"})


def symbol(value):
    if type(value) is not str or re.fullmatch(r"[A-Z0-9]{2,24}", value) is None:
        raise ValueError("a bounded native market symbol or currency is required")
    return value


def validate_request(value, now):
    shared = type(value) is dict and value.get("schema") == SCHEMA_V2
    fields(value, "schema request_id environment from to resolution strategy mandate accounts" + (" capacity" if shared else ""))
    if len(json.dumps(value, allow_nan=False).encode()) > 256 * 1024:
        raise ValueError("autonomous paper request exceeds 256 KiB")
    if value["schema"] not in (SCHEMA, SCHEMA_V2) or value["environment"] != "paper":
        raise ValueError("explicit autonomous PAPER research scope required")
    if shared:
        _shared_capacity(value["capacity"])
    identifier(value["request_id"], "request ID")
    start, end = instant(value["from"]), instant(value["to"])
    if not start < end <= now or end - start > timedelta(days=31):
        raise ValueError("bounded historical window of at most 31 days required")
    if type(value["resolution"]) is not str:
        raise ValueError("explicit fixed bar resolution required")
    spec = BarSpec(value["resolution"])
    if value["resolution"] == "session":
        raise ValueError("autonomous portfolio research requires fixed closed bars")
    fields(value["mandate"], "owner_id mandate_id")
    for key, item in value["mandate"].items():
        identifier(item, key)
    fields(value["strategy"], "id params")
    if type(value["strategy"]["id"]) is not str or value["strategy"]["id"] not in STRATEGIES:
        raise ValueError("supported native single-market strategy identity required")
    strategy = create_strategy(value["strategy"]["id"], value["strategy"]["params"])
    if strategy.params.get("exit_venue_stop"):
        raise ValueError("venue-stop simulation is outside the autonomous portfolio scope")
    rows = value["accounts"]
    if type(rows) is not list or not 1 <= len(rows) <= 4:
        raise ValueError("one through four explicit account scopes required")
    keys, assets = set(), 0
    for row in rows:
        key = _account(row, start, end, shared=shared)
        key = key[:2] if shared else key
        if key in keys:
            raise ValueError("duplicate venue/account/currency scope")
        keys.add(key)
        assets += len(row["symbols"])
    if assets > 32 or ((end - start) // spec.step + 2) * assets > 100_000:
        raise ValueError("autonomous portfolio asset or closed-bar workload exceeds its bound")
    return strategy


def _account(row, start, end, *, shared=False):
    fields(row, "account_id venue quote_asset quote_exponent opening_cash opening_holdings minimum_buffer "
           "status access_expires_at symbols liabilities policy cost")
    identifier(row["account_id"], "account ID")
    if row["venue"] not in ("wallex", "nobitex"):
        raise ValueError("autonomous research supports explicit Wallex or Nobitex spot archives")
    scale = AssetScaleSpec(symbol(row["quote_asset"]), integer(row["quote_exponent"], "quote exponent", 0, 18))
    cash = scale.quanta(amount(row["opening_cash"], "opening cash", positive=not shared))
    scale.quanta(amount(row["minimum_buffer"], "minimum buffer"))
    if shared:
        validate_opening_inventory(row["opening_holdings"], start)
        if not cash and not row["opening_holdings"]:
            raise ValueError("a paper account requires opening cash or declared inventory")
    elif type(row["opening_holdings"]) is not dict or row["opening_holdings"]:
        raise ValueError("schema /1 starts from cash; nonempty opening holdings require explicit /2")
    if row["status"] not in ("ACTIVE", "WITHDRAWAL_HALTED", "FROZEN", "UNCONFIRMED_DEPOSIT"):
        raise ValueError("explicit supported account access status required")
    if row["access_expires_at"] is not None:
        instant(row["access_expires_at"])
    symbols = row["symbols"]
    if type(symbols) is not list or not 2 <= len(symbols) <= 20:
        raise ValueError("two through twenty spot markets required per account")
    for item in symbols:
        symbol(item)
    if len(set(symbols)) != len(symbols):
        raise ValueError("duplicate market in an account")
    _liabilities(row["liabilities"], scale, end)
    policy = PortfolioPolicy(row["policy"], symbols)
    if policy.usdt_fx_risk:
        raise ValueError("implicit FX valuation is outside this coordinator")
    cost_model(row["cost"])
    return row["venue"], row["account_id"], scale.asset


def _shared_capacity(value):
    fields(value, "mode max_participation allocation")
    if value["mode"] != "SHARED_BEST_LEVEL_V1" or value["allocation"] != "ACCOUNT_SCOPE_PRIORITY_V1":
        raise ValueError("explicit shared best-level capacity and deterministic account priority required")
    amount(value["max_participation"], "shared maximum participation", positive=True, ceiling="1")


def _liabilities(rows, scale, end):
    if type(rows) is not list or len(rows) > 32:
        raise ValueError("at most 32 dated liabilities per account")
    seen = set()
    for row in rows:
        fields(row, "liability_id amount due_at priority evidence_ref")
        identifier(row["liability_id"], "liability ID")
        identifier(row["evidence_ref"], "liability evidence reference")
        if row["liability_id"] in seen:
            raise ValueError("duplicate liability identity")
        seen.add(row["liability_id"])
        scale.quanta(amount(row["amount"], "liability amount", positive=True))
        integer(row["priority"], "liability priority", 0, 100)
        if instant(row["due_at"]) > end:
            raise ValueError("declared liability must be within this bounded research horizon")


def cost_model(value):
    fields(value, "fee_rate latency_ms max_wait_s max_participation fee_assumption")
    amount(value["fee_rate"], "fee rate", ceiling="0.1")
    amount(value["max_participation"], "participation", positive=True, ceiling="1")
    integer(value["latency_ms"], "latency", 0, 60_000)
    integer(value["max_wait_s"], "fill wait", 1, 600)
    if value["fee_assumption"] != "fee-in-received-asset":
        raise ValueError("native received-asset fee assumption must be explicit")
    return CostModel.from_description(value)
