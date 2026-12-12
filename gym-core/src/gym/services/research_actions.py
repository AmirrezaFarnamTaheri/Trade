"""Shared bounded research actions for the CLI and local web workbench."""
from __future__ import annotations

from pathlib import Path

from ..domain.model import now_utc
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
from .actions.execution_handlers import (
    _research_action_feed_divergence_screen as _feed_divergence_handler,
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
from .research_diagnostics import convert_series as convert_series
from .research_diagnostics import derived_series as derived_series
from .research_diagnostics import review_runs as review_runs
from .research_ledger import ResearchLedger


def _research_action_feed_divergence_screen(root, action, value, store, at):
    return _feed_divergence_handler(root, action, value, store, at, clock=now_utc)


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


def _research_action_paper_workspace(root, action, value, store, at):
    from .paper_workspace import paper_workspace

    return paper_workspace(root, value, store=store)


_RESEARCH_HANDLERS = (
    (("paper-workspace",), _research_action_paper_workspace),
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
