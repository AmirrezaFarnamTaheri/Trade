"""Exact native-history budgets and declared entry/exit semantics."""

import copy
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction

from ..domain.instruments.lot_math import ceil_fraction, floor_fraction
from ..domain.market_models import instant
from ..domain.model import iso
from ..domain.paper_controller import scheduled_risk_at
from ..domain.paper_instruments import (
    MULTI_QUOTE_ACCOUNT_SCHEMA,
    account_instruments,
    cash_scale,
    declared_quote,
    require_decision_instruments,
)
from ..domain.persistent_paper import FAMILY as ACCOUNT_FAMILY
from ..domain.strategy import digest
from .paper_account_history import read_account_history


def rolling_budget(registry, plan, account, consumed_at):
    """Count account-wide decisions and exact principal in the selected quote."""
    history = read_account_history(registry, plan["request"]["account_id"])
    if not history or history[-1]["id"] != account["state_id"]:
        raise ValueError("account changed while reading controller rolling history")
    opening = history[0]["opening_declaration"]
    multi = opening["schema"] == MULTI_QUOTE_ACCOUNT_SCHEMA
    selected = plan["request"].get("quote_asset", "USDT")
    contracts = account_instruments(opening) if multi else {}
    quote = cash_scale(selected if multi else opening["quote_asset"])
    scales = {contract.quote.asset: contract.quote for contract in contracts.values()} if multi else {quote.asset: quote}
    if quote.asset != selected or quote.asset not in scales:
        raise ValueError("controller rolling budget quote differs from a declared account quote")
    by_quote = dict.fromkeys(scales, 0)
    window = plan["request"]["rolling"]
    cutoff = consumed_at - timedelta(seconds=window["window_seconds"])
    count, included = 0, []
    for row in history:
        recorded = instant(row["recorded_at"])
        if recorded > consumed_at:
            raise ValueError("controller clock precedes committed account history")
        report = row["report"]
        if digest(report) != row["report_sha256"]:
            raise ValueError("canonical decision report identity mismatch")
        if not cutoff < recorded <= consumed_at or row["parent"] is None:
            continue
        parent = registry.read(row["parent"])
        if parent.get("family") != ACCOUNT_FAMILY:
            continue
        decisions, principal = _native_charge(parent, report)
        if not decisions and not principal:
            continue
        count += decisions
        included.append(row["id"])
        charge_asset = _multi_quote_charge_asset(opening, contracts, parent, report) if multi else quote.asset
        by_quote[charge_asset] += principal
    notional = by_quote[quote.asset]
    maximum = quote.quanta(Decimal(window["max_notional_quote"]))
    remaining = max(0, maximum - notional)
    aggregate = {}
    if "max_notional_numeraire" in window:
        aggregate, available = _aggregate_turnover(plan["request"], account, consumed_at, scales, by_quote, quote)
        remaining = min(remaining, available)
    return {"window_start_exclusive": iso(cutoff), "window_end_inclusive": iso(consumed_at),
            "committed_principal_quote_quanta": notional, "committed_decisions": count,
            "remaining_principal_quote_quanta": remaining,
            "remaining_decisions": max(0, window["max_decisions"] - count), "account_state_id": account["state_id"],
            "included_state_ids": included, "scope": "ALL_NATIVE_ACCOUNT_DECISIONS_AND_ORDER_FILLS_BY_ACTUAL_PUBLICATION_TIME",
            "fees_included": False,
            **({"aggregate_turnover": aggregate} if aggregate else {}),
            **({"quote_asset": quote.asset, "quote_atomic_exponent": quote.atomic_exponent} if multi or quote.asset != "USDT" else {}),
            **({"committed_principal_by_quote": {asset: {"atomic_exponent": scales[asset].atomic_exponent,
                                                        "quanta": by_quote[asset]} for asset in sorted(scales)}} if multi else {})}


def _aggregate_turnover(plan, account, at, scales, by_quote, selected):
    """Revalue window principal at the current enrolled cash marks, not historical FX fills."""
    mandate = scheduled_risk_at(plan, at)
    if mandate is None or account["report"]["account"].get("portfolio_risk_mandate") != mandate.body():
        raise ValueError("aggregate turnover requires the exact current scheduled risk policy")
    policy = mandate.policy
    numeraire = cash_scale(policy.quote_asset)
    if not set(scales) <= set(policy.cash_assets):
        raise ValueError("aggregate turnover requires a cash mark for every declared quote")
    marks = {asset: policy.mark(asset) for asset in scales}
    # Exact numeraire quanta per native principal quantum; retain fractional
    # FX marks and round only the final debit, never the individual fills.
    rates = {asset: mark * Fraction(10**numeraire.atomic_exponent, 10**scales[asset].atomic_exponent)
             for asset, mark in marks.items()}
    committed = ceil_fraction(sum((by_quote[asset] * rate for asset, rate in rates.items()), Fraction(0)))
    maximum = numeraire.quanta(Decimal(plan["rolling"]["max_notional_numeraire"]))
    remaining = max(0, maximum - committed)
    available = floor_fraction(Fraction(remaining) / rates[selected.asset])
    return {"numeraire": numeraire.asset, "atomic_exponent": numeraire.atomic_exponent,
            "policy_id": mandate.mandate_id, "policy_sha256": digest(mandate.body()),
            "marks": {asset: str(mark) for asset, mark in sorted(marks.items())},
            "basis": "CURRENT_DECLARED_RISK_CASH_MARKS_NOT_HISTORICAL_EXECUTION_FX",
            "maximum_principal_quanta": maximum, "committed_principal_quanta": committed,
            "remaining_principal_quanta": remaining, "selected_quote_budget_quanta": available}, available


def _multi_quote_charge_asset(opening, contracts, parent, report):
    if parent.get("record_type") == "DECISION":
        require_decision_instruments(opening, parent["request"])
        scale = declared_quote(parent["request"])
    else:
        contract = contracts.get(report["order_contract"]["symbol"])
        if contract is None:
            raise ValueError("multi-quote turnover requires a declared instrument")
        scale = contract.quote
    if report.get("principal_quote") != {"asset": scale.asset, "atomic_exponent": scale.atomic_exponent}:
        raise ValueError("multi-quote turnover differs from the native order denomination")
    return scale.asset


def _native_charge(parent, report):
    if parent.get("record_type") == "DECISION":
        return 1, sum(int(fill["fill"]["quote_quanta"]) for order in report.get("orders", [])
                      for fill in order.get("fills", []))
    if parent.get("record_type") == "ORDER_ACTION":
        transition = report["order_transition"]
        principal = sum(fill["fill"]["quote_quanta"] for order in report["orders"] for fill in order.get("fills", []))
        if principal != transition["new_principal_quote_quanta"]:
            raise ValueError("order action budget differs from its newly committed native fills")
        return transition["admitted_decisions"], principal
    return 0, 0


def _position_quanta(account):
    quote = account.get("quote_asset", "USDT")
    instruments = ({row["rules"]["base_asset"]: "paper:" + row["symbol"] for row in account["instruments"]}
                   if "instruments" in account else {base: "paper:" + base + quote for base in ("BTC", "ETH")})
    return {instruments[row["asset"]]: int(row["quanta"]) for row in account["report"]["account"]["balances"]
            if row["class"] == "ASSET_AVAILABLE" and row["asset"] in instruments}


def gate_proposals(value, policy, account, *, consumed_signals=()):
    proposals, signals = value["decision"]["proposals"], value["signals"]
    if policy == "DECLARED_POLICY_TARGETS_V1":
        if signals:
            raise ValueError("policy-target control cannot borrow entry/exit signals")
        return copy.deepcopy(proposals), []
    by_instrument = {row["instrument_id"]: row for row in signals}
    if set(by_instrument) != {row["instrument_id"] for row in proposals}:
        raise ValueError("entry/exit mode requires one signal for every proposed instrument")
    holdings = _position_quanta(account)
    retained, trace = [], []
    for proposal in proposals:
        signal = by_instrument[proposal["instrument_id"]]
        weight, action = Fraction(proposal["target_weight"]), signal["action"]
        if (action == "EXIT" and weight != 0) or (action == "ENTRY" and weight <= 0):
            raise ValueError("EXIT requires an explicit zero target; ENTRY requires a positive target")
        if instant(signal["available_at"]) < instant(proposal["available_at"]):
            raise ValueError("entry/exit signal cannot precede its supporting proposal")
        existing = holdings.get(proposal["instrument_id"], 0)
        allowed = (action == "EXIT" or (action == "ENTRY" and existing == 0)) and signal["signal_id"] not in consumed_signals
        trace.append({"proposal_id": proposal["proposal_id"], "signal_id": signal["signal_id"], "action": action,
                      "opening_base_quanta": existing, "decision": "ADMITTED_TO_NATIVE_RISK" if allowed else "PRESERVE_POSITION"})
        if allowed:
            retained.append(copy.deepcopy(proposal))
    return retained, trace


def signal_history(registry, plan, cycle):
    """An explicit strategy signal cannot be rebound or applied twice after fills."""
    from .paper_controller_records import cycle_history, result_summary

    def binding(value, signal):
        return digest({"signal": signal, "proposals": [row for row in value["decision"]["proposals"]
                       if row["instrument_id"] == signal["instrument_id"]]})

    current = {signal["signal_id"]: binding(cycle["input"], signal) for signal in cycle["input"]["signals"]}
    consumed = set()
    for prior in cycle_history(registry, plan):
        if prior["sequence"] >= cycle["sequence"]:
            break
        for signal in prior["input"]["signals"]:
            if signal["signal_id"] in current and current[signal["signal_id"]] != binding(prior["input"], signal):
                raise ValueError("strategy signal identity is bound to different inputs")
        consumed.update(result_summary(registry, prior).get("consumed_signal_ids", []))
    return consumed
