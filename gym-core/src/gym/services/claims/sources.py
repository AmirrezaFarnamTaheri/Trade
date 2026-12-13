"""Read existing evidence and balances; do not create another persistence layer."""

import json
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path

from ...adapters.persistence.financial_store import FinancialStore
from ...adapters.sqlite_access import open_readonly_sqlite
from ...domain.accounting.double_entry_ledger import AccountClass, LedgerScope
from ...domain.instruments.quanta import AssetScaleSpec
from ...domain.model import now_utc
from ..research_protocol import ResearchProtocol
from .contracts import Holding, Valuation, VersionRef, identity, scale_spec, typed_tuple


class EvidenceJournalReader:
    """Use the existing receipt-aware selector in one read-only SQLite snapshot.

    Construction refuses missing or unsupported files. It cannot initialize,
    import into, migrate, or write the existing ResearchProtocol database.
    """

    observation_history = ResearchProtocol.observation_history
    resolve_observation = ResearchProtocol.resolve_observation

    def __init__(self, path: Path, *, store="live", clock=now_utc):
        path = Path(path)
        if path.is_symlink() or not path.is_file() or store not in ("live", "demo"):
            raise ValueError("existing regular evidence journal and explicit store required")
        self.root, self.store, self.clock = path.parent, store, clock
        self.conn = open_readonly_sqlite(path)
        try:
            self.conn.execute("PRAGMA query_only=ON")
            self.conn.execute("BEGIN")
            if self.conn.execute("PRAGMA user_version").fetchone() != (2,):
                raise ValueError("receipt-aware evidence journal schema version 2 required")
            if self.conn.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("evidence journal integrity check failed")
        except BaseException:
            self.conn.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.conn.rollback()
        self.conn.close()


@dataclass(frozen=True, slots=True)
class JournalClaimBinding:
    quantity_scale: AssetScaleSpec
    claim: VersionRef | None
    valuation: Valuation | None
    ownership_evidence_id: str | None

    def __post_init__(self):
        scale_spec(self.quantity_scale)
        if self.claim is not None and type(self.claim) is not VersionRef:
            raise ValueError("exact claim version or explicit unknown required")
        if self.valuation is not None and type(self.valuation) is not Valuation:
            raise ValueError("dated valuation or explicit unknown required")
        identity(self.ownership_evidence_id, "ownership evidence", nullable=True)


_CLAIM_ASSET_CLASSES = frozenset({
    AccountClass.ASSET_AVAILABLE, AccountClass.RESERVATION_HOLD,
    AccountClass.ASSET_IN_TRANSIT, AccountClass.CLEARING_UNSETTLED,
})


def holdings_from_journal(path: Path, scope: LedgerScope, owner_id, bindings):
    """Project each scoped asset once, including locked and unsettled holdings.

    Bindings must cover every positive asset balance. Liabilities never offset
    these gross claims; lot overlays and dependent assets are not added again.
    Owner and valuation bindings remain documentary declarations. A verified
    simulation journal does not establish actual holdings or beneficial rights.
    """
    if type(scope) is not LedgerScope:
        raise ValueError("exact journal scope required")
    identity(owner_id, "owner", nullable=True)
    typed_tuple(bindings, JournalClaimBinding)
    snapshot = FinancialStore.scope_snapshot(Path(path), scope)
    balances = _gross_balances(snapshot.balances)
    by_asset = {}
    for binding in bindings:
        if binding.quantity_scale in by_asset:
            raise ValueError("duplicate journal asset binding")
        by_asset[binding.quantity_scale] = binding
    if set(by_asset) != set(balances):
        raise ValueError("claim bindings must cover exactly every positive journal asset balance")
    if balances and snapshot.through is None:
        raise ValueError("positive journal balances need an observation timestamp")
    result = []
    for scale, quantity in sorted(balances.items(), key=lambda item: item[0].asset):
        binding = by_asset[scale]
        key = sha256(json.dumps({"scope": asdict(scope), "asset": asdict(scale)}, sort_keys=True).encode()).hexdigest()
        result.append(Holding(
            holding_id="journal-holding:" + key, economic_id="journal-balance:" + key,
            owner_id=owner_id, scope=scope, claim=binding.claim, quantity_scale=scale,
            quantity_quanta=quantity, valuation=binding.valuation,
            ownership_evidence_id=binding.ownership_evidence_id, observed_at=snapshot.through,
            snapshot_ref="financial-journal:" + snapshot.head.tx_sha256,
            balance_source="VERIFIED_SIMULATION_JOURNAL", reconciliation_clear=not snapshot.reconciliation_breaks,
        ))
    return tuple(result)


def _gross_balances(rows):
    balances = {}
    for account, quantity in rows:
        if quantity and account.account_class in (AccountClass.SUSPENSE_UNRECONCILED, AccountClass.CLEARING_EXCHANGE_SWAP):
            raise ValueError("unresolved suspense or swap clearing prevents a complete claim projection")
        if account.account_class in _CLAIM_ASSET_CLASSES and quantity:
            balances[account.scale] = balances.get(account.scale, 0) + quantity
    return balances
