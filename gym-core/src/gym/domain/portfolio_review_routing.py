"""Exact holding exposure and bounded human-review routing, without target netting."""

from decimal import Decimal
from fractions import Fraction

from .market_models import instant
from .portfolio_evidence_review import ASSET_CLASSES, SEVERITY, signed_number


def holding_exposure(account, marks, *, quote_asset="USDT"):
    quantities = {}
    for row in account["balances"]:
        if row["class"] not in ASSET_CLASSES:
            continue
        units = Fraction(int(row["quanta"]), 10 ** row["atomic_exponent"])
        if units < 0:
            raise ValueError("negative gross holding projection")
        quantities[row["asset"]] = quantities.get(row["asset"], Fraction(0)) + units
    prices = {row["asset"]: Fraction(Decimal(row["bid_quote"])) for row in marks}
    prices[quote_asset] = Fraction(1)
    values = {asset: quantity * prices[asset] if asset in prices else None
              for asset, quantity in quantities.items() if quantity}
    missing = sorted(asset for asset, value in values.items() if value is None)
    total = None if missing else sum(values.values(), Fraction(0))
    return {"quantities": quantities, "values": values, "total": total, "missing_assets": missing}


def explicit_rule(rule, observation):
    operator, threshold = rule["operator"], rule["threshold"]
    if operator == "OBSERVED":
        return True
    if operator == "CONTAINS_LITERAL":
        return threshold in observation["value"]
    measure = observation["evidence"]["measure"]
    if measure["kind"] == "TEXT":
        raise ValueError("numeric rule cannot consume a text measure")
    left = signed_number(observation["value"]) * Fraction(10) ** measure["scale"]
    right = signed_number(threshold)
    return {"LT": left < right, "LE": left <= right, "GT": left > right,
            "GE": left >= right, "EQ": left == right, "NE": left != right}[operator]


def review_item(event, source, exposure, minimum):
    held = sorted(asset for asset in event["affected_assets"] if exposure["quantities"].get(asset, 0) > 0)
    values = [exposure["values"][asset] for asset in held]
    amount = None if any(value is None for value in values) else sum(values, Fraction(0))
    total = exposure["total"]
    share = amount / total if amount is not None and total else None
    triggered = explicit_rule(event["rule"], source["observation"]) if source["observation"] is not None else None
    if not held:
        status = "NO_CURRENT_HOLDING"
    elif triggered is False:
        status = "RULE_CLEAR"
    elif share is not None and share < minimum:
        status = "BELOW_DECLARED_EXPOSURE_THRESHOLD"
    else:
        status = "REVIEW_EVIDENCE_GAP" if triggered is None else "REVIEW_TRIGGERED"
    return {"event_id": event["event_id"], "category": event["category"], "severity": event["severity"],
            "horizon_seconds": event["horizon_seconds"], "review_due_at": event["review_due_at"],
            "association": event["association"], "affected_assets": event["affected_assets"], "held_assets": held,
            "affected_gross_quote": str(amount) if amount is not None else None,
            "gross_exposure_share": str(share) if share is not None else None,
            "rule": event["rule"], "triggered": triggered, "status": status, "source": source}


def _priority(item):
    share = item["gross_exposure_share"]
    return (-SEVERITY[item["severity"]], 0 if share is None else 1,
            -Fraction(share) if share is not None else Fraction(0), instant(item["review_due_at"]), item["event_id"])


def route_reviews(items, routes):
    result = []
    for route in sorted(routes, key=lambda row: row["route_id"]):
        pending = sorted((item for item in items if item["status"].startswith("REVIEW_")
                          and route["min_horizon_seconds"] <= item["horizon_seconds"] <= route["max_horizon_seconds"]),
                         key=_priority)
        result.append({**route, "selected_event_ids": [item["event_id"] for item in pending[:route["capacity"]]],
                       "waiting_event_ids": [item["event_id"] for item in pending[route["capacity"]:]],
                       "pending_count": len(pending)})
    assigned = {key for route in result for name in ("selected_event_ids", "waiting_event_ids") for key in route[name]}
    unrouted = sorted(item["event_id"] for item in items if item["status"].startswith("REVIEW_") and item["event_id"] not in assigned)
    return {"routes": result, "unrouted_event_ids": unrouted,
            "ranking_policy": "DECLARED_SEVERITY_UNKNOWN_EXPOSURE_FIRST_SHARE_DESC_DEADLINE_EVENT_ID_V1",
            "capacity_basis": "CALLER_DECLARED_PER_ASSESSMENT_NOT_PERFORMED_REVIEWS",
            "financial_arbitration": "NOT_PERFORMED_STRAT_04_REQUIRES_INDEPENDENTLY_VALIDATED_STREAMS"}
