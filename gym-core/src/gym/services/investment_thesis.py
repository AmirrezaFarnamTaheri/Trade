"""Read-only common-equity thesis monitor with finite cash-flow and residual-income scenarios.

This composes ResearchProtocol evidence. It owns no positions, orders or capital,
and neither a typed source declaration nor a scenario establishes fair value.
"""
from decimal import Decimal

from ..domain.market_models import decimal, fields, rate
from ..domain.model import iso, parse_ts
from ..domain.periods import instant
from ..domain.research_arithmetic import research_decimal_context
from ..domain.strategy import digest
from .research_grounding import _number
from .research_observations import (
    EvidenceUnavailable,
    identifier,
    require_usable,
    scaled_value,
)


BANK_RESIDUAL_INCOME = "BANK_RESIDUAL_INCOME"


def _text(value, label):
    if type(value) is not str or not value.strip() or len(value) > 512 or any(ord(c) < 32 for c in value):
        raise ValueError(f"{label} requires bounded descriptive text")
    return value


def _scenario(item, currency, *, bank=False):
    common = "name currency discount_rate terminal_multiple assumption_basis calibration_id"
    fields(item, common + (" return_on_equity payout_ratios" if bank else " growth_rates"))
    identifier(item["name"], "scenario name")
    _text(item["assumption_basis"], "scenario assumption basis")
    if item["currency"] != currency:
        basis = "book equity" if bank else "holder cash flow"
        raise ValueError(f"scenario currency must match {basis}; implicit FX is forbidden")
    if item["calibration_id"] is not None:
        raise ValueError("no empirical calibration registry is supported by this scenario model")
    if bank:
        returns, payouts = item["return_on_equity"], item["payout_ratios"]
        if (type(returns) is not list or type(payouts) is not list
                or not 1 <= len(returns) == len(payouts) <= 30):
            raise ValueError("bank scenario requires one through thirty matched annual ROE and payout assumptions")
        for roe, payout in zip(returns, payouts):
            earnings_rate, payout_rate = _number(roe), _number(payout)
            if not Decimal("-1") <= earnings_rate <= Decimal("2") or not 0 <= payout_rate <= 1:
                raise ValueError("bank ROE and payout assumptions exceed the bounded scenario")
            if earnings_rate < 0 and payout_rate != 0:
                raise ValueError("negative bank earnings cannot fund a proportional dividend in this model")
        if not rate(item["discount_rate"], "cost of equity"):
            raise ValueError("bank residual income requires a positive cost of equity")
    else:
        growth = item["growth_rates"]
        if type(growth) is not list or not 1 <= len(growth) <= 30:
            raise ValueError("scenario requires one through thirty annual growth assumptions")
        for value in growth:
            if not Decimal("-1") <= _number(value) <= Decimal("2"):
                raise ValueError("annual growth assumptions must lie between -1 and 2")
        rate(item["discount_rate"], "discount rate")
    if decimal(item["terminal_multiple"], "terminal multiple") > 100:
        raise ValueError("terminal multiple exceeds bounded model support")
    return dict(item)


def _costs(item, currency):
    fields(item, "status currency data compute labor other basis")
    if item["status"] not in ("UNKNOWN", "DECLARED_SCENARIO") or item["currency"] != currency:
        raise ValueError("workflow costs require an explicit status and the scenario currency")
    _text(item["basis"], "cost basis")
    amounts = [item[k] for k in ("data", "compute", "labor", "other")]
    if item["status"] == "UNKNOWN":
        if any(value is not None for value in amounts):
            raise ValueError("unknown workflow costs must be null rather than assumed zero")
        total = None
    else:
        with research_decimal_context(160):
            total = str(sum((decimal(value, "workflow cost") for value in amounts), Decimal(0)))
    return {**item, "total": total, "observed_cost_verified": False}


def _invalidation_rules(rows):
    if type(rows) is not list or len(rows) > 16:
        raise ValueError("invalidation rules require at most sixteen explicit conditions")
    for rule in rows:
        fields(rule, "reference operator threshold unit reason")
        if rule["operator"] not in ("LT", "LE", "GT", "GE", "EQ", "NE"):
            raise ValueError("unsupported invalidation operator")
        _number(rule["threshold"])
        identifier(rule["unit"], "invalidation unit")
        _text(rule["reason"], "invalidation reason")
    return rows


def _input_contract(request, now):
    bank = type(request) is dict and "valuation_model" in request
    common = ("thesis_id subject claim_id as_of expires_at synthetic claim_kind shares_reference "
              "holder_rights_reference scenarios invalidation_rules max_age_seconds workflow_costs")
    fields(request, common + (" valuation_model book_equity_reference" if bank else " cashflow_reference"))
    if bank and request["valuation_model"] != BANK_RESIDUAL_INCOME:
        raise ValueError("unsupported explicit sector valuation model")
    identifier(request["thesis_id"], "thesis ID")
    identifier(request["subject"], "subject")
    identifier(request["claim_id"], "claim ID")
    if type(request["synthetic"]) is not bool:
        raise ValueError("synthetic must be a boolean")
    if request["claim_kind"] != "COMMON_EQUITY":
        raise ValueError("this model supports only an explicitly declared common-equity claim")
    if type(request["as_of"]) is not str or type(request["expires_at"]) is not str:
        raise ValueError("thesis cutoff and expiry require zoned timestamps")
    cutoff, expiry = parse_ts(request["as_of"]), parse_ts(request["expires_at"])
    if cutoff > now or expiry <= cutoff:
        raise ValueError("thesis cutoff must be known and expiry must follow it")
    if type(request["max_age_seconds"]) is not int or not 1 <= request["max_age_seconds"] <= 366 * 86400:
        raise ValueError("fact freshness requires integer seconds up to 366 days")
    scenarios = request["scenarios"]
    if type(scenarios) is not list or not 1 <= len(scenarios) <= 16:
        raise ValueError("thesis requires one through sixteen named scenarios")
    _invalidation_rules(request["invalidation_rules"])
    return cutoff, expiry


def _resolve(protocol, reference, cutoff, now, freshness, usage):
    result = protocol.resolve_observation(reference, cutoff, consumed_at=now, usage=usage)
    if result["status"] != "AVAILABLE_DECLARED":
        raise EvidenceUnavailable(result["reason"], result["related_ids"])
    row = result["observation"]
    require_usable(row, at=now, usage="DISPLAY")
    period_end = parse_ts(row["evidence"]["reporting_context"]["period_end"])
    if not 0 <= (now - period_end).total_seconds() <= freshness:
        raise EvidenceUnavailable("STALE_EVIDENCE", [row["observation_id"]])
    return row


def _claims(rows, subject, claim_id, *, bank=False):
    opening, shares, rights = rows
    if any(row["subject"] != subject for row in rows):
        raise ValueError("all valuation facts must refer to the same explicit subject")
    ce, se, re = (row["evidence"] for row in rows)
    if any(item["reporting_context"]["dimensions"].get("claim_id") != claim_id for item in (ce, se, re)):
        raise ValueError("opening value, share base and holder rights must name the same explicit claim ID" if bank else
                         "cash flow, share base and holder rights must name the same explicit claim ID")
    context = ce["reporting_context"]
    if bank:
        if (ce["measure"]["kind"] != "MONEY" or context["concept"] != "CommonEquityBookValue"
                or context["basis"] != "INSTANT" or context["dimensions"].get("scope") != "equity-holders"):
            raise ValueError("bank model needs explicitly declared common-equity book value, not total assets or equity")
        if any(item["reporting_context"]["dimensions"].get("sector") != "banking" for item in (ce, se, re)):
            raise ValueError("bank model requires a consistent declared banking sector on all source facts")
        if parse_ts(context["period_end"]) != parse_ts(se["reporting_context"]["period_end"]):
            raise ValueError("bank book value and share count require the same reporting instant")
    else:
        if ce["measure"]["kind"] != "MONEY" or context["concept"] != "HolderDistributableCashFlow":
            raise ValueError("issuer revenue or another measure is not holder-distributable cash flow")
        if context["basis"] != "DURATION" or context["dimensions"].get("scope") != "equity-holders":
            raise ValueError("cash-flow reporting context must describe the common-equity holders")
        days = (parse_ts(context["period_end"]) - parse_ts(context["period_start"])).total_seconds() / 86400
        if not 364 <= days <= 367:
            raise ValueError("this model requires an explicit annual cash-flow period; no inferred annualization")
    if se["measure"]["kind"] != "SHARES" or se["reporting_context"]["concept"] != "SharesOutstanding":
        raise ValueError("share base needs a typed SharesOutstanding fact")
    if se["reporting_context"]["basis"] != "INSTANT":
        raise ValueError("share base must be an instantaneous count")
    if re["measure"]["kind"] != "TEXT" or re["reporting_context"]["concept"] != "CommonEquityResidualClaim":
        raise ValueError("holder rights need an explicit source-linked common-equity residual-claim declaration")
    base, count = scaled_value(opening), scaled_value(shares)
    if count <= 0:
        raise ValueError("share base must be strictly positive")
    if base <= 0:
        raise EvidenceUnavailable("NONPOSITIVE_COMMON_EQUITY_BOOK_VALUE" if bank else "NONPOSITIVE_HOLDER_CASH_FLOW",
                                  [opening["observation_id"]])
    return base, count, ce["measure"]["currency"]


def _triggered(rule, row):
    if row["unit"] != rule["unit"]:
        raise ValueError("invalidation threshold unit must match its evidence; no implicit conversion")
    left, right = scaled_value(row), _number(rule["threshold"])
    comparisons = {"LT": left < right, "LE": left <= right, "GT": left > right,
                   "GE": left >= right, "EQ": left == right, "NE": left != right}
    return {"triggered": comparisons[rule["operator"]], "reason": rule["reason"],
            "observation_id": row["observation_id"], "value": str(left), "unit": row["unit"],
            "operator": rule["operator"], "threshold": rule["threshold"],
            "threshold_status": "USER_DECLARED_UNCALIBRATED"}


def _dcf(base, shares, scenario, source_ids):
    with research_decimal_context(160):
        discount = 1 + Decimal(scenario["discount_rate"])
        flow, present, projection = base, Decimal(0), []
        for year, growth in enumerate(scenario["growth_rates"], 1):
            flow *= 1 + Decimal(growth)
            discounted = flow / (discount ** year)
            present += discounted
            projection.append({"year": year, "holder_cash_flow": str(flow), "present_value": str(discounted),
                               "currency": scenario["currency"], "basis_observation_ids": source_ids,
                               "status": "HYPOTHETICAL_NOT_OBSERVED"})
        terminal = flow * Decimal(scenario["terminal_multiple"])
        terminal_present = terminal / discount ** len(projection)
        present += terminal_present
        return {"name": scenario["name"], "currency": scenario["currency"], "annual_projection": projection,
                "terminal_value": str(terminal), "terminal_present_value": str(terminal_present),
                "holder_claim_present_value": str(present), "intrinsic_scenario_per_share": str(present / shares),
                "per_share_unit": scenario["currency"] + "/share", "assumptions": scenario,
                "probability": None, "calibration_status": "UNESTABLISHED", "decimal_precision": 160}


def _bank_residual_income(base, shares, scenario, source_ids):
    """Clean-surplus scenario: opening book plus discounted excess earnings.

    ROE applies to beginning common equity. Payouts are proportional to
    positive earnings. No capital adequacy, issuance, buybacks, OCI or legal
    distributability are inferred, and the terminal is residual income only.
    """
    with research_decimal_context(160):
        cost = Decimal(scenario["discount_rate"])
        book, present, projection = base, base, []
        for year, (roe, payout) in enumerate(zip(scenario["return_on_equity"], scenario["payout_ratios"]), 1):
            earnings = book * Decimal(roe)
            dividends = earnings * Decimal(payout)
            residual = earnings - book * cost
            discounted = residual / ((1 + cost) ** year)
            closing = book + earnings - dividends
            if closing <= 0:
                raise ValueError("bank clean-surplus projection requires positive common equity in every year")
            projection.append({"year": year, "opening_book_equity": str(book), "earnings": str(earnings),
                               "dividends": str(dividends), "closing_book_equity": str(closing),
                               "residual_income": str(residual), "present_value": str(discounted),
                               "currency": scenario["currency"], "basis_observation_ids": source_ids,
                               "status": "HYPOTHETICAL_NOT_OBSERVED"})
            present += discounted
            book = closing
        terminal = residual * Decimal(scenario["terminal_multiple"])
        terminal_present = terminal / ((1 + cost) ** len(projection))
        present += terminal_present
        return {"name": scenario["name"], "currency": scenario["currency"], "annual_projection": projection,
                "opening_book_equity": str(base), "terminal_value": str(terminal),
                "terminal_present_value": str(terminal_present), "holder_claim_present_value": str(present),
                "intrinsic_scenario_per_share": str(present / shares), "per_share_unit": scenario["currency"] + "/share",
                "assumptions": scenario, "probability": None, "calibration_status": "UNESTABLISHED",
                "decimal_precision": 160, "clean_surplus_assumed": True, "capital_adequacy_verified": False,
                "sector_classification_verified": False, "terminal_basis": "FINAL_YEAR_RESIDUAL_INCOME_MULTIPLE"}


def evaluate_thesis(protocol, request):
    """Produce a deterministic review/abstention report; no financial or promotion calls."""
    now = instant(protocol.clock())
    cutoff, expiry = _input_contract(request, now)
    result = {"schema": "documentary-investment-thesis/1", "thesis_id": request["thesis_id"],
              "request_digest": digest(request), "subject": request["subject"], "claim_id": request["claim_id"], "as_of": iso(cutoff),
              "consumed_at": iso(now), "expires_at": iso(expiry), "synthetic": request["synthetic"],
              "status": "ABSTAIN", "reason": None, "facts": [], "invalidation": [], "scenarios": [],
              "workflow_costs": None, "market_mark": None, "account_nav": None,
              "source_authenticity_verified": False, "rights_verified": False, "holder_rights_verified": False,
              "funded_authority": False, "order_submitted": False, "promotion_authority": False,
              "task_utility": "NOT_MEASURED", "prospective_evidence": "NOT_ESTABLISHED",
              "model": "finite-annual-holder-cashflow-scenarios/1", "model_training_used": False,
              "limitation": "Declared documentary inputs and hypothetical growth, discount and terminal assumptions. "
                            "No primary-source authenticity, entitlement, calibrated probability, price target or task utility is inferred."}
    if request.get("valuation_model") == BANK_RESIDUAL_INCOME:
        result.update(model="finite-bank-common-equity-residual-income/1",
                      limitation="Declared common-equity book value, banking sector, ROE, payout and cost of equity. "
                                 "Clean surplus and fixed shares are assumptions; no capital adequacy, legal dividends, "
                                 "source authenticity, calibrated price target or task utility is verified.")
    if now >= expiry:
        result["reason"] = "THESIS_EXPIRED"
        result["report_id"] = digest(result)
        return result
    if protocol.conn.in_transaction:
        raise ValueError("thesis evaluation requires its own read snapshot")
    protocol.conn.execute("BEGIN")
    try:
        _evaluate_snapshot(protocol, request, result, cutoff, now)
    except EvidenceUnavailable as error:
        result.update(status="ABSTAIN", reason=error.reason, related_ids=list(error.observation_ids))
    finally:
        protocol.conn.rollback()
    result["report_id"] = digest(result)
    return result


def _evaluate_snapshot(protocol, request, result, cutoff, now):
    bank = request.get("valuation_model") == BANK_RESIDUAL_INCOME
    base_reference = "book_equity_reference" if bank else "cashflow_reference"
    rows = [_resolve(protocol, request[name], cutoff, now, request["max_age_seconds"], usage)
            for name, usage in ((base_reference, "DERIVE"), ("shares_reference", "DERIVE"),
                                ("holder_rights_reference", "RESEARCH_READ"))]
    base, shares, currency = _claims(rows, request["subject"], request["claim_id"], bank=bank)
    result["facts"] = rows
    scenarios = [_scenario(item, currency, bank=bank) for item in request["scenarios"]]
    if len({item["name"] for item in scenarios}) != len(scenarios):
        raise ValueError("scenario names must be distinct")
    result["workflow_costs"] = _costs(request["workflow_costs"], currency)
    for rule in request["invalidation_rules"]:
        row = _resolve(protocol, rule["reference"], cutoff, now, request["max_age_seconds"], "DERIVE")
        result["invalidation"].append(_triggered(rule, row))
    if any(row["triggered"] for row in result["invalidation"]):
        result.update(status="INVALIDATED", reason="EXPLICIT_INVALIDATION_CONDITION")
        return
    if result["workflow_costs"]["status"] == "UNKNOWN":
        result["reason"] = "WORKFLOW_COST_UNKNOWN"
        return
    source_ids = [row["observation_id"] for row in rows]
    evaluate = _bank_residual_income if bank else _dcf
    result["scenarios"] = [evaluate(base, shares, item, source_ids) for item in scenarios]
    result.update(status="HYPOTHETICAL_REVIEW", reason="SOURCE_AND_RIGHTS_DECLARATIONS_REQUIRE_INDEPENDENT_REVIEW")
