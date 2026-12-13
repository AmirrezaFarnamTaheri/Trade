"""Scoped capital arbitration and the lease lifecycle for simulated orders."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction

from ..instruments.quanta import AssetScaleSpec
from ..periods import instant

_IDENTITY = re.compile(r"[A-Za-z0-9._-]{1,96}\Z")
LEASE_PREFIX = "capital:"
STRATEGY_STOP = "STRATEGY_STOP"


class CapitalAdmissionDenied(ValueError):
    """A local lease condition blocks admission or transmission."""


@dataclass(frozen=True, slots=True)
class StrategyStop:
    strategy_id: str
    state: str
    protective_engine_id: str
    protective_rank: int

    def __post_init__(self):
        if any(not isinstance(value, str) or not _IDENTITY.fullmatch(value)
               for value in (self.strategy_id, self.protective_engine_id)):
            raise ValueError("invalid strategy or protective engine identity")
        if self.state not in ("SUSPENDED", "EXPIRED") or type(self.protective_rank) is not int or self.protective_rank not in (3, 4):
            raise ValueError("strategy stop requires suspended or expired state and Rank-3 or Rank-4 protection")

    @property
    def key(self):
        return f"strategy-stop:{self.strategy_id}:{self.state}"

    def validate_transition(self, previous):
        if previous is not None and (previous.state != "SUSPENDED" or self.state != "EXPIRED"
                                     or previous.protective_engine_id != self.protective_engine_id
                                     or previous.protective_rank != self.protective_rank):
            raise ValueError("invalid strategy stop transition or changed protective ownership")


def validate_lease_id(lease_id):
    if not isinstance(lease_id, str) or not _IDENTITY.fullmatch(lease_id):
        raise ValueError("invalid lease identity")


class LeaseState(StrEnum):
    ACTIVE = "ACTIVE"
    REVOKING_DRAIN_ONLY = "REVOKING_DRAIN_ONLY"
    EXPIRED_RELEASED = "EXPIRED_RELEASED"


class LeaseEventKind(StrEnum):
    GRANT = "CAPITAL_LEASE_GRANT"
    REVOKE = "CAPITAL_LEASE_REVOKE"
    RELEASE = "CAPITAL_LEASE_RELEASE"


LEASE_EVENT_KINDS = frozenset(LeaseEventKind)


@dataclass(frozen=True, slots=True)
class LeaseAllocation:
    scale: AssetScaleSpec
    quanta: int

    def __post_init__(self):
        if type(self.scale) is not AssetScaleSpec or type(self.quanta) is not int or self.quanta <= 0:
            raise ValueError("lease must reserve a positive amount in exact asset quanta")


@dataclass(frozen=True, slots=True)
class LeaseGrant:
    engine_id: str
    pool_id: str
    rank: int
    scale: AssetScaleSpec
    quanta: int
    expires_at: datetime
    additional_allocations: tuple[LeaseAllocation, ...] = ()
    strategy_id: str | None = None

    def __post_init__(self):
        for identity in (self.engine_id, self.pool_id):
            if not isinstance(identity, str) or not _IDENTITY.fullmatch(identity):
                raise ValueError("invalid engine or capital pool")
        if type(self.rank) is not int or not 1 <= self.rank <= 6:
            raise ValueError("capital priority must be in ranks 1 to 6")
        LeaseAllocation(self.scale, self.quanta)
        if not isinstance(self.expires_at, datetime) or self.expires_at.utcoffset() is None:
            raise ValueError("timezone-aware lease expiry required")
        object.__setattr__(self, "expires_at", instant(self.expires_at))
        if (type(self.additional_allocations) is not tuple or len(self.additional_allocations) > 63
                or any(type(row) is not LeaseAllocation for row in self.additional_allocations)):
            raise ValueError("invalid additional capital lease allocations")
        assets = tuple(row.scale.asset for row in self.additional_allocations)
        if self.scale.asset in assets or assets != tuple(sorted(set(assets))):
            raise ValueError("additional lease assets must be unique, ordered and distinct from the primary asset")
        if self.strategy_id is not None and (not isinstance(self.strategy_id, str) or not _IDENTITY.fullmatch(self.strategy_id)):
            raise ValueError("invalid strategy identity")

    @property
    def allocations(self):
        return (LeaseAllocation(self.scale, self.quanta), *self.additional_allocations)

    @property
    def owner_strategy(self):
        return self.strategy_id or self.engine_id


@dataclass(frozen=True, slots=True)
class LeaseEvent:
    lease_id: str
    kind: LeaseEventKind
    grant: LeaseGrant | None = None

    def __post_init__(self):
        validate_lease_id(self.lease_id)
        if type(self.kind) is not LeaseEventKind:
            raise ValueError("typed lease event required")
        expected = LeaseGrant if self.kind == LeaseEventKind.GRANT else type(None)
        if type(self.grant) is not expected:
            raise ValueError("lease grant terms must be pinned only at grant")


@dataclass(frozen=True, slots=True)
class CapitalLease:
    lease_id: str
    grant: LeaseGrant
    state: LeaseState
    changed_at: datetime

    def __post_init__(self):
        object.__setattr__(self, "changed_at", instant(self.changed_at))

    def usable_at(self, at):
        at = instant(at)
        return self.state == LeaseState.ACTIVE and self.changed_at <= at < self.grant.expires_at


def apply_lease_event(prior, event, at, *, unsettled_orders=False):
    at = instant(at)
    if prior is None:
        if event.grant is None or at >= event.grant.expires_at:
            raise ValueError("lease must be granted before lifecycle changes or expiry")
        return CapitalLease(event.lease_id, event.grant, LeaseState.ACTIVE, at)
    if prior.lease_id != event.lease_id or at < prior.changed_at:
        raise ValueError("capital lease identity or clock changed")
    if (prior.state, event.kind) == (LeaseState.ACTIVE, LeaseEventKind.REVOKE):
        return CapitalLease(prior.lease_id, prior.grant, LeaseState.REVOKING_DRAIN_ONLY, at)
    if (prior.state, event.kind) == (LeaseState.REVOKING_DRAIN_ONLY, LeaseEventKind.RELEASE):
        if unsettled_orders:
            raise ValueError("lease cannot release while linked orders remain unsettled")
        return CapitalLease(prior.lease_id, prior.grant, LeaseState.EXPIRED_RELEASED, at)
    raise ValueError("invalid capital lease transition")


@dataclass(frozen=True, slots=True)
class CapitalBudgetRequest:
    engine_id: str
    pool_id: str
    venue_id: str
    account_id: str
    asset: str
    requested_quanta: int
    expected_lock_seconds: int
    expected_net_wealth_quote: Decimal
    lease_ttl_seconds: int


@dataclass(frozen=True, slots=True)
class RankedCapitalRequest:
    lease_id: str
    rank: int
    request: CapitalBudgetRequest
    locked_value_quote: Decimal


class CapitalArbiter:
    """Rank first and use exact regularized return on locked capital-hours within each rank."""

    def __init__(self, *, capital_floor_quote: Decimal, lock_floor_seconds: int):
        if (type(capital_floor_quote) is not Decimal or not capital_floor_quote.is_finite()
                or capital_floor_quote <= 0 or type(lock_floor_seconds) is not int or lock_floor_seconds <= 0):
            raise ValueError("positive capital and holding-time floors are required")
        self.floor, self.seconds = capital_floor_quote, lock_floor_seconds

    def rank(self, candidates):
        scored = {}
        for candidate in candidates:
            validate_lease_id(candidate.lease_id)
            if candidate.lease_id in scored or type(candidate.rank) is not int or not 1 <= candidate.rank <= 6:
                raise ValueError("duplicate lease identity or invalid capital rank")
            request = candidate.request
            amount, value = candidate.locked_value_quote, request.expected_net_wealth_quote
            if (type(amount) is not Decimal or not amount.is_finite() or amount < 0
                    or type(value) is not Decimal or not value.is_finite()
                    or type(request.expected_lock_seconds) is not int or request.expected_lock_seconds < 0):
                raise ValueError("invalid locked capital, expected wealth, or hold time")
            score = Fraction(value) * 3600 / (Fraction(max(self.floor, amount))
                                              * max(self.seconds, request.expected_lock_seconds))
            scored[candidate.lease_id] = candidate.rank, -score, candidate.lease_id, candidate
        return tuple(row[-1] for row in sorted(scored.values()))
