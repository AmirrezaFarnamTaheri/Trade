"""Compose native causal strategies and portfolio replay after treasury partitioning."""

from decimal import Decimal
from functools import partial

from ..domain.autonomous_paper import SCHEMA_V2, cost_model
from ..domain.market_models import instant
from ..domain.research_arithmetic import research_decimal_context
from .autonomous_paper_results import (
    _conservation,
    capture_intent,
    native_result,
    report_result,
)
from .autonomous_paper_sources import frozen_market, market_preflight
from .autonomous_paper_treasury import reserve_treasury
from .portfolio import portfolio


def _replay_account(database, root, request, account, treasury, store):
    intents = []

    out = portfolio(database, sorted(account["symbols"]), instant(request["from"]), instant(request["to"]),
        resolution=request["resolution"], cash=Decimal(treasury["investable_cash"]),
        cost=cost_model(account["cost"]), strategy_id=request["strategy"]["id"], params=request["strategy"]["params"],
        rules_mode="point-in-time", store=store, policy=account["policy"], venue=account["venue"],
        booked_accounting=True, intent_sink=partial(capture_intent, intents))
    return native_result(root, account, treasury, out, intents)


def run_autonomous_replay(root, registration, store):
    if registration["request"]["schema"] == SCHEMA_V2:
        from .autonomous_paper_shared import run_shared_autonomous_replay

        return run_shared_autonomous_replay(root, registration, store)
    request, results = registration["request"], []
    with frozen_market(root, registration["source"]) as database, research_decimal_context(160):
        preflight = market_preflight(database, request)
        for account, inputs in zip(request["accounts"], preflight, strict=True):
            treasury = reserve_treasury(request, account, registration["request_sha256"])
            reason = treasury["reason"] or inputs["reason"]
            if reason:
                result = {"status": "NO_TRADE", "reason": reason, "run_id": None,
                          "generated_intents": [], "targets": [], "conservation": _conservation(account, treasury, None)}
            else:
                try:
                    result = _replay_account(database, root, request, account, treasury, store)
                except ValueError as error:
                    if str(error) != "no qualified quotes for any portfolio market":
                        raise
                    result = {"status": "NO_TRADE", "reason": "NO_QUALIFIED_MARKET_OBSERVATIONS", "run_id": None,
                        "generated_intents": [], "targets": [], "conservation": _conservation(account, treasury, None)}
            if (result["reason"] == "STRATEGY_NO_TRADE"
                    and not any(row["fresh_prior_quotes_at_bar_close"] for row in inputs["markets"])):
                result["reason"] = "NO_FRESH_PRIOR_QUOTE_AT_BAR_CLOSE"
            results.append({"scope": treasury["scope"], "treasury": treasury, "source_preflight": inputs, **result})
    return report_result(registration, results)
