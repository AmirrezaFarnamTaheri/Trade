"""Leaf research diagnostics shared by dispatchers and compatibility callers."""
import re
from decimal import ROUND_HALF_EVEN, Decimal, localcontext

from ..domain.market_models import fields
from ..domain.model import iso, parse_ts
from ..domain.periods import instant
from ..domain.strategy import digest
from .research_grounding import (
    MetricUnavailable,
    check_claims,
    resolve_run_metric,
)
from .research_observations import EvidenceUnavailable, numeric_value


def _series_observation(protocol, reference, cutoff):
    try:
        row = protocol.observation(reference, cutoff)
    except EvidenceUnavailable as error:
        return None, error.reason
    if row is not None and "evidence" in row:
        resolved = protocol.resolve_observation(reference, cutoff, usage="DERIVE")
        return resolved["observation"], resolved["reason"]
    return row, None


def review_runs(root, run_ids, *, as_of, store="live"):
    """Check historical saved-run metrics as of one conservative availability cutoff."""
    as_of = instant(as_of)
    if type(run_ids) is not list or not 1 <= len(run_ids) <= 4 or any(type(key) is not str for key in run_ids) or len(set(run_ids)) != len(run_ids):
        raise ValueError("review requires 1..4 distinct saved run IDs")
    roles = {"performance": ("net_quote",), "risk": ("sampled_drawdown_percent",),
             "benchmark": ("net_quote", "hold_cash_net_quote")}
    reports = []
    with localcontext() as context:
        context.prec = 160
        for key in run_ids:
            _, _, source, _ = resolve_run_metric(root, {"run_id": key, "metric": "starting_cash_quote"}, store=store)
            if parse_ts(source["period"]["to"]) > as_of:
                raise ValueError("review cannot use a run ending after its availability cutoff")
            for role, metrics in roles.items():
                references = [{"run_id": key, "metric": metric} for metric in metrics]
                try:
                    values = [resolve_run_metric(root, ref, store=store)[0] for ref in references]
                except MetricUnavailable:
                    reports.append({"role": role, "run_id": key, "status": "UNAVAILABLE", "reason": "METRIC_NOT_OBSERVED"})
                    continue
                value = values[0] - values[1] if len(values) == 2 else values[0]
                claim = {"id": role, "operation": "DIFFERENCE" if len(values) == 2 else "VALUE", "sources": references,
                         "value": str(value.quantize(Decimal("0.00000001"), rounding=ROUND_HALF_EVEN)), "decimal_places": 8}
                checked = check_claims(root, {"claims": [claim]}, store=store)
                reports.append({"role": role, "run_id": key, "status": "MISMATCH" if not checked["all_matched"] else "VERIFIED_NUMERIC" if source["valuation"]["status"] == "CURRENT" else "STALE_VALUATION",
                                "evidence": checked["claims"][0]})
    result = {"schema": "research-review/1", "authority": "PAPER_ONLY", "funded_authority": False,
              "order_submitted": False, "as_of": as_of.isoformat(), "reports": reports,
              "synthesis": "REVIEW_REQUIRED", "semantic_grounding_verified": False,
              "tools": ["resolve_run_metric", "check_claims"], "tool_call_bound": 48,
              "limitation": "Deterministic performance, risk and cash-benchmark views. Numeric artifact checks do not authenticate feeds, "
                            "validate prose/causality, predict returns or create an execution proposal. No vote overrides hard rules."}
    result["review_id"] = digest(result)[:16]
    return result

def derived_series(protocol, request):
    """Compute point-in-time aligned series arithmetic without using future vintages."""
    fields(request, "left right operation as_of max_age_seconds max_skew_seconds")
    if request["operation"] not in ("RATIO", "DIFFERENCE"):
        raise ValueError("derived series supports RATIO or DIFFERENCE")
    for key, lower in (("max_age_seconds", 1), ("max_skew_seconds", 0)):
        if type(request[key]) is not int or not lower <= request[key] <= 2678400:
            raise ValueError("alignment/freshness bounds must be integer seconds up to 31 days")
    if type(request["as_of"]) is not str:
        raise ValueError("derived series requires a zoned cutoff")
    cutoff = parse_ts(request["as_of"])
    if protocol.conn.in_transaction:
        raise ValueError("derived series requires its own read snapshot")
    protocol.conn.execute("BEGIN")
    try:
        resolved = [_series_observation(protocol, request[side], cutoff) for side in ("left", "right")]
        inputs = [row for row, _ in resolved]
    finally:
        protocol.conn.rollback()
    result = {"authority": "PAPER_ONLY", "funded_authority": False, "order_submitted": False,
              "as_of": iso(cutoff), "operation": request["operation"], "status": "UNAVAILABLE", "reason": None,
              "value": None, "unit": None, "inputs": inputs, "source_authenticity_verified": False,
              "alignment_basis": "MEASUREMENT_TIME", "max_age_seconds": request["max_age_seconds"],
              "decimal_precision": 160,
              "max_skew_seconds": request["max_skew_seconds"],
              "limitation": "Arithmetic over supplied vintages only. Release, receipt, revision and measurement clocks are distinct; "
                            "no missing series, source authenticity, causal effect or trading confidence is inferred."}
    if any(row is None for row in inputs):
        result["reason"] = next((reason for _, reason in resolved if reason), "MISSING_INPUT")
    elif any(row["kind"] == "NEWS" for row in inputs):
        raise ValueError("derived series requires numeric observations")
    elif any("measured_at" not in row for row in inputs):
        result["reason"] = "MEASUREMENT_TIME_UNKNOWN"
    else:
        times = [parse_ts(row["measured_at"]) for row in inputs]
        left, right = inputs
        if any(not 0 <= (cutoff - at).total_seconds() <= request["max_age_seconds"] for at in times):
            result["reason"] = "STALE_MEASUREMENT"
        elif abs((times[0] - times[1]).total_seconds()) > request["max_skew_seconds"]:
            result["reason"] = "MISALIGNED_MEASUREMENTS"
        elif left["unit"] == right["unit"] and left.get("unit_epoch") != right.get("unit_epoch"):
            result["reason"] = "UNIT_EPOCH_MISMATCH_REQUIRES_EXPLICIT_CONVERSION"
        elif request["operation"] == "DIFFERENCE" and left["unit"] != right["unit"]:
            raise ValueError("difference requires identical explicit units")
        elif request["operation"] == "RATIO" and numeric_value(right) == 0:
            result["reason"] = "ZERO_DENOMINATOR"
        else:
            with localcontext() as context:
                context.prec = 160
                context.rounding = ROUND_HALF_EVEN
                a, b = (numeric_value(row) for row in inputs)
                result["value"] = str(a / b if request["operation"] == "RATIO" else a - b)
            result["unit"] = ("dimensionless" if left["unit"] == right["unit"] else left["unit"] + "/" + right["unit"]) if request["operation"] == "RATIO" else left["unit"]
            result["status"] = "AVAILABLE"
    result["report_id"] = digest(result)[:16]
    return result


def convert_series(protocol, request):
    """Convert an observation using an explicit, time-aligned unit-epoch factor."""
    fields(request, "value factor from_epoch to_epoch target_unit as_of max_age_seconds max_skew_seconds")
    for key in ("from_epoch", "to_epoch", "target_unit"):
        pattern = r"[A-Za-z0-9][A-Za-z0-9_.:/%-]{0,63}" if key == "target_unit" else r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}"
        if type(request[key]) is not str or not re.fullmatch(pattern, request[key]):
            raise ValueError("conversion units/epochs must be explicit bounded identifiers")
    if request["from_epoch"] == request["to_epoch"]:
        raise ValueError("conversion requires two distinct unit epochs")
    result = derived_series(protocol, {"left": request["value"], "right": request["factor"], "operation": "RATIO",
        **{k: request[k] for k in ("as_of", "max_age_seconds", "max_skew_seconds")}})
    value, factor = result["inputs"]
    if value is not None and value.get("unit_epoch") != request["from_epoch"]:
        raise ValueError("value does not declare the requested source epoch")
    if value is not None and factor is not None:
        if factor["unit"] != request["target_unit"] + "/" + value["unit"]:
            raise ValueError("factor unit must be exactly target_unit/source_unit")
        if numeric_value(factor) <= 0:
            raise ValueError("unit conversion factor must be positive")
    if result["status"] == "AVAILABLE":
        with localcontext() as context:
            context.prec = 160
            result["value"] = str(numeric_value(value) * numeric_value(factor))
        result["unit"] = request["target_unit"]
    result.update(operation="EXPLICIT_UNIT_CONVERSION", from_epoch=request["from_epoch"], unit_epoch=request["to_epoch"],
                  limitation="Supplied vintage factor, measurement/knowledge cutoffs and declared units only. No raw row is relabeled or source authenticity certified.")
    result.pop("report_id")
    result["report_id"] = digest(result)[:16]
    return result
