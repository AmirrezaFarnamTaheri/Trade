"""Durable reservations and simulated fill acknowledgments for disarmed paper tickets."""

import json
import sqlite3
from contextlib import closing, contextmanager
from decimal import Decimal, localcontext

from ...domain.rebalance_planner import AccountHoldings

ZERO = Decimal(0)


class PaperTicketLedger:
    """Serialize each account transition and retain idempotent operation receipts."""

    def __init__(self, path, initial):
        self.path = path
        with self._transaction() as db:
            db.execute("CREATE TABLE IF NOT EXISTS paper_ticket_events ("
                       "seq INTEGER PRIMARY KEY, key TEXT NOT NULL UNIQUE, "
                       "request TEXT NOT NULL, state TEXT NOT NULL)")
            self._initialize(db, initial)

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self.path)) as db, db, localcontext() as ctx:
            ctx.prec = 128
            db.execute("BEGIN IMMEDIATE")
            yield db

    @staticmethod
    def _initialize(db, initial):
        state = {"cash": initial.cash, "units": dict(initial.units), "open": {}}
        request = _encode(state)
        db.execute("INSERT OR IGNORE INTO paper_ticket_events (key,request,state) VALUES (?,?,?)",
                   ("initial", request, request))
        existing, = db.execute("SELECT request FROM paper_ticket_events WHERE key='initial'").fetchone()
        if existing != request:
            raise ValueError("different initial paper balance")

    def _apply(self, key, request, transition):
        encoded = _encode(request)
        with self._transaction() as db:
            prior = db.execute("SELECT request,state FROM paper_ticket_events WHERE key=?", (key,)).fetchone()
            if prior:
                if prior[0] != encoded:
                    raise ValueError("operation ID already bound to different data")
                return json.loads(prior[1])
            state = _latest(db)
            transition(state)
            db.execute("INSERT INTO paper_ticket_events (key,request,state) VALUES (?,?,?)",
                       (key, encoded, _encode(state)))
            return json.loads(_encode(state))

    def available(self):
        with self._transaction() as db:
            return _available(_latest(db))

    def reserve(self, decision_id, plan):
        intents = {f"{decision_id}:{i}": {"symbol": intent.symbol, "quantity": intent.quantity,
                   "cash": intent.cash_delta, "units": intent.net_units_delta,
                   "price": intent.price, "side": intent.side,
                   "base_fee": intent.fee_asset != plan.snapshot.constraints.quote_asset}
                   for i, intent in enumerate(plan.intents)}
        expected = plan.snapshot.holdings
        request = {"intents": intents, "cash": expected.cash, "units": dict(expected.units)}

        def add(state):
            if _available(state) != expected:
                raise ValueError("paper balances or reservations changed since planning")
            state["open"].update(intents)
            _available(state)  # Reject plans that consume unconfirmed sale proceeds.

        return self._apply("reserve:" + decision_id, request, add)

    def acknowledge(self, event_id, ticket_id, filled_quantity, *, cancel=False, actual_price=None, actual_fee=None):
        """Apply an incremental paper fill or cancellation, with optional observed economics."""
        quantity = Decimal(str(filled_quantity))
        if not quantity.is_finite() or quantity < ZERO or (quantity == ZERO and not cancel):
            raise ValueError("invalid acknowledged quantity")
        request = {"ticket": ticket_id, "quantity": quantity, "cancel": cancel}
        actual = _parse_execution(quantity, actual_price, actual_fee)
        if actual is not None:
            request.update(actual_price=actual[0], actual_fee=actual[1])
        return self._apply("ack:" + event_id, request,
                           lambda state: _acknowledge(state, ticket_id, quantity, cancel, actual))


def _encode(value):
    return json.dumps(value, sort_keys=True, default=str, allow_nan=False)


def _latest(db):
    payload, = db.execute("SELECT state FROM paper_ticket_events ORDER BY seq DESC LIMIT 1").fetchone()
    return json.loads(payload)


def _available(state):
    cash = Decimal(state["cash"])
    units = {s: Decimal(q) for s, q in state["units"].items()}
    for ticket in state["open"].values():
        cash += min(ZERO, Decimal(str(ticket["cash"])))
        symbol = ticket["symbol"]
        if Decimal(str(ticket["units"])) < ZERO:
            units[symbol] = units.get(symbol, ZERO) + Decimal(str(ticket["units"]))
    return AccountHoldings(cash, units)


def _parse_execution(quantity, price, fee):
    if price is None and fee is None:
        return None
    if price is None or fee is None or not quantity:
        raise ValueError("observed fills require quantity, price and fee")
    price, fee = Decimal(str(price)), Decimal(str(fee))
    if not price.is_finite() or price <= ZERO or not fee.is_finite() or fee < ZERO:
        raise ValueError("invalid observed price or fee")
    return price, fee


def _observed_deltas(ticket, quantity, execution, cash_floor, units_floor):
    price, fee = execution
    worst = Decimal(ticket["price"])
    gross = quantity * price
    if ticket["side"] == "BUY":
        if price > worst:
            raise ValueError("paper fill exceeds buy price limit")
        cash, units = (-gross, quantity - fee) if ticket["base_fee"] else (-gross - fee, quantity)
    else:
        if price < worst or ticket["base_fee"]:
            raise ValueError("paper fill violates sell terms")
        cash, units = gross - fee, -quantity
    if units < units_floor or cash < cash_floor:
        raise ValueError("observed fill exceeds the reserved cash or units envelope")
    return cash, units


def _acknowledge(state, ticket_id, quantity, cancel, actual):
    if ticket_id not in state["open"]:
        raise ValueError("unknown or closed paper ticket")
    ticket = state["open"][ticket_id]
    remaining = Decimal(ticket["quantity"])
    if quantity > remaining:
        raise ValueError("paper fill exceeds remaining ticket quantity")
    reserved = {key: Decimal(ticket[key]) for key in ("cash", "units")}
    release = {key: value if quantity == remaining else value * quantity / remaining
               for key, value in reserved.items()}
    cash, units = release["cash"], release["units"]
    if actual is not None:
        if "price" not in ticket:
            raise ValueError("legacy reservation lacks pinned execution terms")
        cash, units = _observed_deltas(ticket, quantity, actual, cash, units)
    symbol = ticket["symbol"]
    state["cash"] = Decimal(state["cash"]) + cash
    state["units"][symbol] = Decimal(state["units"].get(symbol, ZERO)) + units
    ticket.update({key: reserved[key] - release[key] for key in reserved})
    if cancel or quantity == remaining:
        del state["open"][ticket_id]
    else:
        ticket["quantity"] = remaining - quantity
    _available(state)
