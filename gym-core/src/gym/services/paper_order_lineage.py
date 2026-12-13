"""Match every declared order step to its native before/after lifecycle and money."""

from dataclasses import asdict
from decimal import Decimal
from fractions import Fraction

from ..domain.accounting.order_attempt import (
    CancelLifecycle,
    EconomicEffect,
    OrderAttempt,
    OrderEvent,
    OrderEventKind,
    OrderLifecycle,
    OrderSettlement,
    SpotOrderTerms,
    apply_order_event,
)
from ..domain.instruments.lot_math import ceil_fraction, floor_fraction
from ..domain.instruments.quanta import AssetScaleSpec
from ..domain.market_models import instant
from ..domain.strategy import digest


def _attempt(row):
    terms = SpotOrderTerms(AssetScaleSpec(**row["base"]), AssetScaleSpec(**row["quote"]), row["side"],
                           Decimal(row["limit_price"]), proceeds_on_settlement=row["side"] == "SELL")
    return OrderAttempt(row["order_id"], row["requested_quanta"], terms, row["filled_quanta"],
        OrderLifecycle(row["lifecycle"]), EconomicEffect(row["effect"]), OrderSettlement(row["settlement"]),
        CancelLifecycle(row["cancellation"]), row["send_attempts"], row["cancel_attempts"], row["terminal_reported_quanta"])


def _prior_projection(registry, previous, order_id):
    continuity = previous["report"].get("order_continuity")
    if continuity is None:
        row = registry.event_query("SELECT id,body FROM {events} WHERE json_extract(body,'$.family')=? "
            "AND json_extract(body,'$.record_type')='ACCOUNT_STATE' AND json_extract(body,'$.store')=? "
            "AND json_extract(body,'$.account_id')=? AND json_type(body,'$.report.order_continuity')='object' "
            "AND seq<=(SELECT seq FROM {events} WHERE id=?) ORDER BY seq DESC LIMIT 1",
            (previous["family"], registry.store, previous["account_id"], previous["id"])).fetchone()
        continuity = registry.read_record(*row)["report"]["order_continuity"] if row else {"orders": []}
    matches = [row for row in continuity["orders"] if row["order_id"] == order_id]
    native = [row for row in previous["report"]["account"]["orders"] if row["id"] == order_id]
    if len(matches) != 1 or len(native) != 1:
        raise ValueError("order step lacks its native predecessor lifecycle")
    row, actual = matches[0], native[0]
    if ((row["lifecycle"], row["side"], row["requested_quanta"], row["filled_quanta"]) !=
            (actual["state"], actual["side"], int(actual["requested_quanta"]), int(actual["filled_quanta"]))):
        raise ValueError("order predecessor projection has changed outside its explicit native lifecycle")
    holds = {value["asset"]: int(value["quanta"]) for value in previous["report"]["account"]["balances"]
             if value["class"] == "RESERVATION_HOLD" and value["sub_key"] == order_id and int(value["quanta"])}
    if holds != row["residual_holds"]:
        raise ValueError("order predecessor holds differ from the native account")
    return row


def verify_native_transition(registry, registration, previous, report):
    operation, contract = registration["request"]["operation"], registration["order_contract"]
    current = next(row for row in report["order_continuity"]["orders"] if row["order_id"] == contract["order_id"])
    if operation["type"] == "ADMIT":
        _verify_admission(previous, report, current)
        return
    before = _prior_projection(registry, previous, contract["order_id"])
    if report["status"] == "ORDER_OBSERVATION_QUARANTINED":
        _verify_quarantine(previous, report, before, current)
        return
    if report["status"] != "ORDER_OBSERVATION_APPLIED":
        raise ValueError("order action requires a supported native transition status")
    event = _declared_event(operation)
    expected = apply_order_event(_attempt(before), event)
    if expected != _attempt(current):
        raise ValueError("declared order step differs from its native lifecycle transition")
    closing = operation["type"] in ("SETTLE", "VOID_UNSENT")
    _head_growth(previous, report, 3 if closing else 1)
    if closing:
        if current["residual_holds"] or (operation["type"] == "SETTLE" and operation["residual_holds"] != before["residual_holds"]):
            raise ValueError("order closure does not reconcile its exact native residual holds")
    if operation["type"] == "FILL":
        _verify_fill(registration, before, current, report)
    elif report["orders"] or report["order_transition"]["new_principal_quote_quanta"]:
        raise ValueError("non-fill order observation cannot charge historical fill principal")


def _declared_event(operation):
    kind = operation["type"]
    if kind == "OBSERVE":
        return OrderEvent(operation["order_id"], OrderEventKind(operation["event"]), operation["quantity_quanta"])
    if kind == "FILL":
        return OrderEvent(operation["order_id"], OrderEventKind.FILL, operation["quantity_quanta"])
    if kind == "VOID_UNSENT":
        return OrderEvent(operation["order_id"], OrderEventKind.VOID_UNSENT)
    return OrderEvent(operation["order_id"], OrderEventKind.SETTLED, operation["filled_quanta"], "1" * 64, "2" * 64)


def _head_growth(previous, report, transactions):
    old = previous["financial_journal_snapshot"]["head"]
    if (report["financial_head"]["seq"] != old["seq"] + transactions
            or report["account"]["scope_seq"] != previous["report"]["account"]["scope_seq"] + transactions):
        raise ValueError("order action requires its own new native financial transactions")


def _verify_admission(previous, report, current):
    _head_growth(previous, report, 3)
    expected = ("SUBMITTING", "NONE", "UNVERIFIED", "NONE", 0, None, 1, 0)
    fields = ("lifecycle", "cancellation", "settlement", "effect", "filled_quanta", "terminal_reported_quanta",
              "send_attempts", "cancel_attempts")
    if (report["status"] != "ORDER_ADMITTED" or tuple(current[key] for key in fields) != expected
            or current["order_id"] in {row["id"] for row in previous["report"]["account"]["orders"]}
            or len(report["orders"]) != 1 or report["orders"][0].get("fills") != []):
        raise ValueError("order admission does not create exactly one new pending native order")


def _verify_quarantine(previous, report, before, current):
    old = previous["report"]["account"]
    if (report["financial_head"] != previous["financial_journal_snapshot"]["head"] or current != before
            or any(report["account"][key] != old[key] for key in ("balances", "lots", "orders", "leases"))
            or report["account"]["reconciliation_breaks"] <= old["reconciliation_breaks"]
            or report["orders"] or report["order_transition"]["new_principal_quote_quanta"]):
        raise ValueError("quarantined order evidence cannot invent a native economic effect")


def _verify_fill(registration, before, current, report):
    operation, contract = registration["request"]["operation"], registration["order_contract"]
    orders = report["orders"]
    if len(orders) != 1 or len(orders[0].get("fills", [])) != 1:
        raise ValueError("one declared fill requires one new native fill receipt")
    entry, quantity = orders[0]["fills"][0], operation["quantity_quanta"]
    fill = entry["fill"]
    per_quantum = Fraction(current["limit_price"]) * Fraction(10**current["quote"]["atomic_exponent"],
                                                             10**current["base"]["atomic_exponent"])
    rounding = ceil_fraction if current["side"] == "BUY" else floor_fraction
    principal = rounding((before["filled_quanta"] + quantity) * per_quantum) - rounding(before["filled_quanta"] * per_quantum)
    fee = ceil_fraction(quantity * per_quantum * Fraction(contract["fee_rate"]))
    identity = "paper-observation:" + digest({"account_id": registration["account_id"],
        "observation_id": registration["request"]["evidence"]["observation_id"]})[:48]
    expected = {"fill_id": identity, "base_quanta": quantity, "quote_quanta": principal,
                "fee_asset": asdict(AssetScaleSpec(**current["quote"])), "fee_quanta": fee, "unsettled": False}
    if (fill != expected or entry["receipt"] != report["financial_head"]
            or instant(entry["at"]) != instant(registration["consumed_at"])
            or (orders[0]["symbol"], orders[0]["side"], orders[0]["order_id"]) !=
               (contract["symbol"], contract["side"], contract["order_id"])):
        raise ValueError("declared fill differs from its exact new native quantity, principal, fee or receipt")
