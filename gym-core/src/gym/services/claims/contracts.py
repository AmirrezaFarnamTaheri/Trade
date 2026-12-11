"""Immutable declaration contracts; none of these records establish legal rights.

Every registry revision belongs to one exact owner/account context. A different
context needs another assessment; neither matching labels nor a common issuer
creates ownership equivalence. Monetary projections remain separate by asset.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from ...domain.accounting.double_entry_ledger import LedgerScope
from ...domain.instruments.quanta import AssetScaleSpec
from ...domain.venue_contracts import InstrumentMaster
from ..research_observations import identifier


def identity(value, name="identity", *, nullable=False):
    if value is None and nullable:
        return
    identifier(value, name, maximum=128)


MAX_EXACT_BITS = 1024


def exact(value, name="quanta", *, positive=False):
    if type(value) is not int or value < int(positive):
        raise ValueError(f"{name} requires an exact {'positive' if positive else 'nonnegative'} integer")
    # Products of two operands and sums of up to 4096 holdings remain JSON-serializable.
    if value.bit_length() > MAX_EXACT_BITS:
        raise ValueError(f"{name} exceeds the {MAX_EXACT_BITS}-bit integer limit")


def instant(value):
    if type(value) is not datetime or value.utcoffset() is None:
        raise ValueError("timezone-aware claim timestamp required")
    return value.astimezone(UTC)


def scale_spec(value):
    if type(value) is not AssetScaleSpec or not 0 <= value.atomic_exponent <= 18:
        raise ValueError("typed asset scale with exponent 0..18 required")
    identity(value.asset, "asset")


def typed_tuple(value, row_type, limit=4096):
    if type(value) is not tuple or len(value) > limit or any(type(row) is not row_type for row in value):
        raise ValueError(f"bounded immutable {row_type.__name__} tuple required")


def id_tuple(value):
    typed_tuple(value, str)
    for item in value:
        identity(item)
    if len(value) != len(set(value)):
        raise ValueError("repeated dependency or evidence identity")


def sha256_hex(value):
    if type(value) is not str or not re.fullmatch("[0-9a-f]{64}", value):
        raise ValueError("canonical SHA-256 digest required")


@dataclass(frozen=True, slots=True, order=True)
class VersionRef:
    id: str
    version: int

    def __post_init__(self):
        identity(self.id)
        exact(self.version, "version", positive=True)


@dataclass(frozen=True, slots=True, order=True)
class GraphRef:
    kind: str
    ref: VersionRef

    def __post_init__(self):
        if self.kind not in ("CLAIM", "DEPENDENCY") or type(self.ref) is not VersionRef:
            raise ValueError("typed claim or dependency graph reference required")


@dataclass(frozen=True, slots=True)
class RecordValidity:
    known_at: datetime
    effective_from: datetime
    effective_until: datetime | None
    review_by: datetime | None
    evidence_id: str | None

    def __post_init__(self):
        object.__setattr__(self, "known_at", instant(self.known_at))
        object.__setattr__(self, "effective_from", instant(self.effective_from))
        for name in ("effective_until", "review_by"):
            value = getattr(self, name)
            if value is not None:
                value = instant(value)
                object.__setattr__(self, name, value)
                if value <= self.effective_from:
                    raise ValueError("claim expiry must follow its effective start")
        identity(self.evidence_id, "evidence reference", nullable=True)


@dataclass(frozen=True, slots=True)
class EvidenceBinding:
    evidence_id: str
    source_id: str
    series: str
    subject: str
    kind: str
    unit: str
    context_id: str
    observation_id: str
    document_sha256: str

    def __post_init__(self):
        for name in ("evidence_id", "source_id", "series", "subject", "kind", "unit"):
            identity(getattr(self, name), name)
        for name in ("context_id", "observation_id", "document_sha256"):
            sha256_hex(getattr(self, name))

    def reference(self):
        return {name: getattr(self, name) for name in
                ("source_id", "series", "subject", "kind", "unit", "context_id")}


@dataclass(frozen=True, slots=True)
class Party:
    status: str
    node: VersionRef | None

    def __post_init__(self):
        if self.status not in ("UNKNOWN", "DECLARED_NOT_APPLICABLE", "IDENTIFIED"):
            raise ValueError("party status must state identified, unknown or declared not applicable")
        if (self.status == "IDENTIFIED") != (type(self.node) is VersionRef):
            raise ValueError("identified party requires an exact dependency version")
        if self.status != "IDENTIFIED" and self.node is not None:
            raise ValueError("unidentified party cannot carry a node reference")


TERM_CHOICES = {
    "segregation": ("UNKNOWN", "DECLARED_SEGREGATED", "DECLARED_UNSEGREGATED", "DECLARED_NOT_APPLICABLE"),
    "lien": ("UNKNOWN", "DECLARED_NONE", "DECLARED_PRESENT"),
    "rehypothecation": ("UNKNOWN", "DECLARED_PROHIBITED", "DECLARED_PERMITTED"),
    "seniority": ("UNKNOWN", "DECLARED_SENIOR", "DECLARED_UNSECURED", "DECLARED_SUBORDINATED", "DECLARED_EQUITY"),
    "redemption": ("UNKNOWN", "DECLARED_DIRECT", "DECLARED_INTERMEDIATED", "DECLARED_NONE"),
    "enforceability": ("UNKNOWN", "DECLARED_SUPPORTED", "DECLARED_UNSUPPORTED"),
    "route_eligibility": ("UNKNOWN", "DECLARED_ELIGIBLE", "DECLARED_INELIGIBLE"),
}


@dataclass(frozen=True, slots=True)
class ClaimTerms:
    segregation: str
    lien: str
    rehypothecation: str
    seniority: str
    redemption: str
    enforceability: str
    route_eligibility: str

    def __post_init__(self):
        for name, choices in TERM_CHOICES.items():
            if getattr(self, name) not in choices:
                raise ValueError(f"unsupported or implicitly approved {name}")


def _instrument(value):
    if type(value) is not InstrumentMaster:
        raise ValueError("existing InstrumentMaster contract required")
    for name in ("venue", "symbol", "underlying_id", "product_kind", "trading_calendar"):
        identity(getattr(value, name), name)
    identity(value.issuer, "instrument issuer", nullable=True)
    for name in ("price_decimals", "qty_decimals"):
        exact(getattr(value, name), name)
        if getattr(value, name) > 18:
            raise ValueError("instrument precision exceeds supported exact scale")
    for name in ("min_qty", "min_notional"):
        amount = getattr(value, name)
        if type(amount) is not Decimal or not amount.is_finite() or amount < 0:
            raise ValueError("instrument minima require finite nonnegative exact Decimals")
    for name in ("market_order_enabled", "post_only_supported", "custody_eligible"):
        if type(getattr(value, name)) is not bool:
            raise ValueError("instrument flags require booleans")


@dataclass(frozen=True, slots=True)
class ProductVersion:
    ref: VersionRef
    instrument: InstrumentMaster
    quantity_scale: AssetScaleSpec
    validity: RecordValidity

    def __post_init__(self):
        _versioned(self)
        _instrument(self.instrument)
        scale_spec(self.quantity_scale)


@dataclass(frozen=True, slots=True)
class ClaimVersion:
    ref: VersionRef
    product: VersionRef
    beneficiary_id: str | None
    issuer: Party
    custodian: Party
    claim_scale: AssetScaleSpec
    terms: ClaimTerms
    dependency_coverage: str
    dependency_ids: tuple[str, ...]
    validity: RecordValidity

    def __post_init__(self):
        _versioned(self)
        if type(self.product) is not VersionRef or type(self.terms) is not ClaimTerms:
            raise ValueError("typed product version and claim terms required")
        identity(self.beneficiary_id, "beneficiary", nullable=True)
        if type(self.issuer) is not Party or type(self.custodian) is not Party:
            raise ValueError("explicit issuer and custodian identities required")
        scale_spec(self.claim_scale)
        _coverage(self)


@dataclass(frozen=True, slots=True)
class DependencyNode:
    ref: VersionRef
    kind: str
    dependency_coverage: str
    dependency_ids: tuple[str, ...]
    validity: RecordValidity

    def __post_init__(self):
        _versioned(self)
        if self.kind not in ("ISSUER", "CUSTODIAN", "BRIDGE", "ORACLE", "CHAIN", "FUNDING_SOURCE", "LEGAL_CLAIM", "OTHER"):
            raise ValueError("unsupported dependency kind")
        _coverage(self)


@dataclass(frozen=True, slots=True)
class DependencyEdge:
    edge_id: str
    source: GraphRef
    target: VersionRef | None
    materiality: str
    validity: RecordValidity

    def __post_init__(self):
        identity(self.edge_id, "edge")
        if type(self.source) is not GraphRef or (self.target is not None and type(self.target) is not VersionRef):
            raise ValueError("exact graph identities required; unknown target must be null")
        if self.materiality not in ("MATERIAL", "UNKNOWN", "DECLARED_NONMATERIAL"):
            raise ValueError("explicit dependency materiality required")
        if type(self.validity) is not RecordValidity:
            raise ValueError("dated dependency evidence required")


def _versioned(row):
    if type(row.ref) is not VersionRef or type(row.validity) is not RecordValidity:
        raise ValueError("exact record version and dated evidence required")


def _coverage(row):
    if row.dependency_coverage not in ("UNKNOWN", "DECLARED_COMPLETE"):
        raise ValueError("dependency coverage is unknown or declared complete, never verified by a label")
    id_tuple(row.dependency_ids)


@dataclass(frozen=True, slots=True)
class Valuation:
    scale: AssetScaleSpec
    numerator: int
    denominator: int
    validity: RecordValidity

    def __post_init__(self):
        scale_spec(self.scale)
        exact(self.numerator, "valuation numerator", positive=True)
        exact(self.denominator, "valuation denominator", positive=True)
        if type(self.validity) is not RecordValidity:
            raise ValueError("dated valuation evidence required")

    def gross_quanta(self, quantity):
        """Ceil a positive rational mark to avoid understating gross exposure."""
        exact(quantity, "holding quantity")
        return (quantity * self.numerator + self.denominator - 1) // self.denominator


@dataclass(frozen=True, slots=True)
class Holding:
    holding_id: str
    economic_id: str
    owner_id: str | None
    scope: LedgerScope
    claim: VersionRef | None
    quantity_scale: AssetScaleSpec
    quantity_quanta: int
    valuation: Valuation | None
    ownership_evidence_id: str | None
    observed_at: datetime
    snapshot_ref: str
    balance_source: str = "CALLER_SUPPLIED_UNVERIFIED"
    reconciliation_clear: bool = False

    def __post_init__(self):
        for name in ("holding_id", "economic_id", "snapshot_ref"):
            identity(getattr(self, name), name)
        identity(self.owner_id, "owner", nullable=True)
        identity(self.ownership_evidence_id, "ownership evidence", nullable=True)
        if type(self.scope) is not LedgerScope or (self.claim is not None and type(self.claim) is not VersionRef):
            raise ValueError("exact account scope and claim version required")
        scale_spec(self.quantity_scale)
        exact(self.quantity_quanta, "holding quantity", positive=True)
        if self.valuation is not None and type(self.valuation) is not Valuation:
            raise ValueError("typed valuation or explicit unknown required")
        object.__setattr__(self, "observed_at", instant(self.observed_at))
        if self.balance_source not in ("CALLER_SUPPLIED_UNVERIFIED", "VERIFIED_SIMULATION_JOURNAL"):
            raise ValueError("unsupported holding balance source")
        if type(self.reconciliation_clear) is not bool:
            raise ValueError("reconciliation flag requires a boolean")


@dataclass(frozen=True, slots=True)
class ClaimRegistry:
    registry_id: str
    revision: int
    owner_id: str | None
    scope: LedgerScope
    products: tuple[ProductVersion, ...]
    claims: tuple[ClaimVersion, ...]
    nodes: tuple[DependencyNode, ...]
    edges: tuple[DependencyEdge, ...]
    evidence: tuple[EvidenceBinding, ...]

    def __post_init__(self):
        identity(self.registry_id, "registry")
        exact(self.revision, "registry revision", positive=True)
        identity(self.owner_id, "owner", nullable=True)
        if type(self.scope) is not LedgerScope:
            raise ValueError("one exact ledger account scope required")
        for name, kind in (("products", ProductVersion), ("claims", ClaimVersion), ("nodes", DependencyNode),
                           ("edges", DependencyEdge), ("evidence", EvidenceBinding)):
            typed_tuple(getattr(self, name), kind)


@dataclass(frozen=True, slots=True)
class StressScenario:
    scenario_id: str
    failed_nodes: tuple[VersionRef, ...]

    def __post_init__(self):
        identity(self.scenario_id, "scenario")
        typed_tuple(self.failed_nodes, VersionRef)
        if len(self.failed_nodes) != len(set(self.failed_nodes)):
            raise ValueError("duplicate stressed dependency identity")
