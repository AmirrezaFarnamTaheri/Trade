"""Conservative observational allocation using the existing native capital ranker."""

from datetime import timedelta
from decimal import Decimal
from fractions import Fraction

from .accounting.capital import (
    CapitalArbiter,
    CapitalBudgetRequest,
    RankedCapitalRequest,
)
from .decision_workflow import BASE_EXPONENT, SYMBOLS
from .execution.feasibility import compute_worst_case_fee_envelope
from .market_models import instant
from .model import iso
from .paper_financial_actions import pending_cash_fx
from .paper_instruments import (
    CASH_SCALES,
    account_instruments,
    cash_scale,
    instrument_set,
    require_available,
)
from .persistent_paper_treasury import require_trading_access, reserved_quanta
from .portfolio_evidence_review import ASSET_CLASSES
from .portfolio_horizon_review import MULTI_QUOTE_SCHEMA, review_quote
from .portfolio_review_routing import holding_exposure


def _ceil(value):
    return -(-value.numerator // value.denominator)


def _instruments(account, request, consumed_at, quote):
    if "instruments" in account:
        bundles = (account_instruments(account) if request["schema"] == MULTI_QUOTE_SCHEMA
                   else instrument_set(account["instruments"], quote_scale=quote))
        contracts = {bundle.base.asset: bundle for bundle in bundles.values() if bundle.quote == quote}
        unavailable = []
        for asset, bundle in contracts.items():
            try:
                require_available(bundle, instant(request["as_of"]))
                require_available(bundle, consumed_at)
            except ValueError:
                unavailable.append(asset)
        return contracts, sorted(unavailable)
    return {}, []


def _scales(account, contracts, quote, *, multi=False):
    if "instruments" in account:
        scales = {asset: bundle.base.atomic_exponent for asset, bundle in contracts.items()}
    else:
        scales = {symbol[:-4]: BASE_EXPONENT for symbol in SYMBOLS}
    canonical = ({**CASH_SCALES, **{bundle.base.asset: bundle.base.atomic_exponent
                  for bundle in account_instruments(account).values()}} if multi else {**scales, quote.asset: quote.atomic_exponent})
    for row in account["report"]["account"]["balances"]:
        expected = canonical.get(row["asset"])
        if expected is None or row["atomic_exponent"] != expected:
            raise ValueError("holding denomination differs from the canonical instrument contract")
    return scales


def _balances(account, category):
    result = {}
    for row in account["report"]["account"]["balances"]:
        if row["class"] in category:
            result[row["asset"]] = result.get(row["asset"], 0) + int(row["quanta"])
    return result


def _resources(request, account, consumed_at):
    projection = account["report"]["account"]
    quote = review_quote(request, account)
    multi = request["schema"] == MULTI_QUOTE_SCHEMA
    exposure = holding_exposure(projection, request["marks"], quote_asset=quote.asset)
    values = [value for asset, value in exposure["values"].items() if asset != quote.asset]
    gross = None if any(value is None for value in values) else _ceil(sum(values, Fraction(0)) * 10**quote.atomic_exponent)
    available = _balances(account, {"ASSET_AVAILABLE"})
    cash = available.get(quote.asset, 0)
    contracts, unavailable = _instruments(account, request, consumed_at, quote)
    return {"available": available, "holdings": _balances(account, ASSET_CLASSES), "gross": gross,
            "cash": max(0, cash - request["minimum_cash_quanta"]), "native_cash": cash,
            "missing_assets": exposure["missing_assets"], "scales": _scales(account, contracts, quote, multi=multi),
            "quote": quote, "contracts": contracts, "unavailable_instruments": unavailable}


def _account_blockers(account, consumed_at, pending, *, multi=False):
    result = []
    if account["report"]["account"]["reconciliation_breaks"]:
        result.append("NATIVE_RECONCILIATION_BREAK")
    if account["pending_order_ids"] or account["pending_treasury_movements"] or pending:
        result.append("NATIVE_OPERATIONS_PENDING")
    if multi and pending_cash_fx(account["report"]["account"]["balances"]):
        result.append("NATIVE_FX_SETTLEMENT_PENDING")
    try:
        require_trading_access(account["treasury"], consumed_at)
    except ValueError:
        result.append("NATIVE_TRADING_ACCESS_UNAVAILABLE")
    return result


def _cost(row, marks, resources, *, bid=False):
    scales, quote = resources["scales"], resources["quote"]
    if row["asset"] not in marks or row["asset"] not in scales:
        return 0
    price = Fraction(Decimal(marks[row["asset"]]["bid_quote" if bid or row["signal"] == "EXIT" else "ask_quote"]))
    return _ceil(Fraction(row["quantity_quanta"], 10**scales[row["asset"]]) * price * 10**quote.atomic_exponent)


def _minimum_fee(row, marks, resources):
    bundle = resources["contracts"].get(row["asset"])
    if bundle is None or row["signal"] == "HOLD":
        return 0
    quote = resources["quote"]
    gross = Fraction(_cost(row, marks, resources), 10**quote.atomic_exponent)
    rules = bundle.execution_rules
    return compute_worst_case_fee_envelope(gross, rules.taker_fee_rate, quote.atomic_exponent,
                                          rules.max_expected_partial_fills)


def _ranked(request, resources):
    objectives = {row["objective_id"]: row for row in request["objectives"]}
    marks = {row["asset"]: row for row in request["marks"]}
    rows = {row["proposal_id"]: row for row in request["proposals"]}
    candidates = []
    for row in rows.values():
        objective = objectives[row["objective_id"]]
        value = _cost(row, marks, resources)
        candidate = CapitalBudgetRequest(row["strategy_id"], row["objective_id"], "paper", request["account_id"],
            resources["quote"].asset, value + row["fee_quote_quanta"], row["horizon_seconds"],
            Decimal(row["expected_net_wealth_quote"]), 1)
        candidates.append(RankedCapitalRequest(row["proposal_id"], objective["priority_rank"], candidate,
                                              resources["quote"].amount(value)))
    arbiter = CapitalArbiter(capital_floor_quote=Decimal("1"), lock_floor_seconds=60)
    return [rows[row.lease_id] for row in arbiter.rank(candidates)], objectives, marks


def _common_status(row, request, objective, resources, marks, consumed_at):
    if consumed_at - instant(row["observed_at"]) > timedelta(seconds=request["max_proposal_age_seconds"]):
        return "WAIT_STALE_PROPOSAL"
    if not objective["min_horizon_seconds"] <= row["horizon_seconds"] <= objective["max_horizon_seconds"]:
        return "WAIT_OBJECTIVE_HORIZON"
    if row["asset"] not in resources["scales"]:
        return "WAIT_UNSUPPORTED_INSTRUMENT"
    if row["signal"] == "HOLD":
        return "PRESERVE_HOLDING"
    if row["signal"] == "ENTRY" and resources["holdings"].get(row["asset"], 0):
        return "PRESERVE_ALREADY_HELD"
    if row["asset"] in resources["unavailable_instruments"]:
        return "WAIT_INSTRUMENT_UNAVAILABLE"
    if row["asset"] not in marks:
        return "WAIT_MISSING_MARK"
    if row["fee_quote_quanta"] < _minimum_fee(row, marks, resources):
        return "WAIT_PINNED_FEE_ENVELOPE"
    return None


def _conflicts(rows):
    grouped = {}
    for row in rows:
        grouped.setdefault(row["asset"], set()).add((row["signal"], row["quantity_quanta"]))
    return {asset for asset, intents in grouped.items() if len(intents) > 1}


def _entry_status(row, request, objective, resources, budget, cost):
    total = cost + row["fee_quote_quanta"]
    if Decimal(row["expected_net_wealth_quote"]) <= 0:
        return "WAIT_NONPOSITIVE_DECLARED_VALUE"
    if resources["gross"] is None:
        return "WAIT_UNKNOWN_HOLDING_EXPOSURE"
    if total > budget["cash"]:
        return "WAIT_AVAILABLE_CASH"
    if total + budget["entry"] > request["max_entry_quote_quanta"]:
        return "WAIT_TOTAL_ENTRY_BUDGET"
    if total + budget["objectives"].get(row["objective_id"], 0) > objective["max_entry_quote_quanta"]:
        return "WAIT_OBJECTIVE_ENTRY_BUDGET"
    if resources["gross"] + budget["gross_added"] + cost > request["max_gross_exposure_quote_quanta"]:
        return "WAIT_GROSS_EXPOSURE_CAP"
    budget["cash"] -= total
    budget["entry"] += total
    budget["gross_added"] += cost
    budget["objectives"][row["objective_id"]] = budget["objectives"].get(row["objective_id"], 0) + total
    return "SELECTED_ENTRY_SCENARIO"


def _exit_status(row, resources, budget):
    if row["quantity_quanta"] > resources["available"].get(row["asset"], 0):
        return "WAIT_AVAILABLE_HOLDING"
    if row["fee_quote_quanta"] > budget["cash"]:
        return "WAIT_AVAILABLE_CASH"
    budget["cash"] -= row["fee_quote_quanta"]
    return "SELECTED_EXIT_SCENARIO"


def _select(row, request, objective, resources, marks, consumed_at, budget, conflicts, used, blockers):
    status = _common_status(row, request, objective, resources, marks, consumed_at)
    if row["asset"] in conflicts:
        return "WAIT_CONFLICTING_ASSET_INTENT"
    if status is not None:
        return status
    if blockers:
        return "WAIT_NATIVE_ACCOUNT_STATE"
    if row["asset"] in used:
        return "WAIT_DUPLICATE_ASSET_INTENT"
    if row["signal"] == "EXIT":
        return _exit_status(row, resources, budget)
    return _entry_status(row, request, objective, resources, budget, _cost(row, marks, resources))


def source_account(account):
    return {**{key: account[key] for key in ("state_id", "revision", "account_id", "owner_id", "mandate_id",
                                            "recorded_at", "decision_as_of", "report_sha256")},
            "financial_head": account["report"]["financial_head"], "balances": account["report"]["account"]["balances"],
            "treasury": account["treasury"], "instruments": account.get("instruments")}


def arbitrate_horizons(request, account, consumed_at, pending=()):
    resources = _resources(request, account, consumed_at)
    ranked, objectives, marks = _ranked(request, resources)
    multi = request["schema"] == MULTI_QUOTE_SCHEMA
    blockers = _account_blockers(account, consumed_at, pending, multi=multi)
    budget = {"cash": resources["cash"], "entry": 0, "gross_added": 0, "objectives": {}}
    conflicts, used, items = _conflicts(ranked), set(), []
    for row in ranked:
        objective = objectives[row["objective_id"]]
        status = _select(row, request, objective, resources, marks, consumed_at, budget, conflicts, used, blockers)
        if status.startswith("SELECTED_"):
            used.add(row["asset"])
        items.append({"proposal_id": row["proposal_id"], "strategy_id": row["strategy_id"],
            "objective_id": row["objective_id"], "purpose": objective["purpose"], "asset": row["asset"],
            "signal": row["signal"], "quantity_quanta": str(row["quantity_quanta"]),
            "atomic_exponent": resources["scales"].get(row["asset"]), "horizon_seconds": row["horizon_seconds"],
            "priority_rank": objective["priority_rank"], "status": status,
            "scenario_principal_quote_quanta": str(_cost(row, marks, resources)),
            "minimum_pinned_fee_quote_quanta": str(_minimum_fee(row, marks, resources)),
            "declared_fee_quote_quanta": str(row["fee_quote_quanta"])})
    selected = [row["proposal_id"] for row in items if row["status"].startswith("SELECTED_")]
    gross = resources["gross"]
    primary = cash_scale(account.get("quote_asset", "USDT"))
    protected = reserved_quanta(account["treasury"])
    return {"status": "SCENARIO_SELECTED" if selected else "NO_SCENARIO_ACTION",
        "as_of": request["as_of"], "expires_at": request["expires_at"], "consumed_at": iso(consumed_at),
        "source_account": source_account(account), "items": items, "selected_proposal_ids": selected,
        "pending_operation_ids": list(pending), "account_blockers": blockers,
        "resources": {"quote_asset": resources["quote"].asset, "quote_atomic_exponent": resources["quote"].atomic_exponent,
            "native_available_quote_quanta": str(resources["native_cash"]),
            "protected_treasury_quote_quanta": str(protected if primary == resources["quote"] else 0),
            **({"primary_treasury_reserve": {"asset": primary.asset, "atomic_exponent": primary.atomic_exponent,
                                           "quanta": str(protected)},
                "execution_sleeve_assets": sorted(resources["scales"])} if multi else {}),
            "minimum_cash_quanta": str(request["minimum_cash_quanta"]),
            "remaining_scenario_cash_quanta": str(budget["cash"]),
            "selected_entry_quote_quanta": str(budget["entry"]),
            "initial_gross_exposure_quote_quanta": None if gross is None else str(gross),
            "risk_test_gross_exposure_quote_quanta": None if gross is None else str(gross + budget["gross_added"]),
            "max_gross_exposure_quote_quanta": str(request["max_gross_exposure_quote_quanta"]),
            "objective_entry_quote_quanta": {key: str(value) for key, value in sorted(budget["objectives"].items())},
            "missing_mark_assets": resources["missing_assets"],
            "unavailable_instrument_assets": resources["unavailable_instruments"]},
        "ranking_policy": "NATIVE_CAPITAL_ARBITER_DECLARED_RANK_EXACT_VALUE_PER_CAPITAL_TIME",
        "risk_basis": ("ALL_POSITIVE_NONSELECTED_QUOTE_HOLDINGS_AT_BID_PLUS_ENTRY_PRINCIPAL_AT_ASK_NO_EXIT_NETTING"
                       if multi else "POSITIVE_NONCASH_HOLDINGS_AT_BID_PLUS_ENTRY_PRINCIPAL_AT_ASK_NO_EXIT_NETTING"),
        "scenario_basis": "DECLARED_UNQUALIFIED_PROPOSALS_AND_QUOTES_NOT_EXECUTION_FEASIBILITY",
        "financial_arbitration": "OBSERVATIONAL_SCENARIO_STRAT_04_RUNTIME_GATE_RETAINED",
        "projected_exit_proceeds_used_as_cash": False, "scenario_allocations_are_reservations": False,
        "financial_account_updated": False, "order_submitted": False, "funded_authority": False,
        "strategy_qualification_granted": False, "promotion_authority": False,
        "expected_value_calibration": "NOT_ESTABLISHED", "source_authenticity_verified": False}
