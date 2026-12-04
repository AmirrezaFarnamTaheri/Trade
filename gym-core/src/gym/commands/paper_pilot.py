"""Run one receipt-driven spot simulation in an isolated paper ledger."""

import argparse
import hashlib
import json
import time
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from ..adapters.persistence.financial_store import FinancialStore
from ..domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingTransaction,
    FinancialEnvironment,
    LedgerScope,
)
from ..domain.accounting.order_attempt import (
    OrderEvent,
    OrderEventKind,
    OrderLifecycle,
    SpotOrderTerms,
)
from ..domain.accounting.templates import opening_balance_postings
from ..domain.execution.feasibility import (
    FeasibilityBook,
    OrderFeasibilityRequest,
    OrderSide,
    PriceIntentMode,
    VenueInstrumentRules,
    evaluate_order_feasibility,
)
from ..domain.instruments.lot_math import ceil_fraction, floor_fraction
from ..domain.instruments.quanta import AssetScaleSpec
from ..domain.model import parse_ts, strict_loads
from ..domain.spot_risk import SpotGrossRiskPolicy, illustrative_spot_stresses
from ..services.forward.io_utils import journal_lock, write_json_atomic
from ..services.scheduled_job_gate import (
    InputReceipt,
    JobResults,
    SlotState,
    await_required_input,
    delivery_digest,
)
from ..services.trading.paper_pilot import PaperPilot
from ..services.trading.portfolio_statement import MarkObservation
from ..services.trading.workflow_oms import SpotFill

SCOPE = LedgerScope(FinancialEnvironment.PAPER, "wallex", "receipt-pilot")
BASE = AssetScaleSpec("BTC", 8)
QUOTE = AssetScaleSpec("USDT", 6)


class PilotInputBlocked(ValueError):
    def __init__(self, outcome):
        super().__init__(outcome.reason)
        self.outcome = outcome


def _price(value):
    number = Decimal(str(value))
    if not number.is_finite() or number <= 0:
        raise ValueError("prices and quantities must be positive finite decimals")
    return number


def _order(pilot, raw, rules, policy, balance, frame_id, index, at, scope):
    side = OrderSide(raw["side"])
    bid, ask = _price(raw["bid"]), _price(raw["ask"])
    price = ask if side == OrderSide.BUY else bid
    book = FeasibilityBook(((bid, _price(raw["bid_qty"])),), ((ask, _price(raw["ask_qty"])),), 0)
    available = {(scope.venue_id, scope.account_id, asset): qty for asset, qty in balance.items()}
    envelope = evaluate_order_feasibility(OrderFeasibilityRequest(
        rules, scope.account_id, side, PriceIntentMode.MARKETABLE_LIMIT_BOUNDED, price,
        _price(raw["quantity"]), book, 0, available,
    ))
    if not envelope.feasible:
        return {"side": side.value, "status": envelope.rejection_code, "filled_quanta": 0}
    buy = side == OrderSide.BUY
    order_id = f"{frame_id}:{index}"
    first = envelope.qty_quanta // 2 if envelope.qty_quanta > 1 else envelope.qty_quanta
    parts = (first, envelope.qty_quanta - first) if first < envelope.qty_quanta else (first,)
    fills = []
    for part, qty in enumerate(parts):
        notional = Fraction(BASE.amount(qty)) * Fraction(price) * 10**QUOTE.atomic_exponent
        gross = ceil_fraction(notional) if buy else floor_fraction(notional)
        if gross <= 0:
            return {"side": side.value, "status": "BELOW_FILL_QUANTUM", "filled_quanta": 0}
        fee = ceil_fraction(notional * Fraction(rules.taker_fee_rate))
        fills.append(SpotFill(f"{order_id}:{part}", qty, gross, QUOTE, fee))
    attempt = pilot.store.attempt(scope, order_id)
    if attempt is None or attempt.lifecycle != OrderLifecycle.CLOSED:
        pilot.admit_spot(order_id=order_id, frame_id=frame_id, expected_seq=pilot.store.scope_sequence(scope),
                         terms=SpotOrderTerms(BASE, QUOTE, side.value), envelope=envelope,
                         scales={BASE.asset: BASE, QUOTE.asset: QUOTE}, at=at, risk_policy=policy)
        oms = pilot.oms
        oms.observe(f"{order_id}:send", OrderEvent(order_id, OrderEventKind.BEGIN_SEND), at=at)
        for fill in fills:
            fill_receipt = oms.fill(order_id, fill, at=at)
        oms.observe(f"{order_id}:terminal", OrderEvent(order_id, OrderEventKind.TERMINAL, envelope.qty_quanta), at=at)
        residual = pilot.store.reservations(scope, order_id)
        balance_digest = delivery_digest({scale.asset: qty for scale, qty in residual.items()})
        oms.settle(f"{order_id}:settlement", OrderEvent(
            order_id, OrderEventKind.SETTLED, envelope.qty_quanta, fill_receipt.tx_sha256, balance_digest,
        ), residual, at=at)
    fee_paid = sum(fill.fee_quanta for fill in fills)
    gross_paid = sum(fill.quote_quanta for fill in fills)
    balance[BASE.asset] += envelope.qty_quanta if buy else -envelope.qty_quanta
    balance[QUOTE.asset] += (-gross_paid if buy else gross_paid) - fee_paid
    return {"side": side.value, "status": "SETTLED", "order_id": order_id, "filled_quanta": envelope.qty_quanta,
            "fills": len(fills), "fee_quanta": fee_paid}


def run_receipt(root: Path, payload: dict, received_at: datetime) -> dict:
    """Apply one frozen BTC/USDT scenario and compare its arithmetic to the verified journal."""
    at = parse_ts(payload["observed_at"])
    if at > received_at:
        raise ValueError("market observation is later than receipt")
    if payload["symbol"] != "BTCUSDT":
        raise ValueError("this pilot supports BTCUSDT only")
    opening = QUOTE.quanta(_price(payload["opening_cash"]))
    fee = Decimal(str(payload["taker_fee_rate"]))
    if not fee.is_finite() or not 0 <= fee < 1:
        raise ValueError("taker fee must be a whole fraction from zero to less than one")
    mark = _price(payload["mark"])
    bid = _price(payload["bid"])
    depth = _price(payload["bid_qty"])
    frame_id = delivery_digest(payload)
    venue = payload.get("venue", SCOPE.venue_id)
    instrument = payload.get("instrument", f"{SCOPE.venue_id}:BTCUSDT")
    scope = LedgerScope(FinancialEnvironment.PAPER, venue, SCOPE.account_id)
    rules = VenueInstrumentRules(venue, instrument, BASE.asset, QUOTE.asset,
                                 BASE.atomic_exponent, QUOTE.atomic_exponent, 1, Decimal("0.01"),
                                 1, None, Decimal(1), None, None, None, "quote", None, None, fee, fee, False, 2)
    risk_marks = {BASE.asset: Fraction(mark)}
    policy = SpotGrossRiskPolicy(QUOTE.asset, risk_marks, Fraction(1), illustrative_spot_stresses(risk_marks, QUOTE.asset))
    store = FinancialStore(root / "ledger.sqlite3")
    pilot = PaperPilot(store, scope)
    store.commit_transaction(AccountingTransaction(
        scope, "opening:" + frame_id, "OPENING", opening_balance_postings(QUOTE, opening), origin_frame_id=frame_id,
    ), committed_at=at)
    balance = {BASE.asset: 0, QUOTE.asset: opening}
    orders = [_order(pilot, raw, rules, policy, balance, frame_id, i, at, scope)
              for i, raw in enumerate(payload["orders"])]
    fees = sum(row.get("fee_quanta", 0) for row in orders)
    snapshot = FinancialStore.scope_snapshot(store.path, scope)
    holdings = pilot.holdings()
    actual = {asset: holdings[asset].settled_quanta if asset in holdings else 0 for asset in balance}
    posted_fees = sum(quanta for account, quanta in snapshot.balances
                      if account.scale == QUOTE and account.account_class == AccountClass.EXPENSE_FEE)
    if actual != balance or posted_fees != fees or any(item.reserved_quanta or item.in_transit_quanta
                                                       for item in holdings.values()):
        raise ValueError("paper fills, balances or fees did not reconcile to the journal")
    nav = QUOTE.amount(balance[QUOTE.asset]) + BASE.amount(balance[BASE.asset]) * mark
    statement = pilot.statement(as_of=at, marks={BASE.asset: MarkObservation(BASE.asset, at, mark,
                                bid=bid, bid_depth=depth)}, posted_fees_quote=QUOTE.amount(posted_fees),
                                journal_nav_quote=nav, liquidation_fee_bps=fee * 10_000)
    generation = {"owner": "PAPER", "source": "PILOT_RECEIPT", "as_of": at.isoformat(),
                  "books": {"BTCUSDT": {"bid": str(bid), "ask": None, "qualified": True}}}
    return {"status": "RECONCILED", "slot": payload["slot"], "frame_id": frame_id, "generation": generation,
            "orders": orders, "statement": statement.record()}


def _demo(slot, at):
    return {"slot": slot, "observed_at": at.isoformat(), "symbol": "BTCUSDT", "opening_cash": "1000",
            "taker_fee_rate": "0.001", "mark": "110", "bid": "108", "bid_qty": "3", "orders": [
                {"side": "BUY", "bid": "99.99", "ask": "100", "quantity": "3", "bid_qty": "2", "ask_qty": "2"},
                {"side": "SELL", "bid": "110", "ask": "110.01", "quantity": "1", "bid_qty": "1", "ask_qty": "1"},
            ]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--slot", type=date.fromisoformat)
    parser.add_argument("--cutoff-minutes", type=int, default=10, choices=range(1, 61), metavar="1..60")
    parser.add_argument("--demo", action="store_true", help="use a synthetic receipt and a separate ledger")
    opts = parser.parse_args(argv)
    slot_date = opts.slot or datetime.now(UTC).date()
    slot = slot_date.isoformat()
    start = datetime.combine(slot_date, datetime.min.time(), tzinfo=UTC)
    cutoff = start + timedelta(minutes=opts.cutoff_minutes)
    cohort = opts.data / ("paper-pilot-demo" if opts.demo else "paper-pilot")
    root = cohort / "slots" / slot
    accepted_path = root / "accepted.json"
    input_path = cohort / "inputs" / f"{slot}.json"

    def run():
        if accepted_path.is_file():
            saved = strict_loads(accepted_path.read_text(encoding="utf-8"))
            return run_receipt(root, saved["payload"], parse_ts(saved["received_at"]))
        payload = _demo(slot, start) if opts.demo else None
        accepted_at = start
        if not opts.demo:
            def poll():
                nonlocal payload, accepted_at
                try:
                    with input_path.open("rb") as source:
                        raw = source.read(1024 * 1024 + 1)
                        accepted_at = datetime.now(UTC)
                except FileNotFoundError:
                    return None
                if len(raw) > 1024 * 1024:
                    raise ValueError("paper receipt exceeds 1 MiB")
                payload = strict_loads(raw.decode("utf-8"))
                return InputReceipt(payload["slot"], accepted_at, hashlib.sha256(raw).hexdigest())

            outcome = await_required_input(slot_key=slot, cutoff=cutoff, poll=poll,
                                           clock=lambda: datetime.now(UTC), sleeper=time.sleep)
            if outcome.state is SlotState.BLOCKED:
                # The input may be corrected before the cutoff.
                raise PilotInputBlocked(outcome)
            if not outcome.may_decide:
                return outcome.record()
        observed_at = parse_ts(payload["observed_at"])
        if not start <= observed_at <= accepted_at:
            raise ValueError("the receipt's observation must belong to this UTC slot and precede its receipt")
        write_json_atomic(accepted_path, {"payload": payload, "received_at": accepted_at.isoformat()})
        return run_receipt(root, payload, accepted_at)

    try:
        result, _ = JobResults(root / "result.json").deliver(slot, run)
    except PilotInputBlocked as exc:
        print(json.dumps(exc.outcome.record(), indent=2))
        return 1
    latest = cohort / "latest.json"
    with journal_lock(latest):
        prior = strict_loads(latest.read_text(encoding="utf-8")) if latest.is_file() else {}
        published = {**result, "slot": slot}
        if prior != published and prior.get("slot", "") <= slot:
            write_json_atomic(latest, published)
    print(json.dumps(result, indent=2))
    return 0 if result.get("status", result.get("state")) in {"RECONCILED", "MISSED"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
