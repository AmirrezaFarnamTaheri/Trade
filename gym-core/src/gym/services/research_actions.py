"""Shared bounded research actions for the CLI and local web workbench."""
from __future__ import annotations

import re
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from pathlib import Path

from ..domain.market_models import fields
from ..domain.model import iso, now_utc, parse_ts
from ..domain.periods import instant
from ..domain.strategy import digest
from .actions.catalog import (
    CLI_ACTIONS as CLI_ACTIONS,
)
from .actions.catalog import (
    CLI_ONLY_ACTIONS as CLI_ONLY_ACTIONS,
)
from .actions.catalog import (
    LEDGER_ACTIONS as LEDGER_ACTIONS,
)
from .actions.catalog import (
    MARKET_REPORT_ACTIONS as MARKET_REPORT_ACTIONS,
)
from .actions.catalog import (
    OBJECT_ACTIONS as OBJECT_ACTIONS,
)
from .actions.catalog import (
    PROTOCOL_ACTIONS as PROTOCOL_ACTIONS,
)
from .actions.catalog import (
    WORKSPACE_ACTIONS as WORKSPACE_ACTIONS,
)
from .actions.catalog import (
    action_catalog as action_catalog,
)
from .actions.execution_handlers import (
    _market_db,
    _research_action_execution_calibration,
    _research_action_execution_model_calibrate,
    _research_action_experiment_scorecard,
    _research_action_fairprice_observe,
    _research_action_feed_divergence_screen,
    _research_action_fractional_sizing,
    _research_action_market_products,
    _research_action_operator_actions,
    _research_action_postfill_check,
    _research_action_premium_research,
    _research_action_prospective_register,
    _research_action_shadow_drift_screen,
    _research_action_twap_preview,
    _research_action_universe_manifest,
    _research_action_walk_forward,
    _research_action_watchlists,
)
from .actions.market_reports import handle_market_report as _research_action_technicals
from .actions.workflow_handlers import (
    _portfolio_journal_action,
    _reference_decision_audit,
    _research_action_arm_policy,
    _research_action_campaign_status,
    _research_action_claim_check,
    _research_action_coverage,
    _research_action_credit,
    _research_action_depth_audit,
    _research_action_diagnostic,
    _research_action_entry_lock_add,
    _research_action_factor_ic,
    _research_action_job_recover,
    _research_action_l2_depth,
    _research_action_l2_inputs,
    _research_action_prospective_release_draft,
    _research_action_protocol_actions,
    _research_action_raw_audit,
    _research_action_rebalance,
    _research_action_replay,
    _research_action_replay_checkpoint,
    _research_action_return_bootstrap,
    _research_action_review,
    _research_action_robustness,
    _research_action_safe_model,
    _research_action_spot_receipt,
    _research_action_stop_preview,
    _research_action_trend_replay,
    _research_action_verify_release,
)
from .operator_actions import OPERATOR_ACTIONS
from .research_grounding import (
    MetricUnavailable,
    _number,
    check_claims,
    resolve_run_metric,
)
from .research_ledger import ResearchLedger


def _research_action_portfolio_replay(root, action, value, store, at):
    from .actions.portfolio_handlers import handle_portfolio_replay
    return handle_portfolio_replay(root, action, value, store, at)


def _research_action_combine_oos(root, action, value, store, at):
    from .actions.portfolio_handlers import handle_combine_oos
    return handle_combine_oos(root, action, value, store, at)


def _research_action_strategy_retirement_screen(root, action, value, store, at):
    from .actions.portfolio_handlers import handle_strategy_retirement_screen
    return handle_strategy_retirement_screen(root, action, value, store, at)


def _research_action_margin_pairs_replay(root, action, value, store, at):
    from .actions.portfolio_handlers import handle_margin_pairs_replay
    return handle_margin_pairs_replay(root, action, value, store, at)


def _research_action_margin_markets(root, action, value, store, at):
    from .actions.portfolio_handlers import handle_margin_markets
    return handle_margin_markets(root, action, value, store, at)


_RESEARCH_HANDLERS = (
    (("shadow-portfolio-score", "shadow-portfolio-record"), _portfolio_journal_action),
    (frozenset(("raw-replay-audit",)), _research_action_raw_audit),
    (frozenset(("l2-replay-inputs",)), _research_action_l2_inputs),
    (frozenset(("l2-depth-replay", "l2-queue-replay")), _research_action_l2_depth),
    (frozenset(("safe-model-score",)), _research_action_safe_model),
    (frozenset(("spot-receipt-replay",)), _research_action_spot_receipt),
    (frozenset(("trend-replay",)), _research_action_trend_replay),
    (frozenset(("factor-ic-lab",)), _research_action_factor_ic),
    (frozenset(("verify-release-attestation", "verify-prospective-release")), _research_action_verify_release),
    (frozenset(("prospective-release-draft",)), _research_action_prospective_release_draft),
    (frozenset(('premium-research', 'lead-lag-research')), _research_action_premium_research),
    (frozenset(('twap-preview', 'execution-choice-preview', 'adaptive-twap-preview')), _research_action_twap_preview),
    (frozenset(('stop-preview',)), _research_action_stop_preview),
    (frozenset(('arm-policy-read', 'arm-policy-save')), _research_action_arm_policy),
    (frozenset(('credit-packages', 'credit-replay')), _research_action_credit),
    (frozenset(('fairprice-observe', 'fairprice-read')), _research_action_fairprice_observe),
    (frozenset(('feed-divergence-screen', 'feed-divergence-lock')), _research_action_feed_divergence_screen),
    (frozenset(('shadow-drift-screen',)), _research_action_shadow_drift_screen),
    (frozenset(('postfill-check',)), _research_action_postfill_check),
    (frozenset(('prospective-register', 'prospective-status', 'prospective-evaluate',
                'prospective-assess-multiplicity')), _research_action_prospective_register),
    (OPERATOR_ACTIONS, _research_action_operator_actions),
    (frozenset(('fractional-sizing',)), _research_action_fractional_sizing),
    (frozenset(('experiment-scorecard',)), _research_action_experiment_scorecard),
    (frozenset(('universe-manifest',)), _research_action_universe_manifest),
    (frozenset(("watchlist-save", "watchlist-read")), _research_action_watchlists),
    (frozenset(('market-products',)), _research_action_market_products),
    (frozenset(('execution-model-calibrate',)), _research_action_execution_model_calibrate),
    (frozenset(('execution-calibration',)), _research_action_execution_calibration),
    (frozenset(('walk-forward',)), _research_action_walk_forward),
    (frozenset(('portfolio-replay', 'portfolio-read', 'portfolio-list')), _research_action_portfolio_replay),
    (frozenset(("reference-decision-audit",)), _reference_decision_audit),
    (frozenset(('combine-oos',)), _research_action_combine_oos),
    (frozenset(('strategy-retirement-screen',)), _research_action_strategy_retirement_screen),
    (frozenset(('margin-pairs-replay',)), _research_action_margin_pairs_replay),
    (frozenset(('margin-markets', 'margin-preview', 'margin-replay')), _research_action_margin_markets),
    (frozenset(('depth-audit',)), _research_action_depth_audit),
    (frozenset(('diagnostic',)), _research_action_diagnostic),
    (frozenset(('robustness',)), _research_action_robustness),
    (frozenset(('return-bootstrap',)), _research_action_return_bootstrap),
    (frozenset(('replay', 'execution-quality')), _research_action_replay),
    (frozenset(('rebalance',)), _research_action_rebalance),
    (frozenset(('entry-lock-add', 'entry-locks')), _research_action_entry_lock_add),
    (frozenset(('replay-checkpoint', 'replay-resume')), _research_action_replay_checkpoint),
    (frozenset(('coverage', 'market-screen', 'market-breadth', 'return-correlations', 'experiment-run', 'strategy-audit')), _research_action_coverage),
    (frozenset(('campaign-status', 'experiment-list', 'experiment-status', 'registry-page', 'annotation-add', 'annotation-list')), _research_action_campaign_status),
    (frozenset(('job-recover', 'job-catch-up', 'job-interrupt')), _research_action_job_recover),
    (frozenset(('technicals', 'spreads', 'trade-flow', 'candles')), _research_action_technicals),
    (frozenset(('claim-check',)), _research_action_claim_check),
    (frozenset(('review',)), _research_action_review),
    (PROTOCOL_ACTIONS, _research_action_protocol_actions),
)


def research_action(root, action, value=None, *, store="live", at=None):
    """Dispatch bounded paper-only research actions with strict store and clock rules."""
    root = Path(root)
    if not isinstance(action, str):
        raise ValueError("invalid research action")
    if store not in ("live", "demo"):
        raise ValueError("invalid research store")
    if at is not None and action not in ("review", "outcomes", "tick"):
        raise ValueError("protocol mutations use the actual clock, without --at overrides")
    for names, handler in _RESEARCH_HANDLERS:
        if action in names:
            return handler(root, action, value, store, at)
    actions = {"register": "register", "shadow-open": "open_shadow", "shadow-close": "settle_shadow",
               "schedule": "schedule", "pause": "pause", "resume": "resume", "list": "overview"}
    if action not in actions and action != "tick":
        raise ValueError("unknown research action")
    root.mkdir(parents=True, exist_ok=True)
    with ResearchLedger(root / "research.sqlite3") as ledger:
        if action == "tick":
            db = _market_db(root)
            try:
                # One job per supervised worker: the worker deadline covers one replay, not every due job at once.
                return ledger.run_due(db, at or now_utc().isoformat(), store=store, limit=1)
            finally:
                db.c.close()
        method = getattr(ledger, actions[action])
        return method() if action == "list" else method(value)


# Kept together with the only research action dispatcher to avoid pass-through modules.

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
        inputs = [protocol.observation(request[side], cutoff) for side in ("left", "right")]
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
        result["reason"] = "MISSING_INPUT"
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
        elif request["operation"] == "RATIO" and _number(right["value"]) == 0:
            result["reason"] = "ZERO_DENOMINATOR"
        else:
            with localcontext() as context:
                context.prec = 160
                context.rounding = ROUND_HALF_EVEN
                a, b = (_number(row["value"]) for row in inputs)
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
        if _number(factor["value"]) <= 0:
            raise ValueError("unit conversion factor must be positive")
    if result["status"] == "AVAILABLE":
        with localcontext() as context:
            context.prec = 160
            result["value"] = str(_number(value["value"]) * _number(factor["value"]))
        result["unit"] = request["target_unit"]
    result.update(operation="EXPLICIT_UNIT_CONVERSION", from_epoch=request["from_epoch"], unit_epoch=request["to_epoch"],
                  limitation="Supplied vintage factor, measurement/knowledge cutoffs and declared units only. No raw row is relabeled or source authenticity certified.")
    result.pop("report_id")
    result["report_id"] = digest(result)[:16]
    return result
