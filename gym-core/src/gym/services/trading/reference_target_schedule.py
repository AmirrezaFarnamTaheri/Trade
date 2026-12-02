"""Point-in-time normalized target inputs for scheduled simulated replay."""

from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from decimal import Decimal

from ...domain.model import iso
from ...domain.strategy import digest
from ...domain.target_portfolio import NormalizedTargetProblem


@dataclass(frozen=True, slots=True)
class ReferenceTargetVintage:
    effective_at: datetime
    available_at: datetime
    model: NormalizedTargetProblem
    input_sha256: str | None = None

    def __post_init__(self):
        if self.effective_at.utcoffset() is None or self.available_at.utcoffset() is None:
            raise ValueError("reference target vintages require timezone-aware clocks")
        if not isinstance(self.model, NormalizedTargetProblem):
            raise ValueError("reference target vintages require a normalized model")
        object.__setattr__(self, "effective_at", self.effective_at.astimezone(UTC))
        object.__setattr__(self, "available_at", self.available_at.astimezone(UTC))

    def evidence(self):
        evidence = {"effective_at": iso(self.effective_at), "available_at": iso(self.available_at),
                    "model_vintage_sha256": digest(asdict(self))}
        if self.input_sha256 is not None:
            evidence["model_inputs_sha256"] = self.input_sha256
        return evidence


@dataclass(frozen=True, slots=True)
class ReferenceTargetSchedule:
    vintages: tuple[ReferenceTargetVintage, ...]

    def __post_init__(self):
        vintages = tuple(self.vintages)
        if not all(isinstance(row, ReferenceTargetVintage) for row in vintages):
            raise ValueError("reference target schedule requires typed vintages")
        keys = {(row.effective_at, row.available_at) for row in vintages}
        if len(keys) != len(vintages):
            raise ValueError("reference target vintages must have unique clock pairs")
        ordered = tuple(sorted(vintages, key=lambda row: (row.effective_at, row.available_at), reverse=True))
        object.__setattr__(self, "vintages", ordered)

    def select(self, at):
        return next((row for row in self.vintages if max(row.effective_at, row.available_at) <= at), None)


def assemble_reference_target(vintage, snapshot):
    """Revalue the known model against this slot's marked simulated inventory."""
    symbols = {asset.instrument_id.removeprefix("wallex:") for asset in vintage.model.assets}
    held = {symbol for symbol, units in snapshot.holdings.units.items() if units}
    if not (symbols | held) <= snapshot.quotes.keys() or not held <= symbols:
        return None
    marked = {symbol: snapshot.holdings.units.get(symbol, Decimal(0)) * snapshot.quotes[symbol].mark
              for symbol in sorted(symbols)}
    nav = snapshot.holdings.cash + sum(marked.values())
    if nav <= 0:
        return None
    assets = tuple(replace(asset, current_weight=float(marked[asset.instrument_id.removeprefix("wallex:")] / nav))
                   for asset in vintage.model.assets)
    cash = tuple((venue, min(cap, float(snapshot.holdings.cash))) for venue, cap in vintage.model.venue_cash_quote)
    return replace(vintage.model, assets=assets, nav_quote=float(nav), venue_cash_quote=cash)
