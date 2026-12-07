"""Run one receipt-driven spot simulation in an isolated paper ledger."""

import argparse
import hashlib
import json
import sqlite3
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
from ..domain.execution.fill_policy import (
    DEFAULT_FILL_POLICY,
    DETERMINISTIC_FIXTURE,
    EXECUTABLE_BID_ASK,
    SCENARIOS,
    SPLIT_TWO_HALVES,
    FillPolicy,
)
from ..domain.instruments.lot_math import ceil_fraction, floor_fraction
from ..domain.instruments.quanta import AssetScaleSpec
from ..domain.model import parse_ts, strict_loads
from ..domain.spot_risk import SpotGrossRiskPolicy, illustrative_spot_stresses
from ..domain.venue_contracts import venue_fee_mode
from ..services.forward.io_utils import journal_lock, write_json_atomic
from ..services.scheduled_job_gate import (
    InputReceipt,
    JobResults,
    SlotState,
    await_required_input,
    delivery_digest,
)
from ..services.trading.paper_pilot import PaperPilot
from ..services.trading.portfolio_statement import (
    MarkObservation,
    holdings_from_balances,
)
from ..services.trading.workflow_oms import SpotFill

SCOPE = LedgerScope(FinancialEnvironment.PAPER, "wallex", "receipt-pilot")
BASE = AssetScaleSpec("BTC", 8)
QUOTE = AssetScaleSpec("USDT", 6)
#: The one declared rule for turning a base-asset fee into a quote amount. See `_fee_valuation`.
FEE_VALUATION_RULE = (
    "posted_fees_total_quote = posted_fees_quote + ceil_to_quote_quantum("
    "posted_fees_base_quanta / 10**BASE.atomic_exponent * mark)"
)
#: Which keys a receipt producer may bind its identity with. Several spellings are already in use in
#: this repo (`configuration_hash` in prospective comparisons, `config_hash` on a strategy,
#: `config_sha256` on a forecast proposal, `engine_digest` in the forward journals), so each family is
#: accepted under a small set and the one actually found is recorded verbatim next to its value.
#: Nothing here invents a value: a payload that carries none is reported as carrying none.
CONFIGURATION_HASH_KEYS = ("configuration_hash", "config_hash", "config_sha256")
ENGINE_DIGEST_KEYS = ("engine_digest", "engine_sha256")
CUTOFF_KEYS = ("cutoff", "cutoff_at", "decision_cutoff", "input_cutoff")
#: Producer blocks a payload may nest its identity inside instead of carrying it at the top level.
IDENTITY_BLOCKS = ("identity", "provenance")
#: The identity fields a caller may declare an expectation for (`--expect-configuration-hash`, ...).
IDENTITY_FIELDS = ("configuration_hash", "engine_digest")
IDENTITY_ABSENT = "INPUT_IDENTITY_ABSENT"
IDENTITY_MISMATCH = "INPUT_IDENTITY_MISMATCH"
REFUSED = "REFUSED"



class PilotInputBlocked(ValueError):
    def __init__(self, outcome):
        super().__init__(outcome.reason)
        self.outcome = outcome


#: A carried slot opens from the *previous slot's durable record* and nothing else. These names are
#: the refusals that keep a carried book from ever being guessed: a slot that was never committed,
#: that is not the immediately preceding one, or whose stored book disagrees with its own ledger is
#: refused by name with `ledger_effect: NONE` instead of being approximated.
CARRY_SOURCE = "PREVIOUS_SLOT_DURABLE_RECORD"
CARRY_SLOT_NOT_ADJACENT = "CARRY_SLOT_NOT_ADJACENT"
CARRY_RESULT_ABSENT = "CARRY_RESULT_ABSENT"
CARRY_RESULT_NOT_RECONCILED = "CARRY_RESULT_NOT_RECONCILED"
CARRY_LEDGER_MISSING = "CARRY_LEDGER_MISSING"
CARRY_LEDGER_UNVERIFIED = "CARRY_LEDGER_UNVERIFIED"
CARRY_BOOK_NOT_SETTLED = "CARRY_BOOK_NOT_SETTLED"
CARRY_BOOK_UNSUPPORTED_ASSET = "CARRY_BOOK_UNSUPPORTED_ASSET"
CARRY_BOOK_EMPTY = "CARRY_BOOK_EMPTY"
CARRY_RECORD_DISAGREES = "CARRY_RECORD_DISAGREES_WITH_LEDGER"
CARRY_DECLARATION_MISMATCH = "CARRY_DECLARATION_MISMATCH"
#: The only assets one carried book may hand to this pilot. Anything else is refused, not dropped.
CARRY_ASSETS = (BASE, QUOTE)


class PilotCarryRefused(ValueError):
    """A carried slot was asked for and cannot be sourced from the durable record."""

    def __init__(self, reason, detail):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _price(value):
    number = Decimal(str(value))
    if not number.is_finite() or number <= 0:
        raise ValueError("prices and quantities must be positive finite decimals")
    return number


def _order(pilot, raw, rules, policy, balance, frame_id, index, at, scope, fill_policy, depth):
    """One receipt order. The fee is charged in the asset its venue contract debits (`rules.fee_mode`)."""
    side = OrderSide(raw["side"])
    bid, ask = _price(raw["bid"]), _price(raw["ask"])
    price = ask if side == OrderSide.BUY else bid
    # One snapshot serves every order in the receipt, so its displayed size must be *shared*: two orders
    # each sized against the same book would otherwise together consume twice what was ever displayed.
    key = (side.value, price)
    if key not in depth:
        depth[key] = _price(raw["ask_qty"] if side == OrderSide.BUY else raw["bid_qty"])
    remaining = depth[key]
    if remaining <= 0:
        requested = BASE.quanta(_price(raw["quantity"]))
        return {"side": side.value, "status": "NO_DISPLAYED_DEPTH", "reason": "DISPLAYED_SIZE_EXHAUSTED",
                "requested_quanta": requested, "unfilled_quanta": requested, "filled_quanta": 0, "fills": 0,
                **_no_fee()}
    remaining = depth[key]
    book = FeasibilityBook(
        ((bid, remaining if side is OrderSide.SELL else _price(raw["bid_qty"])),),
        ((ask, remaining if side is OrderSide.BUY else _price(raw["ask_qty"])),),
        0,
    )
    available = {(scope.venue_id, scope.account_id, asset): qty for asset, qty in balance.items()}
    envelope = evaluate_order_feasibility(OrderFeasibilityRequest(
        rules, scope.account_id, side, PriceIntentMode.MARKETABLE_LIMIT_BOUNDED, price,
        _price(raw["quantity"]), book, 0, available,
    ))
    if not envelope.feasible:
        return {"side": side.value, "status": envelope.rejection_code, "filled_quanta": 0, **_no_fee()}
    depth[key] = remaining - BASE.amount(envelope.qty_quanta)
    buy = side == OrderSide.BUY
    order_id = f"{frame_id}:{index}"
    requested_quanta = BASE.quanta(_price(raw["quantity"]))
    first = envelope.qty_quanta // 2 if envelope.qty_quanta > 1 else envelope.qty_quanta
    if fill_policy.partial_fill == SPLIT_TWO_HALVES:
        parts = (first, envelope.qty_quanta - first) if first < envelope.qty_quanta else (first,)
    else:
        parts = (envelope.qty_quanta,)
    fills = []
    # A venue whose contract debits the fee in the received asset (Wallex spot: `fee_mode="received"`)
    # charges a BUY in base over the filled quantity; every other case is a quote amount over notional.
    base_fee = buy and rules.fee_mode == "received"
    for part, qty in enumerate(parts):
        notional = Fraction(BASE.amount(qty)) * Fraction(price) * 10**QUOTE.atomic_exponent
        gross = ceil_fraction(notional) if buy else floor_fraction(notional)
        if gross <= 0:
            return {"side": side.value, "status": "BELOW_FILL_QUANTUM", "filled_quanta": 0, **_no_fee()}
        if base_fee:
            fee_scale, fee = BASE, ceil_fraction(Fraction(qty) * Fraction(rules.taker_fee_rate))
        else:
            fee_scale, fee = QUOTE, ceil_fraction(notional * Fraction(rules.taker_fee_rate))
        fills.append(SpotFill(f"{order_id}:{part}", qty, gross, fee_scale, fee))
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
    # Every fill of one order carries the same fee asset, so `fee_quanta` is that asset's own quanta.
    # The per-asset split is explicit: base and quote quanta are never added together.
    fee_paid = sum(fill.fee_quanta for fill in fills)
    fee_base = sum(fill.fee_quanta for fill in fills if fill.fee_asset == BASE)
    fee_quote = sum(fill.fee_quanta for fill in fills if fill.fee_asset == QUOTE)
    gross_paid = sum(fill.quote_quanta for fill in fills)
    balance[BASE.asset] += (envelope.qty_quanta if buy else -envelope.qty_quanta) - fee_base
    balance[QUOTE.asset] += (-gross_paid if buy else gross_paid) - fee_quote
    return {"side": side.value, "status": "SETTLED", "order_id": order_id, "filled_quanta": envelope.qty_quanta,
            "requested_quanta": requested_quanta,
            "unfilled_quanta": max(0, requested_quanta - envelope.qty_quanta),
            "fills": len(fills), "fee_asset": fills[0].fee_asset.asset if fills else None,
            "fee_quanta": fee_paid, "fee_quote_quanta": fee_quote, "fee_base_quanta": fee_base}


def _no_fee() -> dict:
    """The fee fields every non-settling outcome carries, so a caller never reads a missing key."""
    return {"fee_asset": None, "fee_quanta": 0, "fee_quote_quanta": 0, "fee_base_quanta": 0}


def _expired(raw) -> dict:
    """A stale-quote refusal: named, with no economic effect and nothing left reserved."""
    requested = BASE.quanta(_price(raw["quantity"]))
    return {"side": raw["side"], "status": "EXPIRED", "reason": "QUOTE_AGE_EXCEEDED",
            "requested_quanta": requested, "unfilled_quanta": requested,
            "filled_quanta": 0, "fills": 0, **_no_fee()}



def _declared(payload: dict, keys) -> tuple[str | None, str | None]:
    """The first identity value a payload really declares, with the path it was read from.

    Searched at the top level and inside the producer's nesting blocks (`identity`, `provenance`).
    Only a non-empty string counts: a `null` or `""` is an absent identity, never a default, so the
    caller can tell "not declared" from "declared as this value".
    """
    blocks = [("", payload)] + [(f"{name}.", payload[name]) for name in IDENTITY_BLOCKS
                                if isinstance(payload.get(name), dict)]
    for prefix, block in blocks:
        for key in keys:
            value = block.get(key)
            if isinstance(value, str) and value.strip():
                return value, prefix + key
    return None, None


def input_identity(payload: dict, received_at: datetime) -> dict:
    """The producer identity and timing a receipt carries, recorded exactly as written.

    `state` is `IDENTIFIED` only when the payload itself carries a configuration hash or an engine
    digest; otherwise it is `ABSENT` and every identity field stays `None`. `configuration_hash_key`
    and `engine_digest_key` name the key the value was actually read from (`None` when absent), so a
    reader never has to guess which spelling the producer used. The timestamps are the payload's own
    `observed_at` and cutoff verbatim beside the receipt time; a payload without a cutoff reports no
    cutoff rather than this job's own cutoff, which the payload did not observe.
    """
    configuration, configuration_key = _declared(payload, CONFIGURATION_HASH_KEYS)
    engine, engine_key = _declared(payload, ENGINE_DIGEST_KEYS)
    cutoff, cutoff_key = _declared(payload, CUTOFF_KEYS)
    return {
        "state": "IDENTIFIED" if configuration or engine else "ABSENT",
        "configuration_hash": configuration,
        "configuration_hash_key": configuration_key,
        "engine_digest": engine,
        "engine_digest_key": engine_key,
        "observed_at": payload.get("observed_at"),
        "cutoff": cutoff,
        "cutoff_key": cutoff_key,
        "received_at": received_at.isoformat(),
    }


def identity_refusal(payload: dict, received_at: datetime, expected_identity: dict | None) -> dict | None:
    """Refuse a receipt produced against another configuration, or against none, before any ledger effect.

    Returns the slot result to record instead of reconciling, or `None` when the payload is acceptable.
    A declared expectation is checked field by field: a payload that declares a different value is
    `INPUT_IDENTITY_MISMATCH`, and one that declares nothing at all is `INPUT_IDENTITY_ABSENT` — the
    refusal never falls back to a plausible default. Called before `FinancialStore` is opened, so a
    refused slot posts no opening balance, no fill and no fee.
    """
    if not expected_identity:
        return None
    found = input_identity(payload, received_at)
    for field in IDENTITY_FIELDS:
        wanted = expected_identity.get(field)
        if not wanted:
            continue
        have = found[field]
        if have == wanted:
            continue
        return {"status": REFUSED, "reason": IDENTITY_MISMATCH if have is not None else IDENTITY_ABSENT,
                "slot": payload.get("slot"), "identity_field": field,
                "expected_identity": {name: value for name, value in expected_identity.items() if value},
                "input_identity": found, "ledger_effect": "NONE",
                "received_at": received_at.isoformat()}
    return None


def declared_carry(payload: dict) -> str | None:
    """The carried slot the input payload itself declares, or `None` when it declares none.

    A producer that sized against a held book writes what it sized against under `carry`, so the
    pilot can never start flat on a rebalance-shaped input by accident. Only a non-empty string
    counts: a `null`, a `""` or a block without `from_slot` carries nothing and leaves the slot flat.
    """
    block = payload.get("carry")
    if not isinstance(block, dict):
        return None
    declared = block.get("from_slot")
    return declared if isinstance(declared, str) and declared.strip() else None


def settled_book(previous_root: Path, *, slot, carry_from: str, scope: LedgerScope) -> dict:
    """The previous slot's settled book, read from its durable record instead of recomputed.

    A carried slot opens from what the previous slot actually *left behind*: the committed result
    stored under `slots/<slot>/result.json` and the ledger that result was verified against. Nothing
    here prices a forecast, replays a fill or re-derives a target, so a slot that was never committed
    (`CARRY_RESULT_ABSENT`), that is not the immediately preceding one (`CARRY_SLOT_NOT_ADJACENT`),
    whose ledger does not verify (`CARRY_LEDGER_UNVERIFIED`), or whose stored statement disagrees
    with that ledger (`CARRY_RECORD_DISAGREES_WITH_LEDGER`) is refused by name rather than guessed.
    The returned record is what `run_receipt` posts as the opening balance and publishes under
    `carry`.
    """
    previous_root = Path(previous_root)
    try:
        current, previous = date.fromisoformat(slot), date.fromisoformat(carry_from)
    except (TypeError, ValueError):
        raise PilotCarryRefused(
            CARRY_SLOT_NOT_ADJACENT,
            f"{carry_from!r} cannot be shown to be the slot before {slot!r}",
        ) from None
    if previous + timedelta(days=1) != current:
        raise PilotCarryRefused(
            CARRY_SLOT_NOT_ADJACENT,
            f"{carry_from} is not the slot immediately before {slot}; a carried book is never taken "
            "across a gap",
        )
    record = previous_root / "result.json"
    if not record.is_file():
        raise PilotCarryRefused(
            CARRY_RESULT_ABSENT, f"{record} holds no committed result for {carry_from}"
        )
    envelope = strict_loads(record.read_text(encoding="utf-8"))
    stored = envelope.get(carry_from) if isinstance(envelope, dict) else None
    if not isinstance(stored, dict):
        raise PilotCarryRefused(CARRY_RESULT_ABSENT, f"{record} holds no result for {carry_from}")
    statement = stored.get("statement")
    if stored.get("status") != "RECONCILED":
        raise PilotCarryRefused(
            CARRY_RESULT_NOT_RECONCILED,
            f"{record}: {carry_from} was recorded as {stored.get('status')!r}, not RECONCILED",
        )
    if not isinstance(statement, dict) or statement.get("reconciliation_state") != "RECONCILED":
        raise PilotCarryRefused(
            CARRY_RESULT_NOT_RECONCILED,
            f"{record}: {carry_from} carries no reconciled statement to take a book from",
        )
    ledger_path = previous_root / "ledger.sqlite3"
    if not ledger_path.is_file():
        raise PilotCarryRefused(
            CARRY_LEDGER_MISSING,
            f"{ledger_path} is missing; the stored statement alone is not a settled book",
        )
    try:
        receipt = FinancialStore(ledger_path).verify()
        snapshot = FinancialStore.scope_snapshot(ledger_path, scope)
    except (ValueError, OSError, sqlite3.Error) as exc:
        raise PilotCarryRefused(CARRY_LEDGER_UNVERIFIED, f"{ledger_path}: {exc}") from None
    if snapshot.pending_reconciliations:
        raise PilotCarryRefused(
            CARRY_RESULT_NOT_RECONCILED,
            f"{ledger_path} still carries {len(snapshot.pending_reconciliations)} unresolved "
            f"reconciliation break(s) in this scope",
        )
    settled: dict[str, int] = {}
    for asset, holding in holdings_from_balances(snapshot.balances).items():
        if holding.reserved_quanta or holding.in_transit_quanta:
            raise PilotCarryRefused(
                CARRY_BOOK_NOT_SETTLED,
                f"{carry_from} still holds {asset} in reservation or transit "
                f"({holding.reserved_quanta} reserved, {holding.in_transit_quanta} in transit)",
            )
        if holding.settled_quanta:
            settled[asset] = holding.settled_quanta
    unheld = sorted(set(settled) - {scale.asset for scale in CARRY_ASSETS})
    if unheld:
        raise PilotCarryRefused(
            CARRY_BOOK_UNSUPPORTED_ASSET,
            f"{carry_from} holds {unheld}, which this pilot cannot post as an opening balance",
        )
    opening_quanta = {scale.asset: settled.get(scale.asset, 0) for scale in CARRY_ASSETS}
    if not any(opening_quanta.values()):
        raise PilotCarryRefused(
            CARRY_BOOK_EMPTY, f"{carry_from} settled to an empty book; there is nothing to carry"
        )
    try:
        recorded = {QUOTE.asset: QUOTE.quanta(Decimal(str(statement.get("cash_quote"))))}
        base_line = next((line for line in statement.get("lines", ())
                          if isinstance(line, dict) and line.get("asset") == BASE.asset), None)
        recorded[BASE.asset] = 0 if base_line is None else BASE.quanta(Decimal(str(base_line.get("units"))))
    except (ValueError, TypeError, ArithmeticError) as exc:
        raise PilotCarryRefused(
            CARRY_RECORD_DISAGREES, f"{record}: the stored statement's book is unreadable ({exc})"
        ) from None
    if recorded != opening_quanta:
        raise PilotCarryRefused(
            CARRY_RECORD_DISAGREES,
            f"{record} reports {recorded} but {ledger_path} settles to {opening_quanta}",
        )
    return {
        "source": CARRY_SOURCE,
        "from_slot": carry_from,
        "record": str(record),
        "ledger": str(ledger_path),
        "ledger_receipt": {"seq": receipt.seq, "tx_sha256": receipt.tx_sha256},
        "result_status": stored.get("status"),
        "statement_as_of": statement.get("as_of"),
        "statement_reconciliation_state": statement.get("reconciliation_state"),
        "opening_quanta": opening_quanta,
        "opening_book": {scale.asset: str(scale.amount(opening_quanta[scale.asset]))
                         for scale in CARRY_ASSETS},
    }


def carry_refusal(reason, detail, *, payload, carry_from, received_at) -> dict:
    """The named slot result a refused carry records, with no ledger effect."""
    return {"status": REFUSED, "reason": reason, "slot": payload.get("slot"),
            "carry_from": carry_from, "detail": detail, "ledger_effect": "NONE",
            "received_at": received_at.isoformat()}


def run_receipt(root: Path, payload: dict, received_at: datetime, *,
                fill_policy: FillPolicy = DEFAULT_FILL_POLICY,
                expected_identity: dict | None = None,
                carry_from: str | None = None) -> dict:
    """Apply one frozen BTC/USDT scenario and compare its arithmetic to the verified journal.

    The taker fee is charged in the asset the venue contract says it debits (`venue_fee_mode`), and
    each asset's fees are reconciled against that asset's own ledger expense — never summed together.
    The per-asset fees are returned under `fees` (`_fee_valuation`), including one quote total that
    values a base-asset fee at the receipt's mark; `statement(...)` itself is left untouched.

    The receipt's own identity and timestamps are carried into the result under `input_identity`
    (`input_identity`), verbatim and never defaulted. When the caller declares `expected_identity` and
    the payload was produced against another configuration — or against none — the run is refused here,
    before the store is opened, and the named refusal is returned as this slot's result, not raised.

    A carried book is opt-in and explicit: `carry_from` (or a `carry` block in the payload naming its
    `from_slot`) opens the ledger with the previous slot's *settled* book instead of `opening_cash`
    and zero base units. With neither, the slot starts flat exactly as it did before — no existing
    economics change. A carry that cannot be sourced from the durable record is refused by name
    (`settled_book`) before the store is opened, and what was carried plus the opening book it
    produced is published under `carry`.
    """
    refusal = identity_refusal(payload, received_at, expected_identity)
    if refusal is not None:
        return refusal
    at = parse_ts(payload["observed_at"])
    if at > received_at:
        raise ValueError("market observation is later than receipt")
    # The fixture scenario deliberately ignores the market; the executable scenario must not fill on a
    # quote that was already older than its budget when the decision was received.
    stale_quote = ((received_at - at).total_seconds() > fill_policy.max_quote_age_s
                   and fill_policy.scenario == EXECUTABLE_BID_ASK)
    if payload["symbol"] != "BTCUSDT":
        raise ValueError("this pilot supports BTCUSDT only")
    venue = payload.get("venue", SCOPE.venue_id)
    scope = LedgerScope(FinancialEnvironment.PAPER, venue, SCOPE.account_id)
    declared = declared_carry(payload)
    if carry_from and declared and carry_from != declared:
        return carry_refusal(
            CARRY_DECLARATION_MISMATCH,
            f"the receipt was produced against the held book of {declared} but this run names "
            f"{carry_from}; the slot would not open with the book it was sized against",
            payload=payload, carry_from=carry_from, received_at=received_at)
    carry_slot = carry_from or declared
    carried = None
    if carry_slot:
        # The opening book comes from the previous slot's committed result and ledger, never from a
        # recomputed forecast; a slot that cannot be sourced is refused here, before the store exists.
        try:
            carried = settled_book(root.parent / carry_slot, slot=payload.get("slot"),
                                   carry_from=carry_slot, scope=scope)
        except PilotCarryRefused as refused:
            return carry_refusal(refused.reason, refused.detail, payload=payload,
                                 carry_from=carry_slot, received_at=received_at)
        opening = carried["opening_quanta"][QUOTE.asset]
        opening_base = carried["opening_quanta"][BASE.asset]
    else:
        opening = QUOTE.quanta(_price(payload["opening_cash"]))
        opening_base = 0
    fee = Decimal(str(payload["taker_fee_rate"]))
    if not fee.is_finite() or not 0 <= fee < 1:
        raise ValueError("taker fee must be a whole fraction from zero to less than one")
    mark = _price(payload["mark"])
    bid = _price(payload["bid"])
    depth = _price(payload["bid_qty"])
    frame_id = delivery_digest(payload)
    instrument = payload.get("instrument", f"{SCOPE.venue_id}:BTCUSDT")
    fee_mode = venue_fee_mode(venue, quote_asset=QUOTE.asset)
    rules = VenueInstrumentRules(venue, instrument, BASE.asset, QUOTE.asset,
                                 BASE.atomic_exponent, QUOTE.atomic_exponent, 1, Decimal("0.01"),
                                 1, None, Decimal(1), None, None, None, fee_mode, None, None, fee, fee, False, 2)
    risk_marks = {BASE.asset: Fraction(mark)}
    policy = SpotGrossRiskPolicy(QUOTE.asset, risk_marks, Fraction(1), illustrative_spot_stresses(risk_marks, QUOTE.asset))
    root.mkdir(parents=True, exist_ok=True)
    store = FinancialStore(root / "ledger.sqlite3")
    pilot = PaperPilot(store, scope)
    # A flat slot posts the same single quote leg it always did; a carried slot posts the quote and
    # base legs of the book it opens with, so the opening balance *is* the carried book.
    postings: tuple = ()
    for scale, quanta in ((QUOTE, opening), (BASE, opening_base)):
        if quanta:
            postings += opening_balance_postings(scale, quanta)
    store.commit_transaction(AccountingTransaction(
        scope, "opening:" + frame_id, "OPENING", postings, origin_frame_id=frame_id,
    ), committed_at=at)
    balance = {BASE.asset: opening_base, QUOTE.asset: opening}
    remaining_depth: dict = {}
    orders = ([_expired(raw) for raw in payload["orders"]] if stale_quote else
              [_order(pilot, raw, rules, policy, balance, frame_id, i, at, scope, fill_policy, remaining_depth)
               for i, raw in enumerate(payload["orders"])])
    quote_fees = sum(row.get("fee_quote_quanta", 0) for row in orders)
    base_fees = sum(row.get("fee_base_quanta", 0) for row in orders)
    snapshot = FinancialStore.scope_snapshot(store.path, scope)
    holdings = pilot.holdings()
    actual = {asset: holdings[asset].settled_quanta if asset in holdings else 0 for asset in balance}
    posted_quote = _posted_fees(snapshot, QUOTE)
    posted_base = _posted_fees(snapshot, BASE)
    # Per-asset, exact: base quanta and quote quanta are different units, so each is compared only
    # against the expense the journal posted in the same asset.
    if (actual != balance or posted_quote != quote_fees or posted_base != base_fees
            or any(item.reserved_quanta or item.in_transit_quanta for item in holdings.values())):
        raise ValueError("paper fills, balances or fees did not reconcile to the journal")
    nav = QUOTE.amount(balance[QUOTE.asset]) + BASE.amount(balance[BASE.asset]) * mark
    statement = pilot.statement(as_of=at, marks={BASE.asset: MarkObservation(BASE.asset, at, mark,
                                bid=bid, bid_depth=depth)}, posted_fees_quote=QUOTE.amount(posted_quote),
                                journal_nav_quote=nav, liquidation_fee_bps=fee * 10_000)
    generation = {"owner": "PAPER", "source": "PILOT_RECEIPT", "as_of": at.isoformat(),
                  "books": {"BTCUSDT": {"bid": str(bid), "ask": None, "qualified": True}},
                  "fill_policy": fill_policy.record(), "fill_policy_sha256": fill_policy.policy_id}
    result = {"status": "RECONCILED", "slot": payload["slot"], "frame_id": frame_id,
              "fill_policy_sha256": fill_policy.policy_id,
              "quote_age_seconds": (received_at - at).total_seconds(),
              "input_identity": input_identity(payload, received_at),
              "fees": _fee_valuation(posted_quote, posted_base, mark),
              "generation": generation, "orders": orders, "statement": statement.record()}
    if carried is not None:
        # Which slot was carried, where its book was read from and the opening book it produced. Only
        # a carried slot carries this block, so a flat slot's result stays exactly what it was.
        result["carry"] = {**carried, "opening_transaction": "opening:" + frame_id,
                           "payload_opening_cash_not_used": payload.get("opening_cash")}
    return result


def _posted_fees(snapshot, scale: AssetScaleSpec) -> int:
    """Fees the journal charged in one asset. Called once per asset so no two units are ever added."""
    return sum(quanta for account, quanta in snapshot.balances
               if account.scale == scale and account.account_class == AccountClass.EXPENSE_FEE)


def _fee_valuation(posted_quote: int, posted_base: int, mark: Decimal) -> dict:
    """A complete fee figure in one asset, without redefining `PaperPilot.statement(...)`.

    `statement["posted_fees_quote"]` stays exactly what it is: the quote `EXPENSE_FEE` total. On a
    venue whose contract debits a BUY fee in base (Wallex, `fee_mode="received"`) that single number
    under-reports what the receipt cost, so the base leg is reported next to it in its own units and
    valued here at the receipt's own mark.

    Rounding rule: the base fee is worth `posted_fees_base_quanta / 10**BASE.atomic_exponent * mark`
    quote units, and that product is rounded **up** (ceiling) to the quote asset's smallest quantum,
    1e-6 USDT (`QUOTE.atomic_exponent`). Ceiling, because every fee this pilot charges is already
    ceiling-rounded to the debited asset's quantum per fill (`ceil_fraction` in `_order`): a cost
    figure that rounded down would claim a fee smaller than one the ledger actually posted. The
    overstatement is bounded by one quote quantum (0.000001 USDT), four orders of magnitude below
    `build_statement`'s 1e-2 reconciliation tolerance, and the result is exactly representable in
    quote quanta, so `posted_fees_total_quote` is a string with no lost digits.

    Why the mark and not a fill price: the mark is the only price the receipt carries for the base
    asset when the fee is taken, and it is the same observation `nav_marked` uses, so the fee and the
    valuation of the holding it was taken from agree. It is required (`_price(payload["mark"])`
    rejects a missing, non-finite or non-positive mark), so no case here needs a refused valuation;
    the base quanta are exposed unvalued as well, so a reader holding a better price never has to use
    this one.
    """
    base_value_quanta = ceil_fraction(
        Fraction(posted_base) * Fraction(mark) * Fraction(10**QUOTE.atomic_exponent, 10**BASE.atomic_exponent))
    return {
        "posted_fees_quote": str(QUOTE.amount(posted_quote)),
        "posted_fees_base_quanta": posted_base,
        "posted_fees_base_asset": BASE.asset,
        "posted_fees_base_quote_quanta": base_value_quanta,
        "posted_fees_total_quote": str(QUOTE.amount(posted_quote + base_value_quanta)),
        "valuation_mark_quote": str(mark),
        "valuation_rule": FEE_VALUATION_RULE,
    }


def _demo(slot, at):
    return {"slot": slot, "observed_at": at.isoformat(), "symbol": "BTCUSDT", "opening_cash": "1000",
            "taker_fee_rate": "0.001", "mark": "110", "bid": "108", "bid_qty": "3", "orders": [
                {"side": "BUY", "bid": "99.99", "ask": "100", "quantity": "3", "bid_qty": "2", "ask_qty": "2"},
                {"side": "SELL", "bid": "110", "ask": "110.01", "quantity": "1", "bid_qty": "1", "ask_qty": "1"},
            ]}


def store_slot_result(root: Path, slot: str, result: dict) -> dict:
    """Store one durable result per slot under the shared `{slot: result}` envelope.

    Plan task C2. Every entry point has to leave a result the CLI can resume and the desk can read.
    Before this the receipt builder wrote a bare payload here while the CLI wrote the envelope and
    also published `latest.json`, so a slot produced by the builder was invisible to both.
    """
    stored, _ = JobResults(root / "result.json").deliver(slot, lambda: result)
    return stored


def publish_latest(cohort: Path, slot: str, result: dict) -> dict:
    """Publish the most recent slot, never letting an older slot overwrite a newer one."""
    latest = cohort / "latest.json"
    with journal_lock(latest):
        prior = strict_loads(latest.read_text(encoding="utf-8")) if latest.is_file() else {}
        published = {**result, "slot": slot}
        if prior != published and prior.get("slot", "") <= slot:
            write_json_atomic(latest, published)
            return published
        return prior


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--slot", type=date.fromisoformat)
    parser.add_argument("--cutoff-minutes", type=int, default=10, choices=range(1, 61), metavar="1..60")
    parser.add_argument("--demo", action="store_true", help="use a synthetic receipt and a separate ledger")
    parser.add_argument("--fill-policy", choices=SCENARIOS, default=None,
                        help="fill scenario; the real job defaults to EXECUTABLE_BID_ASK, --demo to DETERMINISTIC_FIXTURE")
    parser.add_argument("--max-quote-age-s", type=int, default=120, metavar="N",
                        help="a quote older than this expires the slot under the executable scenario")
    parser.add_argument("--expect-configuration-hash", default=None, metavar="HASH",
                        help="refuse a receipt produced against a different configuration identity")
    parser.add_argument("--expect-engine-digest", default=None, metavar="HASH",
                        help="refuse a receipt produced by a different engine build")
    parser.add_argument("--carry-from", default=None, metavar="SLOT",
                        help="open this slot from the settled book of the slot immediately before it "
                             "(read from that slot's committed result and ledger) instead of from "
                             "--opening-cash/flat; absent, the slot starts flat as before")
    opts = parser.parse_args(argv)
    fill_policy = FillPolicy(
        scenario=opts.fill_policy or (DETERMINISTIC_FIXTURE if opts.demo else EXECUTABLE_BID_ASK),
        max_quote_age_s=opts.max_quote_age_s,
    )
    expected_identity = {field: value for field, value in (
        ("configuration_hash", opts.expect_configuration_hash),
        ("engine_digest", opts.expect_engine_digest),
    ) if value}
    # The carry decision is passed only when it was actually made: an un-flagged run calls
    # `run_receipt` with exactly the arguments it always has.
    receipt_args = {"fill_policy": fill_policy, "expected_identity": expected_identity}
    if opts.carry_from:
        receipt_args["carry_from"] = opts.carry_from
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
            return run_receipt(root, saved["payload"], parse_ts(saved["received_at"]), **receipt_args)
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
        # Identity before the slot window and before `accepted.json`: a receipt produced against another
        # configuration (or against none) is refused here, so it is never frozen as this slot's accepted
        # input and never reaches the store. The named refusal is returned as the slot's result.
        refusal = identity_refusal(payload, accepted_at, expected_identity)
        if refusal is not None:
            return refusal
        observed_at = parse_ts(payload["observed_at"])
        if not start <= observed_at <= accepted_at:
            raise ValueError("the receipt's observation must belong to this UTC slot and precede its receipt")
        write_json_atomic(accepted_path, {"payload": payload, "received_at": accepted_at.isoformat()})
        return run_receipt(root, payload, accepted_at, **receipt_args)

    try:
        result, _ = JobResults(root / "result.json").deliver(slot, run)
    except PilotInputBlocked as exc:
        print(json.dumps(exc.outcome.record(), indent=2))
        return 1
    publish_latest(cohort, slot, result)
    print(json.dumps(result, indent=2))
    return 0 if result.get("status", result.get("state")) in {"RECONCILED", "MISSED"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
