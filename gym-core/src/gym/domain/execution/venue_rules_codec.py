"""Exact JSON representation of the venue rules used by spot feasibility."""

from dataclasses import asdict
from dataclasses import fields as dataclass_fields
from decimal import Decimal

from ..market_models import decimal, fields
from .feasibility import VenueInstrumentRules

_DECIMALS = ("price_tick", "min_notional_quote", "max_notional_quote", "price_band_low", "price_band_high",
             "maker_fee_rate", "taker_fee_rate")


def venue_rules_body(rules):
    body = asdict(rules)
    for key in _DECIMALS:
        amount = body[key]
        if amount is None:
            continue
        if type(amount) is not Decimal or not amount.is_finite():
            raise ValueError(f"venue rule {key} must be a finite Decimal")
        body[key] = format(amount, "f")
    return body


def venue_rules_from_body(value):
    fields(value, " ".join(field.name for field in dataclass_fields(VenueInstrumentRules)))
    parsed = dict(value)
    for key in _DECIMALS:
        amount = parsed[key]
        if amount is None and key in ("max_notional_quote", "price_band_low", "price_band_high"):
            continue
        if key == "maker_fee_rate" and type(amount) is str and amount.startswith("-"):
            parsed[key] = -decimal(amount[1:], key)
        else:
            parsed[key] = decimal(amount, key)
    return VenueInstrumentRules(**parsed)
