"""Project actual cash backing separately from a no-release liquidity scenario."""

from dataclasses import asdict, replace
from pathlib import Path
from tempfile import TemporaryDirectory

from ..domain.accounting.double_entry_ledger import FinancialEnvironment, LedgerScope
from ..domain.decision_workflow import amount
from ..domain.market_models import instant
from ..domain.model import iso
from ..domain.paper_treasury_reassessment import treasury_facts
from ..domain.persistent_paper import treasury_reserve
from ..domain.persistent_paper_treasury import (
    reserved_quanta,
    treasury_scale,
    treasury_state,
)
from .persistent_paper_snapshots import restore_journal
from .treasury.liquidity_contracts import DatedLiability, LiquidityAccount
from .treasury.liquidity_io import accounts_from_journal
from .treasury.liquidity_ladder import evaluate_liquidity_ladder
from .treasury.treasury_service import VenueOperationalStatus


def _cash_node(state, request):
    scope = LedgerScope(FinancialEnvironment.PAPER, "paper", request["account_id"])
    with TemporaryDirectory(prefix="tradinggym-treasury-read-") as temporary:
        path = Path(temporary) / "financial.sqlite3"
        restored = restore_journal(state["financial_journal_snapshot"], request["account_id"], path)
        nodes = accounts_from_journal(path, scope, request["owner_id"])
    scale = treasury_scale(treasury_state(state))
    return next((row for row in nodes if row.scale == scale), LiquidityAccount(
        "paper:" + request["account_id"] + ":" + scale.asset, scope, request["owner_id"], scale, 0,
        "financial-journal:" + restored.head.tx_sha256, observed_at=restored.through))


def _liquidity(state, request, node):
    facts = request["facts"]
    old = treasury_state(state)["contract"]
    old_buffer = node.scale.quanta(amount(old["minimum_buffer"], "existing buffer"))
    desired_buffer = node.scale.quanta(amount(facts["minimum_buffer"], "desired buffer"))
    incremental_buffer = max(0, desired_buffer - old_buffer)
    status = VenueOperationalStatus(facts["status"]) if node.status != VenueOperationalStatus.FROZEN else node.status
    projected = replace(node, minimum_buffer_quanta=incremental_buffer, status=status,
                        access_expires_at=instant(facts["access_expires_at"]) if facts["access_expires_at"] else None)
    liabilities = tuple(DatedLiability(row["liability_id"], node.node_id, request["owner_id"], node.scale,
        node.scale.quanta(amount(row["amount"], "liability amount")), instant(row["due_at"]), row["evidence_ref"], row["priority"])
        for row in facts["liabilities"])
    ladder = evaluate_liquidity_ladder(as_of=instant(request["as_of"]), accounts=(projected,), liabilities=liabilities)
    return projected, incremental_buffer, ladder


def treasury_projection(state, request):
    node, at = _cash_node(state, request), instant(request["as_of"])
    projected, incremental_buffer, ladder = _liquidity(state, request, node)
    protected = reserved_quanta(treasury_state(state))
    required = treasury_reserve({"treasury": treasury_facts(request["facts"]), "quote_asset": node.scale.asset})
    delta, backing = required - protected, node.available_quanta + protected
    accessible = projected.status in (VenueOperationalStatus.ACTIVE, VenueOperationalStatus.WITHDRAWAL_HALTED)
    accessible = accessible and (projected.access_expires_at is None or at < projected.access_expires_at)
    available = node.available_quanta if accessible else 0
    return {"scope": asdict(node.scope), "quote_asset": node.scale.asset, "quote_exponent": node.scale.atomic_exponent,
        "canonical_available_quote_quanta": node.available_quanta, "protected_treasury_quote_quanta": protected,
        "other_reserved_quote_quanta": node.reserved_quanta - protected, "physical_cash_backing_quanta": backing,
        "required_reserve_quanta": required, "reserve_delta_quanta": delta,
        "additional_reserve_needed_quanta": max(0, delta), "reserve_surplus_review_only_quanta": max(0, -delta),
        "physical_cash_backing_shortfall_quanta": max(0, required - backing),
        "currently_accessible_available_quanta": available, "access_available_at_cutoff": accessible,
        "effective_access_status": projected.status.value,
        "access_expires_at": iso(projected.access_expires_at) if projected.access_expires_at else None,
        "additional_reservation_accessible_cash_gap_quanta": max(0, delta - available),
        "available_cash_ladder": asdict(ladder), "incremental_buffer_in_available_cash_quanta": incremental_buffer,
        "available_buffer_gap_quanta": max(0, incremental_buffer - available),
        "liquidity_scope": "AVAILABLE_CASH_ONLY_NO_RESERVED_CASH_RELEASE_OR_INVENTORY_LIQUIDATION",
        "buffer_scope": "EXISTING_DECLARED_BUFFER_STAYS_PROTECTED_ONLY_ITS_INCREASE_REDUCES_AVAILABLE_CASH",
        "reserved_cash_may_back_obligations_but_is_not_spendable": True,
        "inventory_used_as_cash": False, "receivables_assumed_settled": False,
        "treasury_payments_executed": False, "reservation_changed": False,
        "findings": _findings(delta, backing < required, accessible, ladder, incremental_buffer > available)}


def _findings(delta, backing_gap, accessible, ladder, buffer_gap):
    return [label for condition, label in (
        (delta > 0, "RESERVE_INCREASE_REQUIRES_SEPARATE_ACTION"),
        (delta < 0, "RESERVE_SURPLUS_REVIEW_ONLY_NO_RELEASE"),
        (backing_gap, "PHYSICAL_CASH_BACKING_SHORTFALL"),
        (not accessible, "ACCOUNT_ACCESS_UNAVAILABLE"),
        (not ladder.baseline.feasible_on_declared_deadlines, "AVAILABLE_CASH_ONLY_DEADLINE_GAP"),
        (buffer_gap, "INCREMENTAL_BUFFER_UNAVAILABLE")) if condition]
