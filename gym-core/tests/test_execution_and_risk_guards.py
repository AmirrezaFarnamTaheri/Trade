"""Tests for safety invariants absorbed from executor/exec-core into gym.risk and gym.execution."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gym.execution import BalanceHoldLedger, OrderIntentLedger, OrderStatus
from gym.risk import (
    AdmissionPolicy,
    AdmissionRequest,
    ArmingLease,
    ArmingState,
    AuthorityTier,
    FencingToken,
    StopMode,
)

T0 = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)


def _lease(epoch: int = 1, hours: int = 24) -> ArmingLease:
    return ArmingLease(
        policy_sha256="a" * 64,
        authority_epoch=epoch,
        expires_at=T0 + timedelta(hours=hours),
        max_order_quote=Decimal("500"),
        loss_cap_quote=Decimal("1000"),
        kill_max_loss_quote=Decimal("300"),
        max_gross_exposure=Decimal("2.0"),
    )


def test_arming_is_fail_closed_and_expires():
    state = ArmingState()
    assert state.authority == AuthorityTier.NONE
    assert state.mode == StopMode.PASSIVE_OBSERVE
    assert not state.check_lease(T0)

    state.arm_paper(_lease(epoch=1, hours=2), T0)
    assert state.authority == AuthorityTier.PAPER
    assert state.check_lease(T0 + timedelta(hours=1))
    assert not state.check_lease(T0 + timedelta(hours=3))
    assert state.authority == AuthorityTier.NONE
    assert "lease_expired" in state.disarm_reasons


def test_kill_loss_and_stop_mode_escalation_cannot_relax():
    state = ArmingState()
    state.arm_paper(_lease(epoch=1), T0)
    assert not state.check_lease(T0, realized_loss_quote=Decimal("300"))
    assert state.mode == StopMode.HALTED
    assert state.escalate_mode(StopMode.NORMAL_ENTRIES) == StopMode.HALTED


def test_fencing_rejects_regression_stale_and_bad_signature():
    key = b"test-fencing-secret"
    sig = FencingToken.sign(5, "h" * 64, 10_000, key)
    tok = FencingToken(epoch=5, head_sha256="h" * 64, signed_at_ms=10_000, signature=sig)
    assert tok.verify(min_epoch=5, db_head_sha256="h" * 64, now_ms=12_000, max_age_ms=5_000, key=key) is None
    assert tok.verify(min_epoch=6, db_head_sha256="h" * 64, now_ms=12_000, max_age_ms=5_000, key=key) == "AUTHORITY_EPOCH_REGRESSION"
    assert tok.verify(min_epoch=5, db_head_sha256="h" * 64, now_ms=20_000, max_age_ms=5_000, key=key) == "STALE_ANCHOR"
    assert tok.verify(min_epoch=5, db_head_sha256="x" * 64, now_ms=12_000, max_age_ms=5_000, key=key) == "ANCHOR_DB_MISMATCH"
    assert tok.verify(min_epoch=5, db_head_sha256="h" * 64, now_ms=12_000, max_age_ms=5_000, key=b"") == "INVALID_SIGNATURE"


def test_admission_policy_blocks_disarmed_unknown_and_oversized():
    state = ArmingState()
    policy = AdmissionPolicy()
    req = AdmissionRequest(Decimal("100"), Decimal("1000"), Decimal("1.0"), 1, True, True, False, T0)
    assert policy.assess_entry(state, req) == "DISARMED"

    state.arm_paper(_lease(epoch=1), T0)
    assert policy.assess_entry(state, req) is None
    assert policy.assess_entry(state, AdmissionRequest(Decimal("600"), Decimal("1000"), Decimal("1.0"), 1, True, True, False, T0)) == "EXCEEDS_MAX_ORDER"
    assert policy.assess_entry(state, AdmissionRequest(Decimal("100"), Decimal("1000"), Decimal("2.5"), 1, True, True, False, T0)) == "EXCEEDS_GROSS_EXPOSURE"
    assert policy.assess_entry(state, AdmissionRequest(Decimal("100"), Decimal("1000"), Decimal("1.0"), 1, True, True, True, T0)) == "UNKNOWN_ORDER"


def test_order_state_machine_and_idempotent_intent_ledger():
    ledger = OrderIntentLedger()
    rec, created = ledger.register("ord-1", "BTCUSDT", "BUY", Decimal("0.01"))
    assert created and rec.status == OrderStatus.PENDING
    rec2, created2 = ledger.register("ord-1", "BTCUSDT", "BUY", Decimal("0.01"))
    assert not created2 and rec2 is rec
    with pytest.raises(ValueError, match="Conflicting payload"):
        ledger.register("ord-1", "BTCUSDT", "BUY", Decimal("0.02"))

    rec.transition(OrderStatus.ACKNOWLEDGED)
    rec.transition(OrderStatus.PARTIAL, cumulative_filled=Decimal("0.004"))
    with pytest.raises(ValueError, match="fill progression"):
        rec.transition(OrderStatus.PARTIAL, cumulative_filled=Decimal("0.002"))
    rec.transition(OrderStatus.FILLED)
    with pytest.raises(ValueError, match="Illegal order transition"):
        rec.transition(OrderStatus.CANCELED)


def test_balance_hold_ledger_prevents_double_spend():
    book = BalanceHoldLedger()
    book.observe("paper", "USDT", Decimal("500"), seq=1)
    book.reserve("paper", "USDT", "ord-1", Decimal("300"))
    with pytest.raises(ValueError, match="Insufficient free balance"):
        book.reserve("paper", "USDT", "ord-2", Decimal("250"))
    book.consume("paper", "USDT", "ord-1", Decimal("300"))
    with pytest.raises(ValueError, match="Insufficient free balance"):
        book.reserve("paper", "USDT", "ord-2", Decimal("250"))
    book.observe("paper", "USDT", Decimal("200"), seq=2)
    book.reserve("paper", "USDT", "ord-3", Decimal("200"))
