"""Exact research reconciliations and non-destructive declared adjustments."""

from fractions import Fraction

from .financial_statements import (
    CASH_FX_TOTAL,
    GAAP,
    calculation_context,
    canonical,
    computed_number,
    number,
    residual,
    text,
    token,
)
from .market_models import fields
from .strategy import digest

CASH = "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"
CASH_CHANGE = "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseIncludingExchangeRateEffect"
TOTAL_EQUITY = "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"


def _concept(row, allowed):
    if row["concept"] not in {"{" + GAAP + "}" + value for value in allowed}:
        raise ValueError("check binding has the wrong accounting concept")


def _common(rows, *, same_period):
    identities = []
    for row in rows:
        context = row["context"]
        identity = {"entity": context["entity"], "dimensions": context["dimensions"], "unit": row["unit"]}
        if same_period:
            identity.update(basis=context["basis"], start=context["start"], end=context["end"])
        identities.append(digest(identity))
    if len(set(identities)) != 1:
        raise ValueError("reconciliation cannot mix entity, dimensions, currency/unit or reporting periods")


def _rows(bindings, selected):
    result = {}
    for name, label in bindings.items():
        if label is not None:
            token(label, "binding label")
            if label not in selected:
                raise ValueError("check references a missing selected fact")
            result[name] = selected[label]
    labels = [label for label in bindings.values() if label is not None]
    if len(labels) != len(set(labels)):
        raise ValueError("one selected fact cannot occupy multiple accounting roles")
    return result


def _balance(bindings, selected):
    fields(bindings, "assets liabilities_and_equity")
    rows = _rows(bindings, selected)
    if len(rows) != 2:
        raise ValueError("balance check requires both explicitly selected totals")
    _concept(rows["assets"], ["Assets"])
    _concept(rows["liabilities_and_equity"], ["LiabilitiesAndStockholdersEquity"])
    _common(rows.values(), same_period=True)
    return [(rows["assets"], 1), (rows["liabilities_and_equity"], -1)]


def _equity(bindings, selected):
    fields(bindings, "assets liabilities equity noncontrolling_interest")
    rows = _rows(bindings, selected)
    if not {"assets", "liabilities", "equity"} <= set(rows):
        raise ValueError("equity bridge requires assets, liabilities and equity")
    _concept(rows["assets"], ["Assets"])
    _concept(rows["liabilities"], ["Liabilities"])
    _concept(rows["equity"], ["StockholdersEquity", TOTAL_EQUITY])
    owner_only = rows["equity"]["concept"].endswith("}StockholdersEquity")
    if owner_only != ("noncontrolling_interest" in rows):
        raise ValueError("owner equity needs explicit NCI; total equity must not count NCI twice")
    if owner_only:
        _concept(rows["noncontrolling_interest"], ["MinorityInterest"])
    _common(rows.values(), same_period=True)
    return [(row, 1 if name == "assets" else -1) for name, row in rows.items()]


def _cash(bindings, selected):
    fields(bindings, "opening closing change")
    rows = _rows(bindings, selected)
    if len(rows) != 3:
        raise ValueError("cash rollforward requires opening, closing and change facts")
    for key in ("opening", "closing"):
        _concept(rows[key], [CASH])
    _concept(rows["change"], [CASH_CHANGE])
    _common(rows.values(), same_period=False)
    opening, closing, change = (rows[key]["context"] for key in ("opening", "closing", "change"))
    if opening["end_boundary"] != change["start_boundary"] or closing["end_boundary"] != change["end_boundary"]:
        raise ValueError("cash balances must meet the duration's exact calendar boundaries")
    return [(rows["closing"], 1), (rows["opening"], -1), (rows["change"], -1)]


def _signed_bridge(bindings, selected, concepts, *, missing_message="bridge requires all explicitly selected totals"):
    """First concept is the reported total; subsequent terms are subtracted.

    Concepts are explicit and signed as reported. No missing value is zero,
    and matching arithmetic does not adjudicate accounting semantics.
    """
    fields(bindings, " ".join(concepts))
    rows = _rows(bindings, selected)
    if set(rows) != set(concepts):
        raise ValueError(missing_message)
    for role, concept in concepts.items():
        _concept(rows[role], [concept])
    _common(rows.values(), same_period=True)
    return [(rows[role], 1 if index == 0 else -1) for index, role in enumerate(concepts)]


def _cash_flow_components(bindings, selected):
    concepts = {"change": CASH_CHANGE,
                "operating": "NetCashProvidedByUsedInOperatingActivities",
                "investing": "NetCashProvidedByUsedInInvestingActivities",
                "financing": "NetCashProvidedByUsedInFinancingActivities",
                "fx": CASH_FX_TOTAL}
    return _signed_bridge(bindings, selected, concepts,
                          missing_message="cash flow components require all five explicitly selected totals")


def _gross_profit(bindings, selected):
    # Revenue = gross profit + cost of revenue. The cost concept is an
    # expense magnitude; do not guess the sign of custom or net revenue tags.
    return _signed_bridge(bindings, selected, {"revenue": "Revenues", "gross_profit": "GrossProfit",
                                               "cost_of_revenue": "CostOfRevenue"})


def _profit_attribution(bindings, selected):
    return _signed_bridge(bindings, selected, {"profit_loss": "ProfitLoss", "owner_income": "NetIncomeLoss",
                                               "noncontrolling_income": "NetIncomeLossAttributableToNoncontrollingInterest"})


def reconcile(requests, selected):
    if type(requests) is not list or len(requests) > 16:
        raise ValueError("at most 16 named reconciliation checks")
    handlers = {"BALANCE_SHEET": _balance, "EQUITY_BRIDGE": _equity, "CASH_ROLLFORWARD": _cash,
                "CASH_FLOW_COMPONENTS": _cash_flow_components, "GROSS_PROFIT_BRIDGE": _gross_profit,
                "PROFIT_ATTRIBUTION": _profit_attribution}
    result, identifiers = [], set()
    for request in requests:
        fields(request, "id kind bindings")
        identifier = token(request["id"], "check id")
        if identifier in identifiers or type(request["kind"]) is not str or request["kind"] not in handlers:
            raise ValueError("duplicate check id or unsupported reconciliation kind")
        identifiers.add(identifier)
        terms = handlers[request["kind"]](request["bindings"], selected)
        result.append({**request, **residual(terms), "fact_ids": [fact for row, _ in terms for fact in row["fact_ids"]],
                       "accounting_semantics_verified": False})
    return result


def _adjustment(request, selected, facts):
    fields(request, "id event_id selection delta unit category reason proposer reviewer decision decision_reason evidence_fact_ids")
    for key in ("id", "event_id", "selection", "proposer"):
        token(request[key], key)
    if request["selection"] not in selected:
        raise ValueError("adjustment references an unknown selection")
    selected_row = selected[request["selection"]]
    delta = number(request["delta"])
    if delta == 0 or request["unit"] != selected_row["unit"]:
        raise ValueError("adjustments need a nonzero exact delta in the selected unit")
    if request["category"] not in ("EARNINGS_NORMALIZATION", "REPORTED_ERROR_SCENARIO"):
        raise ValueError("unsupported adjustment category")
    if request["category"] == "EARNINGS_NORMALIZATION":
        _concept(selected_row, ["NetIncomeLoss"])
    if request["decision"] not in ("PROPOSED", "DISPUTED", "DECLARED_ACCEPTED", "REJECTED"):
        raise ValueError("unsupported declared adjustment decision")
    for key in ("reason", "decision_reason"):
        text(request[key], key, 1024)
    reviewer = request["reviewer"]
    if reviewer is not None:
        token(reviewer, "declared reviewer")
    if request["decision"] == "DECLARED_ACCEPTED" and (reviewer is None or reviewer == request["proposer"]):
        raise ValueError("accepted scenario adjustment needs a distinct declared reviewer")
    references = request["evidence_fact_ids"]
    if type(references) is not list or not 1 <= len(references) <= 16 or any(type(key) is not str or key not in facts for key in references):
        raise ValueError("adjustment evidence must reference 1..16 actual facts in the supplied document")
    if len(set(references)) != len(references):
        raise ValueError("duplicate adjustment evidence")
    return {**request, "delta": canonical(delta), "reviewer_identity_verified": False,
            "evidence_locators": [facts[key]["locator"] for key in references]}


def apply_adjustments(requests, selected, facts):
    if type(requests) is not list or len(requests) > 64:
        raise ValueError("at most 64 auditable adjustments per report")
    audit, events, identifiers = [], set(), set()
    normalized = {key: {**row, "reported_value": row["value"], "adjustment_ids": []} for key, row in selected.items()}
    for request in requests:
        row = _adjustment(request, selected, facts)
        if row["id"] in identifiers or row["event_id"] in events:
            raise ValueError("duplicate adjustment/event id could double-count an economic event")
        identifiers.add(row["id"])
        events.add(row["event_id"])
        target = normalized[row["selection"]]
        before = target["value"]
        if row["decision"] == "DECLARED_ACCEPTED":
            with calculation_context():
                target["value"] = canonical(computed_number(before) + number(row["delta"]))
            target["adjustment_ids"].append(row["id"])
        audit.append({**row, "scenario_before": before, "scenario_after": target["value"],
                      "applied_to_scenario": row["decision"] == "DECLARED_ACCEPTED"})
    return normalized, audit


_RATIO_CONCEPTS = {
    "LIABILITIES_TO_ASSETS": (("Liabilities",), ("Assets",)),
    "CASH_TO_ASSETS": (("CashAndCashEquivalentsAtCarryingValue",), ("Assets",)),
    "CASH_TO_LIABILITIES": (("CashAndCashEquivalentsAtCarryingValue",), ("Liabilities",)),
    "LIABILITIES_TO_EQUITY": (("Liabilities",), (TOTAL_EQUITY,)),
    "GROSS_MARGIN": (("GrossProfit",), ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax")),
    "NET_MARGIN": (("NetIncomeLoss",), ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax")),
    "OPERATING_CASH_FLOW_MARGIN": (("NetCashProvidedByUsedInOperatingActivities",),
                                   ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax")),
    "OPERATING_CASH_FLOW_TO_NET_INCOME": (("NetCashProvidedByUsedInOperatingActivities",), ("NetIncomeLoss",)),
    "OPERATING_CASH_FLOW_TO_CAPEX": (("NetCashProvidedByUsedInOperatingActivities",),
                                     ("PaymentsToAcquirePropertyPlantAndEquipment",)),
    "CAPEX_TO_REVENUE": (("PaymentsToAcquirePropertyPlantAndEquipment",),
                         ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax")),
}


def _ratio_interval(row):
    value = Fraction(computed_number(row["value"]))
    error = Fraction(0) if row["decimals"] == "INF" else Fraction(10) ** -int(row["decimals"]) / 2
    return value, value - error, value + error


def _capex_interval(row):
    value, low, high = _ratio_interval(row)
    if value < 0:
        raise ValueError("capital expenditure must be a nonnegative payment magnitude")
    return value, max(Fraction(0), low), high


def _ratio_value(numerator_interval, denominator_interval):
    value, low, high = numerator_interval
    divisor, bottom, top = denominator_interval
    if bottom <= 0:
        return {"status": "UNDEFINED_NONPOSITIVE_DENOMINATOR", "value": None,
                "rounding_lower": None, "rounding_upper": None}
    corners = (low / bottom, low / top, high / bottom, high / top)
    return {"status": "COMPUTED_REVIEW_REQUIRED", "value": str(value / divisor),
            "rounding_lower": str(min(corners)), "rounding_upper": str(max(corners))}


def _ratio_inputs(kind, bindings, selected):
    if kind == "FREE_CASH_FLOW_MARGIN":
        fields(bindings, "operating_cash_flow capex revenue")
        rows = _rows(bindings, selected)
        if set(rows) != {"operating_cash_flow", "capex", "revenue"}:
            raise ValueError("free cash flow requires all three explicitly selected facts")
        _concept(rows["operating_cash_flow"], _RATIO_CONCEPTS["OPERATING_CASH_FLOW_MARGIN"][0])
        _concept(rows["capex"], _RATIO_CONCEPTS["CAPEX_TO_REVENUE"][0])
        _concept(rows["revenue"], _RATIO_CONCEPTS["CAPEX_TO_REVENUE"][1])
        _common(rows.values(), same_period=True)
        if any(row["context"]["basis"] != "DURATION" for row in rows.values()):
            raise ValueError("free cash flow requires duration facts")
        ocf, low, high = _ratio_interval(rows["operating_cash_flow"])
        capex, capex_low, capex_high = _capex_interval(rows["capex"])
        return rows, (ocf - capex, low - capex_high, high - capex_low), _ratio_interval(rows["revenue"])
    fields(bindings, "numerator denominator")
    rows = _rows(bindings, selected)
    if set(rows) != {"numerator", "denominator"}:
        raise ValueError("statement ratio requires both explicitly selected facts")
    numerator, denominator = rows["numerator"], rows["denominator"]
    for row, concepts in zip((numerator, denominator), _RATIO_CONCEPTS[kind], strict=True):
        _concept(row, concepts)
    _common(rows.values(), same_period=True)
    numerator_interval = _capex_interval(numerator) if kind == "CAPEX_TO_REVENUE" else _ratio_interval(numerator)
    denominator_interval = (_capex_interval(denominator) if kind == "OPERATING_CASH_FLOW_TO_CAPEX"
                            else _ratio_interval(denominator))
    return rows, numerator_interval, denominator_interval


def statement_ratios(requests, selected):
    """Compute bounded same-entity, same-period, same-unit ratios without imputing facts."""
    if type(requests) is not list or len(requests) > 16:
        raise ValueError("at most 16 named statement ratios")
    results, seen = [], set()
    for request in requests:
        fields(request, "id kind bindings")
        key = token(request["id"], "ratio identity")
        kind = request["kind"]
        if key in seen or type(kind) is not str or kind not in {*_RATIO_CONCEPTS, "FREE_CASH_FLOW_MARGIN"}:
            raise ValueError("duplicate or unsupported statement ratio")
        seen.add(key)
        rows, numerator, denominator = _ratio_inputs(kind, request["bindings"], selected)
        results.append({**request, **_ratio_value(numerator, denominator),
                        "fact_ids": [fact for row in rows.values() for fact in row["fact_ids"]],
                        "locators": [locator for row in rows.values() for locator in row["locators"]],
                        "rounding_assumption": "NEAREST_REPORTED_UNIT_NOT_ACCOUNTING_CERTAINTY",
                        "accounting_semantics_verified": False})
    return results
