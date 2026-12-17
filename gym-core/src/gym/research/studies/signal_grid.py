"""Prospective $250 spot research candidates. Never filter observations or exits."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping

from gym.domain.bars import FEASIBLE_SIGNAL_RESOLUTIONS


def clock_replacements(
    live: Mapping[str, tuple[float, ...]],
    history: Mapping[str, tuple[float, ...]],
) -> dict[str, str]:
    """Require the same witness in both panels, ranking all six dimensions higher first."""

    def wins(panel: Mapping[str, tuple[float, ...]], a: str, b: str) -> bool:
        x, y = panel.get(a, ()), panel.get(b, ())
        return (
            len(x) == len(y) == 6
            and all(map(math.isfinite, x + y))
            and x != y
            and all(i >= j for i, j in zip(x, y, strict=True))
        )

    clocks = FEASIBLE_SIGNAL_RESOLUTIONS
    winners = {
        b: [a for a in clocks if wins(live, a, b) and wins(history, a, b)]
        for b in clocks
    }
    # Coordinate-wise dominance is transitive, so a maximal witness exists.
    return {
        b: next(a for a in choices if not winners[a])
        for b, choices in winners.items()
        if choices
    }


def signal_grid(
    candidates: Iterable[tuple[str, str]],
    market_cuts: Mapping[tuple[str, str], str],
    clock_cuts: Mapping[tuple[str, str], Mapping[str, str]],
) -> dict[tuple[str, str], tuple[str, ...]]:
    """Only for new $250 spot research trials, before venue eligibility checks."""
    pairs = set(candidates)
    for (venue, symbol), replacement in market_cuts.items():
        if (venue, symbol) not in pairs or (
            venue,
            replacement,
        ) not in pairs - market_cuts.keys():
            raise ValueError("Missing or removed market replacement")
        if symbol.endswith("TMN") != replacement.endswith("TMN"):
            raise ValueError("Mismatched quote currency")
    for pair, cuts in clock_cuts.items():
        if pair not in pairs or not set(cuts).issubset(FEASIBLE_SIGNAL_RESOLUTIONS):
            raise ValueError("Unknown clock candidate")
        if not set(cuts.values()).issubset(
            set(FEASIBLE_SIGNAL_RESOLUTIONS) - cuts.keys()
        ):
            raise ValueError("Missing or removed clock replacement")
    return {
        (venue, symbol): tuple(
            c
            for c in FEASIBLE_SIGNAL_RESOLUTIONS
            if c not in clock_cuts.get((venue, symbol), {})
        )
        for venue, symbol in sorted(pairs)
        if (venue, symbol) not in market_cuts
    }
