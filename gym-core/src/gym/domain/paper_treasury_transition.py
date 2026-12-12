"""Pure treasury state transitions and their canonical per-commodity cash legs."""

import copy
from dataclasses import dataclass
from datetime import timedelta

from .accounting.double_entry_ledger import AccountClass as C
from .accounting.double_entry_ledger import JournalPosting, LedgerAccount, transfer
from .decision_workflow import QUOTE
from .market_models import instant
from .model import iso
from .paper_treasury_actions import quanta
from .persistent_paper import TREASURY_HOLD
from .persistent_paper_treasury import (
    MAX_MOVEMENTS,
    MOVEMENT_PREFIX,
    MULTICURRENCY_SCHEMA,
    movement_scale,
    pending_movements,
    reserved_quanta,
    treasury_scale,
    treasury_state,
    validate_state,
)


@dataclass(frozen=True)
class TreasuryPostingStep:
    kind: str
    postings: tuple[JournalPosting, ...]
    acknowledged: bool = False


def _reserve(current, operation, available, scale):
    prior = reserved_quanta(current)
    replacement = copy.deepcopy(operation["treasury"])
    pending = {row["liability_id"] for row in pending_movements(current) if row["kind"] == "PAYMENT"}
    old = {row["liability_id"]: row for row in current["contract"]["liabilities"]}
    new = {row["liability_id"]: row for row in replacement["liabilities"]}
    if any(old[key] != new.get(key) for key in pending):
        raise ValueError("a liability with an in-transit payment cannot be replaced")
    current["contract"] = replacement
    delta = reserved_quanta(current) - prior
    if delta > available:
        raise ValueError("available canonical cash cannot fund the replacement reserve")
    if not delta:
        return []
    postings = (transfer(scale, delta, C.ASSET_AVAILABLE, C.RESERVATION_HOLD, destination_key=TREASURY_HOLD)
                if delta > 0 else transfer(scale, -delta, C.RESERVATION_HOLD, C.ASSET_AVAILABLE, source_key=TREASURY_HOLD))
    return [TreasuryPostingStep("TREASURY_RESERVE_REPLACED", postings)]


def _initiate(current, operation, available, at, scale):
    if len(current["movements"]) >= MAX_MOVEMENTS:
        raise ValueError("treasury movement budget exhausted")
    if any(row["movement_id"] == operation["movement_id"] for row in current["movements"]):
        raise ValueError("treasury movement identity cannot be reused")
    principal = quanta(operation["amount"], "principal", positive=True, scale=scale)
    fee = quanta(operation["fee"], "fee", scale=scale)
    payment = operation["type"] == "PAYMENT_INITIATE"
    if payment:
        _payment_capacity(current, operation["liability_id"], principal, scale)
    if available < fee + (0 if payment else principal):
        raise ValueError("available canonical cash cannot fund the cash movement and fee")
    movement = {"movement_id": operation["movement_id"], "kind": "PAYMENT" if payment else "TRANSFER",
        "liability_id": operation.get("liability_id"), "amount_quanta": principal, "fee_quanta": fee,
        "destination_ref": operation["destination_ref"], "initiated_at": at, "status": "IN_TRANSIT", "acknowledgement": None}
    if scale != QUOTE:
        current["schema"] = MULTICURRENCY_SCHEMA
        movement.update(asset=scale.asset, atomic_exponent=scale.atomic_exponent)
    current["movements"].append(movement)
    source, source_key = (C.RESERVATION_HOLD, TREASURY_HOLD) if payment else (C.ASSET_AVAILABLE, "")
    rows = transfer(scale, principal, source, C.ASSET_IN_TRANSIT, source_key=source_key,
                    destination_key=MOVEMENT_PREFIX + operation["movement_id"])
    if fee:
        rows += transfer(scale, fee, C.ASSET_AVAILABLE, C.EXPENSE_TRANSFER)
    return [TreasuryPostingStep("PAPER_" + ("PAYMENT" if payment else "TRANSFER") + "_INITIATED", rows)]


def _payment_capacity(current, liability_id, principal, scale):
    liability = next((row for row in current["contract"]["liabilities"] if row["liability_id"] == liability_id), None)
    pending = sum(row["amount_quanta"] for row in pending_movements(current) if row["liability_id"] == liability_id)
    if liability is None or principal + pending > quanta(liability["amount"], "outstanding liability", scale=scale):
        raise ValueError("payment principal exceeds the uncommitted declared liability")


def _discharge(current, movement, scale):
    rows = current["contract"]["liabilities"]
    liability = next(row for row in rows if row["liability_id"] == movement["liability_id"])
    remainder = quanta(liability["amount"], "outstanding liability", scale=scale) - movement["amount_quanta"]
    if remainder:
        liability["amount"] = format(scale.amount(remainder), "f")
    else:
        rows.remove(liability)


def _acknowledge(current, operation, scale):
    row = next((item for item in current["movements"] if item["movement_id"] == operation["movement_id"]), None)
    kind = operation["type"].removesuffix("_ACKNOWLEDGE")
    if row is None or row["kind"] != kind or row["status"] != "IN_TRANSIT" or movement_scale(row) != scale:
        raise ValueError("acknowledgement requires its matching in-transit cash movement")
    ack = operation["acknowledgement"]
    if (quanta(ack["amount"], "acknowledged principal", positive=True, scale=scale) != row["amount_quanta"]
            or instant(ack["observed_at"]) < instant(row["initiated_at"])):
        raise ValueError("settlement principal or chronology differs from initiation")
    row.update(status=operation["outcome"], acknowledgement=copy.deepcopy(ack))
    settled = row["status"] == "SETTLED"
    if settled and kind == "PAYMENT":
        _discharge(current, row, scale)
    target = C.EQUITY_EXTERNAL_FLOW if settled else C.ASSET_AVAILABLE
    postings = transfer(scale, row["amount_quanta"], C.ASSET_IN_TRANSIT, target,
                        source_key=MOVEMENT_PREFIX + row["movement_id"])
    steps = [TreasuryPostingStep("PAPER_" + kind + "_" + row["status"], postings, acknowledged=True)]
    if not settled and kind == "PAYMENT":
        steps.append(TreasuryPostingStep("RETURNED_PAYMENT_RESERVE_RESTORED", transfer(
            scale, row["amount_quanta"], C.ASSET_AVAILABLE, C.RESERVATION_HOLD, destination_key=TREASURY_HOLD)))
    return steps


def _capture_access(current, request):
    facts, old = request["facts"], current.get("access")
    if old is not None:
        prior = old["facts"]
        older = any(instant(facts[key]) < instant(prior[key]) for key in ("observed_at", "known_at"))
        same = all(instant(facts[key]) == instant(prior[key]) for key in ("observed_at", "known_at"))
        if older or (same and facts != prior):
            if request["operation"]["type"].endswith("_ACKNOWLEDGE"):
                return  # Settlement evidence drains cash; stale access cannot reopen admission.
            raise ValueError("older or conflicting same-vintage access facts cannot replace current treasury facts")
    until = min(instant(request["expires_at"]),
                instant(facts["observed_at"]) + timedelta(seconds=request["max_fact_age_seconds"]))
    if facts["access_expires_at"] is not None:
        until = min(until, instant(facts["access_expires_at"]))
    if old is not None and facts == old["facts"]:
        until = min(until, instant(old["valid_until"]))
    current["access"] = {"facts": copy.deepcopy(facts), "valid_until": iso(until)}


def plan_treasury_transition(previous, request, *, initiated_at=None, capture_access=False, scale=None):
    current, operation = treasury_state(previous), request["operation"]
    account_scale = treasury_scale(current)
    if scale is None:
        scale = account_scale
    if scale != account_scale and operation["type"] not in ("TRANSFER_INITIATE", "TRANSFER_ACKNOWLEDGE"):
        raise ValueError("foreign treasury cash supports paired transfers only")
    available = _available_cash(previous, scale)
    if operation["type"] == "SET_RESERVE":
        steps = _reserve(current, operation, available, scale)
    elif operation["type"].endswith("_INITIATE"):
        steps = _initiate(current, operation, available, initiated_at or request["as_of"], scale)
    else:
        steps = _acknowledge(current, operation, scale)
    if capture_access:
        _capture_access(current, request)
    validate_state(current)
    return current, steps


def outflow_risk_scenarios(balances, current, operation):
    """Project terminal custody without inventing evidence or posting a settlement."""
    if not operation["type"].endswith("_INITIATE"):
        return {}
    movements = pending_movements(current)
    if len(movements) != 1 or movements[0]["movement_id"] != operation["movement_id"]:
        raise ValueError("guarded outflow requires exactly its newly initiated movement")
    movement = movements[0]
    scale, principal = movement_scale(movement), movement["amount_quanta"]
    transit = LedgerAccount(scale, C.ASSET_IN_TRANSIT, MOVEMENT_PREFIX + movement["movement_id"])
    settled = dict(balances)
    if settled.pop(transit, None) != principal:
        raise ValueError("guarded outflow differs from its native transit balance")
    returned = dict(settled)
    target = (LedgerAccount(scale, C.RESERVATION_HOLD, TREASURY_HOLD) if movement["kind"] == "PAYMENT"
              else LedgerAccount(scale, C.ASSET_AVAILABLE))
    returned[target] = returned.get(target, 0) + principal
    return {"SETTLED": tuple(settled.items()), "RETURNED": tuple(returned.items())}


def _available_cash(previous, scale):
    return sum(int(row["quanta"]) for row in previous["report"]["account"]["balances"]
               if row["asset"] == scale.asset and row["class"] == "ASSET_AVAILABLE"
               and row.get("atomic_exponent", QUOTE.atomic_exponent if scale == QUOTE else None)
               == scale.atomic_exponent)


def plan_reciprocal_cash(previous, request, scale, principal, fee):
    """Settle a signed reciprocal principal and an independently funded fee."""
    current = treasury_state(previous)
    if _available_cash(previous, scale) < max(principal, 0) + fee:
        raise ValueError("available canonical cash cannot fund net payable principal and fee")
    postings = ()
    if principal > 0:
        postings += transfer(scale, principal, C.ASSET_AVAILABLE, C.EQUITY_EXTERNAL_FLOW)
    elif principal < 0:
        postings += transfer(scale, -principal, C.EQUITY_EXTERNAL_FLOW, C.ASSET_AVAILABLE)
    if fee:
        postings += transfer(scale, fee, C.ASSET_AVAILABLE, C.EXPENSE_TRANSFER)
    _capture_access(current, request)
    validate_state(current)
    steps = [TreasuryPostingStep("PAIRED_PAPER_NET_SETTLEMENT", postings)] if postings else []
    return current, steps


def plan_pending_reciprocal_cash(previous, request, scale, movements, incoming):
    """Consume selected original transit, release offsets and book only the net flow."""
    current = treasury_state(previous)
    agreement = request["operation"]["agreement"]
    postings = []
    remaining = incoming
    for movement in movements:
        principal = movement["amount_quanta"]
        acknowledgement = {key: agreement[key] for key in ("observed_at", "known_at", "evidence_ref")}
        acknowledgement["amount"] = scale.encode(principal)
        _acknowledge(current, {"type": "TRANSFER_ACKNOWLEDGE", "movement_id": movement["movement_id"],
                               "outcome": "SETTLED", "acknowledgement": acknowledgement}, scale)
        offset = min(principal, remaining)
        transit = MOVEMENT_PREFIX + movement["movement_id"]
        if offset:
            postings.extend(transfer(scale, offset, C.ASSET_IN_TRANSIT, C.ASSET_AVAILABLE, source_key=transit))
        if principal > offset:
            postings.extend(transfer(scale, principal - offset, C.ASSET_IN_TRANSIT, C.EQUITY_EXTERNAL_FLOW, source_key=transit))
        remaining -= offset
    if remaining:
        postings.extend(transfer(scale, remaining, C.EQUITY_EXTERNAL_FLOW, C.ASSET_AVAILABLE))
    _capture_access(current, request)
    validate_state(current)
    return current, [TreasuryPostingStep("PAIRED_PAPER_PENDING_NET_SETTLEMENT", tuple(postings), acknowledged=True)]
