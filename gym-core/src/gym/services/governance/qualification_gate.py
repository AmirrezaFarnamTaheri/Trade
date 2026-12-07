"""Qualification gate: tie one claim to its frozen plan, its receipts and its evidence reuse.

`evaluate_strategy_qualification` decides whether a numeric sample clears the statistical gates. It
cannot know whether that sample is *allowed to count*: whether its window was already inspected,
whether a finalized registration stands behind it, or whether the thresholds it was scored against are
the ones that were predeclared. This module supplies that context, and it refuses to let a reused or
unsupported sample qualify.

A window that has already been seen is not deleted evidence; it is engineering evidence. It can still
be reported, but it cannot raise a strategy's qualification.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ...domain.model import parse_ts
from ..evidence_protocol import ComparisonPlan, window_already_seen
from ..research_receipts import ReceiptState, read_receipt
from .qualification import (
    FAMILY_NULL_BENCHMARKS,
    QualificationEvidenceInput,
    evaluate_strategy_qualification,
)

EVIDENCE_USE_INDEPENDENT = "INDEPENDENT"
EVIDENCE_USE_ENGINEERING = "ENGINEERING"


@dataclass(frozen=True, slots=True)
class QualificationClaim:
    """One request to qualify a strategy, with everything the gate must be able to check."""

    plan: ComparisonPlan
    evidence: QualificationEvidenceInput
    receipts: tuple[str, ...] = ()
    holdout_class: str = ""
    consumed_windows: tuple[tuple[datetime, datetime], ...] = ()


def _window(value: object) -> tuple[datetime, datetime] | None:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    try:
        start, end = (parse_ts(item) for item in value)
    except (TypeError, ValueError):
        return None
    return (start, end) if start < end else None


def _query(root: Path, filename: str, statement: str) -> list:
    path = Path(root) / filename
    if not path.is_file() or path.is_symlink():
        return []
    try:
        with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as conn:
            return conn.execute(statement).fetchall()
    except sqlite3.Error:
        return []


def _json_windows(rows: Iterable, field: str | None = None) -> list[tuple[datetime, datetime]]:
    """Read test_from/test_to from each stored record, or from its nested ``field``."""
    out: list[tuple[datetime, datetime]] = []
    for row in rows:
        try:
            body = json.loads(row[0])
        except (TypeError, IndexError, json.JSONDecodeError):
            continue
        configuration = (body.get(field) if field else body) or {}
        if not isinstance(configuration, dict):
            continue
        window = _window([configuration.get("test_from"), configuration.get("test_to")])
        if window is not None:
            out.append(window)
    return out


def _holdout_windows(root: Path) -> list[tuple[datetime, datetime]]:
    out: list[tuple[datetime, datetime]] = []
    for row in _query(root, "holdout_ledger.sqlite3", "SELECT spec FROM looks"):
        try:
            coverage = (json.loads(row[0]) or {}).get("coverage") or {}
        except (TypeError, IndexError, json.JSONDecodeError):
            continue
        for bounds in coverage.values():
            window = _window(bounds)
            if window is not None:
                out.append(window)
    return out


def recorded_windows(root: Path | str) -> tuple[tuple[datetime, datetime], ...]:
    """Every evidence window a local registration has already claimed, read from the durable stores.

    This is the caller `check_comparison_inputs` never had: the reuse rule existed, but nothing supplied
    it with the windows already in use.
    """
    root = Path(root)
    windows: list[tuple[datetime, datetime]] = []
    windows += _json_windows(_query(
        root, "research_protocol.sqlite3",
        "SELECT body FROM evaluations WHERE state IN ('CONSUMED','EVALUATED','INCOMPLETE')"))
    windows += _json_windows(_query(
        root, "experiments.sqlite3", "SELECT body FROM events WHERE kind='PROSPECTIVE_COMPARE'"),
        "configuration")
    windows += _holdout_windows(root)
    return tuple(sorted(windows))


def _unresolved_receipt(root: Path, identifier: str) -> str | None:
    try:
        receipt = read_receipt(root, identifier)
    except ValueError:
        return f"MISSING_RECEIPT:{identifier}"
    if receipt is None:
        return f"MISSING_RECEIPT:{identifier}"
    if receipt.state is not ReceiptState.FINALIZED:
        return f"UNRESOLVED_RECEIPT:{identifier}:{receipt.state.value}"
    return None


def _sample_outside_window(claim: QualificationClaim) -> bool:
    for stamp in claim.evidence.common_timestamps:
        try:
            moment = parse_ts(stamp)
        except (TypeError, ValueError):
            return True
        if not claim.plan.test_from <= moment <= claim.plan.test_to:
            return True
    return False


def gate_qualification(root: Path | str, claim: QualificationClaim) -> dict:
    """Return the qualification decision for one claim, with every blocking reason recorded."""
    root = Path(root)
    reasons = list(claim.plan.structural_problems())
    family = FAMILY_NULL_BENCHMARKS.get(claim.evidence.family_id, ())
    if not family:
        reasons.append(f"UNKNOWN_FAMILY:{claim.evidence.family_id}")
    for control in claim.plan.required_controls:
        if family and control not in family:
            reasons.append(f"UNREGISTERED_CONTROL:{control}")
    if family and claim.plan.primary_benchmark not in family:
        reasons.append(f"PRIMARY_BENCHMARK_NOT_A_FAMILY_CONTROL:{claim.plan.primary_benchmark}")
    if claim.plan.executable_cost_bps not in claim.evidence.net_returns_by_cost_bps:
        reasons.append(f"MISSING_COST_SURFACE:{claim.plan.executable_cost_bps}")
    # A claim may raise the bar it is judged against, never lower it.
    if claim.evidence.min_economic_edge_bps < claim.plan.min_net_effect_bps:
        reasons.append("THRESHOLD_WEAKENED:min_economic_edge_bps")
    if claim.evidence.min_power < claim.plan.min_power:
        reasons.append("THRESHOLD_WEAKENED:min_power")
    if not claim.holdout_class:
        reasons.append("MISSING_HOLDOUT_CLASS")
    if not claim.receipts:
        reasons.append("MISSING_REGISTRATION_RECEIPT")
    for identifier in claim.receipts:
        reason = _unresolved_receipt(root, identifier)
        if reason:
            reasons.append(reason)
    if claim.evidence.common_timestamps and _sample_outside_window(claim):
        reasons.append("SAMPLE_OUTSIDE_REGISTERED_WINDOW")

    reused = window_already_seen((claim.plan.test_from, claim.plan.test_to), claim.consumed_windows)
    try:
        qualification = evaluate_strategy_qualification(claim.evidence)
    except ValueError as error:
        qualification = None
        reasons.append(f"EVIDENCE_REJECTED:{error}")

    statistical = qualification["verdict"] if qualification is not None else "INVALID_INPUT"
    if reasons or statistical == "INVALID_INPUT":
        verdict = "INVALID_INPUT"
    elif reused:
        verdict = "ENGINEERING_ONLY"
    else:
        verdict = statistical
    if reused and verdict != "INVALID_INPUT":
        reasons.append("WINDOW_ALREADY_SEEN")

    return {
        "schema": "qualification-gate/1",
        "plan_id": claim.plan.plan_id,
        "strategy_id": claim.plan.strategy_id,
        "family_id": claim.evidence.family_id,
        "verdict": verdict,
        "statistical_verdict": statistical,
        "evidence_use": EVIDENCE_USE_ENGINEERING if reused else EVIDENCE_USE_INDEPENDENT,
        "holdout_class": claim.holdout_class,
        "receipts": list(claim.receipts),
        "reasons": reasons,
        "qualification": qualification,
        "authority": "PAPER_ONLY",
        "funded_authority": False,
        "independent_final_evidence": False,
        "limitation": "Local plan, receipt and reuse checks only. A reused window cannot qualify, but the same "
                      "filesystem user can still alter the ledger, the data or the clock.",
    }
