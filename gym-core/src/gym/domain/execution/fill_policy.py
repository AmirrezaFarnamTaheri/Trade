"""The declared fill scenario for paper orders (plan task C1).

C1 requires three fill adapters — historical next-open, executable bid/ask with displayed size, and a
deterministic fixture — plus a policy difference that is *visible in the run inputs and digest*. Before
this module the pilot had exactly one implicit behaviour: cross at the far side of the top of book,
split the quantity into two halves, and never say any of that in the output. Two runs with different
assumptions were indistinguishable.

Only the declarations live here; the adapters themselves stay with their callers.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from ..strategy import digest

#: Cross the far side of the stored top, capped by the displayed size. The pilot's live scenario.
EXECUTABLE_BID_ASK = "EXECUTABLE_BID_ASK_DISPLAYED_SIZE"
#: Fill at the next bar's open. The historical replay scenario.
HISTORICAL_NEXT_OPEN = "HISTORICAL_NEXT_OPEN"
#: Fill exactly as the fixture says, with no market check. Deterministic tests only.
DETERMINISTIC_FIXTURE = "DETERMINISTIC_FIXTURE"

SCENARIOS = (EXECUTABLE_BID_ASK, HISTORICAL_NEXT_OPEN, DETERMINISTIC_FIXTURE)

#: Split the admitted quantity into two committed fills, the smaller half first.
SPLIT_TWO_HALVES = "SPLIT_TWO_HALVES"
#: One committed fill for the whole admitted quantity.
SINGLE_FILL = "SINGLE_FILL"

PARTIAL_FILL_RULES = (SPLIT_TWO_HALVES, SINGLE_FILL)


@dataclass(frozen=True, slots=True)
class FillPolicy:
    """The declared fill scenario, the quote-age budget and the partial-fill rule."""

    scenario: str = DETERMINISTIC_FIXTURE
    max_quote_age_s: int = 120
    partial_fill: str = SPLIT_TWO_HALVES

    def __post_init__(self) -> None:
        if self.scenario not in SCENARIOS:
            raise ValueError(f"unknown fill scenario {self.scenario!r}")
        if self.partial_fill not in PARTIAL_FILL_RULES:
            raise ValueError(f"unknown partial-fill rule {self.partial_fill!r}")
        if type(self.max_quote_age_s) is not int or self.max_quote_age_s < 0:
            raise ValueError("max_quote_age_s must be a nonnegative integer")

    def record(self) -> dict:
        """Journal-ready description, identical for identical policies."""
        return asdict(self)

    @property
    def policy_id(self) -> str:
        return digest(self.record())


DEFAULT_FILL_POLICY = FillPolicy()
