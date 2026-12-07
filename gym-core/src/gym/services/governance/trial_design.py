"""D1: freeze a profitability trial before any training, then test whether its cohort is evidence.

`evaluate_strategy_qualification` scores a sample and `gate_qualification` decides whether that sample
is allowed to count. Neither knows what the experiment was. This module owns that third piece: one
immutable design record — venue, schedule, dated universe, account sizes, starting state, benchmarks,
cost policy, limits, uncertainty method and a chronological split — that a later reader can turn back
into the exact comparison it froze.

A cohort that does not reach the declared evidence is reported as insufficient evidence with its
numbers, never as a weaker result.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from ...domain.model import parse_ts
from ..evidence_protocol import digest_payload, window_already_seen
from .qualification import compute_ex_ante_power, estimate_effective_sample_size

SUFFICIENT = "SUFFICIENT"
INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"

PRIMARY_OUTCOMES = frozenset({"NET_RETURN_SAME_CALENDAR"})
WEEKLY_MONDAY_UTC = "WEEKLY_MONDAY_UTC"
SCHEDULES = frozenset({"DAILY_CLOSE_UTC", "DAILY_OPEN_UTC", WEEKLY_MONDAY_UTC})
UNCERTAINTY_METHODS = frozenset({"BLOCK_BOOTSTRAP", "HAC_MEAN", "PAIRED_BOOTSTRAP"})
ESTIMANDS = frozenset({"TIME_SERIES_HAC", "EPISODE_CLUSTERED", "PANEL_CROSS_SECTIONAL"})


def monday_utc_boundary(stamp: datetime) -> bool:
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        return False
    boundary = stamp.astimezone(UTC)
    return boundary.weekday() == 0 and not (
        boundary.hour or boundary.minute or boundary.second or boundary.microsecond
    )


@dataclass(frozen=True, slots=True)
class TrialDesign:
    """The declaration that must exist before the reserved data is opened."""

    strategy_id: str
    control_id: str
    venue: str
    decision_schedule: str
    universe_symbols: tuple[str, ...]
    universe_as_of: datetime
    account_sizes_quote: tuple[Decimal, ...]
    starting_state_quote: Decimal
    quote_asset: str
    primary_outcome: str
    benchmarks: tuple[str, ...]
    exposure_matched_benchmark: str
    cost_policy_bps: int
    min_net_improvement_bps: Decimal
    max_drawdown_fraction: Decimal
    capacity_quote: Decimal
    uncertainty_method: str
    min_power: float
    target_per_period_sharpe: float
    estimand_kind: str
    train_from: datetime
    train_to: datetime
    tune_from: datetime
    tune_to: datetime
    test_from: datetime
    test_to: datetime
    label_overlap_gap_days: int
    data_digest: str
    code_digest: str
    fee_digest: str

    def structural_problems(self) -> list[str]:
        problems: list[str] = []
        if not self.strategy_id:
            problems.append("MISSING_STRATEGY")
        if not self.control_id or self.control_id == self.strategy_id:
            problems.append("MISSING_INDEPENDENT_CONTROL")
        if not self.venue:
            problems.append("MISSING_VENUE")
        if self.decision_schedule not in SCHEDULES:
            problems.append("UNKNOWN_DECISION_SCHEDULE")
        if not self.universe_symbols or len(set(self.universe_symbols)) != len(self.universe_symbols):
            problems.append("INVALID_UNIVERSE")
        if self.universe_as_of.tzinfo is None:
            problems.append("UNDATED_UNIVERSE")
        if not self.account_sizes_quote or any(size <= 0 for size in self.account_sizes_quote):
            problems.append("INVALID_ACCOUNT_SIZES")
        if self.starting_state_quote <= 0:
            problems.append("MISSING_STARTING_STATE")
        if not self.quote_asset:
            problems.append("MISSING_QUOTE_ASSET")
        if self.primary_outcome not in PRIMARY_OUTCOMES:
            problems.append("UNKNOWN_PRIMARY_OUTCOME")
        if self.control_id not in self.benchmarks:
            problems.append("CONTROL_NOT_IN_BENCHMARKS")
        if self.exposure_matched_benchmark not in self.benchmarks:
            problems.append("EXPOSURE_MATCHED_NOT_IN_BENCHMARKS")
        if self.exposure_matched_benchmark == self.control_id:
            problems.append("EXPOSURE_MATCHED_REUSES_CONTROL")
        if self.cost_policy_bps < 0:
            problems.append("NEGATIVE_COST_POLICY")
        if self.min_net_improvement_bps <= 0:
            problems.append("MISSING_WORTHWHILE_IMPROVEMENT")
        if not Decimal(0) < self.max_drawdown_fraction <= Decimal(1):
            problems.append("INVALID_DRAWDOWN_LIMIT")
        if self.capacity_quote <= 0:
            problems.append("MISSING_CAPACITY_LIMIT")
        if self.uncertainty_method not in UNCERTAINTY_METHODS:
            problems.append("UNKNOWN_UNCERTAINTY_METHOD")
        if not 0.0 < self.min_power < 1.0:
            problems.append("INVALID_MIN_POWER")
        if self.target_per_period_sharpe <= 0.0:
            problems.append("INVALID_TARGET_SHARPE")
        if self.estimand_kind not in ESTIMANDS:
            problems.append("UNKNOWN_ESTIMAND")
        problems.extend(self._split_problems())
        for name, value in (("data", self.data_digest), ("code", self.code_digest), ("fee", self.fee_digest)):
            if not isinstance(value, str) or len(value) < 16:
                problems.append(f"MISSING_{name.upper()}_DIGEST")
        return problems

    def _split_problems(self) -> list[str]:
        stamps = (self.train_from, self.train_to, self.tune_from, self.tune_to, self.test_from, self.test_to)
        if any(stamp.tzinfo is None for stamp in stamps):
            return ["NAIVE_SPLIT_WINDOW"]
        if not self.train_from < self.train_to <= self.tune_from < self.tune_to <= self.test_from < self.test_to:
            return ["NON_CHRONOLOGICAL_SPLIT"]
        if self.decision_schedule == WEEKLY_MONDAY_UTC and not all(
            monday_utc_boundary(stamp) for stamp in (self.test_from, self.test_to)
        ):
            return ["WEEKLY_WINDOW_NOT_ALIGNED"]
        if self.label_overlap_gap_days < 1:
            return ["MISSING_LABEL_OVERLAP_GAP"]
        gap = timedelta(days=self.label_overlap_gap_days)
        if self.tune_from - self.train_to < gap or self.test_from - self.tune_to < gap:
            return ["LABEL_GAP_NOT_RESERVED"]
        return []

    def as_record(self) -> dict:
        return {
            "schema": "trial-design/1",
            "strategy_id": self.strategy_id,
            "control_id": self.control_id,
            "venue": self.venue,
            "decision_schedule": self.decision_schedule,
            "universe_symbols": list(self.universe_symbols),
            "universe_as_of": self.universe_as_of.isoformat(),
            "account_sizes_quote": [str(size) for size in self.account_sizes_quote],
            "starting_state_quote": str(self.starting_state_quote),
            "quote_asset": self.quote_asset,
            "primary_outcome": self.primary_outcome,
            "benchmarks": list(self.benchmarks),
            "exposure_matched_benchmark": self.exposure_matched_benchmark,
            "cost_policy_bps": self.cost_policy_bps,
            "min_net_improvement_bps": str(self.min_net_improvement_bps),
            "max_drawdown_fraction": str(self.max_drawdown_fraction),
            "capacity_quote": str(self.capacity_quote),
            "uncertainty_method": self.uncertainty_method,
            "min_power": self.min_power,
            "target_per_period_sharpe": self.target_per_period_sharpe,
            "estimand_kind": self.estimand_kind,
            "train_from": self.train_from.isoformat(),
            "train_to": self.train_to.isoformat(),
            "tune_from": self.tune_from.isoformat(),
            "tune_to": self.tune_to.isoformat(),
            "test_from": self.test_from.isoformat(),
            "test_to": self.test_to.isoformat(),
            "label_overlap_gap_days": self.label_overlap_gap_days,
            "data_digest": self.data_digest,
            "code_digest": self.code_digest,
            "fee_digest": self.fee_digest,
        }

    @property
    def design_id(self) -> str:
        return digest_payload(self.as_record())


def decode_design(record: dict) -> TrialDesign:
    """Rebuild a `TrialDesign` from its stored record."""
    if not isinstance(record, dict) or record.get("schema") != "trial-design/1":
        raise ValueError("not a trial design record")
    return TrialDesign(
        strategy_id=str(record["strategy_id"]),
        control_id=str(record["control_id"]),
        venue=str(record["venue"]),
        decision_schedule=str(record["decision_schedule"]),
        universe_symbols=tuple(str(symbol) for symbol in record["universe_symbols"]),
        universe_as_of=parse_ts(record["universe_as_of"]),
        account_sizes_quote=tuple(Decimal(size) for size in record["account_sizes_quote"]),
        starting_state_quote=Decimal(record["starting_state_quote"]),
        quote_asset=str(record["quote_asset"]),
        primary_outcome=str(record["primary_outcome"]),
        benchmarks=tuple(str(name) for name in record["benchmarks"]),
        exposure_matched_benchmark=str(record["exposure_matched_benchmark"]),
        cost_policy_bps=int(record["cost_policy_bps"]),
        min_net_improvement_bps=Decimal(record["min_net_improvement_bps"]),
        max_drawdown_fraction=Decimal(record["max_drawdown_fraction"]),
        capacity_quote=Decimal(record["capacity_quote"]),
        uncertainty_method=str(record["uncertainty_method"]),
        min_power=float(record["min_power"]),
        target_per_period_sharpe=float(record["target_per_period_sharpe"]),
        estimand_kind=str(record["estimand_kind"]),
        train_from=parse_ts(record["train_from"]),
        train_to=parse_ts(record["train_to"]),
        tune_from=parse_ts(record["tune_from"]),
        tune_to=parse_ts(record["tune_to"]),
        test_from=parse_ts(record["test_from"]),
        test_to=parse_ts(record["test_to"]),
        label_overlap_gap_days=int(record["label_overlap_gap_days"]),
        data_digest=str(record["data_digest"]),
        code_digest=str(record["code_digest"]),
        fee_digest=str(record["fee_digest"]),
    )


def freeze_trial(registry, design: TrialDesign) -> dict:
    """Append the design to the immutable registry and return its identity."""
    problems = design.structural_problems()
    if problems:
        raise ValueError("invalid trial design: " + ",".join(problems))
    record = design.as_record()
    event = registry.append("TRIAL_DESIGN", None, {"design": record, "exploratory": False})
    return {"design_id": design.design_id, "event_id": event["id"], "design": record}


def reconstruct_trial(event: dict, *, expected_design_id: str | None = None) -> TrialDesign:
    """Turn a stored registration back into the comparison it froze, or refuse."""
    record = event.get("design")
    design = decode_design(record)
    if design.as_record() != record:
        raise ValueError("trial design does not reproduce its record")
    if expected_design_id is not None and design.design_id != expected_design_id:
        raise ValueError("trial design identity mismatch")
    if design.structural_problems():
        raise ValueError("stored trial design is not valid: " + ",".join(design.structural_problems()))
    return design


@dataclass(frozen=True, slots=True)
class ObservedCohort:
    """What actually happened, as the sufficiency test needs it."""

    decision_slots: int
    complete: bool
    consumed_windows: tuple[tuple[datetime, datetime], ...] = ()
    returns: tuple[float, ...] = ()
    missing_slots: int = 0
    unfilled_orders: int = 0


def assess_cohort(design: TrialDesign, cohort: ObservedCohort) -> dict:
    """Decide whether this cohort is evidence for the design, and say why not when it is not."""
    reasons: list[str] = []
    if cohort.decision_slots <= 0:
        reasons.append("NO_DECISIONS")
    if not cohort.complete:
        reasons.append(f"INCOMPLETE_COHORT:{cohort.missing_slots}_MISSING")
    effective_n = estimate_effective_sample_size(
        estimand_kind=design.estimand_kind, raw_count=cohort.decision_slots,
        returns=list(cohort.returns) or None,
    )
    power = compute_ex_ante_power(
        effective_n=effective_n, target_per_period_sharpe=design.target_per_period_sharpe,
    )["power"]
    if power < design.min_power:
        reasons.append(f"UNDERPOWERED:{power:.4f}<{design.min_power:.2f}")
    if window_already_seen((design.test_from, design.test_to), cohort.consumed_windows):
        reasons.append("EVIDENCE_ALREADY_SEEN")

    return {
        "schema": "trial-cohort/1",
        "design_id": design.design_id,
        "outcome": INSUFFICIENT_EVIDENCE if reasons else SUFFICIENT,
        "reasons": reasons,
        "evidence": {
            "decision_slots": cohort.decision_slots,
            "effective_n": effective_n,
            "power": power,
            "required_power": design.min_power,
            "complete": cohort.complete,
            "missing_slots": cohort.missing_slots,
            "unfilled_orders": cohort.unfilled_orders,
        },
        "authority": "PAPER_ONLY",
        "funded_authority": False,
        "independent_final_evidence": False,
        "limitation": "A sufficient cohort is a prerequisite for qualification, not a result. The design, the "
                      "reserved data and the counted attempts remain local records under one filesystem user.",
    }
