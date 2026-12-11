"""Exact, source-linked inputs for read-only dated liquidity projections.

These are caller-supplied scenario facts, not an authority grant or a second
financial journal. Reserved collateral is never treated as spendable cash.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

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


def validate_inputs(as_of, accounts, liabilities, receivables, transfers):
    as_of = instant(as_of)
    groups = ((accounts, LiquidityAccount, "node_id"), (liabilities, DatedLiability, "liability_id"),
              (receivables, DatedReceivable, "receipt_id"), (transfers, DatedTransfer, "transfer_id"))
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
