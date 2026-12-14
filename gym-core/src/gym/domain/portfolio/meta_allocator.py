"""Nested-OOS MetaAllocator over qualified specialist return streams (v5.1 §5.2 Stage F)."""

from __future__ import annotations

import math
from collections.abc import Mapping, Set
from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction

from ..meta_combiner import DecayedShrinkageCombiner, bounded_proportional_allocation
from ..model import iso, parse_observation_time


class AllocationParadigm(StrEnum):
    STATIC_EQUAL = "STATIC_EQUAL"
    EQUAL_RISK_CONTRIBUTION = "EQUAL_RISK_CONTRIBUTION"
    BLACK_LITTERMAN_UNCERTAINTY = "BLACK_LITTERMAN_UNCERTAINTY"
    OPPORTUNITY_CONDITIONED = "OPPORTUNITY_CONDITIONED"


def _normalize_windows(windows, count):
    """Normalize declared (start, end, known-at) return windows to exact UTC."""
    if type(windows) is not tuple or len(windows) != count:
        raise ValueError("OOS streams require one window per return")
    normalized = []
    previous_end = horizon = None
    for row in windows:
        if type(row) is not tuple or len(row) != 3:
            raise ValueError("OOS windows require three timestamps")
        start, end, known = map(parse_observation_time, row)
        if not start < end <= known or (previous_end is not None and start < previous_end):
            raise ValueError("OOS windows require ordered nonoverlapping periods and known outcomes")
        if horizon is not None and end - start != horizon:
            raise ValueError("OOS windows require a common return horizon")
        horizon, previous_end = end - start, end
        normalized.append((iso(start), iso(end), iso(known)))
    return tuple(normalized)


@dataclass(frozen=True, slots=True)
class SpecialistStreamRecord:
    engine_id: str
    oos_returns: tuple[float, ...]
    opportunity_score: float = 1.0
    view_confidence: float = 0.5
    oos_windows: tuple[tuple[str, str, str], ...] | None = None

    def __post_init__(self) -> None:
        if not self.engine_id or any(not math.isfinite(r) for r in self.oos_returns):
            raise ValueError("specialist stream requires finite OOS returns")
        if not (0.0 <= self.opportunity_score <= 10.0) or not (0.0 <= self.view_confidence <= 1.0):
            raise ValueError("invalid specialist opportunity or confidence score")
        if self.oos_windows is not None:
            if type(self.oos_returns) is not tuple:
                raise ValueError("timestamped OOS streams require an immutable return tuple")
            object.__setattr__(self, "oos_windows", _normalize_windows(self.oos_windows, len(self.oos_returns)))


@dataclass(frozen=True, slots=True)
class MetaAllocationResult:
    paradigm: AllocationParadigm
    weights: dict[str, Fraction]
    cash_abstention: Fraction
    shrunk_covariance: tuple[tuple[float, ...], ...]
    portfolio_vol_estimate: float
    active_engines: tuple[str, ...]
    # Declared observation clocks checked, not authenticated source evidence.
    oos_as_of: str | None = None
    oos_periods_checked: int = 0


def _oos_cutoff(streams, as_of):
    if as_of is None:
        if any(stream.oos_windows is not None for stream in streams):
            raise ValueError("timestamped streams require an explicit OOS cutoff")
        return None, 0
    cutoff = iso(parse_observation_time(as_of))
    periods = None
    for stream in streams:
        windows = stream.oos_windows
        if not windows:
            raise ValueError("timestamped allocation requires windows for every active stream")
        if any(known > cutoff for _, _, known in windows):
            raise ValueError("OOS outcomes must be available by the cutoff")
        current = tuple((start, end) for start, end, _ in windows)
        if periods is not None and current != periods:
            raise ValueError("active OOS streams require identical return periods")
        periods = current
    return cutoff, len(periods or ())


def _ledoit_wolf_style_covariance(series_list: list[tuple[float, ...]], shrinkage: float = 0.20) -> list[list[float]]:
    k = len(series_list)
    if k == 0:
        return []
    # Callers must supply the same ordered observation window for every active stream.
    n = len(series_list[0])
    if not n or any(len(s) != n for s in series_list):
        raise ValueError("active OOS streams require aligned nonempty observation windows")
    if n < 2:
        return [[0.0001 if i == j else 0.0 for j in range(k)] for i in range(k)]
    means = [sum(s) / n for s in series_list]
    if any(not math.isfinite(mean) for mean in means):
        raise ValueError("nonfinite specialist return mean")
    sample = [[0.0] * k for _ in range(k)]
    for i in range(k):
        for j in range(i, k):
            cov = sum((series_list[i][t] - means[i]) * (series_list[j][t] - means[j]) for t in range(n)) / (n - 1)
            if not math.isfinite(cov):
                raise ValueError("nonfinite specialist covariance")
            sample[i][j] = sample[j][i] = cov
    avg_var = sum(sample[i][i] for i in range(k)) / k
    if not math.isfinite(avg_var):
        raise ValueError("nonfinite specialist average variance")
    avg_var = max(1e-8, avg_var)
    return [
        [
            max(1e-8, (1.0 - shrinkage) * sample[i][j] + shrinkage * avg_var)
            if i == j
            else (1.0 - shrinkage) * sample[i][j]
            for j in range(k)
        ]
        for i in range(k)
    ]


def _erc_weights(cov: list[list[float]], *, iters: int = 80) -> list[float]:
    k = len(cov)
    if k == 0:
        return []
    if k == 1:
        return [1.0]
    w = [1.0 / max(1e-5, math.sqrt(cov[i][i])) for i in range(k)]
    s = sum(w)
    w = [x / s for x in w]
    for _ in range(iters):
        sigma_w = [sum(cov[i][j] * w[j] for j in range(k)) for i in range(k)]
        port_var = sum(w[i] * sigma_w[i] for i in range(k))
        if not math.isfinite(port_var) or any(not math.isfinite(value) for value in sigma_w):
            raise ValueError("nonfinite specialist risk contribution")
        target_rc = max(1e-12, port_var) / k
        next_w = [max(1e-6, w[i] * math.sqrt(target_rc / max(1e-12, w[i] * sigma_w[i]))) for i in range(k)]
        tot = sum(next_w)
        if not math.isfinite(tot):
            raise ValueError("nonfinite specialist risk allocation")
        w = [x / tot for x in next_w]
    return w


class MetaAllocator:
    """Combines qualified OOS specialist streams without touching in-sample curves."""

    def __init__(
        self,
        engines: tuple[str, ...],
        *,
        min_weight: Fraction = Fraction(0),
        max_weight: Fraction = Fraction(1, 2),
        half_life: float = 20.0,
    ) -> None:
        self._engines = tuple(sorted(engines))
        self._combiner = DecayedShrinkageCombiner(
            self._engines,
            half_life=half_life,
            min_weight=min_weight,
            max_weight=max_weight,
        )
        self._min_w = min_weight
        self._max_w = max_weight
        self._combiner_updated = False
        self._combiner_known_at: str | None = None

    def step_combiner(self, sequence: int, realized_oos_returns: Mapping[str, float], *, known_at: str | None = None) -> None:
        known = None if known_at is None else iso(parse_observation_time(known_at))
        if self._combiner_updated:
            previous = self._combiner_known_at
            if (known is None) != (previous is None):
                raise ValueError("cannot mix timed and untimed combiner observations")
            if known is not None and known < previous:
                raise ValueError("combiner availability must be nondecreasing")
        self._combiner.update(sequence, realized_oos_returns)
        self._combiner_updated, self._combiner_known_at = True, known

    def _check_combiner_cutoff(self, cutoff):
        if not self._combiner_updated:
            return
        known = self._combiner_known_at
        if cutoff is None:
            if known is not None:
                raise ValueError("timed combiner observations require an explicit OOS cutoff")
        elif known is None or known > cutoff:
            raise ValueError("combiner observations must have declared availability by the cutoff")

    def allocate(
        self,
        *,
        streams: tuple[SpecialistStreamRecord, ...],
        qualified_engines: Set[str],
        available_engines: Set[str],
        paradigm: AllocationParadigm = AllocationParadigm.EQUAL_RISK_CONTRIBUTION,
        as_of: str | None = None,
    ) -> MetaAllocationResult:
        try:
            paradigm = AllocationParadigm(paradigm)
        except ValueError as error:
            raise ValueError("unknown specialist allocation paradigm") from error
        by_id = {s.engine_id: s for s in streams}
        if len(by_id) != len(streams):
            raise ValueError("specialist streams require distinct engine identities")
        qualified, available = set(qualified_engines), set(available_engines)
        if (by_id.keys() | qualified | available) - set(self._engines):
            raise ValueError("unknown specialist engine in streams or admission scope")
        active = tuple(sorted(qualified & available & set(by_id)))
        cutoff, checked = _oos_cutoff([by_id[eid] for eid in active], as_of)
        if not active:
            zeros = dict.fromkeys(self._engines, Fraction(0))
            return MetaAllocationResult(paradigm, zeros, Fraction(1), (), 0.0, (), cutoff, checked)
        if paradigm == AllocationParadigm.OPPORTUNITY_CONDITIONED:
            self._check_combiner_cutoff(cutoff)

        cov = _ledoit_wolf_style_covariance([by_id[eid].oos_returns for eid in active])
        raw_map = self._raw_weights_for_paradigm(active, by_id, cov, paradigm)
        bounded = self._project_bounds(raw_map)
        out = {eid: bounded.get(eid, Fraction(0)) for eid in self._engines}
        abstention = Fraction(1) - sum(out.values())
        w_vec = [float(out[eid]) for eid in active]
        port_var = sum(w_vec[i] * cov[i][j] * w_vec[j] for i in range(len(active)) for j in range(len(active)))
        if not math.isfinite(port_var):
            raise ValueError("nonfinite specialist portfolio variance")
        return MetaAllocationResult(
            paradigm=paradigm,
            weights=out,
            cash_abstention=abstention,
            shrunk_covariance=tuple(tuple(row) for row in cov),
            portfolio_vol_estimate=math.sqrt(max(0.0, port_var)),
            active_engines=active,
            oos_as_of=cutoff,
            oos_periods_checked=checked,
        )

    def _raw_weights_for_paradigm(
        self,
        active: tuple[str, ...],
        by_id: dict[str, SpecialistStreamRecord],
        cov: list[list[float]],
        paradigm: AllocationParadigm,
    ) -> dict[str, float]:
        if paradigm == AllocationParadigm.STATIC_EQUAL:
            return dict.fromkeys(active, 1.0 / len(active))
        if paradigm == AllocationParadigm.EQUAL_RISK_CONTRIBUTION:
            w = _erc_weights(cov)
            return dict(zip(active, w, strict=True))
        if paradigm == AllocationParadigm.BLACK_LITTERMAN_UNCERTAINTY:
            erc = _erc_weights(cov)
            scores = []
            for i, eid in enumerate(active):
                s = by_id[eid]
                mean_ret = sum(s.oos_returns) / max(1, len(s.oos_returns))
                var = max(1e-6, cov[i][i])
                tilted = erc[i] + s.view_confidence * (mean_ret / var) * 0.05
                if not math.isfinite(tilted):
                    raise ValueError("nonfinite specialist view score")
                scores.append(max(0.0, tilted))
            tot = sum(scores) or 1.0
            if not math.isfinite(tot):
                raise ValueError("nonfinite specialist view normalization")
            return {eid: scores[i] / tot for i, eid in enumerate(active)}
        # OPPORTUNITY_CONDITIONED
        decayed, _ = self._combiner.weights(qualified=set(active), available=set(active))
        tilts = {eid: float(decayed[eid]) * max(0.0, by_id[eid].opportunity_score) for eid in active}
        tot = sum(tilts.values())
        if tot <= 1e-12:
            return dict.fromkeys(active, 1.0 / len(active))
        return {eid: v / tot for eid, v in tilts.items()}

    def _project_bounds(self, weights: dict[str, float]) -> dict[str, Fraction]:
        if any(not math.isfinite(value) or value < 0 for value in weights.values()):
            raise ValueError("allocation scores must be finite and nonnegative")
        scores = {name: Fraction(str(value)) for name, value in weights.items()}
        return bounded_proportional_allocation(scores, floor=self._min_w, cap=self._max_w)
