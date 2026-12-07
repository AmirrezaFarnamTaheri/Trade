"""Produce one paper-pilot input from the real reference forecast, or refuse the slot by name.

`commands.paper_pilot` polls `<cohort>/inputs/<slot>.json` until its cutoff and then hands that file
to `run_receipt`, which reconciles the fills against a double-entry journal. Nothing wrote the file,
so the ordinary scheduled job could never decide. This producer is that step and nothing else: it
reads the decision-time reference forecast and the live market, writes one input file atomically and
stops. It submits no order, creates no task and registers no schedule.

Honesty rules:
  * the forecast is the promoted slow sleeve reference allocation reached through the shadow
    journal's own `new_decision` (`reference_allocation` over the frozen S1+S5 target provider), so
    no fixture and no second scoring rule is introduced here;
  * every price written is copied from a stored observation; a quote that is missing, outside the
    slot's decision window or older than the declared age budget refuses the slot instead of being
    replaced by anything inferred;
  * the venue's own `instrument_specs` entry supplies the quantity increment and the minimum
    notional; a size that cannot reach them refuses rather than emitting a dust order;
  * the pilot's holdings are flat per slot *unless* `--carry-from` names the slot immediately before
    it: the slot is then sized against the book that slot actually settled to, read from its
    committed result and ledger (`settled_book`) and never recomputed, and the payload declares it
    under `carry` so `run_receipt` opens the same book instead of `opening_cash`;
  * an input that already exists for the slot is never overwritten.

Every refusal is a named status with its own non-zero exit code and one JSON object on stdout; a
failure never prints a traceback and never writes a payload it could not source.

Usage:
    python gym-core/scripts/produce_pilot_input.py --db data/live/market.db --slot 2026-12-03 [--carry-from 2026-12-02]
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_FLOOR, Decimal, InvalidOperation
from pathlib import Path

from gym.adapters.candle_reader import open_readonly_market_db
from gym.commands.paper_pilot import (
    BASE as PILOT_BASE,
)
from gym.commands.paper_pilot import (
    QUOTE as PILOT_QUOTE,
)
from gym.commands.paper_pilot import (
    SCOPE as PILOT_SCOPE,
)
from gym.commands.paper_pilot import (
    PilotCarryRefused,
    settled_book,
)
from gym.domain.accounting.double_entry_ledger import LedgerScope
from gym.domain.model import iso, parse_ts
from gym.domain.paper_ledger import SelfFinancingLedger
from gym.domain.promoted_strategies import SlowCorePolicy
from gym.domain.strategy import digest as data_digest
from gym.services.forward.io_utils import journal_lock, write_json_atomic
from gym.services.trading import shadow_portfolio_journal as shadow

DEFAULT_VENUE = "wallex"
PILOT_SYMBOL = "BTCUSDT"
COHORT = "paper-pilot"
#: The one decision this producer freezes. It names the reference path, not a new strategy.
DECISION = "REFERENCE_FORECAST_SLOW_S1_S5"
#: `run_receipt` builds its venue rules with `min_notional_quote=Decimal("1")`; an order below that
#: never settles, so the producer refuses instead of writing one the pilot would only reject.
RECEIPT_MIN_NOTIONAL = Decimal("1")

#: One exit code per named status, so a scheduler can branch without parsing the message.
STATUS_EXIT_CODES = {
    "PRODUCED": 0,
    "INVALID_ARGUMENT": 3,
    "MARKET_DB_MISSING": 4,
    "MARKET_DB_UNREADABLE": 5,
    "MISSING_VENUE_RULES": 6,
    "MISSING_QUOTE": 7,
    "STALE_QUOTE": 8,
    "MISSING_MARK": 9,
    "EMPTY_FORECAST": 10,
    "FORECAST_REJECTED": 11,
    "NO_PILOT_ORDER": 12,
    "BELOW_MIN_NOTIONAL": 13,
    "UNSUPPORTED_INSTRUMENT": 14,
    "INPUT_ALREADY_EXISTS": 15,
    "PRODUCER_FAILED": 16,
    "CARRY_FROM_REFUSED": 17,
}


class Refused(Exception):
    """A named refusal: the producer has no honest payload to write for this slot."""

    def __init__(self, status: str, reason: str) -> None:
        super().__init__(reason)
        self.status = status
        self.reason = reason


@dataclass(frozen=True)
class Outcome:
    """What one production attempt left behind: a payload, or the reason there is none."""

    status: str
    reason: str | None = None
    payload: dict | None = None
    input_path: Path | None = None

    @property
    def exit_code(self) -> int:
        return STATUS_EXIT_CODES[self.status]

    def record(self) -> dict:
        body: dict = {
            "status": self.status,
            "exit_code": self.exit_code,
            "input": None if self.input_path is None else str(self.input_path),
        }
        if self.reason is not None:
            body["reason"] = self.reason
        if self.payload is not None:
            body["slot"] = self.payload["slot"]
            body["cutoff"] = self.payload["cutoff"]
            body["orders"] = len(self.payload["orders"])
            body["configuration_sha256"] = self.payload["configuration"]["configuration_sha256"]
            body["payload"] = self.payload
        return body


def input_path(cohort: Path, slot: date) -> Path:
    """The one path the pilot polls for this slot."""
    return cohort / "inputs" / f"{slot.isoformat()}.json"


def cutoff_for(slot: date, cutoff_minutes: int) -> tuple[datetime, datetime]:
    """The slot's decision window: the UTC slot start and the pilot's own cutoff."""
    start = datetime.combine(slot, datetime.min.time(), tzinfo=UTC)
    return start, start + timedelta(minutes=cutoff_minutes)


def _split(instrument: str) -> tuple[str, str]:
    venue, _, symbol = instrument.partition(":")
    if not venue or not symbol:
        raise Refused("INVALID_ARGUMENT", f"instrument must be <venue>:<symbol>, got {instrument!r}")
    return venue, symbol


def _decimal(value, what: str) -> Decimal:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise Refused("INVALID_ARGUMENT", f"{what} must be an exact decimal, got {value!r}") from None
    if not number.is_finite():
        raise Refused("INVALID_ARGUMENT", f"{what} must be finite, got {value!r}")
    return number


def _book(con, instrument: str, start: datetime, cutoff: datetime, max_age_s: int) -> dict:
    """The newest crossed-free two-sided quote inside the window, if it is inside the age budget.

    A book that exists but is too old is refused as `STALE_QUOTE`; the producer never falls back to
    an older observation or to a synthesized mid.
    """
    rows = con.execute(
        "SELECT ts_avail, bid, ask, bid_qty, ask_qty, flags, clock_status"
        " FROM book_top"
        " WHERE instrument_id = ? AND ts_avail >= ? AND ts_avail <= ?"
        "   AND bid IS NOT NULL AND ask IS NOT NULL"
        " ORDER BY ts_avail DESC LIMIT 200",
        (instrument, iso(start), iso(cutoff)),
    ).fetchall()
    for ts_avail, bid, ask, bid_qty, ask_qty, flags, clock_status in rows:
        try:
            bid, ask = Decimal(bid), Decimal(ask)
            bid_qty, ask_qty = Decimal(bid_qty or "0"), Decimal(ask_qty or "0")
        except (InvalidOperation, ValueError):
            continue
        if not (bid > 0 and ask > bid and bid_qty > 0 and ask_qty > 0):
            continue
        observed_at = parse_ts(ts_avail)
        age = (cutoff - observed_at).total_seconds()
        if age > max_age_s:
            raise Refused(
                "STALE_QUOTE",
                f"{instrument}: the newest usable quote ({ts_avail}) is {age:.0f}s old at the "
                f"{iso(cutoff)} cutoff, beyond the {max_age_s}s budget",
            )
        return {
            "observed_at": observed_at,
            "bid": bid,
            "ask": ask,
            "bid_qty": bid_qty,
            "ask_qty": ask_qty,
            "flags": flags,
            "clock_status": clock_status,
            "age_seconds": age,
        }
    raise Refused(
        "MISSING_QUOTE",
        f"{instrument}: no uncrossed two-sided quote between {iso(start)} and {iso(cutoff)}",
    )


def _mark(con, instrument: str, at: datetime) -> tuple[Decimal, datetime, str]:
    """The last real traded price at or before `at`: a 1min close, else the last trade."""
    row = con.execute(
        "SELECT t, c FROM venue_candles"
        " WHERE instrument_id = ? AND resolution = '1min' AND t <= ?"
        " ORDER BY t DESC LIMIT 1",
        (instrument, iso(at)),
    ).fetchone()
    if row is not None and _positive(row[1]):
        return _decimal(row[1], "mark"), parse_ts(row[0]), "venue_candles:1min close"
    row = con.execute(
        "SELECT ts_avail, price FROM trades"
        " WHERE instrument_id = ? AND ts_avail <= ?"
        " ORDER BY ts_avail DESC LIMIT 1",
        (instrument, iso(at)),
    ).fetchone()
    if row is not None and _positive(row[1]):
        return _decimal(row[1], "mark"), parse_ts(row[0]), "trades:last traded price"
    raise Refused(
        "MISSING_MARK",
        f"{instrument}: no traded price at or before {iso(at)} in candles or trades",
    )


def _positive(value) -> bool:
    try:
        return Decimal(str(value)) > 0
    except (InvalidOperation, ValueError, TypeError):
        return False


def _lot(con, symbol: str, cutoff: datetime, override: Decimal | None):
    """The venue's declared increment and minimum notional, or the operator's explicit override."""
    if override is not None:
        rule = shadow_lot_override(override)
        return rule, "operator:--min-notional"
    rules = shadow.lot_rules(con, cutoff)
    rule = rules.get(symbol)
    if rule is None:
        raise Refused(
            "MISSING_VENUE_RULES",
            f"instrument_specs declares no stepSize/minQty/minNotional for {DEFAULT_VENUE}:{symbol} "
            f"at {iso(cutoff)}; the venue minimum cannot be sourced",
        )
    return rule, "instrument_specs"


def shadow_lot_override(min_notional: Decimal):
    """A rule the operator declared: only the minimum notional is stated, nothing else is invented."""
    from gym.domain.rebalance_planner import LotRule

    return LotRule(PILOT_BASE.atomic_exponent, Decimal(1).scaleb(-PILOT_BASE.atomic_exponent), min_notional)


def _carried(cohort: Path, *, slot: date, carry_from: date, venue: str) -> dict:
    """The carried book of `carry_from`, read from that slot's durable record, or a named refusal.

    Nothing is inferred here: `settled_book` requires `carry_from` to be the slot immediately before
    `slot`, to hold a committed, reconciled result and a ledger that verifies and agrees with that
    result's own statement, and it reads the settled book from that ledger.
    """
    scope = LedgerScope(PILOT_SCOPE.environment, venue, PILOT_SCOPE.account_id)
    previous_root = Path(cohort) / "slots" / carry_from.isoformat()
    try:
        return settled_book(previous_root, slot=slot.isoformat(), carry_from=carry_from.isoformat(),
                            scope=scope)
    except PilotCarryRefused as refused:
        raise Refused("CARRY_FROM_REFUSED", f"{refused.reason}: {refused.detail}") from None


def _forecast(con, slot_at: datetime, opening_cash: Decimal, policy: SlowCorePolicy,
              carried: dict | None = None) -> dict:
    """The decision-time reference forecast, from the shadow journal's own allocation path.

    When the slot carries a book, the ledger is seeded with that book's settled units and cash, so
    the reference sleeve and the pilot are both priced against what is really held instead of a flat
    `opening_cash`. Without a carried book the ledger starts exactly as it always has.
    """
    units: dict[str, Decimal] = {}
    if carried is not None:
        opening_cash = _decimal(carried["opening_book"][PILOT_QUOTE.asset], "carried quote cash")
        units = {PILOT_SYMBOL: _decimal(carried["opening_book"][PILOT_BASE.asset], "carried base units")}
        if opening_cash <= 0:
            raise Refused(
                "CARRY_FROM_REFUSED",
                f"the carried book of {carried['from_slot']} holds no quote cash ({opening_cash}) to "
                "size a rebalance against",
            )
    ledger = SelfFinancingLedger(
        opening_cash, fee_rate=Decimal(str(policy.leg_fee_rate)), fee_in_received_asset=True
    )
    ledger.units.update({symbol: qty for symbol, qty in units.items() if qty > 0})
    marks: dict = {}
    try:
        weights, goal = shadow.new_decision(con, slot_at, marks, ledger, policy)
    except (ValueError, ArithmeticError, KeyError) as exc:
        raise Refused(
            "FORECAST_REJECTED", f"the reference forecast refused {iso(slot_at)}: {exc}"
        ) from None
    if not weights or not goal:
        raise Refused(
            "EMPTY_FORECAST",
            f"the reference forecast priced nothing for {iso(slot_at)} (no eligible closed bar); "
            "refusing to substitute one",
        )
    return {"weights": weights, "goal": goal, "marks": marks, "ledger": ledger,
            "nav": ledger.mark_nav(marks)}


def _order(*, target_units: Decimal, held_units: Decimal, cash: Decimal, book: dict,
           lot, fee: Decimal) -> tuple[dict, list[str]]:
    """Size the pilot order from the forecasted units, the live book, the venue rule and the cash.

    A target above the held units is the BUY this producer has always written. A target *below* the
    held units -- only reachable when the slot carries a book -- is a SELL of the difference: the
    rebalance a flat-start slot cannot express. A delta of exactly zero places no order at all.
    """
    delta = target_units - held_units
    step = Decimal(1).scaleb(-min(lot.qty_decimals, PILOT_BASE.atomic_exponent))
    minimum = max(lot.min_notional, RECEIPT_MIN_NOTIONAL)
    caps: list[str] = []
    if delta == 0:
        raise Refused(
            "NO_PILOT_ORDER",
            f"the forecast asks for exactly the {held_units} held units; nothing to trade for the pilot",
        )
    if delta < 0:
        # Reduce a carried book: sized against the displayed bid and the units actually held.
        price = book["bid"]
        quantity = (-delta).quantize(step, rounding=ROUND_FLOOR)
        displayed = book["bid_qty"].quantize(step, rounding=ROUND_FLOOR)
        if displayed < quantity:
            quantity = displayed
            caps.append("DISPLAYED_BID_QTY")
        held = held_units.quantize(step, rounding=ROUND_FLOOR)
        if held < quantity:
            quantity = held
            caps.append("HELD_UNITS")
        notional = quantity * price
        if quantity <= 0 or quantity < lot.min_qty or notional < minimum:
            raise Refused(
                "BELOW_MIN_NOTIONAL",
                f"the forecast's {delta} units at bid {price} size to {quantity} "
                f"(notional {notional}, floor {minimum}); the venue minimum is not met",
            )
        return (
            {
                "side": "SELL",
                "bid": str(price),
                "ask": str(book["ask"]),
                "quantity": str(quantity),
                "bid_qty": str(book["bid_qty"]),
                "ask_qty": str(book["ask_qty"]),
            },
            caps,
        )
    price = book["ask"]
    quantity = delta.quantize(step, rounding=ROUND_FLOOR)
    displayed = book["ask_qty"].quantize(step, rounding=ROUND_FLOOR)
    if displayed < quantity:
        quantity = displayed
        caps.append("DISPLAYED_ASK_QTY")
    affordable = (cash / (price * (Decimal(1) + fee))).quantize(step, rounding=ROUND_FLOOR)
    if affordable < quantity:
        quantity = affordable
        caps.append("AVAILABLE_CASH")
    notional = quantity * price
    if quantity <= 0 or quantity < lot.min_qty or notional < minimum:
        raise Refused(
            "BELOW_MIN_NOTIONAL",
            f"the forecast's {delta} units at ask {price} size to {quantity} "
            f"(notional {notional}, floor {minimum}); the venue minimum is not met",
        )
    return (
        {
            "side": "BUY",
            "bid": str(book["bid"]),
            "ask": str(price),
            "quantity": str(quantity),
            "bid_qty": str(book["bid_qty"]),
            "ask_qty": str(book["ask_qty"]),
        },
        caps,
    )


def _configuration(*, policy: SlowCorePolicy, instrument: str, symbol: str, fee: Decimal,
                   opening_cash: Decimal, minimum: Decimal, lot, lot_source: str,
                   max_quote_age_s: int, cutoff_minutes: int,
                   carry_from: str | None = None) -> dict:
    """The identity of the decision: engine digest plus a hash of the strategy and its parameters."""
    config = {
        "decision": DECISION,
        "engine": shadow.ENGINE,
        "policy": asdict(policy),
        "instrument": instrument,
        "symbol": symbol,
        "taker_fee_rate": str(fee),
        "opening_cash": str(opening_cash),
        "min_notional": str(minimum),
        "lot_rule": {"qty_decimals": lot.qty_decimals, "min_qty": str(lot.min_qty),
                     "min_notional": str(lot.min_notional), "source": lot_source},
        "max_quote_age_s": max_quote_age_s,
        "cutoff_minutes": cutoff_minutes,
    }
    if carry_from is not None:
        # A carried decision is sized against another slot's held book, so its identity says which.
        # A flat decision's configuration hash is exactly what it was before this option existed.
        config["carry_from"] = carry_from
    return {
        "engine": shadow.ENGINE,
        "engine_digest": shadow.engine_digest(),
        "configuration_sha256": data_digest(config),
        "configuration": config,
    }


def _payload(*, cohort: Path, market_db: Path, slot: date, cutoff_minutes: int, opening_cash: Decimal,
             taker_fee_rate: Decimal | None, max_quote_age_s: int, instrument: str,
             min_notional: Decimal | None, policy: SlowCorePolicy | None,
             carry_from: date | None = None) -> dict:
    """Read the forecast and the market, then assemble the exact payload `run_receipt` consumes.

    With `carry_from` the payload is sized against that slot's settled book, `opening_cash` becomes
    the carried cash (what the ledger will actually open with) and a `carry` block names the record
    the book was read from, so `run_receipt` opens the same book. Without it nothing changes.
    """
    market_db = Path(market_db)
    if not market_db.is_file():
        raise Refused("MARKET_DB_MISSING", f"missing market journal {market_db}")
    if carry_from is None and opening_cash <= 0:
        raise Refused("INVALID_ARGUMENT", f"opening cash must be positive, got {opening_cash}")
    if max_quote_age_s <= 0:
        raise Refused("INVALID_ARGUMENT", f"quote age budget must be positive, got {max_quote_age_s}")
    venue, symbol = _split(instrument)
    if symbol != PILOT_SYMBOL:
        raise Refused(
            "UNSUPPORTED_INSTRUMENT",
            f"this pilot reconciles {PILOT_SYMBOL} only, got {instrument!r}",
        )
    start, cutoff = cutoff_for(slot, cutoff_minutes)
    policy = policy or SlowCorePolicy()
    fee = _decimal(taker_fee_rate if taker_fee_rate is not None
                   else policy.leg_fee_rate, "taker fee rate")
    if not Decimal(0) <= fee < Decimal(1):
        raise Refused("INVALID_ARGUMENT", f"taker fee must be a fraction below one, got {fee}")
    carried = None if carry_from is None else _carried(cohort, slot=slot, carry_from=carry_from,
                                                      venue=venue)
    if carried is not None:
        opening_cash = _decimal(carried["opening_book"][PILOT_QUOTE.asset], "carried quote cash")
    try:
        con = open_readonly_market_db(market_db)
    except Exception as exc:  # a store this build cannot read is a refusal, not a crash
        raise Refused("MARKET_DB_UNREADABLE", f"{market_db}: {exc}") from None
    try:
        book = _book(con, instrument, start, cutoff, max_quote_age_s)
        mark, mark_at, mark_source = _mark(con, instrument, book["observed_at"])
        lot, lot_source = _lot(con, symbol, cutoff, min_notional)
        forecast = _forecast(con, start, opening_cash, policy, carried)
    finally:
        con.close()
    ledger = forecast["ledger"]
    held = ledger.units.get(symbol, Decimal(0))
    target = forecast["goal"].get(symbol)
    if target is None:
        raise Refused(
            "EMPTY_FORECAST",
            f"the reference forecast priced no {symbol} units for {iso(start)}; "
            "the pilot cannot be sized from it",
        )
    order, caps = _order(target_units=target, held_units=held, cash=ledger.cash,
                         book=book, lot=lot, fee=fee)
    minimum = max(lot.min_notional, RECEIPT_MIN_NOTIONAL)
    configuration = _configuration(
        policy=policy, instrument=instrument, symbol=symbol, fee=fee, opening_cash=opening_cash,
        minimum=minimum, lot=lot, lot_source=lot_source, max_quote_age_s=max_quote_age_s,
        cutoff_minutes=cutoff_minutes,
        carry_from=None if carried is None else carried["from_slot"],
    )
    weights = forecast["weights"]
    payload = {
        "slot": slot.isoformat(),
        "observed_at": iso(book["observed_at"]),
        "cutoff": iso(cutoff),
        "symbol": symbol,
        "venue": venue,
        "instrument": instrument,
        "opening_cash": str(opening_cash),
        "taker_fee_rate": str(fee),
        "mark": str(mark),
        "bid": str(book["bid"]),
        "bid_qty": str(book["bid_qty"]),
        "orders": [order],
        "quote_age_seconds": book["age_seconds"],
        "configuration": configuration,
        "forecast": {
            "decision": DECISION,
            "slot_key": iso(start),
            "nav_quote": str(forecast["nav"]),
            "weights": {s: str(w) for s, w in sorted(weights.items())},
            "target_units": {s: str(q) for s, q in sorted(forecast["goal"].items())},
            "held_units": {s: str(q) for s, q in sorted(ledger.units.items())},
            "marks": {s: str(px) for s, px in sorted(forecast["marks"].items())},
            "unpilotable_weights": {s: str(w) for s, w in sorted(weights.items()) if s != symbol},
        },
        "provenance": {
            "journal": market_db.name,
            "book_ts": iso(book["observed_at"]),
            "book_flags": book["flags"],
            "book_clock_status": book["clock_status"],
            "mark_ts": iso(mark_at),
            "mark_source": mark_source,
            "mark_age_seconds": (book["observed_at"] - mark_at).total_seconds(),
            "venue_rule_source": lot_source,
            "sizing_caps": caps,
            "holdings_source": holdings_source(carried, symbol),
            "configuration_sha256": configuration["configuration_sha256"],
        },
    }
    if carried is not None:
        # The same declaration `run_receipt` reads back: which slot's book this input was sized
        # against, where that book was read from, and the opening book it produced. A flat input
        # carries no such block, so nothing about it changes.
        payload["carry"] = {
            "from_slot": carried["from_slot"],
            "source": carried["source"],
            "record": carried["record"],
            "ledger": carried["ledger"],
            "ledger_receipt": carried["ledger_receipt"],
            "result_status": carried["result_status"],
            "statement_reconciliation_state": carried["statement_reconciliation_state"],
            "opening_quanta": carried["opening_quanta"],
            "opening_book": carried["opening_book"],
        }
    return payload


def holdings_source(carried: dict | None, symbol: str) -> str:
    """Where the units this input was sized against came from, stated as a fact about this payload."""
    if carried is None:
        return ("PILOT_SLOT_FLAT_CASH: run_receipt opens every slot with opening_cash and zero base "
                "units, so the slot starts flat")
    return (f"PILOT_CARRY_FROM_{carried['from_slot']}: the settled book of {carried['from_slot']}, read "
            f"from {carried['record']} and {carried['ledger']}; {symbol} opens with "
            f"{carried['opening_book'][PILOT_BASE.asset]} units and "
            f"{carried['opening_book'][PILOT_QUOTE.asset]} quote")


def produce(*, market_db: Path, cohort: Path, slot: date, cutoff_minutes: int = 10,
            opening_cash: Decimal = Decimal("10000"),
            taker_fee_rate: Decimal | None = None, max_quote_age_s: int = 120,
            instrument: str = f"{DEFAULT_VENUE}:{PILOT_SYMBOL}",
            min_notional: Decimal | None = None,
            policy: SlowCorePolicy | None = None,
            carry_from: date | None = None) -> Outcome:
    """Produce this slot's pilot input exactly once, or return the named reason it was refused."""
    cohort = Path(cohort)
    destination = input_path(cohort, slot)
    try:
        if destination.exists():
            raise Refused(
                "INPUT_ALREADY_EXISTS",
                f"{destination} already holds this slot's frozen input; refusing to overwrite it",
            )
        payload = _payload(
            cohort=cohort, market_db=market_db, slot=slot, cutoff_minutes=cutoff_minutes,
            opening_cash=opening_cash, taker_fee_rate=taker_fee_rate,
            max_quote_age_s=max_quote_age_s, instrument=instrument,
            min_notional=min_notional, policy=policy, carry_from=carry_from,
        )
        _write_once(cohort, slot, payload)
    except Refused as refused:
        return Outcome(refused.status, refused.reason, input_path=destination)
    return Outcome("PRODUCED", None, payload, destination)


def _write_once(cohort: Path, slot: date, payload: dict) -> Path:
    """Write the input atomically, re-checking under the lock so a race cannot overwrite a frozen one."""
    destination = input_path(cohort, slot)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with journal_lock(destination):
        if destination.exists():
            raise Refused(
                "INPUT_ALREADY_EXISTS",
                f"{destination} already holds this slot's frozen input; refusing to overwrite it",
            )
        write_json_atomic(destination, payload)
    return destination


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True, help="market journal, opened read-only")
    parser.add_argument("--data", type=Path, default=Path("data"),
                        help="pilot data root; the cohort is <data>/paper-pilot")
    parser.add_argument("--slot", type=date.fromisoformat, required=True)
    parser.add_argument("--cutoff-minutes", type=int, default=10, choices=range(1, 61), metavar="1..60")
    parser.add_argument("--max-quote-age-s", type=int, default=120, metavar="N",
                        help="a quote older than this at the cutoff refuses the slot")
    parser.add_argument("--opening-cash", type=Decimal, default=Decimal("10000"),
                        help="the cash every slot's pilot ledger is opened with")
    parser.add_argument("--taker-fee-rate", type=Decimal, default=None,
                        help="defaults to the reference policy's modeled leg fee")
    parser.add_argument("--instrument", default=f"{DEFAULT_VENUE}:{PILOT_SYMBOL}")
    parser.add_argument("--min-notional", type=Decimal, default=None,
                        help="operator override; the venue's instrument_specs entry is preferred")
    parser.add_argument("--carry-from", type=date.fromisoformat, default=None, metavar="SLOT",
                        help="size this slot against the settled book of SLOT (the slot immediately "
                             "before it, read from its committed result and ledger) instead of flat "
                             "cash; the payload declares it so the pilot opens the same book")
    opts = parser.parse_args(argv)
    try:
        outcome = produce(
            market_db=opts.db, cohort=opts.data / COHORT, slot=opts.slot,
            cutoff_minutes=opts.cutoff_minutes, opening_cash=opts.opening_cash,
            taker_fee_rate=opts.taker_fee_rate, max_quote_age_s=opts.max_quote_age_s,
            instrument=opts.instrument, min_notional=opts.min_notional,
            carry_from=opts.carry_from,
        )
    except Refused as refused:  # an argument refused before the destination is even known
        outcome = Outcome(refused.status, refused.reason)
    except Exception as exc:  # the CLI reports one named failure; it never prints a traceback
        outcome = Outcome("PRODUCER_FAILED", f"{type(exc).__name__}: {exc}")
    print(json.dumps(outcome.record(), indent=2, sort_keys=True))
    return outcome.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
