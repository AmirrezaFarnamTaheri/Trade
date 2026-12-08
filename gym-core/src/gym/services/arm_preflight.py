"""Workspace arm-readiness diagnostic: READY or BLOCKED with reasons. It never arms anything.

Native approval is implemented by the privileged executor. This workspace report cannot establish its actual
installed state, responsive STOP gate, reconciled account or owner approval; those need service-side evidence.
A READY result is not permission. Native approval must verify the owner policy and current evidence, and bind
the exact policy file hash into the arm record.

Policy file: <data root>/live/arm-policy.json, chosen by the owner from contracts/arm-policy/ with
`gymctl arm-policy set <option>` (see docs/arming-policy.md):
    {"schema": 1, "venue": "wallex", "quote_asset": "USDT|TMN", "symbols": ["ETHUSDT", ...],
     "loss_cap_quote": "<decimal>", "max_order_quote": "<decimal>", "max_orders_per_day": <int>,
     "kill": {"max_loss_quote": "<decimal>", "stale_data_seconds": <int>, "max_open_orders": <int>},
     "expires_days": <int 1..30>}
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import subprocess
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ..domain.execution.feasibility import (
    FeasibilityBook,
    OrderFeasibilityRequest,
    OrderSide,
    PriceIntentMode,
    QuoteFloor,
    VenueInstrumentRules,
    evaluate_order_feasibility,
)
from ..domain.promoted_strategies import SlowCorePolicy

POLICY = "arm-policy.json"
OBSERVATION_FRESH = timedelta(minutes=5)
# ADR 0007 starting values: a first funded probe risks pocket money, never the account. The owner can change
# every number from the workspace; this diagnostic never arms, and native approval requires its own current evidence.
DEFAULT_POLICY = {"schema": 1, "venue": "wallex", "quote_asset": "USDT", "symbols": ["BTCUSDT"],
                  "loss_cap_quote": "50", "max_order_quote": "10", "max_orders_per_day": 10,
                  "kill": {"max_loss_quote": "20", "stale_data_seconds": 120, "max_open_orders": 2},
                  "expires_days": 7}


def read_policy(root: Path):
    """The saved owner policy, or None; invalid JSON surfaces as an error, never as a silent default."""
    path = Path(root) / POLICY
    if not path.is_file():
        return None
    return json.loads(path.read_bytes())


def save_policy(root: Path, policy: object) -> str:
    """Validate and atomically write the owner policy; returns its sha256 (the digest the arm record binds)."""
    problems = validate_policy(policy)
    if problems:
        raise ValueError("; ".join(problems))
    raw = json.dumps(policy, indent=2, sort_keys=True).encode() + b"\n"
    path = Path(root) / POLICY
    stage = path.with_suffix(".json.tmp")
    stage.write_bytes(raw)
    stage.replace(path)
    return hashlib.sha256(raw).hexdigest()


def _item(name, ok, detail):
    return {"item": name, "ok": bool(ok), "detail": detail}


def _positive(value) -> bool:
    try:
        number = Decimal(value) if isinstance(value, str) else None
    except InvalidOperation:
        return False
    return number is not None and number.is_finite() and number > 0


def validate_policy(policy: object) -> list[str]:
    """Problems with an owner policy; empty when it is complete and coherent."""
    if not isinstance(policy, dict):
        return ["policy must be a JSON object"]
    problems = []
    expected = {"schema", "loss_cap_quote", "max_order_quote", "max_orders_per_day", "quote_asset", "venue", "symbols",
                "kill", "expires_days"}
    if set(policy) != expected:
        problems.append(f"policy keys must be exactly {sorted(expected)}")
        return problems
    if policy["schema"] != 1 or policy["venue"] != "wallex" or policy["quote_asset"] not in ("USDT", "TMN"):
        problems.append("schema 1, venue wallex, quote_asset USDT or TMN")
    if not _positive(policy["loss_cap_quote"]):
        problems.append("loss_cap_quote must be a positive decimal string")
    elif not _positive(policy["max_order_quote"]) or Decimal(policy["max_order_quote"]) > Decimal(policy["loss_cap_quote"]):
        problems.append("max_order_quote must be positive and at most loss_cap_quote")
    if type(policy["max_orders_per_day"]) is not int or not 1 <= policy["max_orders_per_day"] <= 100:
        problems.append("max_orders_per_day must be 1..100")
    symbols = policy["symbols"]
    if not (isinstance(symbols, list) and 1 <= len(symbols) <= 20
            and all(isinstance(s, str) and re.fullmatch(r"[A-Z0-9]{2,24}", s) for s in symbols)):
        problems.append("symbols must list 1..20 market symbols")
    elif not all(s.endswith(policy["quote_asset"]) for s in symbols):
        problems.append("every symbol must be quoted in quote_asset")
    kill = policy["kill"]
    if not (isinstance(kill, dict) and set(kill) == {"max_loss_quote", "stale_data_seconds", "max_open_orders"}):
        problems.append("kill must have max_loss_quote, stale_data_seconds, max_open_orders")
    else:
        if not _positive(kill["max_loss_quote"]) or (_positive(policy["loss_cap_quote"])
                                                     and Decimal(kill["max_loss_quote"]) > Decimal(policy["loss_cap_quote"])):
            problems.append("kill.max_loss_quote must be positive and at most loss_cap_quote")
        if type(kill["stale_data_seconds"]) is not int or not 1 <= kill["stale_data_seconds"] <= 300:
            problems.append("kill.stale_data_seconds must be 1..300")
        if type(kill["max_open_orders"]) is not int or not 1 <= kill["max_open_orders"] <= 10:
            problems.append("kill.max_open_orders must be 1..10")
    if type(policy["expires_days"]) is not int or not 1 <= policy["expires_days"] <= 30:
        problems.append("expires_days must be 1..30 (arming always expires on its own)")
    return problems


def _policy(root: Path):
    path = root / POLICY
    if not path.is_file():
        return _item("owner_policy", False, f"no {POLICY}: the owner has not set a loss cap and kill rules"), None
    raw = path.read_bytes()
    try:
        policy = json.loads(raw)
    except ValueError:
        return _item("owner_policy", False, f"{POLICY} is not valid JSON"), None
    problems = validate_policy(policy)
    digest = hashlib.sha256(raw).hexdigest()
    return _item("owner_policy", not problems, "; ".join(problems) or f"complete; sha256 {digest[:16]}"), digest


def _executor_service():
    if os.name != "nt":
        return _item("executor_service", False, "the executor runs only on Windows")
    try:
        out = subprocess.run(["sc", "query", "TradingGYMExecutor"], capture_output=True, text=True, timeout=10,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return _item("executor_service", False, "service state unreadable")
    if "RUNNING" in out:
        return _item("executor_service", True, "installed and running")
    return _item("executor_service", False, "not installed" if "1060" in out else "installed but not running")


def _account(root: Path, now: datetime):
    path = root / "external_journal.db"
    if not path.is_file():
        return _item("fresh_account_observation", False, "no account observation recorded")
    from .external_journal import ExternalJournal
    try:
        with ExternalJournal(path) as journal:
            snapshot = journal.latest_snapshot()
    except (ValueError, OSError):
        return _item("fresh_account_observation", False, "account journal unreadable")
    if not snapshot:
        return _item("fresh_account_observation", False, "no account observation recorded")
    at = datetime.fromisoformat(str(snapshot.get("observed_at")))
    age = now - at
    return _item("fresh_account_observation", age <= OBSERVATION_FRESH,
                 f"newest observation {age.total_seconds() / 60:.0f} min old (needs <= {OBSERVATION_FRESH.seconds // 60})")


def ticket_feasibility(root, *, policy_path=None, now=None, policy_bytes=None):
    path = policy_path if policy_path is not None else root / POLICY
    if policy_bytes is None and not path.is_file():
        return _item("ticket_feasibility", False, "owner policy missing")
    try:
        policy = json.loads(path.read_bytes() if policy_bytes is None else policy_bytes)
        cap = Decimal(str(policy["max_order_quote"]))
        if not cap.is_finite() or cap <= 0:
            raise ValueError("invalid order ceiling")
        problems = check_reference_cohort_policy(policy)
        if policy["venue"] == "wallex":
            reference = SlowCorePolicy()
            problems.extend(check_venue_instrument_feasibility(
                root, policy["venue"], policy["symbols"], cap, now or datetime.now(UTC),
                taker_fee_rate=Decimal(str(reference.leg_fee_rate)),
                quote_asset=policy.get("quote_asset", "USDT"),
            ))
        else:
            problems.append("no verified lot and quote adapter for policy venue")
        return _item("ticket_feasibility", not problems, "; ".join(problems) or "all allowed symbols pass current lot checks")
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return _item("ticket_feasibility", False, "invalid owner policy or venue specifications")
    except sqlite3.Error:
        return _item("ticket_feasibility", False, "market snapshot unavailable")


def check_reference_cohort_policy(policy, *, strategy_min_notional: Decimal = Decimal(5)) -> list[str]:
    problems = [] if "XAUTUSDT" in policy["symbols"] else ["defensive gold symbol excluded"]
    quote = policy.get("quote_asset", "USDT")
    if Decimal(str(policy["max_order_quote"])) < strategy_min_notional:
        problems.append(f"max_order_quote below reference minimum {strategy_min_notional} {quote}")
    return problems


def _legacy_venue_rules(venue: str, symbol: str, rule, quote_asset: str, taker_fee_rate: Decimal) -> VenueInstrumentRules:
    exp = rule.qty_decimals
    scale = 10**exp
    base_asset = symbol.removesuffix(quote_asset) if symbol.endswith(quote_asset) and len(symbol) > len(quote_asset) else symbol
    return VenueInstrumentRules(
        venue_id=venue,
        instrument_id=f"{venue}:{symbol}",
        base_asset=base_asset,
        quote_asset=quote_asset,
        base_exponent=exp,
        quote_exponent=0 if quote_asset in {"TMN", "IRR"} else 6,
        qty_step_quanta=1,
        price_tick=Decimal("1e-8"),
        min_qty_quanta=max(0, int((rule.min_qty * scale).to_integral_value())),
        max_qty_quanta=None,
        min_notional_quote=rule.min_notional,
        max_notional_quote=None,
        price_band_low=None,
        price_band_high=None,
        fee_mode="quote",
        third_fee_asset=None,
        third_fee_exponent=None,
        maker_fee_rate=taker_fee_rate,
        taker_fee_rate=taker_fee_rate,
        supports_post_only=False,
        max_expected_partial_fills=1,
    )


def check_venue_instrument_feasibility(root, venue, symbols, cap, now, *,
                                      taker_fee_rate, quote_asset: str = "USDT",
                                      strategy_min_notional: Decimal = Decimal(0)):
    from ..adapters.candle_reader import lot_rules_by_date, open_readonly_market_db
    from ..adapters.snapshot_io import readonly_snapshot
    from ..domain.instruments.quanta import AssetScaleSpec
    from ..domain.model import iso
    from .trading.shadow_portfolio_journal import validate_quote

    problems = []
    quote_scale = AssetScaleSpec(quote_asset, 0 if quote_asset in {"TMN", "IRR"} else 6)
    with closing(open_readonly_market_db(root / "market.db")) as db, readonly_snapshot(db):
        history = lot_rules_by_date(db, symbols, venue=venue)
        for symbol in symbols:
            matching = [rule for lo, hi, rule in history.get(symbol, ())
                        if lo <= now and (hi is None or now < hi)]
            if len(matching) != 1 or matching[0] is None:
                problems.append(f"{symbol} has no unambiguous effective lot specification")
                continue
            quote = db.execute(
                "SELECT ts_avail,ts_event,bid,ask,bid_qty,ask_qty,flags FROM book_top "
                "WHERE instrument_id=? AND ts_avail<=? ORDER BY ts_avail DESC LIMIT 1",
                (f"{venue}:{symbol}", iso(now)),
            ).fetchone()
            observation = validate_quote(quote, now, max_age_seconds=2)
            if not observation["fresh"]:
                problems.append(f"{symbol} has no executable quote within 2 seconds")
                continue
            ask = Decimal(observation["ask"])
            bid = Decimal(observation["bid"])
            ask_depth = Decimal(observation["ask_qty"])
            bid_depth = Decimal(observation["bid_qty"])
            rules = _legacy_venue_rules(venue, symbol, matching[0], quote_asset, taker_fee_rate)
            floor = QuoteFloor(quote_asset, strategy_min_notional) if strategy_min_notional > 0 else None
            envelope = evaluate_order_feasibility(
                OrderFeasibilityRequest(
                    rules=rules,
                    account_id="preflight",
                    side=OrderSide.BUY,
                    price_intent=PriceIntentMode.MARKETABLE_LIMIT_BOUNDED,
                    limit_price=ask,
                    desired_qty=ask_depth,
                    book=FeasibilityBook(((bid, bid_depth),), ((ask, ask_depth),), 0),
                    max_book_age_ms=2000,
                    available_balances={(venue, "preflight", quote_asset): quote_scale.quanta(cap) * 2},
                    strategy_floor=floor,
                    max_order_quote=cap,
                )
            )
            if not envelope.feasible:
                if envelope.rejection_code == "BELOW_MIN_LOT_OR_NOTIONAL":
                    problems.append(f"{symbol} lot-rounded ticket falls below venue or strategy minimum")
                else:
                    problems.append(f"{symbol} lot-rounded ticket rejected ({envelope.rejection_code})")
    return problems


def preflight(root: Path, now: datetime) -> dict:
    from .doctor import diagnose
    health = {c["check"]: c for c in diagnose(root, now, quick=True)["checks"]}
    policy_item, policy_digest = _policy(root)
    feed = health.get("collector_feed", {})
    backup = health.get("backup_receipts", {})
    items = [
        policy_item,
        ticket_feasibility(root, now=now),
        _executor_service(),
        _item("stop_gate_responsive", False, "not probed from the unprivileged workspace; the privileged arm path must ping it"),
        _item("credentials_present", (Path(os.environ.get("LOCALAPPDATA", Path.home())) / "TradingGYM" / "keys" /
                                      "wallex-trade.dpapi").is_file(), "protected executor credential presence"),
        _account(root, now),
        _item("reconciliation_clean", False, "no executor reconciliation record exists yet"),
        _item("collector_feed_fresh", feed.get("status") == "PASS", feed.get("detail", "no quote store")),
        _item("recent_backup", backup.get("status") == "PASS", backup.get("detail", "no backup receipts")),
        _item("no_open_incident", all(c["status"] != "FAIL" for c in health.values()),
              "no failing health check" if all(c["status"] != "FAIL" for c in health.values()) else "a health check fails"),
    ]
    blocked = [i["item"] for i in items if not i["ok"]]
    return {"as_of": now.isoformat(), "state": "BLOCKED" if blocked else "READY", "blocked_by": blocked,
            "items": items, "policy_sha256": policy_digest, "arms": False, "funded_authority": False,
            "note": "READY is a workspace checklist result, not permission. Native approval requires current service-side evidence and an authenticated owner decision."}


def arm_record(policy_bytes: bytes, approver: str, runtime_epoch: int, armed_at_ms: int, expires_days: int) -> dict:
    """Canonical arm-record text and digest shared with the native exec_core::arming implementation.
    Shown on the approval screen so the owner sees exactly which policy file and window an approval binds."""
    expires_at_ms = armed_at_ms + expires_days * 86_400_000
    canonical = (f"TGARM1\npolicy_sha256={hashlib.sha256(policy_bytes).hexdigest()}\napprover={approver}\n"
                 f"runtime_epoch={runtime_epoch}\narmed_at_ms={armed_at_ms}\nexpires_at_ms={expires_at_ms}\n")
    return {"canonical": canonical, "digest": hashlib.sha256(canonical.encode()).hexdigest(),
            "expires_at_ms": expires_at_ms}
