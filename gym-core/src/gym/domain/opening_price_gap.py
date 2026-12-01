"""A deterministic downward price gap in the simulated spot replay."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from .model import iso


@dataclass(frozen=True, slots=True)
class OpeningPriceGap:
    at: datetime
    drop_bps: int

    def __post_init__(self):
        if not isinstance(self.at, datetime) or self.at.utcoffset() is None:
            raise ValueError("opening price gap needs an aware decision timestamp")
        if type(self.drop_bps) is not int or not 1 <= self.drop_bps <= 9999:
            raise ValueError("opening price gap must be an integer from 1 to 9999 basis points")

    def applies(self, at):
        return at >= self.at

    def prices(self, opening_prices):
        factor = Decimal(10_000 - self.drop_bps).scaleb(-4)
        return {symbol: price * factor for symbol, price in opening_prices.items()}

    def body(self):
        return {"at": iso(self.at), "drop_bps": self.drop_bps}
