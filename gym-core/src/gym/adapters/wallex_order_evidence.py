"""Strict observation of one Wallex order, never fill/settlement authority.

Only the documented order-detail GET shape is accepted. Returned identifiers
must match the requested identity. Amounts are exact lexical decimals, not
Python floats; raw status names are intentionally not mapped to economic truth.
No API key, raw headers, undocumented fields or active order operations here.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation

from ..domain.research_arithmetic import research_decimal_context

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}\Z")
_ASSET = re.compile(r"[A-Z0-9]{1,20}\Z")
_SYMBOL = re.compile(r"[A-Z0-9]{3,32}\Z")
_STATUS = re.compile(r"[A-Za-z0-9_ .:-]{1,128}\Z")


class InvalidOrderEvidence(ValueError):
    """Incomplete or inconsistent private GET evidence; never imply absence."""


def _decimal(value: object, *, label: str, zero: bool = True) -> Decimal:
    if isinstance(value, (bool, float)) or not isinstance(value, (str, int, Decimal)):
        raise InvalidOrderEvidence(f"invalid {label} decimal type")
    if len(str(value)) > 80:
        raise InvalidOrderEvidence(f"unbounded {label}")
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise InvalidOrderEvidence(f"invalid {label} decimal") from None
    if not number.is_finite() or number < 0 or (not zero and number == 0):
        raise InvalidOrderEvidence(f"invalid {label} decimal")
    if number.adjusted() > 79 or number.as_tuple().exponent < -24:
        raise InvalidOrderEvidence(f"unsupported {label} decimal precision")
    # Fixed-point up to 24 decimals (no exponent/floating-binary promotion).
    normalized = format(number, "f")
    if len(normalized) > 80 or (
        "." in normalized and len(normalized.split(".", 1)[1]) > 24
    ):
        raise InvalidOrderEvidence(f"unsupported {label} decimal precision")
    return number


def _format(value: Decimal) -> str:
    # A decimal's str() may use exponent form; never expose scientific money.
    fixed = format(value, "f")
    return fixed.rstrip("0").rstrip(".") if "." in fixed else fixed


# The shared fill-timestamp profile in contracts/v1/fixtures/fill-timestamps.json, also enforced by the executor.
_FILL_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?(?:Z|[+-][0-9]{2}:[0-9]{2})")


def _timestamp(value: object) -> str | int:
    if type(value) is int and 946_684_800 <= value <= 4_102_444_800_000:
        return value
    if isinstance(value, str) and _FILL_TIME.fullmatch(value):
        zone = value[-6:] if value[-6] in "+-" else None
        try:
            datetime.fromisoformat(value[:19])  # calendar date and time; the fraction is checked by the pattern
        except ValueError:
            raise InvalidOrderEvidence("invalid fill timestamp") from None
        if zone is None or (int(zone[1:3]) <= 23 and int(zone[4:6]) <= 59):
            return value
    raise InvalidOrderEvidence("invalid fill timestamp")


def _parse_fill_coefficients(fill: dict) -> dict:
    """Validate optional maker/taker fee attribution fields on a single fill."""
    coefficients = ("feeCoefficient", "makerFeeCoefficient", "takerFeeCoefficient")
    observed = [field in fill for field in coefficients]
    if not any(observed):
        return {}
    if not all(observed) or type(fill.get("isBuyer")) is not bool:
        raise InvalidOrderEvidence("incomplete fill maker/taker coefficients")
    values = [_decimal(fill[key], label=key) for key in coefficients]
    if any(value >= 1 for value in values):
        raise InvalidOrderEvidence("invalid fill fee coefficient")
    applied, maker_rate, taker_rate = values
    if applied == maker_rate == taker_rate:
        role = "AMBIGUOUS_RATE_MATCH"
    elif applied == maker_rate:
        role = "MAKER_RATE_MATCH"
    elif applied == taker_rate:
        role = "TAKER_RATE_MATCH"
    else:
        raise InvalidOrderEvidence("reported fee rate disagrees with maker/taker coefficients")
    return {
        "fee_coefficient": _format(applied),
        "maker_fee_coefficient": _format(maker_rate),
        "taker_fee_coefficient": _format(taker_rate),
        "maker_taker_attribution": role,
        "is_buyer": fill["isBuyer"],
    }


def _parse_order_fills(
    fills_raw: object, requested_qty: Decimal, executed_qty: Decimal
) -> tuple[list[dict], str]:
    """Parse bounded raw fills and return (sanitized fills, fill_coverage)."""
    if fills_raw is None:
        return [], "UNVERIFIED"
    if not isinstance(fills_raw, list) or len(fills_raw) > 256:
        raise InvalidOrderEvidence("unbounded fill list")
    fills: list[dict] = []
    total = Decimal(0)
    for fill in fills_raw:
        if not isinstance(fill, dict):
            raise InvalidOrderEvidence("invalid fill object")
        quantity = _decimal(fill.get("quantity"), label="fill quantity", zero=False)
        price = _decimal(fill.get("price"), label="fill price", zero=False)
        fee = _decimal(fill.get("fee"), label="fill fee")
        fee_asset = fill.get("feeAsset")
        if not isinstance(fee_asset, str) or not _ASSET.fullmatch(fee_asset):
            raise InvalidOrderEvidence("invalid fee asset")
        with research_decimal_context(256):
            total += quantity
        if total > requested_qty:
            raise InvalidOrderEvidence("total fills exceed order quantity")
        measured = _parse_fill_coefficients(fill)
        fills.append({
            "quantity": _format(quantity), "price": _format(price),
            "fee": _format(fee), "fee_asset": fee_asset,
            "timestamp": _timestamp(fill.get("timestamp")),
            **measured,
        })
    if fills:
        if total != executed_qty:
            raise InvalidOrderEvidence("inconsistent executed quantity and fills")
        return fills, "REPORTED_QUANTITY_MATCHES"
    # Empty filled list for positive execution cannot demonstrate
    # fee postings or establish which asset incurred the fee.
    return fills, "UNVERIFIED"


def _order_header(payload, requested_id, *, require_symbol):
    if not isinstance(requested_id, str) or not _ID.fullmatch(requested_id):
        raise InvalidOrderEvidence("invalid requested identity")
    if not isinstance(payload, dict) or payload.get("success") is not True:
        raise InvalidOrderEvidence("unconfirmed order response")
    order = payload.get("result")
    if not isinstance(order, dict) or order.get("clientOrderId") != requested_id:
        raise InvalidOrderEvidence("unverified order identity")
    status = order.get("status")
    if not isinstance(status, str) or not status.strip() or not _STATUS.fullmatch(status):
        raise InvalidOrderEvidence("invalid raw order status")
    symbol = order.get("symbol")
    if (require_symbol or symbol is not None) and (not isinstance(symbol, str) or not _SYMBOL.fullmatch(symbol)):
        raise InvalidOrderEvidence("invalid order symbol")
    return order, status, symbol


def _order_quantities(order, *, require_quantities):
    requested = (_decimal(order.get("origQty"), label="requested quantity", zero=False)
                 if require_quantities or "origQty" in order else None)
    executed = (_decimal(order.get("executedQty"), label="executed quantity")
                if require_quantities or order.get("executedQty") is not None else None)
    if requested is not None and executed is not None and executed > requested:
        raise InvalidOrderEvidence("executed quantity exceeds request")
    return requested, executed


def parse_manual_order_summary(payload: object, requested_id: str) -> dict:
    """Identity-bound compatibility summary; absent optional fields stay unknown."""
    order, status, symbol = _order_header(payload, requested_id, require_symbol=False)
    _, executed = _order_quantities(order, require_quantities=False)
    return {"client_id": requested_id, "status": status, "symbol": symbol,
            "filled": None if executed is None else format(executed, "f")}


def parse_manual_order_evidence(payload: object, requested_id: str) -> dict:
    """Return sanitized, identity-bound order/fill evidence only.

    Repeated, absent or inconsistent fill detail stays UNKNOWN or fails closed;
    a quantity match is *not* proof of the venue's cash/fee settlement.
    """
    order, status, symbol = _order_header(payload, requested_id, require_symbol=True)
    side = order.get("side")
    if side not in ("BUY", "SELL"):
        raise InvalidOrderEvidence("invalid order side")
    requested_qty, executed_qty = _order_quantities(order, require_quantities=True)
    fills, fill_coverage = _parse_order_fills(order.get("fills"), requested_qty, executed_qty)
    return {
        "client_id": requested_id, "raw_status": status, "symbol": symbol,
        "side": side, "requested_qty": _format(requested_qty),
        "executed_qty": _format(executed_qty), "fills": fills,
        "fill_coverage": fill_coverage,
        "settlement": "UNKNOWN", "money_authority": False,
    }


def parse_order_page(payload, *, kind, page, per_page):
    """Map-of-order-arrays only; a page never proves collection completeness.

    developers.wallex.ir documents both reads (spot Swagger, 2026-11-08): GET /v1/account/openOrders and
    GET /v1/account/orders, each with page/per_page (history: at most 100) and a result map of order arrays.
    """
    if kind not in ("OPEN", "HISTORY") or type(page) is not int or not 1 <= page <= 1000 or type(per_page) is not int or not 1 <= per_page <= 100:
        raise InvalidOrderEvidence("invalid bounded order page request")
    result = payload.get("result") if type(payload) is dict and payload.get("success") is True else None
    if type(result) is not dict or len(result) > 100 or any(type(rows) is not list for rows in result.values()):
        raise InvalidOrderEvidence("unverified order collection contract")
    orders, seen = [], set()
    for group in result.values():
        for row in group:
            if len(orders) >= per_page or type(row) is not dict:
                raise InvalidOrderEvidence("order page exceeds request bound or contains invalid rows")
            evidence = parse_manual_order_evidence({"success": True, "result": row}, row.get("clientOrderId"))
            if evidence["client_id"] in seen:
                raise InvalidOrderEvidence("duplicate order identity in page")
            seen.add(evidence["client_id"])
            orders.append(evidence)
    info = payload.get("result_info")
    echoed = type(info) is dict and "page" in info and "per_page" in info
    if echoed and (type(info["page"]) is not int or type(info["per_page"]) is not int or info["page"] != page or info["per_page"] != per_page):
        raise InvalidOrderEvidence("order page identity differs from request")
    return {"kind": kind, "requested_page": page, "requested_per_page": per_page, "orders": orders,
            "pagination_echo": "MATCHED" if echoed else "UNVERIFIED", "collection_complete": False,
            "snapshot_atomic": False, "absence_proven": False, "settlement": "UNKNOWN", "funded_authority": False}


def validate_order_evidence(value):
    """Validate stored sanitized evidence with the same parser used for actual GETs."""
    if not isinstance(value, list) or len(value) > 1000:
        raise InvalidOrderEvidence("invalid stored order evidence collection")
    clean, seen = [], set()
    for row in value:
        if not isinstance(row, dict) or not isinstance(row.get("fills"), list) or len(row["fills"]) > 256 or row.get("money_authority") is not False:
            raise InvalidOrderEvidence("invalid stored order evidence")
        try:
            fills = [{"quantity": fill["quantity"], "price": fill["price"], "fee": fill["fee"],
                      "feeAsset": fill["fee_asset"], "timestamp": fill["timestamp"],
                      **({"feeCoefficient": fill["fee_coefficient"],
                          "makerFeeCoefficient": fill["maker_fee_coefficient"],
                          "takerFeeCoefficient": fill["taker_fee_coefficient"],
                          "isBuyer": fill["is_buyer"]}
                         if "fee_coefficient" in fill else {})}
                     for fill in row["fills"]]
            parsed = parse_manual_order_evidence({"success": True, "result": {
                "clientOrderId": row["client_id"], "status": row["raw_status"], "symbol": row["symbol"],
                "side": row["side"], "origQty": row["requested_qty"], "executedQty": row["executed_qty"],
                "fills": fills,
            }}, row["client_id"])
        except (KeyError, TypeError):
            raise InvalidOrderEvidence("invalid stored order evidence") from None
        if parsed != row or parsed["client_id"] in seen:
            raise InvalidOrderEvidence("changed or duplicate stored order evidence")
        seen.add(parsed["client_id"])
        clean.append(parsed)
    return clean


def validate_order_pages(value):
    """Recheck stored pages without inferring completeness from empty results."""
    if not isinstance(value, list) or len(value) > 2:
        raise InvalidOrderEvidence("invalid stored order page collection")
    clean, seen = [], set()
    for row in value:
        if not isinstance(row, dict) or any(row.get(key) is not False for key in (
            "collection_complete", "snapshot_atomic", "absence_proven", "funded_authority"
        )) or row.get("pagination_echo") not in ("MATCHED", "UNVERIFIED"):
            raise InvalidOrderEvidence("invalid stored order page")
        try:
            payload = {"success": True, "result": {}}
            if row["pagination_echo"] == "MATCHED":
                payload["result_info"] = {"page": row["requested_page"], "per_page": row["requested_per_page"]}
            parsed = parse_order_page(payload, kind=row["kind"], page=row["requested_page"], per_page=row["requested_per_page"])
            parsed["orders"] = validate_order_evidence(row["orders"])
            identity = parsed["kind"], parsed["requested_page"], parsed["requested_per_page"]
            if len(parsed["orders"]) > parsed["requested_per_page"] or parsed != row or identity in seen:
                raise InvalidOrderEvidence("changed or duplicate stored order page")
        except (KeyError, TypeError):
            raise InvalidOrderEvidence("invalid stored order page") from None
        seen.add(identity)
        clean.append(parsed)
    return clean


def merge_agreeing_order_observations(*collections):
    """Deduplicate identical observations; refuse inconsistent detail across reads."""
    by_id = {}
    for collection in collections:
        for row in collection:
            identity = row["client_id"]
            if identity in by_id and by_id[identity] != row:
                raise InvalidOrderEvidence("order changed across separate observations; refresh before recording")
            by_id[identity] = row
    return list(by_id.values())


def validate_order_identity(previous, current):
    """A client ID is bound to one declared order, not a replacement order."""
    if any(previous[key] != current[key] for key in ("client_id", "symbol", "side", "requested_qty")):
        raise InvalidOrderEvidence("historical order identity or terms changed; separate review required")
    if Decimal(current["executed_qty"]) < Decimal(previous["executed_qty"]):
        raise InvalidOrderEvidence("historical order cumulative quantity regressed")


def incremental_fills(previous, current):
    """Return newly reported fills, or None when positive execution lacks detail.

    With no venue fill ID, compare the multiset of exact economic fields. Row
    order is immaterial; a different reported timestamp is not silently merged.
    Optional fee attribution is diagnostic, not part of the economic amount.
    """
    validate_order_identity(previous, current)
    if any(Decimal(row["executed_qty"]) and row["fill_coverage"] != "REPORTED_QUANTITY_MATCHES"
           for row in (previous, current)):
        return None

    def identity(fill):
        return tuple(fill[key] for key in ("quantity", "price", "fee", "fee_asset", "timestamp"))

    remaining = Counter(identity(fill) for fill in previous["fills"])
    added = []
    for fill in current["fills"]:
        key = identity(fill)
        if remaining[key]:
            remaining[key] -= 1
        else:
            added.append(fill)
    if any(remaining.values()):
        raise InvalidOrderEvidence("historical fill economics changed or disappeared; separate review required")
    return added
