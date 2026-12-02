"""Decode operator-supplied scenarios for the simulated settlement workflow."""

from decimal import Decimal

from ...domain.accounting.settlement_buy import ContingentBuyPlan
from ...domain.execution.feasibility import (
    FeasibilityBook,
    OrderFeasibilityRequest,
    OrderSide,
    PriceIntentMode,
)
from ...domain.execution.venue_rules_codec import venue_rules_from_body
from ...domain.market_models import decimal, fields, instant
from ...domain.model import BookTop


def decode_queued_buy(value):
    fields(value, "at plan")
    try:
        plan = ContingentBuyPlan.from_body(value["plan"])
    except (TypeError, KeyError, ArithmeticError) as error:
        raise ValueError("invalid contingent buy plan") from error
    if plan.body() != value["plan"]:
        raise ValueError("contingent buy plan must use its canonical JSON form")
    return instant(value["at"]), plan


def decode_market_event(scope, value):
    fields(value, "at known_at instrument_id bid ask bid_qty ask_qty rules_known_at rules third_fee_quote_per_unit")
    at, known = instant(value["at"]), instant(value["known_at"])
    instrument = value["instrument_id"]
    if type(instrument) is not str or not instrument.startswith(scope.venue_id + ":") or not instrument.partition(":")[2]:
        raise ValueError("market event requires an instrument in the account venue")
    if known > at or instant(value["rules_known_at"]) > at:
        raise ValueError("market and instrument facts must already be known")
    rules = venue_rules_from_body(value["rules"])
    if rules.instrument_id != instrument or rules.venue_id != scope.venue_id:
        raise ValueError("market event instrument and rules disagree")
    symbol = instrument.partition(":")[2]
    book = BookTop(symbol, known, decimal(value["bid"], "bid", positive=True), decimal(value["ask"], "ask", positive=True),
                   decimal(value["bid_qty"], "bid quantity"), decimal(value["ask_qty"], "ask quantity"), frozenset())
    fx = value["third_fee_quote_per_unit"]
    template = OrderFeasibilityRequest(
        rules, scope.account_id, OrderSide.BUY, PriceIntentMode.MARKETABLE_LIMIT_BOUNDED, book.ask, Decimal(1),
        FeasibilityBook((), (), 0), 60_000, {}, third_fee_quote_per_unit=decimal(fx, "fee conversion", positive=True)
        if fx is not None else None,
    )
    return at, instrument, book, template
