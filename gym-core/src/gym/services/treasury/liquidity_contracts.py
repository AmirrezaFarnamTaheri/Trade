"""Exact, source-linked inputs for read-only dated liquidity projections.

These are caller-supplied scenario facts, not an authority grant or a second
financial journal. Reserved collateral is never treated as spendable cash.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

from ...domain.accounting.cash_fx import CashFXTerms, gross_destination_quanta
from ...domain.accounting.double_entry_ledger import LedgerScope
from ...domain.instruments.quanta import AssetScaleSpec
from .treasury_service import VenueOperationalStatus


def identity(value, label):
    if type(value) is not str or not value.strip() or len(value) > 256 or value.strip() != value:
        raise ValueError(f"bounded {label} required")


def instant(value):
    """Normalize to UTC before ordering or grouping actual instants."""
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("timezone-aware liquidity time required")
    return value.astimezone(UTC)


def quanta(value, *, positive=False):
    if type(value) is not int or value < (1 if positive else 0):
        raise ValueError("exact nonnegative integer liquidity quanta required")


@dataclass(frozen=True, slots=True)
class LiquidityAccount:
    node_id: str
    scope: LedgerScope
    owner_id: str
    scale: AssetScaleSpec
    available_quanta: int
    evidence_ref: str
    receivable_quanta: int = 0
    reserved_quanta: int = 0
    gross_debt_quanta: int = 0
    minimum_buffer_quanta: int = 0
    status: VenueOperationalStatus = VenueOperationalStatus.ACTIVE
    access_expires_at: datetime | None = None
    observed_at: datetime | None = None

    def __post_init__(self):
        for value, label in ((self.node_id, "node identity"), (self.owner_id, "owner identity"),
                             (self.evidence_ref, "snapshot evidence")):
            identity(value, label)
        if type(self.scope) is not LedgerScope or type(self.scale) is not AssetScaleSpec:
            raise ValueError("typed ledger scope and asset scale required")
        for value in (self.available_quanta, self.receivable_quanta, self.reserved_quanta,
                      self.gross_debt_quanta, self.minimum_buffer_quanta):
            quanta(value)
        if type(self.status) is not VenueOperationalStatus:
            raise ValueError("typed account access status required")
        if self.access_expires_at is not None:
            object.__setattr__(self, "access_expires_at", instant(self.access_expires_at))
        if self.observed_at is not None:
            object.__setattr__(self, "observed_at", instant(self.observed_at))


@dataclass(frozen=True, slots=True)
class DatedLiability:
    liability_id: str
    node_id: str
    owner_id: str
    scale: AssetScaleSpec
    amount_quanta: int
    due_at: datetime
    evidence_ref: str
    priority: int = 0

    def __post_init__(self):
        for value, label in ((self.liability_id, "liability identity"), (self.node_id, "node identity"),
                             (self.owner_id, "owner identity"), (self.evidence_ref, "liability evidence")):
            identity(value, label)
        quanta(self.amount_quanta, positive=True)
        quanta(self.priority)
        object.__setattr__(self, "due_at", instant(self.due_at))
        if type(self.scale) is not AssetScaleSpec:
            raise ValueError("typed liability denomination required")


@dataclass(frozen=True, slots=True)
class DatedReceivable:
    receipt_id: str
    node_id: str
    amount_quanta: int
    earliest_at: datetime
    latest_at: datetime | None
    evidence_ref: str

    def __post_init__(self):
        for value, label in ((self.receipt_id, "receipt identity"), (self.node_id, "node identity"),
                             (self.evidence_ref, "settlement evidence")):
            identity(value, label)
        quanta(self.amount_quanta, positive=True)
        object.__setattr__(self, "earliest_at", instant(self.earliest_at))
        if self.latest_at is not None:
            object.__setattr__(self, "latest_at", instant(self.latest_at))
            if self.latest_at < self.earliest_at:
                raise ValueError("settlement window is reversed")


@dataclass(frozen=True, slots=True)
class DatedTransfer:
    transfer_id: str
    source_node: str
    destination_node: str
    owner_id: str
    scale: AssetScaleSpec
    amount_quanta: int
    fee_quanta: int
    send_at: datetime
    arrive_at: datetime
    rights_expires_at: datetime
    evidence_ref: str

    def __post_init__(self):
        for value, label in ((self.transfer_id, "transfer identity"), (self.source_node, "source node"),
                             (self.destination_node, "destination node"), (self.owner_id, "owner identity"),
                             (self.evidence_ref, "transfer rights and timing evidence")):
            identity(value, label)
        quanta(self.amount_quanta, positive=True)
        quanta(self.fee_quanta)
        for field in ("send_at", "arrive_at", "rights_expires_at"):
            object.__setattr__(self, field, instant(getattr(self, field)))
        if type(self.scale) is not AssetScaleSpec or self.source_node == self.destination_node:
            raise ValueError("typed transfer denomination and distinct accounts required")
        if self.arrive_at <= self.send_at:
            raise ValueError("transfer settlement must follow departure")


@dataclass(frozen=True, slots=True)
class ClearingPosition:
    node_id: str
    gross_outgoing_quanta: int
    gross_incoming_quanta: int
    fee_quanta: int
    net_payable_quanta: int
    net_receivable_quanta: int

    @property
    def prefund_quanta(self):
        return self.net_payable_quanta + self.fee_quanta


@dataclass(frozen=True, slots=True)
class MultilateralClearing:
    """Explicit, unverified agreement for one dated same-owner cash netting set."""

    netting_id: str
    clearing_venue_id: str
    participant_nodes: tuple[str, ...]
    transfers: tuple[DatedTransfer, ...]
    agreement_evidence_ref: str
    agreement_observed_at: datetime
    agreement_known_at: datetime
    agreement_expires_at: datetime

    def __post_init__(self):
        for name in ("netting_id", "clearing_venue_id", "agreement_evidence_ref"):
            identity(getattr(self, name), name)
        if (type(self.transfers) is not tuple or not 3 <= len(self.transfers) <= 32
                or any(type(row) is not DatedTransfer for row in self.transfers)
                or len({row.transfer_id for row in self.transfers}) != len(self.transfers)):
            raise ValueError("multilateral clearing requires three to 32 distinct transfers")
        participants = self.participant_nodes
        if type(participants) is not tuple or not 3 <= len(participants) <= 8:
            raise ValueError("multilateral clearing requires three to eight explicit participants")
        for key in participants:
            identity(key, "clearing participant")
        endpoints = {node for row in self.transfers for node in (row.source_node, row.destination_node)}
        if len(set(participants)) != len(participants) or set(participants) != endpoints:
            raise ValueError("clearing participants must exactly match all transfer endpoints")
        first = self.transfers[0]
        if any((row.owner_id, row.scale, row.send_at, row.arrive_at) !=
               (first.owner_id, first.scale, first.send_at, first.arrive_at) for row in self.transfers):
            raise ValueError("clearing requires common owner, denomination and settlement window")
        for name in ("agreement_observed_at", "agreement_known_at", "agreement_expires_at"):
            object.__setattr__(self, name, instant(getattr(self, name)))
        if not self.agreement_observed_at <= self.agreement_known_at < self.agreement_expires_at:
            raise ValueError("clearing agreement chronology is inconsistent")
        if min(self.agreement_expires_at, *(row.rights_expires_at for row in self.transfers)) <= first.arrive_at:
            raise ValueError("clearing agreement and rights must cover the entire settlement window")
        object.__setattr__(self, "participant_nodes", tuple(sorted(participants)))
        object.__setattr__(self, "transfers", tuple(sorted(self.transfers, key=lambda row: row.transfer_id)))

    @property
    def send_at(self):
        return self.transfers[0].send_at

    @property
    def arrive_at(self):
        return self.transfers[0].arrive_at

    def positions(self):
        amounts = {key: [0, 0, 0] for key in self.participant_nodes}
        for row in self.transfers:
            amounts[row.source_node][0] += row.amount_quanta
            amounts[row.source_node][2] += row.fee_quanta
            amounts[row.destination_node][1] += row.amount_quanta
        return tuple(ClearingPosition(key, outgoing, incoming, fee, max(outgoing - incoming, 0),
                                      max(incoming - outgoing, 0))
                     for key, (outgoing, incoming, fee) in amounts.items())


def validate_clearing_inputs(as_of, transfers, conversions, clearings):
    if (type(clearings) is not tuple or not 1 <= len(clearings) <= 64
            or any(type(group) is not MultilateralClearing for group in clearings)):
        raise ValueError("one through 64 explicit multilateral clearing sets required")
    known = {row.transfer_id: row for row in transfers}
    identities = set(known) | {row.conversion_id for row in conversions}
    used = set()
    for group in clearings:
        if group.netting_id in identities:
            raise ValueError("duplicate clearing or movement identity")
        identities.add(group.netting_id)
        if group.agreement_known_at > as_of:
            raise ValueError("clearing agreement must be known at the snapshot cutoff")
        for row in group.transfers:
            if known.get(row.transfer_id) != row:
                raise ValueError("clearing requires exact known transfers")
            if row.transfer_id in used:
                raise ValueError("clearing requires transfers unused by another set")
            used.add(row.transfer_id)


@dataclass(frozen=True, slots=True)
class DatedFXConversion:
    """One declared, finite quote: destination units per source unit, never a mark."""

    conversion_id: str
    source_node: str
    destination_node: str
    owner_id: str
    source_scale: AssetScaleSpec
    destination_scale: AssetScaleSpec
    source_quanta: int
    source_fee_quanta: int
    rate_numerator: int
    rate_denominator: int
    destination_fee_quanta: int
    max_source_quanta: int
    quote_observed_at: datetime
    quote_known_at: datetime
    quote_expires_at: datetime
    send_at: datetime
    arrive_at: datetime
    rights_expires_at: datetime
    quote_evidence_ref: str
    rights_evidence_ref: str

    def __post_init__(self):
        for name in ("source_node", "destination_node", "owner_id"):
            identity(getattr(self, name), name)
        if self.source_node == self.destination_node:
            raise ValueError("FX requires distinct source and destination balances")
        # Scenario and journal paths share the finite-quote contract and rounding.
        quote = self.quote_terms()
        for name in ("quote_observed_at", "quote_known_at", "quote_expires_at", "send_at",
                     "arrive_at", "rights_expires_at"):
            object.__setattr__(self, name, getattr(quote, name))

    def quote_terms(self) -> CashFXTerms:
        """Return the quote contract, not authority to execute the scenario."""
        return CashFXTerms(self.conversion_id, self.source_scale, self.destination_scale,
                           self.source_quanta, self.source_fee_quanta, self.rate_numerator,
                           self.rate_denominator, self.destination_fee_quanta, self.max_source_quanta,
                           self.quote_observed_at, self.quote_known_at, self.quote_expires_at,
                           self.send_at, self.arrive_at, self.rights_expires_at,
                           self.quote_evidence_ref, self.rights_evidence_ref)

    @property
    def destination_credit_quanta(self):
        return gross_destination_quanta(self) - self.destination_fee_quanta

    @property
    def source_debit_quanta(self):
        return self.source_quanta + self.source_fee_quanta


def validate_inputs(as_of, accounts, liabilities, receivables, transfers, conversions=()):
    as_of = instant(as_of)
    groups = ((accounts, LiquidityAccount, "node_id"), (liabilities, DatedLiability, "liability_id"),
              (receivables, DatedReceivable, "receipt_id"), (transfers, DatedTransfer, "transfer_id"),
              (conversions, DatedFXConversion, "conversion_id"))
    for rows, cls, key in groups:
        if type(rows) is not tuple or any(type(row) is not cls for row in rows):
            raise ValueError("typed immutable liquidity input tuples required")
        if len({getattr(row, key) for row in rows}) != len(rows):
            raise ValueError("duplicate liquidity input identity")
    nodes = {row.node_id: row for row in accounts}
    if not nodes:
        raise ValueError("liquidity assessment requires account evidence")
    if len({(row.scope, row.scale.asset) for row in accounts}) != len(accounts):
        raise ValueError("one snapshot per scoped asset required")
    if len({row.scope.environment for row in accounts}) > 1:
        raise ValueError("liquidity projection cannot mix environments")
    scales = {}
    owners = {}
    for row in accounts:
        if scales.setdefault(row.scale.asset, row.scale) != row.scale:
            raise ValueError("asset scales disagree across accounts")
        if owners.setdefault(row.scope, row.owner_id) != row.owner_id:
            raise ValueError("one owner per scoped account required")
        if row.observed_at is not None and row.observed_at > as_of:
            raise ValueError("account snapshot is unavailable at the requested cutoff")
    _validate_obligations(nodes, liabilities)
    _validate_receivables(as_of, nodes, receivables)
    _validate_transfers(as_of, nodes, transfers)
    _validate_conversions(as_of, nodes, transfers, conversions)
    return nodes


def _validate_obligations(nodes, liabilities):
    for row in liabilities:
        node = nodes.get(row.node_id)
        if node is None or (row.owner_id, row.scale) != (node.owner_id, node.scale):
            raise ValueError("liability owner and denomination must match its account")


def _validate_receivables(as_of, nodes, receivables):
    allocated = dict.fromkeys(nodes, 0)
    for row in receivables:
        if row.node_id not in nodes or row.earliest_at < as_of:
            raise ValueError("receivable requires a known account and a window after the snapshot")
        allocated[row.node_id] += row.amount_quanta
    if any(value > nodes[key].receivable_quanta for key, value in allocated.items()):
        raise ValueError("scheduled receipts exceed unsettled receivable balance")


def _validate_transfers(as_of, nodes, transfers):
    for row in transfers:
        source, target = nodes.get(row.source_node), nodes.get(row.destination_node)
        if source is None or target is None:
            raise ValueError("transfer requires two known accounts")
        if (row.owner_id, row.scale) != (source.owner_id, source.scale) or (
            row.owner_id, row.scale
        ) != (target.owner_id, target.scale):
            raise ValueError("transfer cannot cross owners or denominations")
        if row.send_at < as_of:
            raise ValueError("planned transfer cannot precede the snapshot")


def _validate_conversions(as_of, nodes, transfers, conversions):
    if {row.transfer_id for row in transfers} & {row.conversion_id for row in conversions}:
        raise ValueError("duplicate movement identity across transfer and FX conversion")
    # A quote evidence reference identifies one finite capacity envelope. Do not
    # allow several distinct conversions to independently spend its capacity.
    if len({row.quote_evidence_ref for row in conversions}) != len(conversions):
        raise ValueError("duplicate FX quote evidence; declare one conversion per quote")
    for row in conversions:
        source, target = nodes.get(row.source_node), nodes.get(row.destination_node)
        if source is None or target is None:
            raise ValueError("FX requires two known currency balances")
        if row.owner_id != source.owner_id or row.owner_id != target.owner_id or source.scope != target.scope:
            raise ValueError("FX cannot cross owners or account scope; use an explicit transfer separately")
        if row.source_scale != source.scale or row.destination_scale != target.scale:
            raise ValueError("FX denomination must match the declared account balances")
        if row.send_at < as_of or row.quote_known_at > as_of:
            raise ValueError("FX quote and planned departure must respect the snapshot cutoff")
