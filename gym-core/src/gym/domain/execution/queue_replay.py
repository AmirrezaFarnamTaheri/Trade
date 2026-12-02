"""Price-time queue sensitivity replay for simulated post-only resting orders."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal, localcontext
from heapq import merge

from ..market_models import decimal, instant
from .depth_replay import VenueBookDepletionTracker, _schedule

_ZERO = Decimal(0)
ASSUMPTIONS = ("CONSERVATIVE", "CENTRAL", "OPTIMISTIC")


@dataclass(frozen=True, slots=True)
class QueueReportLatencies:
    order_ack: int
    fill_report: int
    cancel_ack: int

    def __post_init__(self):
        values = (self.order_ack, self.fill_report, self.cancel_ack)
        if any(type(delay) is not int or not 0 <= delay <= 60_000_000 for delay in values):
            raise ValueError("private report latencies must be integer microseconds between zero and one minute")


class QueueLevel:
    def __init__(self):
        self.entries = []

    def join(self, order_id, quantity):
        self.entries.append([order_id, quantity])

    def remove_order(self, order_id):
        self.entries[:] = [entry for entry in self.entries if entry[0] != order_id]

    def reduce(self, order_id, quantity):
        entry = next(entry for entry in self.entries if entry[0] == order_id)
        entry[1] = min(entry[1], quantity)
        return entry[1]

    def snapshot(self, observed, assumption):
        external = sum((qty for owner, qty in self.entries if owner is None), _ZERO)
        if observed > external:
            self.entries.append([None, observed - external])
        elif observed < external:
            change = external - observed
            front = (_ZERO if assumption == "CONSERVATIVE" else change
                     if assumption == "OPTIMISTIC" else change / 2)
            self._remove_external(front, self.entries)
            self._remove_external(change - front, reversed(self.entries))
            self.entries[:] = [entry for entry in self.entries if entry[1]]

    @staticmethod
    def _remove_external(quantity, entries):
        for entry in entries:
            if not quantity:
                break
            if entry[0] is None:
                consumed = min(quantity, entry[1])
                entry[1] -= consumed
                quantity -= consumed

    def trade(self, quantity, eligible):
        fills = []
        for entry in self.entries:
            if not quantity:
                break
            if entry[0] is not None and not eligible(entry[0]):
                continue
            consumed = min(quantity, entry[1])
            entry[1] -= consumed
            quantity -= consumed
            if entry[0] is not None:
                fills.append((entry[0], consumed))
        self.entries[:] = [entry for entry in self.entries if entry[1]]
        return fills


def _resting_side(side):
    return "bid" if side == "BUY" else "ask"


def _covered(book, side, price):
    levels = book.observed[side]
    return bool(levels and (price >= min(levels) if side == "bid" else price <= max(levels)))


def _placement_status(book, order, at, max_age):
    if book.receipt(at, max_age) is None or any(not levels for levels in book.observed.values()):
        return "STALE_OR_MISSING_ARRIVAL_BOOK"
    if (order.side == "BUY" and order.limit_price >= min(book.observed["ask"])) or (
        order.side == "SELL" and order.limit_price <= max(book.observed["bid"])
    ):
        return "POST_ONLY_REJECTED"
    if not _covered(book, _resting_side(order.side), order.limit_price):
        return "PRICE_OUTSIDE_CAPTURED_DEPTH"
    return "RESTING"


def _order_events(updates, orders, latencies, start, end, max_age, states):
    scheduled = []
    amend_delay = timedelta(microseconds=latencies.compute_us + latencies.submit_us + latencies.match_us)
    for match, order_id, order, decision_refs, arrival, cancel in _schedule(updates, orders, latencies, max_age):
        row = states[order_id] = {"status": "PENDING", "decision_side_refs": decision_refs,
                                  "fills": [], "terminal_at": None, "match_at": match}
        if not start <= order.decision_at <= match < end:
            row["status"] = "OUTSIDE_VERIFIED_WINDOW"
        elif decision_refs is None:
            row["status"] = "STALE_OR_MISSING_DECISION_BOOK"
        elif cancel is not None and cancel <= arrival:
            row["status"] = "CANCEL_RACES_SUBMISSION"
        elif cancel is not None and cancel < match:
            row.update(status="CANCELLED_BEFORE_RESTING", terminal_at=cancel)
        else:
            scheduled.append((match, 1, order_id, order))
            if cancel is not None and cancel < end:
                scheduled.append((cancel, 2, order_id, order))
        if order.reductions:
            row["reductions"] = []
        for decision_at, cap in order.reductions:
            effective_at = decision_at + amend_delay
            reduction = {"decision_at": decision_at, "match_at": effective_at, "cap": cap,
                         "status": "OUTSIDE_VERIFIED_WINDOW"}
            row["reductions"].append(reduction)
            if start <= decision_at <= effective_at < end:
                scheduled.append((effective_at, 3, order_id, (order, reduction)))
    return sorted(scheduled, key=lambda row: row[:3])


def _update_levels(book, queues, at, ref, depth, assumption):
    for side, levels in depth:
        book.update(side, levels, at, ref)
        for price, queue in queues[side].items():
            if _covered(book, side, price):
                queue.snapshot(book.observed[side].get(price, _ZERO), assumption)


def _consume_prints(book, queues, at, ref, prints, states, seen, max_age):
    usable = book.receipt(at, max_age) is not None
    for instrument, event_at, _, raw_price, raw_quantity, aggressor, *venue_id in prints:
        price = decimal(raw_price, "trade price", positive=True)
        quantity = decimal(raw_quantity, "trade quantity", positive=True)
        event_at = instant(event_at)
        identity = (instrument, venue_id[0]) if venue_id else (event_at, price, quantity, aggressor)
        if identity in seen:
            continue
        seen.add(identity)
        side = {"BUY": "ask", "SELL": "bid"}.get(aggressor)
        if not usable or side is None or event_at > at:
            continue
        queue = queues[side].get(price)
        if queue is None or not _covered(book, side, price):
            continue
        for order_id, qty in queue.trade(quantity, lambda order_id, event_at=event_at: states[order_id]["match_at"] < event_at):
            row = states[order_id]
            row["fills"].append((at, ref, price, qty))
            row["remaining"] -= qty
            if not row["remaining"]:
                row.update(status="FILLED", terminal_at=at)


def _cancel_self_crosses(queues, order, at, states):
    # All submitted orders in this replay belong to the same simulated account.
    side = _resting_side(order.side)
    opposing = "ask" if side == "bid" else "bid"
    for price, queue in queues[opposing].items():
        crosses = price <= order.limit_price if side == "bid" else price >= order.limit_price
        if not crosses:
            continue
        for order_id, _ in queue.entries:
            if order_id is not None:
                states[order_id].update(status="STP_CANCELLED", terminal_at=at,
                                        cancelled_by_order_id=order.order_id)
        queue.entries[:] = [entry for entry in queue.entries if entry[0] is None]


def _rest_order(book, queues, order, at, states, max_age):
    row = states[order.order_id]
    status = _placement_status(book, order, at, max_age)
    row.update(status=status, match_side_refs=book.receipt(at, max_age))
    if status != "RESTING":
        row["terminal_at"] = at
        return
    _cancel_self_crosses(queues, order, at, states)
    side = _resting_side(order.side)
    if order.limit_price not in queues[side]:
        queue = queues[side][order.limit_price] = QueueLevel()
        queue.snapshot(book.observed[side].get(order.limit_price, _ZERO), "CONSERVATIVE")
    queues[side][order.limit_price].join(order.order_id, order.quantity)
    row["remaining"] = order.quantity


def _replacement_is_ready(order, states, cancel_ack_delay):
    if order.replaces is None:
        return True
    parent = states[order.replaces]
    if parent["status"] not in ("CANCELLED", "CANCELLED_BEFORE_RESTING"):
        return False
    parent_report = parent["terminal_at"] + cancel_ack_delay
    return parent_report < order.decision_at


def simulate_queue_orders(updates, orders, latencies, start, end, max_age, assumption, *, private_reports=None):
    if assumption not in ASSUMPTIONS:
        raise ValueError("unsupported queue assumption")
    with localcontext() as ctx:
        ctx.prec = 160
        return _simulate_queue_orders(updates, orders, latencies, start, end, max_age, assumption, private_reports)


def _simulate_queue_orders(updates, orders, latencies, start, end, max_age, assumption, private_reports):
    states, seen = {}, set()
    commands = _order_events(updates, orders, latencies, start, end, max_age, states)
    market = ((row[0], 0, row[1], row) for row in updates)
    book, queues = VenueBookDepletionTracker(), defaultdict(dict)
    reports = private_reports or QueueReportLatencies(latencies.report_us, latencies.report_us, latencies.report_us)
    order_ack_delay = timedelta(microseconds=reports.order_ack)
    fill_report_delay = timedelta(microseconds=reports.fill_report)
    cancel_ack_delay = timedelta(microseconds=reports.cancel_ack)
    for at, phase, identity, item in merge(market, commands, key=lambda row: row[:3]):
        if phase == 0:
            _, _, ref, depth, prints = item
            _consume_prints(book, queues, at, ref, prints, states, seen, max_age)
            _update_levels(book, queues, at, ref, depth, assumption)
        elif phase == 1:
            if _replacement_is_ready(item, states, cancel_ack_delay):
                _rest_order(book, queues, item, at, states, max_age)
                if private_reports is not None:
                    states[identity]["order_ack_at"] = at + order_ack_delay
            else:
                states[identity]["status"] = "REPLACEMENT_WAITING_FOR_CANCEL_REPORT"
        elif phase == 2:
            if states[identity]["status"] == "RESTING":
                side = _resting_side(item.side)
                queues[side][item.limit_price].remove_order(identity)
                states[identity].update(status="CANCELLED", terminal_at=at)
        else:
            order, reduction = item
            row = states[identity]
            reduction.update(status="ORDER_NOT_RESTING", report_at=at + order_ack_delay)
            if row["status"] == "RESTING":
                queue = queues[_resting_side(order.side)][order.limit_price]
                before = row["remaining"]
                row["remaining"] = queue.reduce(identity, reduction["cap"])
                reduction.update(status="REDUCED" if row["remaining"] < before else "ALREADY_AT_OR_BELOW_CAP",
                                 remaining=row["remaining"])
    terminal_delays = {"FILLED": fill_report_delay, "CANCELLED": cancel_ack_delay,
                       "CANCELLED_BEFORE_RESTING": cancel_ack_delay, "STP_CANCELLED": cancel_ack_delay}
    for row in states.values():
        if row["status"] == "RESTING":
            row["status"] = "OPEN_AT_WINDOW_END"
        if row["terminal_at"] is not None:
            row["report_at"] = row["terminal_at"] + terminal_delays.get(row["status"], order_ack_delay)
        if private_reports is not None:
            row["fill_report_times"] = [fill[0] + fill_report_delay for fill in row["fills"]]
    return states
