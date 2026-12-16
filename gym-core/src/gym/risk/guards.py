"""Pure-Python risk, arming, fencing, stop-mode, and admission guards (absorbed from executor/exec-core)."""
from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum


class AuthorityTier(StrEnum):
    NONE = "NONE"
    PAPER = "PAPER"
    LIVE = "LIVE"


class StopMode(StrEnum):
    PASSIVE_OBSERVE = "PASSIVE_OBSERVE"
    NORMAL_ENTRIES = "NORMAL_ENTRIES"
    PAUSE_ENTRIES = "PAUSE_ENTRIES"
    EXIT_ONLY = "EXIT_ONLY"
    EMERGENCY_CANCEL = "EMERGENCY_CANCEL"
    RECONCILE_LOCK = "RECONCILE_LOCK"
    HALTED = "HALTED"


_STOP_SEVERITY = {
    StopMode.PASSIVE_OBSERVE: 0,
    StopMode.NORMAL_ENTRIES: 1,
    StopMode.PAUSE_ENTRIES: 2,
    StopMode.EXIT_ONLY: 3,
    StopMode.EMERGENCY_CANCEL: 4,
    StopMode.RECONCILE_LOCK: 5,
    StopMode.HALTED: 6,
}


@dataclass(frozen=True)
class ArmingLease:
    policy_sha256: str
    authority_epoch: int
    expires_at: datetime
    max_order_quote: Decimal
    loss_cap_quote: Decimal
    kill_max_loss_quote: Decimal
    max_gross_exposure: Decimal = Decimal("2.0")

    def is_expired(self, now: datetime) -> bool:
        return now >= self.expires_at


@dataclass
class ArmingState:
    """Fail-closed arming posture: defaults to AuthorityTier.NONE / PASSIVE_OBSERVE."""

    authority: AuthorityTier = AuthorityTier.NONE
    mode: StopMode = StopMode.PASSIVE_OBSERVE
    epoch: int = 0
    lease: ArmingLease | None = None
    disarm_reasons: list[str] = field(default_factory=list)

    def escalate_mode(self, next_mode: StopMode) -> StopMode:
        if _STOP_SEVERITY[next_mode] > _STOP_SEVERITY[self.mode]:
            self.mode = next_mode
        return self.mode

    def disarm(self, reason: str) -> None:
        self.authority = AuthorityTier.NONE
        self.lease = None
        self.disarm_reasons.append(reason)
        self.escalate_mode(StopMode.PAUSE_ENTRIES)

    def arm_paper(self, lease: ArmingLease, now: datetime) -> None:
        if lease.authority_epoch <= self.epoch:
            raise ValueError("authority_epoch must strictly advance")
        if lease.is_expired(now):
            raise ValueError("cannot arm with an already-expired lease")
        self.epoch = lease.authority_epoch
        self.lease = lease
        self.authority = AuthorityTier.PAPER
        self.mode = StopMode.NORMAL_ENTRIES

    def check_lease(self, now: datetime, realized_loss_quote: Decimal = Decimal(0)) -> bool:
        if self.authority == AuthorityTier.NONE or self.lease is None:
            return False
        if self.lease.is_expired(now):
            self.disarm("lease_expired")
            return False
        if realized_loss_quote >= self.lease.kill_max_loss_quote:
            self.disarm("kill_max_loss_breached")
            self.escalate_mode(StopMode.HALTED)
            return False
        return True


@dataclass(frozen=True)
class FencingToken:
    """Monotonic epoch + HMAC-SHA256 anchor check preventing rollback or stale execution."""

    epoch: int
    head_sha256: str
    signed_at_ms: int
    signature: str

    @staticmethod
    def sign(epoch: int, head_sha256: str, signed_at_ms: int, key: bytes) -> str:
        payload = f"TRADINGGYM-FENCE-V1:{epoch}:{head_sha256}:{signed_at_ms}".encode("ascii")
        return hmac.new(key, payload, hashlib.sha256).hexdigest()

    def verify(self, *, min_epoch: int, db_head_sha256: str, now_ms: int, max_age_ms: int, key: bytes) -> str | None:
        if not key:
            return "INVALID_SIGNATURE"
        if self.epoch < min_epoch:
            return "AUTHORITY_EPOCH_REGRESSION"
        expected = self.sign(self.epoch, self.head_sha256, self.signed_at_ms, key)
        if not hmac.compare_digest(self.signature, expected):
            return "INVALID_SIGNATURE"
        if self.head_sha256 != db_head_sha256:
            return "ANCHOR_DB_MISMATCH"
        if now_ms < 0 or self.signed_at_ms < 0 or max_age_ms < 0:
            return "INVALID_CLOCK"
        if self.signed_at_ms > now_ms:
            return "FUTURE_DATED_ANCHOR"
        if now_ms - self.signed_at_ms > max_age_ms:
            return "STALE_ANCHOR"
        return None


@dataclass(frozen=True)
class AdmissionRequest:
    requested_quote: Decimal
    available_quote: Decimal
    proposed_gross_exposure: Decimal
    epoch: int
    reconciled: bool
    quote_fresh: bool
    has_unknown_order: bool
    now: datetime
    realized_loss_quote: Decimal = Decimal(0)


@dataclass(frozen=True)
class AdmissionPolicy:
    require_paper_or_live: bool = True

    def assess_entry(self, state: ArmingState, req: AdmissionRequest) -> str | None:
        if self.require_paper_or_live and state.authority == AuthorityTier.NONE:
            return "DISARMED"
        if not state.check_lease(req.now, req.realized_loss_quote):
            return "LEASE_INVALID_OR_KILLED"
        if state.epoch == 0 or req.epoch != state.epoch:
            return "STALE_EPOCH"
        if state.mode != StopMode.NORMAL_ENTRIES:
            return f"BLOCKED_BY_MODE:{state.mode.value}"
        if req.has_unknown_order:
            return "UNKNOWN_ORDER"
        if not req.reconciled:
            return "UNRECONCILED"
        if not req.quote_fresh:
            return "STALE_QUOTE"
        if req.requested_quote <= 0:
            return "INVALID_QUANTITY"
        assert state.lease is not None
        if req.requested_quote > state.lease.max_order_quote:
            return "EXCEEDS_MAX_ORDER"
        if req.proposed_gross_exposure > state.lease.max_gross_exposure:
            return "EXCEEDS_GROSS_EXPOSURE"
        if req.requested_quote > req.available_quote:
            return "INSUFFICIENT_AVAILABLE"
        return None
