"""Paired research-task cost and quality accounting; no financial authority."""
from decimal import ROUND_HALF_EVEN, Decimal

from .market_models import decimal, fields
from .research_arithmetic import research_decimal_context

_COSTS = ("hourly_labor", "data", "compute", "operations", "review", "incidents", "migration", "capital")
_TASK_VALUES = ("baseline_minutes", "candidate_minutes", "baseline_quality", "candidate_quality")


def _number(value, name, *, maximum=Decimal("1e15")):
    if value is None:
        return None
    if type(value) is not str:
        raise ValueError(f"{name} requires a finite decimal string or explicit null")
    number = decimal(value, name)
    if number > maximum:
        raise ValueError(f"invalid {name}")
    return number


def _label(value, name):
    if type(value) is not str or not value.strip() or len(value) > 256:
        raise ValueError(f"{name} requires a bounded nonempty label")
    return value


def _money(value):
    return format(value.quantize(Decimal("0.000001"), rounding=ROUND_HALF_EVEN), "f")


def _tasks(rows):
    if type(rows) is not list or not 1 <= len(rows) <= 1000:
        raise ValueError("supply 1..1000 paired tasks")
    result, seen = [], set()
    for row in rows:
        fields(row, "task_id independent_unit evidence_ref " + " ".join(_TASK_VALUES))
        for key in ("task_id", "independent_unit", "evidence_ref"):
            _label(row[key], key)
        if row["task_id"] in seen:
            raise ValueError("paired task IDs must be unique")
        seen.add(row["task_id"])
        values = {key: _number(row[key], key, maximum=Decimal(1) if "quality" in key else Decimal("1e9"))
                  for key in _TASK_VALUES}
        result.append({**row, **values})
    return result


def evaluate_task_value(request):
    """Account for one declared period, retaining unknown costs and paired quality.

    The caller supplies normalized quality scores and the predeclared floor/loss
    tolerance. Neither their provenance nor a causal benefit is attested here.
    Costs other than hourly_labor are totals over the same declared period.
    """
    fields(request, "task_family currency period evidence_basis quality_floor max_quality_loss baseline_costs candidate_costs tasks")
    for key in ("task_family", "currency", "period"):
        _label(request[key], key)
    if request["evidence_basis"] not in ("SYNTHETIC", "DECLARED", "OBSERVED_TASKS"):
        raise ValueError("explicit evidence_basis required")
    floor = _number(request["quality_floor"], "quality_floor", maximum=Decimal(1))
    tolerance = _number(request["max_quality_loss"], "max_quality_loss", maximum=Decimal(1))
    rows = _tasks(request["tasks"])
    costs, missing = {}, []
    for arm in ("baseline", "candidate"):
        fields(request[arm + "_costs"], " ".join(_COSTS))
        costs[arm] = {key: _number(request[arm + "_costs"][key], key) for key in _COSTS}
        missing.extend(f"{arm}_costs.{key}" for key, value in costs[arm].items() if value is None)
    missing.extend(f"tasks.{row['task_id']}.{key}" for row in rows for key in _TASK_VALUES if row[key] is None)
    missing.extend(key for key, value in (("quality_floor", floor), ("max_quality_loss", tolerance)) if value is None)
    result = {"schema": "research-task-value/1", "task_family": request["task_family"],
              "currency": request["currency"], "period": request["period"], "evidence_basis": request["evidence_basis"],
              "provenance_verified": False, "paired_tasks": len(rows),
              "declared_independent_units": len({row["independent_unit"] for row in rows}),
              "missing": missing, "funded_authority": False, "prospective_efficacy": "UNESTABLISHED",
              "limitation": "Caller-supplied paired tasks and period costs. No statistical, causal, investment-return or adoption claim."}
    if missing:
        return {**result, "status": "INCOMPLETE_INPUTS", "incremental_value": None}
    with research_decimal_context(80):
        return _comparison(result, rows, costs, floor, tolerance)


def _comparison(result, rows, costs, floor, tolerance):
    totals, minutes = {}, {}
    for arm in ("baseline", "candidate"):
        minutes[arm] = sum(row[arm + "_minutes"] for row in rows)
        labor = minutes[arm] * costs[arm]["hourly_labor"] / 60
        overhead = sum(value for key, value in costs[arm].items() if key != "hourly_labor")
        totals[arm] = labor + overhead
        result[arm] = {"minutes": str(minutes[arm]), "labor_cost": _money(labor),
                       "other_period_costs": _money(overhead), "total_cost": _money(totals[arm])}
    failed = [row["task_id"] for row in rows if row["candidate_quality"] < floor
              or row["candidate_quality"] + tolerance < row["baseline_quality"]]
    savings = totals["baseline"] - totals["candidate"]
    status = "QUALITY_GATE_FAILED" if failed else (
        "LOWER_DECLARED_COST" if savings > 0 else "HIGHER_DECLARED_COST" if savings < 0 else "EQUAL_DECLARED_COST")
    return {**result, "status": status, "failed_quality_tasks": failed,
            "incremental_value": _money(savings), "minutes_saved": str(minutes["baseline"] - minutes["candidate"]),
            "adoption_qualified": False, "rounding": "Monetary outputs: 6 decimals, half-even, in the declared currency."}
