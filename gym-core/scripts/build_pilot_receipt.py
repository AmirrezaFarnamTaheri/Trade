"""Build one paper-pilot receipt from real market observations.

B1 of the roadmap: the pilot could only be driven by a synthetic demo. This
producer reads a real top-of-book snapshot and a real traded mark out of the
market journal, freezes them into the receipt the pilot's ``run_receipt``
already consumes, and (with ``--run``) sends that receipt through the same
code path the CLI uses, ending in a reconciled statement.

Honesty rules:
  * every value written to the receipt is copied from a stored observation;
    a missing, stale or crossed book fails the run instead of being invented;
  * the mark is a real traded close, never a mid, because the pilot prices
    risk and marks from traded data only;
  * the decision is deliberately trivial and is *not* a strategy claim -- see
    ``probe_orders``. It exists to exercise plumbing, not to earn.

The scheduler's own timing gate (receipt must arrive before the slot cutoff) is
not faked here: a historical slot's window has already closed, so ``--run``
calls ``run_receipt`` directly, which checks ordering of observation against
receipt but not the wall-clock cutoff. Live enforcement needs the registered
task, which is still outstanding.

Usage:
    python gym-core/scripts/build_pilot_receipt.py --db data/live/market.db --slot 2026-12-03
    python gym-core/scripts/build_pilot_receipt.py --db ... --slot ... --run
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_FLOOR, Decimal
from pathlib import Path

from gym.adapters.market_history import open_market_readonly
from gym.commands.paper_pilot import publish_latest, run_receipt, store_slot_result
from gym.domain.execution.fill_policy import EXECUTABLE_BID_ASK, SCENARIOS, FillPolicy
from gym.domain.model import parse_ts
from gym.services.forward.io_utils import journal_lock, write_json_atomic

STEP = Decimal("0.01")
DEFAULT_INSTRUMENT = "wallex:BTCUSDT"
WINDOW_MINUTES = 10


class NoQualifiedObservation(RuntimeError):
    """The journal has no usable snapshot for this slot; refuse rather than invent."""


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _book(con: sqlite3.Connection, instrument: str, start: datetime, cutoff: datetime):
    """Latest crossed-free top of book observed inside the slot's decision window."""
    rows = con.execute(
        "SELECT ts_avail, bid, ask, bid_qty, ask_qty, flags, clock_status"
        " FROM book_top"
        " WHERE instrument_id = ? AND ts_avail >= ? AND ts_avail <= ?"
        "   AND bid IS NOT NULL AND ask IS NOT NULL"
        " ORDER BY ts_avail DESC LIMIT 200",
        (instrument, _iso(start), _iso(cutoff)),
    ).fetchall()
    for ts_avail, bid, ask, bid_qty, ask_qty, flags, clock_status in rows:
        bid, ask = Decimal(bid), Decimal(ask)
        bid_qty, ask_qty = Decimal(bid_qty or "0"), Decimal(ask_qty or "0")
        if bid > 0 and ask > bid and bid_qty > 0 and ask_qty > 0:
            return {
                "observed_at": parse_ts(ts_avail),
                "bid": bid,
                "ask": ask,
                "bid_qty": bid_qty,
                "ask_qty": ask_qty,
                "flags": flags,
                "clock_status": clock_status,
            }
    raise NoQualifiedObservation(
        f"{instrument}: no uncrossed two-sided quote between "
        f"{_iso(start)} and {_iso(cutoff)}"
    )


def _mark(
    con: sqlite3.Connection, instrument: str, at: datetime
) -> tuple[Decimal, datetime, str]:
    """Latest real traded price at or before ``at``: a 1min close, else the last trade."""
    row = con.execute(
        "SELECT t, c FROM venue_candles"
        " WHERE instrument_id = ? AND resolution = '1min' AND t <= ?"
        " ORDER BY t DESC LIMIT 1",
        (instrument, _iso(at)),
    ).fetchone()
    if row is not None and Decimal(row[1]) > 0:
        return Decimal(row[1]), parse_ts(row[0]), "venue_candles:1min close"
    row = con.execute(
        "SELECT ts_avail, price FROM trades"
        " WHERE instrument_id = ? AND ts_avail <= ?"
        " ORDER BY ts_avail DESC LIMIT 1",
        (instrument, _iso(at)),
    ).fetchone()
    if row is not None and Decimal(row[1]) > 0:
        return Decimal(row[1]), parse_ts(row[0]), "trades:last traded price"
    raise NoQualifiedObservation(
        f"{instrument}: no traded price at or before {_iso(at)} in candles or trades"
    )


def probe_orders(book: dict, cash: Decimal) -> list[dict]:
    """One marketable buy of the displayed ask size, capped by available cash.

    This is a plumbing probe, not a trading rule: it takes liquidity that was
    actually displayed and refuses to spend cash it does not have. Any claim
    about edge belongs to the strategy work, not here.
    """
    affordable = (cash / book["ask"]).quantize(STEP, rounding=ROUND_FLOOR)
    quantity = min(book["ask_qty"].quantize(STEP, rounding=ROUND_FLOOR), affordable)
    if quantity <= 0:
        raise NoQualifiedObservation(
            f"cash {cash} cannot afford one {STEP} lot at ask {book['ask']}"
        )
    return [
        {
            "side": "BUY",
            "bid": str(book["bid"]),
            "ask": str(book["ask"]),
            "quantity": str(quantity),
            "bid_qty": str(book["bid_qty"]),
            "ask_qty": str(book["ask_qty"]),
        }
    ]


def build(
    db: Path,
    slot: date,
    instrument: str,
    opening_cash: Decimal,
    taker_fee_rate: Decimal,
) -> dict:
    start = datetime.combine(slot, datetime.min.time(), tzinfo=UTC)
    cutoff = start + timedelta(minutes=WINDOW_MINUTES)
    con = open_market_readonly(db)
    try:
        book = _book(con, instrument, start, cutoff)
        mark, mark_at, mark_source = _mark(con, instrument, book["observed_at"])
    finally:
        con.close()
    return {
        "slot": slot.isoformat(),
        "observed_at": book["observed_at"].isoformat(),
        "symbol": "BTCUSDT",
        "venue": instrument.split(":", 1)[0],
        "instrument": instrument,
        "opening_cash": str(opening_cash),
        "taker_fee_rate": str(taker_fee_rate),
        "mark": str(mark),
        "bid": str(book["bid"]),
        "bid_qty": str(book["bid_qty"]),
        "orders": probe_orders(book, opening_cash),
        "provenance": {
            "instrument": instrument,
            "journal": db.name,
            "book_ts": _iso(book["observed_at"]),
            "book_flags": book["flags"],
            "book_clock_status": book["clock_status"],
            "mark_ts": _iso(mark_at),
            "mark_source": mark_source,
            "decision": "PROBE_ONLY_NOT_A_STRATEGY",
        },
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--slot", type=date.fromisoformat, required=True)
    parser.add_argument("--instrument", default=DEFAULT_INSTRUMENT)
    parser.add_argument("--opening-cash", type=Decimal, default=Decimal("10000"))
    parser.add_argument("--taker-fee-rate", type=Decimal, default=Decimal("0.001"))
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--run", action="store_true", help="send the receipt through the pilot")
    parser.add_argument("--out", type=Path, help="write the receipt here instead of --data/paper-pilot")
    parser.add_argument("--fill-policy", choices=SCENARIOS, default=EXECUTABLE_BID_ASK,
                        help="fill scenario; the real receipt path enforces quote age by default")
    args = parser.parse_args(argv)

    if not args.db.is_file():
        print(json.dumps({"error": f"missing journal: {args.db}"}), file=sys.stderr)
        return 2
    try:
        payload = build(
            args.db, args.slot, args.instrument, args.opening_cash, args.taker_fee_rate
        )
    except NoQualifiedObservation as exc:
        print(json.dumps({"status": "NO_QUALIFIED_OBSERVATION", "reason": str(exc)}), file=sys.stderr)
        return 1

    cohort = args.data / "paper-pilot"
    receipt_path = args.out or (cohort / "inputs" / f"{payload['slot']}.json")
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    with journal_lock(receipt_path):
        if receipt_path.exists():
            print(json.dumps({"error": f"refusing to overwrite frozen receipt {receipt_path}"}),
                  file=sys.stderr)
            return 2
        write_json_atomic(receipt_path, payload)

    record: dict = {"receipt": str(receipt_path), "payload": payload}
    if args.run:
        root = cohort / "slots" / payload["slot"]
        # One writer for the durable slot result and for the published generation (plan task C2).
        result = run_receipt(root, payload, datetime.now(UTC),
                             fill_policy=FillPolicy(scenario=args.fill_policy))
        stored = store_slot_result(root, payload["slot"], result)
        publish_latest(cohort, payload["slot"], stored)
        record["result"] = stored
        record["status"] = stored["status"]
    print(json.dumps(record, indent=2, default=str))
    return 0 if record.get("status", "BUILT") in {"BUILT", "RECONCILED"} else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
