"""Decayed, shrunk sleeve allocation with an explicit abstention reserve."""

from collections.abc import Mapping, Set
from dataclasses import dataclass
from fractions import Fraction
from math import exp, isfinite, sqrt


@dataclass(slots=True)
class _Moments:
    mass: float = 0.0
    first: float = 0.0
    second: float = 0.0


def bounded_proportional_allocation(
    scores: Mapping[str, Fraction], *, floor: Fraction, cap: Fraction,
) -> dict[str, Fraction]:
    """Allocate one exact budget, leaving unavoidable cap headroom in cash.

    Scores may originate in a statistical estimate, but normalization and bound
    projection use rationals throughout. Independent rounded shares do not
    conserve a budget, even when each looks individually reasonable.
    """
    if not isinstance(floor, Fraction) or not isinstance(cap, Fraction):
        raise ValueError("exact Fraction weight bounds required")
    if not 0 <= floor <= cap <= 1 or floor * len(scores) > 1:
        raise ValueError("weight floors and caps are infeasible")
    if any(not isinstance(value, Fraction) or value < 0 for value in scores.values()):
        raise ValueError("nonnegative exact scores required")
    weights = dict.fromkeys(sorted(scores), floor)
    remaining = min(Fraction(1), len(weights) * cap) - sum(weights.values())
    unfilled = {name: scores[name] for name in weights}
    room = cap - floor
    while remaining > 0 and unfilled:
        total = sum(unfilled.values())
        shares = {
            name: remaining * value / total if total else remaining / len(unfilled)
            for name, value in unfilled.items()
        }
        capped = [name for name, value in shares.items() if value > room]
        if not capped:
            weights.update((name, floor + value) for name, value in shares.items())
            break
        for name in capped:
            del unfilled[name]
            weights[name] = cap
            remaining -= room
    return weights


class DecayedShrinkageCombiner:
    """Use realized returns only. Missing or unqualified sleeves keep their share in cash."""

    def __init__(
        self, sleeves: tuple[str, ...], *, half_life: float,
        min_weight: Fraction, max_weight: Fraction, prior_mass: float = 10.0,
    ) -> None:
        if not sleeves or len(set(sleeves)) != len(sleeves) or any(not sleeve for sleeve in sleeves):
            raise ValueError("unique named sleeves required")
        if not isfinite(half_life) or half_life <= 0 or not isfinite(prior_mass) or prior_mass <= 0:
            raise ValueError("positive finite half life and prior mass required")
        if not isinstance(min_weight, Fraction) or not isinstance(max_weight, Fraction):
            raise ValueError("exact Fraction weight bounds required")
        if not 0 <= min_weight <= max_weight <= 1 or min_weight * len(sleeves) > 1:
            raise ValueError("weight floors and caps are infeasible")
        self._moments = {name: _Moments() for name in sorted(sleeves)}
        self._half_life = half_life
        self._prior = prior_mass
        self._floor, self._cap = min_weight, max_weight
        self._sequence: int | None = None

    def update(self, sequence: int, realized_returns: Mapping[str, float]) -> None:
        """Advance a strictly ordered observation clock, even if some sleeves lack outcomes."""
        previous = self._sequence
        if type(sequence) is not int or sequence < 0 or (previous is not None and sequence <= previous):
            raise ValueError("realized outcomes must advance the observation clock")
        if realized_returns.keys() - self._moments.keys() or any(
            not isfinite(value) or not isfinite(value * value) for value in realized_returns.values()
        ):
            raise ValueError("invalid realized sleeve return")
        decay = 0.5 ** ((sequence - previous) / self._half_life) if previous is not None else 0.0
        # Stage the entire observation before publishing any moments or the clock.
        updated = {}
        for name, prior in self._moments.items():
            moment = _Moments(prior.mass * decay, prior.first * decay, prior.second * decay)
            if name in realized_returns:
                value = realized_returns[name]
                moment.mass += 1
                moment.first += value
                moment.second += value * value
            if not all(isfinite(value) for value in (moment.mass, moment.first, moment.second)):
                raise ValueError("nonfinite accumulated sleeve moments")
            updated[name] = moment
        self._moments = updated
        self._sequence = sequence

    def weights(self, *, qualified: Set[str], available: Set[str]) -> tuple[dict[str, Fraction], Fraction]:
        if (qualified | available) - self._moments.keys():
            raise ValueError("unknown sleeve")
        score = {
            name: self._score(moment) if name in qualified else Fraction(1)
            for name, moment in self._moments.items()
        }
        active = qualified & available
        allocated = self._bounded_allocation(score)
        weights = {name: allocated[name] if name in active else Fraction(0) for name in score}
        return weights, Fraction(1) - sum(weights.values())

    def _score(self, moment: _Moments) -> Fraction:
        mass = moment.mass + self._prior
        mean = moment.first / mass
        variance = max(1e-12, moment.second / mass - mean**2)
        return Fraction(str(exp(max(-2.0, min(2.0, mean / sqrt(variance))))))

    def _bounded_allocation(self, score: dict[str, Fraction]) -> dict[str, Fraction]:
        return bounded_proportional_allocation(score, floor=self._floor, cap=self._cap)
