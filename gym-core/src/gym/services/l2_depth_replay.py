"""Offline entry point for shared-depth IOC and passive queue replay."""

import re
from datetime import timedelta

from ..domain.execution.capacity_curve import CapacityScenario, evaluate_capacity_curve
from ..domain.execution.depth_replay import (
    DepthOrder,
    ReplayLatencies,
    simulate_depth_orders,
)
from ..domain.execution.queue_replay import (
    ASSUMPTIONS,
    QueueReportLatencies,
    simulate_queue_orders,
)
from ..domain.market_models import decimal, fields, instant
from ..domain.model import iso
from ..domain.strategy import digest
from .l2_replay_inputs import (
    check_registered_manifest,
    read_l2_dataset,
    registered_archive_roots,
)

_LATENCIES = "feed_us compute_us submit_us match_us cancel_us report_us"
_ORDER_FIELDS = "id side decision_at limit_price quantity cancel_at"


def _reductions(payload, decision_at, cancel_at, quantity):
    if type(payload) is not list or len(payload) > 64:
        raise ValueError("reductions must be a list of at most 64 size changes")
    reductions = []
    for row in payload:
        fields(row, "decision_at remaining_quantity")
        at = instant(row["decision_at"])
        cap = decimal(row["remaining_quantity"], "remaining quantity", positive=True)
        if at <= decision_at or (cancel_at is not None and at >= cancel_at) or cap >= quantity:
            raise ValueError("reductions require increasing decision times before cancellation and strictly decreasing size caps")
        reductions.append((at, cap))
        decision_at, quantity = at, cap
    return tuple(reductions)


def _orders(payload, *, queue=False):
    if not isinstance(payload, list) or not 1 <= len(payload) <= 256:
        raise ValueError("need one to 256 simulated orders")
    orders = {}
    for row in payload:
        optional = ("replaces", "reductions") if queue and type(row) is dict else ()
        fields(row, " ".join((_ORDER_FIELDS, *(field for field in optional if field in row))))
        order_id, side = row["id"], row["side"]
        if not isinstance(order_id, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", order_id):
            raise ValueError("invalid simulated order identity")
        if order_id in orders or side not in ("BUY", "SELL"):
            raise ValueError("duplicate order identity or invalid side")
        cancel = None if row["cancel_at"] is None else instant(row["cancel_at"])
        replaces = row.get("replaces")
        if replaces is not None and (not isinstance(replaces, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", replaces)):
            raise ValueError("invalid replaced order identity")
        decision_at = instant(row["decision_at"])
        quantity = decimal(row["quantity"], "quantity", positive=True)
        reductions = _reductions(row.get("reductions", []), decision_at, cancel, quantity)
        orders[order_id] = DepthOrder(order_id, side, decision_at,
                                     decimal(row["limit_price"], "limit price", positive=True),
                                     quantity, cancel, replaces, reductions)
    _validate_replacements(orders)
    return orders.values()


def _validate_replacements(orders):
    used = set()
    for order in orders.values():
        if order.replaces is None:
            continue
        parent = orders.get(order.replaces)
        if (parent is None or parent.cancel_at is None or parent.side != order.side
                or order.replaces in used or parent.decision_at >= order.decision_at):
            raise ValueError("a replacement requires one earlier cancelled order on the same side")
        used.add(order.replaces)


def replay_l2_depth(db, root, request, *, queue=False):
    optional = ("private_report_us", "capacity") if queue and type(request) is dict else ()
    optional = (*optional, "venue")
    request_fields = "symbol from to dataset_id max_book_age_us latencies orders"
    fields(request, " ".join((request_fields, *(name for name in optional if type(request) is dict and name in request))))
    fields(request["latencies"], _LATENCIES)
    latencies = ReplayLatencies(**request["latencies"])
    private_reports = None
    if "private_report_us" in request:
        fields(request["private_report_us"], "order_ack fill_report cancel_ack")
        private_reports = QueueReportLatencies(**request["private_report_us"])
    max_age = request["max_book_age_us"]
    if type(max_age) is not int or not 0 < max_age <= 60_000_000:
        raise ValueError("max book age must be a positive integer no greater than one minute in microseconds")
    orders = _orders(request["orders"], queue=queue)
    start, end = instant(request["from"]), instant(request["to"])
    capacity = _capacity_scenario(request, start, orders) if "capacity" in request else None
    roots = tuple(registered_archive_roots(db, root))
    fidelity = "QUEUE_REACTIVE_L2" if queue else "L2_DEPTH"
    inputs, observations = read_l2_dataset(db, roots, request["symbol"], start, end, fidelity,
                                          venue=request.get("venue", "wallex"))
    inputs = check_registered_manifest(db, request["dataset_id"], inputs)
    report = {
        "schema": "l2-queue-replay/1" if queue else "l2-depth-replay/1",
        "status": "FIDELITY_NOT_AVAILABLE",
        "verified": inputs["verified"],
        "inputs": inputs,
        "funded_authority": False,
    }
    if not inputs["verified"]:
        return report
    max_age = timedelta(microseconds=max_age)
    if queue:
        def replay(rows, assumption):
            return simulate_queue_orders(observations, rows, latencies, start, end, max_age, assumption,
                                         private_reports=private_reports)

        result = dict(report, status="COUNTERFACTUAL_QUEUE_SENSITIVITY",
                      assumptions={assumption: _queue_rows(replay(orders, assumption)) for assumption in ASSUMPTIONS})
        if capacity is not None:
            result["capacity_curve"] = _capacity_report(capacity, request, orders, observations, replay)
        return result
    report.update(status="COUNTERFACTUAL_IOC_REPLAY", orders=[])
    for order, state, match, reported, decision_refs, match_refs, fills in simulate_depth_orders(
            observations, orders, latencies, start, end, max_age):
        report["orders"].append({
            "id": order.order_id, "state": state, "match_at": iso(match), "reported_at": iso(reported),
            "decision_side_refs": decision_refs, "match_side_refs": match_refs,
            "fills": [{"price": str(price), "quantity": str(quantity)} for price, quantity in fills],
        })
    return report


def _capacity_scenario(request, start, orders):
    if len(orders) > 16 or any(row.replaces is not None or row.reductions for row in orders):
        raise ValueError("capacity requires up to sixteen orders without replacements or reductions")
    return CapacityScenario.from_request(request["capacity"], start)


def _capacity_report(capacity, request, orders, observations, replay):
    report = {
        "schema": "queue-capacity-curve/1", "status": "COUNTERFACTUAL_CAPACITY_SENSITIVITY",
        "input_authority": "CALLER_SUPPLIED_COST_AND_EDGE_ASSUMPTIONS",
        "units": "INSTRUMENT_QUOTE", "request_sha256": digest(request), "inputs": request["capacity"],
    }
    if len(observations) * len(capacity.nav_grid) > 120_000:
        return dict(report, status="REPLAY_WORK_LIMIT")
    return dict(report, assumptions=evaluate_capacity_curve(capacity, orders, replay))


def _queue_rows(states):
    rows = []
    for order_id, row in states.items():
        fills = [{"at": iso(time), "ref": ref, "price": str(price), "quantity": str(quantity)}
                 for time, ref, price, quantity in row["fills"]]
        result = {
            "id": order_id, "state": row["status"], "match_at": iso(row["match_at"]),
            "reported_at": iso(row.get("report_at")), "decision_side_refs": row["decision_side_refs"],
            "match_side_refs": row.get("match_side_refs"), "fills": fills,
        }
        if "fill_report_times" in row:
            result["order_ack_at"] = iso(row.get("order_ack_at"))
            for fill, report_at in zip(fills, row["fill_report_times"], strict=True):
                fill["reported_at"] = iso(report_at)
        if "cancelled_by_order_id" in row:
            result["cancelled_by_order_id"] = row["cancelled_by_order_id"]
        if "reductions" in row:
            result["reductions"] = [
                {"decision_at": iso(reduction["decision_at"]),
                 "match_at": iso(reduction["match_at"]),
                 "reported_at": iso(reduction.get("report_at")),
                 "requested_remaining": str(reduction["cap"]),
                 "remaining": str(reduction["remaining"]) if "remaining" in reduction else None,
                 "state": reduction["status"]}
                for reduction in row["reductions"]
            ]
        rows.append(result)
    return rows
