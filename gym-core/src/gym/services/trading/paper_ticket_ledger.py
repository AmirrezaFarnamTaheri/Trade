"""Durable reservations and simulated fill acknowledgments for disarmed paper tickets."""

import json
import sqlite3
from contextlib import closing, contextmanager
from copy import deepcopy
from decimal import Decimal, localcontext
from hashlib import sha256

from ...domain.rebalance_planner import AccountHoldings

ZERO = Decimal(0)
_CHECKPOINT_INTERVAL = 100


class PaperTicketLedger:
    """Serialize each account transition and retain idempotent operation receipts."""

    def __init__(self, path, initial):
        self.path = path
        with self._transaction() as db:
            db.execute("CREATE TABLE IF NOT EXISTS paper_ticket_events ("
                       "seq INTEGER PRIMARY KEY, key TEXT NOT NULL UNIQUE, "
                       "request TEXT NOT NULL, state TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS paper_ticket_checkpoints ("
                       "seq INTEGER PRIMARY KEY REFERENCES paper_ticket_events(seq), "
                       "state TEXT NOT NULL, sha256 TEXT NOT NULL)")
            self._initialize(db, initial)

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self.path)) as db, db, localcontext() as ctx:
            ctx.prec = 128
            db.execute("PRAGMA foreign_keys=ON")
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
        if db.execute("SELECT 1 FROM paper_ticket_checkpoints LIMIT 1").fetchone() is None:
            seq, payload = db.execute("SELECT seq,state FROM paper_ticket_events ORDER BY seq DESC LIMIT 1").fetchone()
            if "delta_version" in json.loads(payload):
                raise ValueError("paper ticket checkpoint is missing")
            _save_checkpoint(db, seq, payload)

    def _apply(self, key, request, transition):
        encoded = _encode(request)
        with self._transaction() as db:
            prior = db.execute("SELECT seq,request,state FROM paper_ticket_events WHERE key=?", (key,)).fetchone()
            if prior:
                seq, original, payload = prior
                if original != encoded:
                    raise ValueError("operation ID already bound to different data")
                return _state_at(db, seq, payload)
            before = _latest(db)
            state = deepcopy(before)
            transition(state)
            state = json.loads(_encode(state))
            cursor = db.execute("INSERT INTO paper_ticket_events (key,request,state) VALUES (?,?,?)",
                                (key, encoded, _encode(_delta(before, state))))
            if (cursor.lastrowid - 1) % _CHECKPOINT_INTERVAL == 0:
                _save_checkpoint(db, cursor.lastrowid, _encode(state))
            return state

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
    seq, payload = db.execute("SELECT seq,state FROM paper_ticket_events ORDER BY seq DESC LIMIT 1").fetchone()
    return _state_at(db, seq, payload)


def _checkpoint_hash(seq, payload):
    return sha256(f"{seq}\n{payload}".encode()).hexdigest()


def _save_checkpoint(db, seq, payload):
    db.execute("INSERT INTO paper_ticket_checkpoints (seq,state,sha256) VALUES (?,?,?)",
               (seq, payload, _checkpoint_hash(seq, payload)))


def _delta(before, after):
    delta = {"delta_version": 1}
    if before["cash"] != after["cash"]:
        delta["cash"] = after["cash"]
    for key in ("units", "open"):
        changed = {k: v for k, v in after[key].items() if k not in before[key] or before[key][k] != v}
        changed.update(dict.fromkeys(before[key].keys() - after[key].keys()))
        if changed:
            delta[key] = changed
    return delta


def _state_at(db, seq, payload):
    event = json.loads(payload)
    if "delta_version" not in event:
        return event
    checkpoint = db.execute(
        "SELECT seq,state,sha256 FROM paper_ticket_checkpoints WHERE seq<=? ORDER BY seq DESC LIMIT 1",
        (seq,),
    ).fetchone()
    if checkpoint is None:
        raise ValueError("paper ticket checkpoint is missing")
    through, body, digest = checkpoint
    if _checkpoint_hash(through, body) != digest:
        raise ValueError("paper ticket checkpoint digest mismatch")
    if seq - through >= _CHECKPOINT_INTERVAL:
        raise ValueError("paper ticket checkpoint interval exceeded")
    state = json.loads(body)
    events = db.execute("SELECT seq,state FROM paper_ticket_events WHERE seq>? AND seq<=? ORDER BY seq", (through, seq))
    for index, (event_seq, event_body) in enumerate(events, through + 1):
        if index != event_seq:
            raise ValueError("paper ticket delta sequence has a gap")
        _apply_delta(state, json.loads(event_body))
    return state


def _apply_delta(state, event):
    if event.get("delta_version") != 1 or event.keys() - {"delta_version", "cash", "units", "open"}:
        raise ValueError("invalid paper ticket delta")
    if "cash" in event:
        state["cash"] = event["cash"]
    for key in ("units", "open"):
        for name, value in event.get(key, {}).items():
            if value is None:
                del state[key][name]
            else:
                state[key][name] = value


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
