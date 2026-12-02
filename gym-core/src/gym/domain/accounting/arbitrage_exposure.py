"""Measure scoped arbitrage exposure from confirmed economic fill changes."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from fractions import Fraction

ARBITRAGE_HEDGE_BREACH = "ARBITRAGE_HEDGE_BREACH"


@dataclass(frozen=True, slots=True)
class ArbitrageFillDelta:
    known_at: datetime
    scope: tuple[str, str, str]
    changes: tuple[tuple[str, Fraction], ...]


@dataclass(frozen=True, slots=True)
class ArbitrageHedgeBreach:
    reason: str
    due_at: datetime
    notional_quote: Fraction


@dataclass(frozen=True, slots=True)
class ArbitrageExposure:
    notional_quote: Fraction
    opened_at: datetime | None
    deadline: datetime | None
    breach: ArbitrageHedgeBreach | None
    open_scopes: tuple[tuple[str, str, str], ...] = ()


def _notional(inventory, reporting_asset, marks):
    positive = negative = Fraction()
    for amounts in inventory.values():
        # A completed local conversion has only realized reporting cash P&L.
        if not any(
            amount for asset, amount in amounts.items() if asset != reporting_asset
        ):
            continue
        for asset, amount in amounts.items():
            value = amount * marks[asset]
            if value >= 0:
                positive += value
            else:
                negative -= value
    return max(positive, negative)


def measure_arbitrage_exposure(
    fills, *, at, reporting_asset, marks, max_seconds, max_notional
):
    inventory = defaultdict(lambda: defaultdict(Fraction))
    exposure = Fraction()
    opened = deadline = breach = last = None
    duration = timedelta(seconds=max_seconds)
    for fill in fills:
        # A historical source timestamp cannot rewind the receipt-ordered journal.
        known = max(last, fill.known_at) if last is not None else fill.known_at
        if known > at:
            raise ValueError("arbitrage risk clock precedes confirmed route evidence")
        if breach is None and deadline is not None and known >= deadline:
            breach = ArbitrageHedgeBreach("UNHEDGED_TIME_LIMIT", deadline, exposure)
        last = known
        for asset, delta in fill.changes:
            inventory[fill.scope][asset] += delta
        exposure = _notional(inventory, reporting_asset, marks)
        if exposure:
            if opened is None:
                opened, deadline = known, known + duration
            if breach is None and exposure > max_notional:
                breach = ArbitrageHedgeBreach(
                    "UNHEDGED_NOTIONAL_LIMIT", known, exposure
                )
        else:
            opened = deadline = None
    if breach is None and deadline is not None and at >= deadline:
        breach = ArbitrageHedgeBreach("UNHEDGED_TIME_LIMIT", deadline, exposure)
    open_scopes = tuple(
        sorted(
            scope
            for scope, amounts in inventory.items()
            if any(
                amount for asset, amount in amounts.items() if asset != reporting_asset
            )
        )
    )
    return ArbitrageExposure(exposure, opened, deadline, breach, open_scopes)
