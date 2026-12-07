"""V1: multi-venue and multi-currency invariants exercised through the owning paths.

Design checks only. These go through `VenueOwnershipLedger` and `evaluate_treasury_state` — the
components that own the rule — and they say nothing about an installed host. The installed submit,
cancel, settlement, restart and STOP paths need an owner-supervised protocol; that subcheck is
recorded as blocked in `docs/architecture/consolidation-v1-installed-host.md`.
"""

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from gym.domain.accounting.double_entry_ledger import (
    AccountClass,
    FinancialEnvironment,
    LedgerAccount,
    LedgerScope,
)
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.services.trading.venue_ownership import (
    INSUFFICIENT_SOURCE_FOR_TRANSFER,
    NO_SETTLED_INVENTORY,
    TRANSFER_ALREADY_RECORDED,
    TransferState,
    VenueOwnershipLedger,
)
from gym.services.treasury.treasury_service import (
    TreasuryBufferPolicy,
    VenueLiquidityBuffer,
    VenueOperationalStatus,
    evaluate_treasury_state,
)

AT = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
USDT = AssetScaleSpec("USDT", 6)
USDC = AssetScaleSpec("USDC", 2)
PAPER = FinancialEnvironment.PAPER


def ledger() -> VenueOwnershipLedger:
    return VenueOwnershipLedger({"USDT": USDT, "USDC": USDC, "BTC": AssetScaleSpec("BTC", 6)})


def scope(venue: str, account: str = "main") -> LedgerScope:
    return LedgerScope(PAPER, venue, account)


def available(scale: AssetScaleSpec, quanta: int) -> tuple[tuple[LedgerAccount, int], ...]:
    return ((LedgerAccount(scale=scale, account_class=AccountClass.ASSET_AVAILABLE), quanta),)


def in_transit(scale: AssetScaleSpec, quanta: int, sub_key: str) -> tuple[tuple[LedgerAccount, int], ...]:
    return ((LedgerAccount(scale=scale, account_class=AccountClass.ASSET_IN_TRANSIT, sub_key=sub_key), quanta),)


def buffer(venue: str, scale: AssetScaleSpec, min_quanta: int, target_quanta: int) -> VenueLiquidityBuffer:
    return VenueLiquidityBuffer(venue_id=venue, account_id="main", scale=scale,
                                min_buffer_quanta=min_quanta, target_buffer_quanta=target_quanta)


def snapshot_of(scoped_balances, policy, *, statuses=None):
    return evaluate_treasury_state(
        as_of=AT,
        scoped_balances=scoped_balances,
        policy=policy,
        marks_quote={"USDT": Decimal("1"), "USDC": Decimal("1")},
        total_nav_quote=Decimal("10"),
        venue_statuses=statuses,
    )


def test_similar_venue_and_account_names_stay_distinct():
    """A name that merely resembles another venue is a different venue."""
    own = ledger()
    own.deposit("wallex", "USDT", 1_000_000)

    assert own.spendable("wallex", "USDT") == 1_000_000
    for stranger in ("wallex2", "wallex-2", "walle", "Wallex"):
        assert own.spendable(stranger, "USDT") == 0
        assert own.can_sell(stranger, "USDT", 1) == NO_SETTLED_INVENTORY
    assert own.total_quanta("USDT") == 1_000_000

    # The same rule at the treasury planning layer: one balance, one scope, one key.
    snapshot = snapshot_of(
        {scope("wallex"): available(USDT, 2_000_000), scope("wallex2"): available(USDT, 0)},
        TreasuryBufferPolicy(buffers=(buffer("wallex", USDT, 0, 0), buffer("wallex2", USDT, 0, 0))),
    )
    assert snapshot.spendable_after_buffers[("paper", "wallex", "main", "USDT")] == 2_000_000
    assert snapshot.spendable_after_buffers[("paper", "wallex2", "main", "USDT")] == 0


def test_one_transfer_consumes_source_headroom_once():
    own = ledger()
    own.deposit("wallex", "USDT", 1_000_000)

    first = own.begin_transfer("t-1", asset="USDT", from_venue="wallex", to_venue="nobitex",
                               amount_quanta=600_000)
    assert first.state is TransferState.IN_TRANSIT
    assert own.spendable("wallex", "USDT") == 400_000

    # Replaying the same identity must not debit the source a second time.
    with pytest.raises(ValueError, match=TRANSFER_ALREADY_RECORDED):
        own.begin_transfer("t-1", asset="USDT", from_venue="wallex", to_venue="nobitex",
                           amount_quanta=600_000)
    assert own.spendable("wallex", "USDT") == 400_000

    # The headroom is gone, so a second transfer of the same size cannot also draw on it.
    second = own.begin_transfer("t-2", asset="USDT", from_venue="wallex", to_venue="kraken",
                                amount_quanta=600_000)
    assert second.state is TransferState.REJECTED
    assert second.rejection == INSUFFICIENT_SOURCE_FOR_TRANSFER
    assert own.spendable("wallex", "USDT") == 400_000


def test_funds_in_transit_are_spendable_nowhere():
    own = ledger()
    own.deposit("wallex", "USDT", 1_000_000)
    own.begin_transfer("t-1", asset="USDT", from_venue="wallex", to_venue="nobitex", amount_quanta=200_000)

    assert own.spendable("wallex", "USDT") == 800_000, "the source was debited, not merely reduced"
    assert own.spendable("nobitex", "USDT") == 0
    assert own.can_sell("nobitex", "USDT", 1) == NO_SETTLED_INVENTORY
    assert own.position("nobitex", "USDT").in_transit_quanta == 200_000
    assert own.total_quanta("USDT") == 1_000_000, "in transit is held, not created or destroyed"

    own.settle_transfer("t-1")
    assert own.spendable("nobitex", "USDT") == 200_000
    assert own.total_quanta("USDT") == 1_000_000


def test_treasury_never_plans_more_than_the_source_surplus():
    """Two deficits compete for one surplus; the plan may not spend a unit twice."""
    policy = TreasuryBufferPolicy(
        buffers=(
            buffer("wallex", USDT, 0, 0),
            buffer("nobitex", USDT, 1_000_000, 1_000_000),
            buffer("kraken", USDT, 1_000_000, 1_000_000),
        ),
        default_transfer_fee_quanta=100_000,
    )
    snapshot = snapshot_of(
        {scope("wallex"): available(USDT, 2_000_000), scope("nobitex"): available(USDT, 0),
         scope("kraken"): available(USDT, 0)},
        policy,
    )

    planned = sum(snapshot.planned_source_debits.values())
    assert planned == 2_000_000, "the plan spends the surplus exactly once, fee included"
    assert len(snapshot.suggested_transfers) == 2
    assert all(intent.blocked_reason is None for intent in snapshot.suggested_transfers)
    # The second deficit is only partly fundable, and the remainder is reported rather than invented.
    assert snapshot.unmet_needs[("paper", "nobitex", "main", "USDT")] == 200_000
    assert {intent.to_scope.venue_id for intent in snapshot.suggested_transfers} == {"nobitex", "kraken"}
    for intent in snapshot.suggested_transfers:
        assert intent.fee_quanta == 100_000
        assert intent.amount_quanta + intent.fee_quanta <= 1_100_000


def test_treasury_keeps_in_transit_and_frozen_balances_out_of_spendable():
    policy = TreasuryBufferPolicy(buffers=(buffer("wallex", USDT, 0, 0), buffer("nobitex", USDT, 0, 0)))
    snapshot = snapshot_of(
        {scope("wallex"): available(USDT, 500_000), scope("nobitex"): in_transit(USDT, 250_000, "t-1")},
        policy,
        statuses={("wallex", "main", "USDT"): VenueOperationalStatus.FROZEN},
    )

    assert snapshot.spendable_after_buffers[("paper", "wallex", "main", "USDT")] == 0
    assert snapshot.spendable_after_buffers[("paper", "nobitex", "main", "USDT")] == 0
    assert snapshot.restricted_by_status[("paper", "wallex", "main", "USDT")] == 500_000
    assert snapshot.restricted_by_status[("paper", "nobitex", "main", "USDT")] == 250_000
    assert snapshot.local_close_allowed[("paper", "wallex", "main", "USDT")] is False
    assert snapshot.local_close_allowed[("paper", "nobitex", "main", "USDT")] is True


def test_a_deficit_in_one_currency_is_never_funded_from_another():
    policy = TreasuryBufferPolicy(
        buffers=(buffer("wallex", USDT, 0, 0), buffer("nobitex", USDC, 50_00, 50_00)),
        default_transfer_fee_quanta=0,
    )
    snapshot = snapshot_of(
        {scope("wallex"): available(USDT, 10_000_000), scope("nobitex"): available(USDC, 0)},
        policy,
    )

    assert snapshot.suggested_transfers == (), "a USDT surplus cannot settle a USDC requirement"
    assert snapshot.unmet_needs[("paper", "nobitex", "main", "USDC")] == 50_00
    assert len(snapshot.shortfall_requests) == 1


def test_fees_and_scale_conversions_reconcile_in_each_asset():
    """Two assets, two atomic exponents: the fee leaves in the asset it was charged in."""
    own = ledger()
    own.deposit("wallex", "USDT", 1_000_000)
    own.deposit("wallex", "USDC", 100_00)          # 100.00 USDC at exponent 2

    own.begin_transfer("t-usdt", asset="USDT", from_venue="wallex", to_venue="nobitex",
                       amount_quanta=400_000, fee_quanta=1_000)
    own.begin_transfer("t-usdc", asset="USDC", from_venue="wallex", to_venue="nobitex",
                       amount_quanta=60_00, fee_quanta=1_00)

    assert own.fees_charged("USDT") == 1_000 and own.fees_charged("USDC") == 1_00
    assert own.total_quanta("USDT") == 999_000
    assert own.total_quanta("USDC") == 99_00
    assert USDC.amount(1_00) == Decimal("1.00"), "the same quanta mean a different amount per asset"

    own.settle_transfer("t-usdt")
    own.settle_transfer("t-usdc")
    assert own.total_quanta("USDT") == 999_000 and own.total_quanta("USDC") == 99_00
    assert own.position("nobitex", "USDC").settled_quanta == 60_00
