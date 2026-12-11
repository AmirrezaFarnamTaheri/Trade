"""Shared, read-only quote and ticket feasibility checks; never grant authority."""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from decimal import Decimal

from ...domain.execution.feasibility import (
    FeasibilityBook,
    OrderFeasibilityRequest,
    OrderSide,
    PriceIntentMode,
    QuoteFloor,
    VenueInstrumentRules,
    evaluate_order_feasibility,
)
from ...domain.model import parse_ts
from ...domain.promoted_strategies import SlowCorePolicy

POLICY = "arm-policy.json"


def _item(name, ok, detail):
    return {"item": name, "ok": bool(ok), "detail": detail}


def validate_quote(row, now, *, max_age_seconds=30):
    if row is None:
        return {"fresh": False, "reason": "missing"}
    q = dict(
        zip(
            ("ts_avail", "ts_event", "bid", "ask", "bid_qty", "ask_qty", "flags"),
            row,
            strict=True,
        )
    )
    q["fresh"] = False
    try:
        ages = [
            (now - parse_ts(q[k])).total_seconds() for k in ("ts_avail", "ts_event") if q[k] is not None
        ]
        bid, ask, bq, aq = (
            Decimal(str(q[k])) for k in ("bid", "ask", "bid_qty", "ask_qty")
        )
        q["fresh"] = (
            all(x.is_finite() for x in (bid, ask, bq, aq))
            and 0 < bid < ask
            and min(bq, aq) > 0
            and min(ages) >= 0
            and max(ages) <= max_age_seconds
            and not q["flags"]
        )
    except (TypeError, ValueError, ArithmeticError):
        pass
    return q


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
    from ...adapters.candle_reader import lot_rules_by_date, open_readonly_market_db
    from ...adapters.snapshot_io import readonly_snapshot
    from ...domain.instruments.quanta import AssetScaleSpec
    from ...domain.model import iso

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
