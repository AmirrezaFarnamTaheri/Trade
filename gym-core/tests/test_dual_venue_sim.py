"""Tests for dual-venue Spot + Taahodi (<=2x) simulator."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gym.portfolio.dual_venue_sim import (
    NOBITEX_CONTRACT,
    WALLEX_CONTRACT,
    DualVenueAccount,
)
from gym.risk import ArmingLease, ArmingState

T0 = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)


def _armed_account(cash_wallex: str = "5000", cash_nobitex: str = "5000") -> DualVenueAccount:
    arming = ArmingState()
    arming.arm_paper(
        ArmingLease(
            policy_sha256="b" * 64,
            authority_epoch=1,
            expires_at=T0 + timedelta(days=7),
            max_order_quote=Decimal("500"),
            loss_cap_quote=Decimal("2000"),
            kill_max_loss_quote=Decimal("1000"),
            max_gross_exposure=Decimal("2.0"),
        ),
        T0,
    )
    acct = DualVenueAccount(arming=arming)
    acct.deposit("wallex", Decimal(cash_wallex))
    acct.deposit("nobitex", Decimal(cash_nobitex))
    return acct


def test_margin_open_financing_and_liquidation():
    acct = _armed_account("0", "500")
    marks = {"BTCUSDT": Decimal("100000")}
    acct.open_position(
        client_order_id="m1",
        contract=NOBITEX_CONTRACT,
        symbol="BTCUSDT",
        side="LONG",
        notional_usdt=Decimal("500"),
        mark_price=Decimal("100000"),
        leverage=Decimal("2.0"),
        marks=marks,
        now=T0,
        borrow_pool_available_usdt=Decimal("1000"),
    )
    fee = acct.accrue_daily_financing({"nobitex": NOBITEX_CONTRACT}, days=Decimal("10"))
    assert fee == Decimal("250") * Decimal("0.0005") * Decimal("10")
    assert not acct.check_liquidations(marks, {"nobitex": NOBITEX_CONTRACT})
    # Severe 40% crash breaches 20% maintenance margin on 2x position
    liq = acct.check_liquidations({"BTCUSDT": Decimal("60000")}, {"nobitex": NOBITEX_CONTRACT})
    assert liq == [("nobitex", "BTCUSDT")]


def test_aggregate_2x_ceiling_and_borrow_pool_cap():
    acct = _armed_account("260", "260")
    marks = {"BTCUSDT": Decimal("100000"), "ETHUSDT": Decimal("3000"), "XAUTUSDT": Decimal("2600")}
    acct.open_position(
        client_order_id="p1", contract=NOBITEX_CONTRACT, symbol="BTCUSDT", side="LONG",
        notional_usdt=Decimal("500"), mark_price=Decimal("100000"), leverage=Decimal("2.0"), marks=marks, now=T0,
    )
    acct.open_position(
        client_order_id="p2", contract=WALLEX_CONTRACT, symbol="ETHUSDT", side="SHORT",
        notional_usdt=Decimal("500"), mark_price=Decimal("3000"), leverage=Decimal("2.0"), marks=marks, now=T0,
    )
    with pytest.raises(ValueError, match="Aggregate gross leverage"):
        acct.open_position(
            client_order_id="p3", contract=NOBITEX_CONTRACT, symbol="XAUTUSDT", side="LONG",
            notional_usdt=Decimal("200"), mark_price=Decimal("2600"), leverage=Decimal("2.0"), marks=marks, now=T0,
        )
    with pytest.raises(ValueError, match="liquidity pool borrow capacity"):
        acct.open_position(
            client_order_id="p4", contract=NOBITEX_CONTRACT, symbol="XAUTUSDT", side="LONG",
            notional_usdt=Decimal("100"), mark_price=Decimal("2600"), leverage=Decimal("2.0"),
            marks={"XAUTUSDT": Decimal("2600")}, now=T0, borrow_pool_available_usdt=Decimal("10"),
        )
