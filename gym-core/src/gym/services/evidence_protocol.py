"""Evidence protocol gates (C2, C3): a frozen comparison plan and pinned replay verification.

C2 fixes the comparison before the holdout is inspected: one primary benchmark, the required controls,
the sample unit, the minimum economic effect and the power, all under an immutable identity. C3 reruns
a pinned replay and proves the decision, valuation and receipt digests are unchanged.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime

PLAN_FIDELITY = frozenset({"BAR_CLOSE", "EXECUTABLE_DEPTH", "QUEUE_REPLAY"})
PLAN_SAMPLE_UNIT = frozenset({"DAY", "HOUR", "EPISODE", "ORDER"})
PLAN_GAP_POLICY = frozenset({"DROP", "ABSTAIN", "REQUIRE"})


def digest_payload(payload: dict) -> str:
    """Canonical digest of one evidence payload, independent of key order or spacing."""
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    ).hexdigest()


@dataclass(frozen=True, slots=True)
class ComparisonPlan:
    """A preregistered comparison. Every field is fixed before the holdout is opened."""

    strategy_id: str
    primary_benchmark: str
    required_controls: tuple[str, ...]
    test_from: datetime
    test_to: datetime
    sample_unit: str
    min_net_effect_bps: float
    min_power: float
    trial_count: int
    executable_cost_bps: int
    fill_fidelity: str
    gap_policy: str = "ABSTAIN"
    coverage_floor: float = 1.0
    notes: str = ""

    def __post_init__(self) -> None:
        problems = self.structural_problems()
        if problems:
            raise ValueError("invalid comparison plan: " + ",".join(problems))

    def structural_problems(self) -> list[str]:
        problems: list[str] = []
        if not self.strategy_id:
            problems.append("MISSING_STRATEGY")
        if not self.primary_benchmark:
            problems.append("MISSING_PRIMARY_BENCHMARK")
        if self.primary_benchmark not in self.required_controls:
            problems.append("PRIMARY_NOT_IN_CONTROLS")
        if len(set(self.required_controls)) != len(self.required_controls):
            problems.append("DUPLICATE_CONTROL")
        if self.test_from.tzinfo is None or self.test_to.tzinfo is None:
            problems.append("NAIVE_WINDOW")
        elif self.test_to <= self.test_from:
            problems.append("EMPTY_WINDOW")
        if self.sample_unit not in PLAN_SAMPLE_UNIT:
            problems.append("UNKNOWN_SAMPLE_UNIT")
        if not self.min_net_effect_bps > 0.0:
            problems.append("MISSING_MIN_EFFECT")
        if not 0.0 < self.min_power < 1.0:
            problems.append("INVALID_POWER")
        if self.trial_count < 1:
            problems.append("MISSING_TRIAL_DENOMINATOR")
        if self.executable_cost_bps < 0:
            problems.append("NEGATIVE_COST")
        if self.fill_fidelity not in PLAN_FIDELITY:
            problems.append("UNKNOWN_FILL_FIDELITY")
        if self.gap_policy not in PLAN_GAP_POLICY:
            problems.append("UNKNOWN_GAP_POLICY")
        if not 0.0 < self.coverage_floor <= 1.0:
            problems.append("INVALID_COVERAGE_FLOOR")
        return problems

    @property
    def plan_id(self) -> str:
        return digest_payload(self.as_record())

    def as_record(self) -> dict:
        return {
            "strategy_id": self.strategy_id,
            "primary_benchmark": self.primary_benchmark,
            "required_controls": list(self.required_controls),
            "test_from": self.test_from.isoformat(),
            "test_to": self.test_to.isoformat(),
            "sample_unit": self.sample_unit,
            "min_net_effect_bps": self.min_net_effect_bps,
            "min_power": self.min_power,
            "trial_count": self.trial_count,
            "executable_cost_bps": self.executable_cost_bps,
            "fill_fidelity": self.fill_fidelity,
            "gap_policy": self.gap_policy,
            "coverage_floor": self.coverage_floor,
            "notes": self.notes,
        }


def window_already_seen(
    window: tuple[datetime, datetime],
    consumed_windows: Iterable[tuple[datetime, datetime]],
) -> bool:
    """True when a candidate window overlaps any window whose data was already inspected.

    One owner for the reuse rule: the comparison freeze and the qualification gate both ask this.
    """
    start, end = window
    return any(seen_start < end and seen_end > start for seen_start, seen_end in consumed_windows)


def check_comparison_inputs(
    plan: ComparisonPlan,
    *,
    candidate_dates: Iterable[datetime],
    control_dates: dict[str, Iterable[datetime]],
    consumed_windows: Iterable[tuple[datetime, datetime]] = (),
    available_fill_fidelity: str = "BAR_CLOSE",
) -> list[str]:
    """Return the reasons a comparison cannot be frozen; an empty list means it is ready."""
    reasons: list[str] = []
    candidate = sorted(candidate_dates)
    if not candidate:
        return ["NO_CANDIDATE_SAMPLE"]

    for control in plan.required_controls:
        dates = sorted(control_dates.get(control, ()))
        if not dates:
            reasons.append(f"NO_CONTROL_SAMPLE:{control}")
        elif dates != candidate:
            reasons.append(f"MISALIGNED_CONTROL:{control}")

    in_window = [stamp for stamp in candidate if plan.test_from <= stamp <= plan.test_to]
    if candidate != in_window:
        reasons.append("SAMPLE_OUTSIDE_REGISTERED_WINDOW")
    if plan.test_from < (candidate[0] if candidate else plan.test_from):
        reasons.append("WINDOW_STARTS_BEFORE_SAMPLE")

    if window_already_seen((plan.test_from, plan.test_to), consumed_windows):
        reasons.append("WINDOW_ALREADY_SEEN")

    order = {"BAR_CLOSE": 0, "EXECUTABLE_DEPTH": 1, "QUEUE_REPLAY": 2}
    if order.get(available_fill_fidelity, -1) < order.get(plan.fill_fidelity, 99):
        reasons.append("FILL_FIDELITY_UNAVAILABLE")
    return reasons


@dataclass(frozen=True, slots=True)
class ReplayVerification:
    identical: bool
    digests: tuple[str, ...]
    payload_digest: str
    mismatched_keys: tuple[str, ...] = ()

    def record(self) -> dict:
        return {
            "schema": "replay-verification/1",
            "identical": self.identical,
            "digests": list(self.digests),
            "payload_digest": self.payload_digest,
            "mismatched_keys": list(self.mismatched_keys),
        }


def verify_pinned_replay(run: Callable[[], dict], *, runs: int = 2) -> ReplayVerification:
    """Run a pinned replay repeatedly and prove the emitted payload digest is unchanged."""
    if runs < 2:
        raise ValueError("replay verification needs at least two runs")
    payloads = [run() for _ in range(runs)]
    digests = tuple(digest_payload(payload) for payload in payloads)
    identical = len(set(digests)) == 1
    mismatched: tuple[str, ...] = ()
    if not identical:
        keys = set().union(*(payload.keys() for payload in payloads))
        mismatched = tuple(
            sorted(key for key in keys if len({digest_payload(p.get(key, {})) for p in payloads}) > 1)
        )
    return ReplayVerification(
        identical=identical,
        digests=digests,
        payload_digest=digests[0],
        mismatched_keys=mismatched,
    )
