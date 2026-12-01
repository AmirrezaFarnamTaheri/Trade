"""Exact independent-fill bounds for simulated risk admission."""

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from types import MappingProxyType

_ZERO = Fraction(0)
STRESS_SCENARIOS = frozenset({
    "CRASH_GAP", "BOOK_VANISH", "STABLECOIN_DEPEG", "GOLD_DEPEG",
    "WITHDRAWAL_FREEZE", "FUNDING_SPIKE", "BORROW_SPIKE",
})


def _exact(values):
    clean = {}
    for key, value in values.items():
        if type(key) is not str or not key or type(value) not in (int, Fraction):
            raise ValueError("risk inputs require named exact rational coordinates")
        clean[key] = Fraction(value)
    return MappingProxyType(clean)


@dataclass(frozen=True, slots=True)
class LinearForm:
    terms: Mapping[str, Fraction]
    constant: Fraction = _ZERO

    def __post_init__(self):
        object.__setattr__(self, "terms", _exact(self.terms))
        if type(self.constant) not in (int, Fraction):
            raise ValueError("risk form constant requires an exact rational")

    def evaluate(self, state):
        return self.constant + self.delta(state)

    def delta(self, effect):
        return sum((coefficient * effect.get(key, _ZERO) for key, coefficient in self.terms.items()), _ZERO)


@dataclass(frozen=True, slots=True)
class RiskLimit:
    name: str
    numerator: LinearForm
    cap: Fraction
    denominator: LinearForm | None = None
    custody: bool = False

    def __post_init__(self):
        if not self.name or type(self.cap) not in (int, Fraction):
            raise ValueError("risk limits require a named exact cap")

    def margin(self, state, fills=(), *, force=()):
        base_num = self.numerator.evaluate(state) + sum(self.numerator.delta(effect) for effect in force)
        if self.denominator is None:
            return base_num - self.cap + sum(max(_ZERO, self.numerator.delta(effect)) for effect in fills)
        base_den = self.denominator.evaluate(state) + sum(self.denominator.delta(effect) for effect in force)
        least_den = base_den + sum(min(_ZERO, self.denominator.delta(effect)) for effect in fills)
        if least_den <= 0:
            raise ValueError(f"{self.name} denominator may become nonpositive")
        pairs = tuple((self.numerator.delta(effect), self.denominator.delta(effect)) for effect in fills)
        return _worst_ratio(base_num, base_den, pairs) - self.cap


def _worst_ratio(numerator, denominator, fill_deltas):
    # At a candidate ratio r, the maximizing corner includes exactly fills
    # with positive dN - r*dD. This exact iteration ascends to a finite corner optimum.
    ratio = numerator / denominator
    while True:
        active = tuple((dn, dd) for dn, dd in fill_deltas if dn - ratio * dd > 0)
        revised = (numerator + sum(dn for dn, _ in active)) / (denominator + sum(dd for _, dd in active))
        if revised == ratio:
            return ratio
        ratio = revised


@dataclass(frozen=True, slots=True)
class StressScenario:
    name: str
    multipliers: Mapping[str, Fraction]

    def __post_init__(self):
        object.__setattr__(self, "multipliers", _exact(self.multipliers))
        if self.name not in STRESS_SCENARIOS or not self.multipliers:
            raise ValueError("supported economic stress with explicit shock parameters required")

    def transform(self, state):
        return {key: value * self.multipliers.get(key, Fraction(1)) for key, value in state.items()}


@dataclass(frozen=True, slots=True)
class RiskBound:
    scenario: str
    name: str
    previous: Fraction
    worst: Fraction
    completed: Fraction
    custody: bool


@dataclass(frozen=True, slots=True)
class RiskReport:
    allowed: bool
    reason: str
    bounds: tuple[RiskBound, ...]


def _scenario_bounds(name, state, working, proposed, limits):
    return [RiskBound(name, limit.name,
                      limit.margin(state, working),
                      limit.margin(state, working + proposed),
                      limit.margin(state, working, force=proposed), limit.custody)
            for limit in limits]


def verify_risk_envelope(state, working, proposed, limits, stresses, *, disposition):
    """Independent fractional fills span a box. A ratio cap becomes linear when its denominator stays positive."""
    if (len(stresses) != len(STRESS_SCENARIOS)
            or {stress.name for stress in stresses} != STRESS_SCENARIOS or not limits):
        raise ValueError("both risk layers require limits and all seven stress scenarios")
    state = _exact(state)
    working, proposed = tuple(map(_exact, working)), tuple(map(_exact, proposed))
    bounds = _scenario_bounds("HARD", state, working, proposed, limits)
    for stress in sorted(stresses, key=lambda scenario: scenario.name):
        bounds.extend(_scenario_bounds(
            stress.name, stress.transform(state), tuple(map(stress.transform, working)),
            tuple(map(stress.transform, proposed)), limits,
        ))
    evidence = tuple(bounds)
    if all(row.worst <= 0 for row in bounds):
        return RiskReport(True, "WITHIN_LIMITS", evidence)
    if disposition in {"SELL", "REDUCE_ONLY"} and proposed and _reduces_every_breach(bounds):
        return RiskReport(True, "MONOTONE_BREACH_REDUCTION", evidence)
    return RiskReport(False, "RISK_LIMIT_BREACH", evidence)


def _reduces_every_breach(bounds):
    for bound in bounds:
        if bound.previous <= 0:
            if bound.worst > 0:
                return False
        elif bound.custody or bound.worst > bound.previous or bound.completed >= bound.previous:
            return False
    return True
