"""Apply ranked capital decisions to the simulated double-entry journal."""

from datetime import timedelta

from ...adapters.persistence.capital_leases import lease_key
from ...adapters.persistence.financial_store import ProposalAdmissionCommand
from ...domain.accounting.capital import (
    LEASE_PREFIX,
    LeaseEvent,
    LeaseEventKind,
    LeaseGrant,
)
from ...domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingTransaction,
    transfer,
)
from ...domain.periods import instant


class CapitalLeaseService:
    def __init__(self, store, scope):
        self.store, self.scope = store, scope

    def grant(self, candidate, scale, frame_id, expected_seq, *, at, additional_allocations=(), strategy_id=None):
        at = instant(at)
        request = candidate.request
        if (request.venue_id, request.account_id, request.asset) != (self.scope.venue_id, self.scope.account_id, scale.asset):
            raise ValueError("capital request cannot cross its venue, account or denomination")
        if type(request.lease_ttl_seconds) is not int or not 0 < request.lease_ttl_seconds <= 30 * 86_400:
            raise ValueError("capital lease TTL must be positive and no longer than 30 days")
        grant = LeaseGrant(request.engine_id, request.pool_id, candidate.rank, scale, request.requested_quanta,
                           at + timedelta(seconds=request.lease_ttl_seconds), additional_allocations, strategy_id)
        event = LeaseEvent(candidate.lease_id, LeaseEventKind.GRANT, grant)
        postings = tuple(
            posting for row in grant.allocations
            for posting in transfer(row.scale, row.quanta, AccountClass.ASSET_AVAILABLE, AccountClass.RESERVATION_HOLD,
                                    destination_key=LEASE_PREFIX + event.lease_id)
        )
        tx = self._transaction(event, postings, frame_id)
        return self.store.commit_transaction(ProposalAdmissionCommand(tx, expected_seq), committed_at=at)

    def revoke(self, lease_id, *, at):
        event = LeaseEvent(lease_id, LeaseEventKind.REVOKE)
        return self.store.commit_transaction(self._transaction(event, ()), committed_at=at)

    def release(self, lease_id, residual_quanta, *, at):
        event = LeaseEvent(lease_id, LeaseEventKind.RELEASE)
        prior = self.store.capital_lease(self.scope, lease_id)
        if prior is None:
            raise ValueError("existing lease required")
        allocations = prior.grant.allocations
        if len(allocations) == 1 and type(residual_quanta) is int:
            residual_quanta = {prior.grant.scale.asset: residual_quanta}
        if (type(residual_quanta) is not dict or set(residual_quanta) != {row.scale.asset for row in allocations}
                or any(type(quantity) is not int or quantity < 0 for quantity in residual_quanta.values())):
            raise ValueError("nonnegative residual quanta required for every lease asset")
        postings = tuple(
            posting for row in allocations if (amount := residual_quanta[row.scale.asset])
            for posting in transfer(row.scale, amount, AccountClass.RESERVATION_HOLD, AccountClass.ASSET_AVAILABLE,
                                    source_key=LEASE_PREFIX + lease_id)
        )
        return self.store.commit_transaction(self._transaction(event, postings), committed_at=at)

    def _transaction(self, event, postings, frame_id=None):
        key = lease_key(event.kind, event.lease_id)
        return AccountingTransaction(self.scope, key, event.kind.value, postings,
                                     origin_frame_id=frame_id, lease_event=event)
