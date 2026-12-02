"""Availability-checked, streaming technical features for finalized bars."""

from datetime import datetime
from typing import Protocol

from .bars import Bar
from .technical_features import TechnicalFeatures


class StreamingFeatureProtocol(Protocol):
    def update(self, bar: Bar, *, as_of: datetime) -> dict:
        """Advance only on information visible by the supplied decision clock."""
        ...


class StreamingTechnicalFeatures:
    def __init__(self, *, reset_on_gap=False):
        self.reset_on_gap = reset_on_gap
        self.previous = None
        self.state = TechnicalFeatures()
        self.as_of = None

    def update(self, bar: Bar, *, as_of: datetime) -> dict:
        if (bar.forming or not bar.start < bar.end <= bar.avail <= as_of
                or (self.as_of is not None and as_of < self.as_of)):
            raise ValueError("closed bar must be available by a nondecreasing decision clock")
        if not bar.low <= bar.open <= bar.high:
            raise ValueError("bar open is outside its observed range")
        previous = self.previous
        next_state = self.state
        if previous is not None:
            if ((previous.symbol, previous.spec) != (bar.symbol, bar.spec) or bar.start < previous.end
                    or bar.avail < previous.avail):
                raise ValueError("feature stream changed market, resolution, or chronological order")
            if previous.end != bar.start:
                if not self.reset_on_gap:
                    raise ValueError("indicators require contiguous closed bars")
                next_state = TechnicalFeatures()
        values = next_state.update(bar.close, high=bar.high, low=bar.low)
        self.state, self.previous, self.as_of = next_state, bar, as_of
        return values
