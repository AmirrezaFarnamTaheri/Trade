"""Read-only status surface for frozen trial designs, cohort sufficiency and the qualification gate.

The decisions stay with their owners: `trial_design.reconstruct_trial`, `trial_design.assess_cohort`
and `qualification_gate.gate_qualification`. This command only decodes operator input into those
components' own dataclasses, calls them and prints their answer, including the `authority`,
`funded_authority` and `independent_final_evidence` fields they set themselves.

It authorizes nothing: it writes no store, places no order, allocates no capital and cannot fund a
strategy. A QUALIFIED verdict printed here is a local paper-only record, not permission.
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
from pathlib import Path

from ..domain.model import iso, parse_ts
from ..domain.strategy import digest
from .common import _strict_offline_json, store_root

SCHEMA = "qualification-status/1"
_ID = re.compile(r"[0-9a-f]{64}")
_COST_KEY = re.compile(r"[0-9]{1,6}")

_PLAN_REQUIRED = (
    "strategy_id", "primary_benchmark", "required_controls", "test_from", "test_to", "sample_unit",
    "min_net_effect_bps", "min_power", "trial_count", "executable_cost_bps", "fill_fidelity",
)
_PLAN_OPTIONAL = ("gap_policy", "coverage_floor", "notes")
_EVIDENCE_REQUIRED = (
    "strategy_id", "family_id", "estimand_kind", "common_timestamps", "net_returns_by_cost_bps",
    "benchmark_returns", "abstention_count", "total_opportunities", "dsr_probability",
    "placebo_p_value", "queue_uncertainty_ci_low_bps", "leave_one_out_pass", "parameter_plateau_pass",
    "subperiod_pass", "missing_data_policy_sha256", "regime_policy_sha256",
    "custodian_signature_verified", "factor_attribution_bps",
)
_EVIDENCE_OPTIONAL = ("min_economic_edge_bps", "min_power", "target_per_period_sharpe", "primary_benchmark")
_CLAIM_FIELDS = ("plan", "evidence", "receipts", "holdout_class", "consumed_windows")
_COHORT_FIELDS = ("decision_slots", "complete", "missing_slots", "unfilled_orders", "consumed_windows", "returns")


def _object(value, what: str) -> dict:
    if type(value) is not dict:
        raise ValueError(f"{what} must be a JSON object")
    return value


def _known(record: dict, allowed, what: str) -> None:
    unknown = sorted(set(record) - set(allowed))
    if unknown:
        raise ValueError(f"{what} has unknown field(s): {', '.join(unknown)}")


def _require(record: dict, names, what: str) -> None:
    missing = [name for name in names if name not in record]
    if missing:
        raise ValueError(f"{what} is missing {', '.join(missing)}")


def _text(value, what: str) -> str:
    if type(value) is not str or not value:
        raise ValueError(f"{what} must be a non-empty string")
    return value


def _number(value, what: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"{what} must be a finite number")
    return float(value)


def _integer(value, what: str) -> int:
    if type(value) is not int:
        raise ValueError(f"{what} must be an integer")
    return value


def _flag(value, what: str) -> bool:
    if type(value) is not bool:
        raise ValueError(f"{what} must be true or false")
    return value


def _list(value, what: str) -> list:
    if type(value) is not list:
        raise ValueError(f"{what} must be a JSON array")
    return value


def _time(value, what: str):
    return parse_ts(_text(value, what))


def _series(value, what: str) -> tuple[float, ...]:
    return tuple(_number(item, what) for item in _list(value, what))


def _windows(value, what: str) -> tuple[tuple, ...]:
    out = []
    for item in _list(value, what):
        if type(item) is not list or len(item) != 2:
            raise ValueError(f"{what} entries must be [from, to] pairs")
        start, end = (_time(stamp, what) for stamp in item)
        if start >= end:
            raise ValueError(f"{what} entries must be forward windows")
        out.append((start, end))
    return tuple(out)


def _plan(record):
    """Decode one frozen comparison plan; `ComparisonPlan` keeps the last word on validity."""
    from ..services.evidence_protocol import ComparisonPlan

    record = _object(record, "claim plan")
    _known(record, _PLAN_REQUIRED + _PLAN_OPTIONAL, "claim plan")
    _require(record, _PLAN_REQUIRED, "claim plan")
    return ComparisonPlan(
        strategy_id=_text(record["strategy_id"], "plan strategy_id"),
        primary_benchmark=_text(record["primary_benchmark"], "plan primary_benchmark"),
        required_controls=tuple(_text(name, "plan required_controls")
                                for name in _list(record["required_controls"], "plan required_controls")),
        test_from=_time(record["test_from"], "plan test_from"),
        test_to=_time(record["test_to"], "plan test_to"),
        sample_unit=_text(record["sample_unit"], "plan sample_unit"),
        min_net_effect_bps=_number(record["min_net_effect_bps"], "plan min_net_effect_bps"),
        min_power=_number(record["min_power"], "plan min_power"),
        trial_count=_integer(record["trial_count"], "plan trial_count"),
        executable_cost_bps=_integer(record["executable_cost_bps"], "plan executable_cost_bps"),
        fill_fidelity=_text(record["fill_fidelity"], "plan fill_fidelity"),
        gap_policy=_text(record.get("gap_policy", "ABSTAIN"), "plan gap_policy"),
        coverage_floor=_number(record.get("coverage_floor", 1.0), "plan coverage_floor"),
        notes=str(record.get("notes", "")),
    )


def _evidence(record):
    """Decode one observed sample into the qualification component's own input dataclass."""
    from ..services.governance.qualification import QualificationEvidenceInput

    record = _object(record, "claim evidence")
    _known(record, _EVIDENCE_REQUIRED + _EVIDENCE_OPTIONAL, "claim evidence")
    _require(record, _EVIDENCE_REQUIRED, "claim evidence")
    returns_by_cost = {}
    for key, series in _object(record["net_returns_by_cost_bps"], "evidence net_returns_by_cost_bps").items():
        if not _COST_KEY.fullmatch(str(key)):
            raise ValueError("evidence net_returns_by_cost_bps keys must be cost bps")
        returns_by_cost[int(key)] = _series(series, "evidence net_returns_by_cost_bps")
    benchmarks = {
        _text(name, "evidence benchmark_returns"): _series(series, "evidence benchmark_returns")
        for name, series in _object(record["benchmark_returns"], "evidence benchmark_returns").items()
    }
    attribution = {
        _text(name, "evidence factor_attribution_bps"): _number(value, "evidence factor_attribution_bps")
        for name, value in _object(record["factor_attribution_bps"], "evidence factor_attribution_bps").items()
    }
    return QualificationEvidenceInput(
        strategy_id=_text(record["strategy_id"], "evidence strategy_id"),
        family_id=_text(record["family_id"], "evidence family_id"),
        estimand_kind=_text(record["estimand_kind"], "evidence estimand_kind"),
        common_timestamps=tuple(_text(stamp, "evidence common_timestamps")
                                for stamp in _list(record["common_timestamps"], "evidence common_timestamps")),
        net_returns_by_cost_bps=returns_by_cost,
        benchmark_returns=benchmarks,
        abstention_count=_integer(record["abstention_count"], "evidence abstention_count"),
        total_opportunities=_integer(record["total_opportunities"], "evidence total_opportunities"),
        dsr_probability=_number(record["dsr_probability"], "evidence dsr_probability"),
        placebo_p_value=_number(record["placebo_p_value"], "evidence placebo_p_value"),
        queue_uncertainty_ci_low_bps=_number(record["queue_uncertainty_ci_low_bps"],
                                             "evidence queue_uncertainty_ci_low_bps"),
        leave_one_out_pass=_flag(record["leave_one_out_pass"], "evidence leave_one_out_pass"),
        parameter_plateau_pass=_flag(record["parameter_plateau_pass"], "evidence parameter_plateau_pass"),
        subperiod_pass=_flag(record["subperiod_pass"], "evidence subperiod_pass"),
        missing_data_policy_sha256=_text(record["missing_data_policy_sha256"], "evidence missing_data_policy_sha256"),
        regime_policy_sha256=_text(record["regime_policy_sha256"], "evidence regime_policy_sha256"),
        custodian_signature_verified=_flag(record["custodian_signature_verified"],
                                           "evidence custodian_signature_verified"),
        factor_attribution_bps=attribution,
        min_economic_edge_bps=_number(record.get("min_economic_edge_bps", 5.0), "evidence min_economic_edge_bps"),
        min_power=_number(record.get("min_power", 0.80), "evidence min_power"),
        target_per_period_sharpe=_number(record.get("target_per_period_sharpe", 0.04),
                                         "evidence target_per_period_sharpe"),
        primary_benchmark=(None if record.get("primary_benchmark") is None
                           else _text(record["primary_benchmark"], "evidence primary_benchmark")),
    )


def _claim(record):
    """Decode one qualification claim; it is passed to the gate unchanged."""
    from ..services.governance.qualification_gate import QualificationClaim

    record = _object(record, "claim")
    _known(record, _CLAIM_FIELDS, "claim")
    _require(record, ("plan", "evidence"), "claim")
    return QualificationClaim(
        plan=_plan(record["plan"]),
        evidence=_evidence(record["evidence"]),
        receipts=tuple(_text(item, "claim receipts") for item in _list(record.get("receipts", []), "claim receipts")),
        holdout_class=str(record.get("holdout_class", "")),
        consumed_windows=_windows(record.get("consumed_windows", []), "claim consumed_windows"),
    )


def _cohort(record):
    """Decode one observed cohort for the sufficiency test."""
    from ..services.governance.trial_design import ObservedCohort

    record = _object(record, "observed cohort")
    _known(record, _COHORT_FIELDS, "observed cohort")
    _require(record, ("decision_slots", "complete"), "observed cohort")
    return ObservedCohort(
        decision_slots=_integer(record["decision_slots"], "cohort decision_slots"),
        complete=_flag(record["complete"], "cohort complete"),
        consumed_windows=_windows(record.get("consumed_windows", []), "cohort consumed_windows"),
        returns=_series(record.get("returns", []), "cohort returns"),
        missing_slots=_integer(record.get("missing_slots", 0), "cohort missing_slots"),
        unfilled_orders=_integer(record.get("unfilled_orders", 0), "cohort unfilled_orders"),
    )


def _registry_rows(root: Path, store: str):
    """Read one store's frozen trial-design events; `None` when no registry exists yet."""
    path = Path(root) / "experiments.sqlite3"
    if not path.is_file() or path.is_symlink():
        return None
    try:
        with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as conn:
            return conn.execute(
                "SELECT id, body FROM events WHERE kind='TRIAL_DESIGN' AND json_extract(body,'$.store')=? "
                "ORDER BY seq", (store,)).fetchall()
    except sqlite3.Error as error:
        raise ValueError(f"experiment registry is unreadable: {error}") from error


def _decode_event(row, store: str):
    """Rebuild one stored design, refusing a record that does not reproduce its own identity."""
    from ..services.governance.trial_design import reconstruct_trial

    event_id, encoded = row
    try:
        body = json.loads(encoded)
    except (TypeError, json.JSONDecodeError):
        raise ValueError("stored registry event is not JSON") from None
    if type(body) is not dict or digest(body) != event_id or body.get("store") != store:
        raise ValueError("registry digest or store mismatch")
    return reconstruct_trial(body)


def _summary(design, event_id: str) -> dict:
    return {
        "design_id": design.design_id,
        "event_id": event_id,
        "strategy_id": design.strategy_id,
        "control_id": design.control_id,
        "venue": design.venue,
        "decision_schedule": design.decision_schedule,
        "window": {
            "train": [iso(design.train_from), iso(design.train_to)],
            "tune": [iso(design.tune_from), iso(design.tune_to)],
            "test": [iso(design.test_from), iso(design.test_to)],
        },
        "digests": {"data": design.data_digest, "code": design.code_digest, "fee": design.fee_digest},
        "record": design.as_record(),
    }


def _find_design(root: Path, store: str, identifier: str):
    if type(identifier) is not str or not _ID.fullmatch(identifier):
        raise ValueError("design id must be a 64-character lowercase hex digest")
    rows = _registry_rows(root, store)
    if rows is None:
        raise ValueError(f"no experiment registry in the {store} store")
    for row in rows:
        try:
            design = _decode_event(row, store)
        except (ValueError, KeyError, TypeError, ArithmeticError):
            continue
        if design.design_id == identifier:
            return design
    raise ValueError(f"unknown design id: {identifier}")


def _list_mode(root: Path, store: str) -> int:
    """Enumerate only the designs actually stored; nothing is inferred or invented."""
    rows = _registry_rows(root, store)
    designs, rejected = [], []
    for row in rows or ():
        try:
            designs.append(_summary(_decode_event(row, store), row[0]))
        except (ValueError, KeyError, TypeError, ArithmeticError) as error:
            rejected.append({"event_id": row[0], "reason": str(error)})
    report = {
        "schema": SCHEMA,
        "mode": "list",
        "store": store,
        "registry": "ABSENT" if rows is None else "PRESENT",
        "designs": designs,
    }
    if rejected:
        report["rejected"] = rejected
    report["authorizes"] = "NOTHING"
    report["read_only"] = True
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return 1 if rejected else 0


def _cohort_mode(args, root: Path, store: str) -> int:
    from ..services.governance.trial_design import assess_cohort

    if not args.design_id:
        raise ValueError("cohort mode requires --design-id")
    if not args.cohort:
        raise ValueError("cohort mode requires --cohort")
    design = _find_design(root, store, args.design_id)
    cohort = _cohort(_strict_offline_json(str(args.cohort), max_bytes=65_536))
    print(json.dumps(assess_cohort(design, cohort), ensure_ascii=False, indent=2, default=str))
    return 0


def _gate_mode(args, root: Path) -> int:
    from ..services.governance.qualification_gate import gate_qualification

    if not args.claim:
        raise ValueError("gate mode requires --claim")
    claim = _claim(_strict_offline_json(str(args.claim), max_bytes=4 * 1024 * 1024))
    print(json.dumps(gate_qualification(root, claim), ensure_ascii=False, indent=2, default=str))
    return 0


def qualification_cmd(args) -> int:
    """Print frozen designs, cohort sufficiency or the qualification gate; authorizes nothing."""
    root = store_root(args)
    store = "demo" if getattr(args, "demo", False) else "live"
    try:
        if args.mode == "list":
            return _list_mode(root, store)
        if args.mode == "cohort":
            return _cohort_mode(args, root, store)
        return _gate_mode(args, root)
    except (ValueError, OSError, sqlite3.Error) as error:
        print(json.dumps({"schema": SCHEMA, "mode": getattr(args, "mode", None), "error": str(error),
                          "authorizes": "NOTHING", "read_only": True}, ensure_ascii=False))
        return 2
