"""Explicit opening lots for bounded spot research; no purchase is inferred."""

import re
from decimal import Decimal, localcontext

from .decision_contracts import identifier
from .decision_workflow import amount
from .market_models import fields, instant


def validate_opening_inventory(value, start):
    """Require exact quantities and declared entry basis known by the opening cutoff."""
    if type(value) is not dict or len(value) > 20:
        raise ValueError("opening inventory requires at most twenty named base assets")
    for asset, row in value.items():
        if type(asset) is not str or re.fullmatch(r"[A-Z0-9]{2,24}", asset) is None:
            raise ValueError("opening inventory requires a named base asset")
        fields(row, "quantity entry_price acquired_at known_at evidence_ref")
        for field in ("quantity", "entry_price"):
            parsed = amount(row[field], "opening " + field, positive=True)
            if parsed.as_tuple().exponent < -18:
                raise ValueError("opening quantities and prices support at most eighteen decimal places")
        if not instant(row["acquired_at"]) <= instant(row["known_at"]) <= start:
            raise ValueError("opening inventory acquisition and evidence must be known by the start")
        identifier(row["evidence_ref"], "opening inventory evidence reference")


def opening_lot(row):
    if row is None:
        return None
    with localcontext() as context:
        context.prec = 80
        cost = Decimal(row["quantity"]) * Decimal(row["entry_price"])
    return {"quantity": row["quantity"], "cost": format(cost, "f"), "opened_at": row["acquired_at"]}
