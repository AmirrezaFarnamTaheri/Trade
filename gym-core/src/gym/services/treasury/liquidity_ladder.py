"""Read-only dated cash feasibility; no orders, valuation netting or authority.

The baseline uses existing available cash without transfers or assumed receipts.
Conditional scenarios honor supplied settlement windows and explicit transfer
paths. Even their latest-settlement case is not a guaranteed worst-case bound:
default, invalid input rights and an unknown latest date remain external risks.
"""

from dataclasses import dataclass
from datetime import datetime

from ...domain.instruments.quanta import AssetScaleSpec
from .liquidity_contracts import (
    ClearingPosition,
    DatedFXConversion,
    DatedLiability,
    DatedReceivable,
    DatedTransfer,
    LiquidityAccount,
    MultilateralClearing,
    instant,
    validate_clearing_inputs,
    validate_inputs,
)
from .treasury_service import VenueOperationalStatus


@dataclass(frozen=True, slots=True)
class LiabilityOutcome:
    liability_id: str
    node_id: str
    due_at: datetime
    amount_quanta: int
    paid_on_time_quanta: int
    paid_late_quanta: int
    missed_at_due_quanta: int
    remaining_quanta: int


@dataclass(frozen=True, slots=True)
class TransferOutcome:
    transfer_id: str
    status: str
    amount_quanta: int
    fee_quanta: int


@dataclass(frozen=True, slots=True)
class FXConversionOutcome:
    conversion_id: str
    status: str
    source_node: str
    destination_node: str
    source_debit_quanta: int
    destination_credit_quanta: int
    source_fee_quanta: int
    destination_fee_quanta: int
    quote_evidence_ref: str
    rights_evidence_ref: str


@dataclass(frozen=True, slots=True)
class LiquidityBalance:
    node_id: str
    owner_id: str
    environment: str
    venue_id: str
    account_id: str
    asset: str
    atomic_exponent: int
    evidence_ref: str
    observed_at: datetime | None
    available_quanta: int
    receivable_quanta: int
    reserved_quanta: int
    remaining_scheduled_debt_quanta: int
    unscheduled_gross_debt_quanta: int


@dataclass(frozen=True, slots=True)
class LiquidityScenario:
    name: str
    feasible_on_declared_deadlines: bool
    liabilities: tuple[LiabilityOutcome, ...]
    transfers: tuple[TransferOutcome, ...]
    balances: tuple[LiquidityBalance, ...]
    conversions: tuple[FXConversionOutcome, ...] = ()


@dataclass(frozen=True, slots=True)
class ClearingOutcome:
    netting_id: str
    clearing_venue_id: str
    transfer_ids: tuple[str, ...]
    owner_id: str
    scale: AssetScaleSpec
    send_at: datetime
    arrive_at: datetime
    agreement_evidence_ref: str
    agreement_observed_at: datetime
    agreement_known_at: datetime
    agreement_expires_at: datetime
    positions: tuple[ClearingPosition, ...]
    gross_principal_quanta: int
    net_principal_quanta: int
    gross_fees_quanta: int
    fees_charged_quanta: int
    status: str
    prefunding_shortfalls: dict[str, int]


@dataclass(frozen=True, slots=True)
class ClearingLiquidityScenario(LiquidityScenario):
    clearings: tuple[ClearingOutcome, ...] = ()
    all_clearing_sets_settled: bool = False


@dataclass(frozen=True, slots=True)
class LiquidityLadderReport:
    as_of: datetime
    evidence_kind: str
    baseline: LiquidityScenario
    earliest_settlement: LiquidityScenario
    latest_settlement: LiquidityScenario
    warnings: tuple[str, ...]
    funded_authority: bool = False

    def __post_init__(self):
        if self.funded_authority is not False:
            raise ValueError("a liquidity scenario cannot grant funded authority")


def evaluate_liquidity_ladder(
    *, as_of: datetime, accounts: tuple[LiquidityAccount, ...], liabilities: tuple[DatedLiability, ...],
    receivables: tuple[DatedReceivable, ...] = (), transfers: tuple[DatedTransfer, ...] = (),
    conversions: tuple[DatedFXConversion, ...] = (),
    evidence_kind: str = "CALLER_SUPPLIED_UNVERIFIED",
) -> LiquidityLadderReport:
    """Assess exact cash by account, denomination and deadline without mutations.

    Liabilities are outstanding at the snapshot. Past-due obligations therefore
    remain late even when current cash pays them. Same-time liabilities have
    caller-declared priority followed by a stable identity; we do not optimize or
    infer which creditor should be paid. A supplied gross debt without a dated
    liability is reported separately and prevents a feasible result.
    """
    if evidence_kind not in ("SYNTHETIC", "CALLER_SUPPLIED_UNVERIFIED"):
        raise ValueError("liquidity inputs cannot assert verified financial authority")
    as_of = instant(as_of)
    nodes = validate_inputs(as_of, accounts, liabilities, receivables, transfers, conversions)
    warnings = ["READ_ONLY_SCENARIO_NOT_ACCOUNT_AUTHORITY", "SETTLEMENT_WINDOWS_AND_RIGHTS_ARE_CALLER_SUPPLIED"]
    if any(row.observed_at is None for row in accounts):
        warnings.append("ACCOUNT_SNAPSHOT_TIME_NOT_INDEPENDENTLY_BOUND")
    if any(row.latest_at is None for row in receivables):
        warnings.append("UNKNOWN_LATEST_SETTLEMENT_EXCLUDED_FROM_LATEST_CASE")
    if any(row.due_at < as_of for row in liabilities):
        warnings.append("PAST_DUE_OBLIGATIONS_AT_SNAPSHOT")
    if any(row.reserved_quanta for row in accounts):
        warnings.append("RESERVATIONS_AND_COLLATERAL_EXCLUDED_FROM_SPENDABLE_CASH")
    if conversions:
        warnings.append("FX_QUOTES_ARE_DECLARED_FINITE_SCENARIOS_NOT_EXECUTED_SETTLEMENTS")
    args = as_of, nodes, liabilities, receivables, transfers, conversions
    results = tuple(_scenario(name, *args) for name in ("CURRENT_CASH_NO_TRANSFER", "EARLIEST_SETTLEMENT", "LATEST_SETTLEMENT"))
    if any(row.unscheduled_gross_debt_quanta for row in results[0].balances):
        warnings.append("UNSCHEDULED_GROSS_DEBT_REQUIRES_DUE_DATE_EVIDENCE")
    return LiquidityLadderReport(as_of, evidence_kind, *results, tuple(warnings))


def evaluate_multilateral_liquidity(*, as_of, accounts, liabilities, receivables, transfers, conversions,
                                    clearings: tuple[MultilateralClearing, ...]):
    """Compare conditional clearing without rewriting the existing gross scenarios."""
    as_of = instant(as_of)
    nodes = validate_inputs(as_of, accounts, liabilities, receivables, transfers, conversions)
    validate_clearing_inputs(as_of, transfers, conversions, clearings)
    return {key: _scenario(name, as_of, nodes, liabilities, receivables, transfers, conversions, clearings=clearings)
            for key, name in (("earliest_settlement", "EARLIEST_SETTLEMENT"),
                              ("latest_settlement", "LATEST_SETTLEMENT"))}


def _events(name, as_of, liabilities, receivables, transfers, conversions, *, clearings=()):
    events = {as_of: []}
    for row in liabilities:
        events.setdefault(max(as_of, row.due_at), []).append(("DUE", row))
    if name != "CURRENT_CASH_NO_TRANSFER":
        for row in receivables:
            at = row.earliest_at if name == "EARLIEST_SETTLEMENT" else row.latest_at
            if at is not None:
                events.setdefault(at, []).append(("RECEIPT", row))
        netted = {row.transfer_id for group in clearings for row in group.transfers}
        for row in transfers:
            if row.transfer_id not in netted:
                events.setdefault(row.send_at, []).append(("SEND", row))
                events.setdefault(row.arrive_at, []).append(("ARRIVE", row))
        for group in clearings:
            events.setdefault(group.send_at, []).append(("CLEAR_SEND", group))
            events.setdefault(group.arrive_at, []).append(("CLEAR_ARRIVE", group))
        for row in conversions:
            events.setdefault(row.send_at, []).append(("FX_SEND", row))
            events.setdefault(row.arrive_at, []).append(("FX_ARRIVE", row))
    return events


def _accessible(node, at, *, withdrawal=False):
    allowed = (VenueOperationalStatus.ACTIVE,) if withdrawal else (
        VenueOperationalStatus.ACTIVE, VenueOperationalStatus.WITHDRAWAL_HALTED,
    )
    return node.status in allowed and (node.access_expires_at is None or at < node.access_expires_at)


def _pay_due(at, nodes, cash, due, payments):
    for row in sorted(due.values(), key=lambda row: (row.due_at, row.priority, row.liability_id)):
        node = nodes[row.node_id]
        if not _accessible(node, at):
            continue
        paid = payments[row.liability_id]
        remaining = row.amount_quanta - sum(paid)
        amount = min(remaining, max(0, cash[row.node_id] - node.minimum_buffer_quanta))
        cash[row.node_id] -= amount
        paid[int(at > row.due_at)] += amount


def _send(row, at, nodes, cash):
    source, target = nodes[row.source_node], nodes[row.destination_node]
    reason = "IN_TRANSIT"
    if at >= row.rights_expires_at:
        reason = "RIGHTS_EXPIRED"
    elif not _accessible(source, at, withdrawal=True):
        reason = "SOURCE_ACCESS_UNAVAILABLE"
    elif not _accessible(target, row.arrive_at, withdrawal=True):
        reason = "DESTINATION_ACCESS_UNAVAILABLE"
    elif cash[row.source_node] - source.minimum_buffer_quanta < row.amount_quanta + row.fee_quanta:
        reason = "INSUFFICIENT_ACCESSIBLE_CASH"
    if reason == "IN_TRANSIT":
        cash[row.source_node] -= row.amount_quanta + row.fee_quanta
    return reason


def _send_fx(row, at, nodes, cash):
    source, target = nodes[row.source_node], nodes[row.destination_node]
    if at >= row.quote_expires_at:
        return "QUOTE_EXPIRED"
    if at >= row.rights_expires_at:
        return "RIGHTS_EXPIRED"
    if row.source_quanta > row.max_source_quanta:
        return "QUOTE_CAPACITY_EXCEEDED"
    if not _accessible(source, at, withdrawal=True):
        return "SOURCE_ACCESS_UNAVAILABLE"
    if not _accessible(target, row.arrive_at, withdrawal=True):
        return "DESTINATION_ACCESS_UNAVAILABLE"
    if cash[row.source_node] - source.minimum_buffer_quanta < row.source_debit_quanta:
        return "INSUFFICIENT_ACCESSIBLE_CASH"
    cash[row.source_node] -= row.source_debit_quanta
    return "IN_TRANSIT"


def _send_clearing(group, at, nodes, cash):
    if any(not _accessible(nodes[key], at, withdrawal=True)
           or not _accessible(nodes[key], group.arrive_at, withdrawal=True) for key in group.participant_nodes):
        return "PARTICIPANT_ACCESS_UNAVAILABLE", {}
    positions = group.positions()
    shortfalls = {}
    for row in positions:
        available = max(0, cash[row.node_id] - nodes[row.node_id].minimum_buffer_quanta)
        if row.prefund_quanta > available:
            shortfalls[row.node_id] = row.prefund_quanta - available
    if shortfalls:
        return "INSUFFICIENT_ACCESSIBLE_CASH", shortfalls
    for row in positions:
        cash[row.node_id] -= row.prefund_quanta
    return "IN_TRANSIT", {}


def _clearing_outcome(group, status, shortfalls):
    positions = group.positions()
    fees = sum(row.fee_quanta for row in positions)
    first = group.transfers[0]
    return ClearingOutcome(group.netting_id, group.clearing_venue_id, tuple(row.transfer_id for row in group.transfers),
        first.owner_id, first.scale, group.send_at, group.arrive_at, group.agreement_evidence_ref,
        group.agreement_observed_at, group.agreement_known_at, group.agreement_expires_at, positions,
        sum(row.gross_outgoing_quanta for row in positions), sum(row.net_payable_quanta for row in positions),
        fees, fees if status == "SETTLED_IN_SCENARIO" else 0, status, shortfalls)


def _apply_arrivals(rows, cash, receivable, transfers, conversions, clearing_status):
    for kind, row in rows:
        if kind == "RECEIPT":
            cash[row.node_id] += row.amount_quanta
            receivable[row.node_id] -= row.amount_quanta
        elif kind == "ARRIVE" and transfers.get(row.transfer_id) == "IN_TRANSIT":
            cash[row.destination_node] += row.amount_quanta
            transfers[row.transfer_id] = "SETTLED_IN_SCENARIO"
        elif kind == "FX_ARRIVE" and conversions.get(row.conversion_id) == "IN_TRANSIT":
            cash[row.destination_node] += row.destination_credit_quanta
            conversions[row.conversion_id] = "SETTLED_IN_SCENARIO"
        elif kind == "CLEAR_ARRIVE" and clearing_status[row.netting_id][0] == "IN_TRANSIT":
            for position in row.positions():
                cash[position.node_id] += position.net_receivable_quanta
            clearing_status[row.netting_id] = "SETTLED_IN_SCENARIO", {}
            for transfer in row.transfers:
                transfers[transfer.transfer_id] = "NETTED_IN_SCENARIO"


def _scenario(name, as_of, nodes, liabilities, receivables, transfers, conversions, *, clearings=()):
    cash = {key: row.available_quanta for key, row in nodes.items()}
    receivable = {key: row.receivable_quanta for key, row in nodes.items()}
    payments = {row.liability_id: [0, 0] for row in liabilities}
    missed, due = {}, {}
    moves = dict.fromkeys((row.transfer_id for row in transfers), "NOT_APPLIED_BASELINE")
    exchanges = dict.fromkeys((row.conversion_id for row in conversions), "NOT_APPLIED_BASELINE")
    clearing_status = {group.netting_id: ("NOT_APPLIED_BASELINE", {}) for group in clearings}
    events = _events(name, as_of, liabilities, receivables, transfers, conversions, clearings=clearings)
    for at, rows in sorted(events.items()):
        _apply_arrivals(rows, cash, receivable, moves, exchanges, clearing_status)
        due.update((row.liability_id, row) for kind, row in rows if kind == "DUE")
        _pay_due(at, nodes, cash, due, payments)
        for kind, row in rows:
            if kind == "DUE":
                missed[row.liability_id] = row.amount_quanta - payments[row.liability_id][0]
        outgoing = ((kind, row) for kind, row in rows if kind in ("SEND", "FX_SEND", "CLEAR_SEND"))
        for kind, row in sorted(outgoing, key=lambda event: _movement_id(*event)):
            if kind == "SEND":
                moves[row.transfer_id] = _send(row, at, nodes, cash)
            elif kind == "FX_SEND":
                exchanges[row.conversion_id] = _send_fx(row, at, nodes, cash)
            else:
                status, shortfalls = _send_clearing(row, at, nodes, cash)
                clearing_status[row.netting_id] = status, shortfalls
                for transfer in row.transfers:
                    moves[transfer.transfer_id] = "CLEARING_IN_TRANSIT" if status == "IN_TRANSIT" else "CLEARING_REJECTED"
    outcomes = tuple(LiabilityOutcome(
        row.liability_id, row.node_id, row.due_at, row.amount_quanta,
        *payments[row.liability_id], missed[row.liability_id], row.amount_quanta - sum(payments[row.liability_id]),
    ) for row in sorted(liabilities, key=lambda row: row.liability_id))
    balances = _balances(nodes, liabilities, outcomes, cash, receivable)
    transfer_outcomes = tuple(TransferOutcome(
        row.transfer_id, moves[row.transfer_id], row.amount_quanta,
        row.fee_quanta if moves[row.transfer_id] in ("SETTLED_IN_SCENARIO", "NETTED_IN_SCENARIO") else 0,
    ) for row in sorted(transfers, key=lambda row: row.transfer_id))
    feasible = not any(row.missed_at_due_quanta for row in outcomes) and not any(
        row.unscheduled_gross_debt_quanta for row in balances
    )
    args = (name, feasible, outcomes, transfer_outcomes, balances,
            tuple(_fx_outcome(row, exchanges[row.conversion_id])
                  for row in sorted(conversions, key=lambda row: row.conversion_id)))
    if clearings:
        outcomes = tuple(_clearing_outcome(group, *clearing_status[group.netting_id])
                         for group in sorted(clearings, key=lambda group: group.netting_id))
        return ClearingLiquidityScenario(*args, outcomes, all(row.status == "SETTLED_IN_SCENARIO" for row in outcomes))
    return LiquidityScenario(*args)


def _movement_id(kind, row):
    if kind == "SEND":
        return row.transfer_id
    return row.netting_id if kind == "CLEAR_SEND" else row.conversion_id


def _fx_outcome(row, status):
    settled = status == "SETTLED_IN_SCENARIO"
    return FXConversionOutcome(row.conversion_id, status, row.source_node, row.destination_node,
        row.source_debit_quanta if settled else 0, row.destination_credit_quanta if settled else 0,
        row.source_fee_quanta if settled else 0, row.destination_fee_quanta if settled else 0,
        row.quote_evidence_ref, row.rights_evidence_ref)


def _balances(nodes, liabilities, outcomes, cash, receivable):
    scheduled = dict.fromkeys(nodes, 0)
    remaining = dict.fromkeys(nodes, 0)
    for row in liabilities:
        scheduled[row.node_id] += row.amount_quanta
    for row in outcomes:
        remaining[row.node_id] += row.remaining_quanta
    return tuple(LiquidityBalance(
        key, row.owner_id, row.scope.environment.value, row.scope.venue_id, row.scope.account_id,
        row.scale.asset, row.scale.atomic_exponent, row.evidence_ref, row.observed_at,
        cash[key], receivable[key], row.reserved_quanta, remaining[key],
        max(0, row.gross_debt_quanta - scheduled[key]),
    ) for key, row in sorted(nodes.items()))
