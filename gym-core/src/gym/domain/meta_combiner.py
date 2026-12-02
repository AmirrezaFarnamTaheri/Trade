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
        for name, moment in self._moments.items():
            moment.mass *= decay
            moment.first *= decay
            moment.second *= decay
            if name in realized_returns:
                value = realized_returns[name]
                moment.mass += 1
                moment.first += value
                moment.second += value * value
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
        weights = dict.fromkeys(score, self._floor)
        remaining = min(Fraction(1), len(weights) * self._cap) - sum(weights.values())
        unfilled = dict(score)
        room = self._cap - self._floor
        while remaining:
            total = sum(unfilled.values())
            shares = {name: remaining * value / total for name, value in unfilled.items()}
            capped = [name for name, value in shares.items() if value > room]
            if not capped:
                weights.update((name, weight + self._floor) for name, weight in shares.items())
                break
            for name in capped:
                del unfilled[name]
                weights[name] = self._cap
                remaining -= room
        return weights
