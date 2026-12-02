"""Non-alpha Shared Treasury: venue liquidity buffers, transfer windows, issuer caps & freezes."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum

from ...domain.accounting.double_entry_ledger import (
    AccountClass,
    LedgerAccount,
    LedgerScope,
)
from ...domain.accounting.templates import external_withdrawal_initiate_postings
from ...domain.forecasts.proposals import CapitalBudgetRequest
from ...domain.instruments.quanta import AssetScaleSpec


class VenueOperationalStatus(StrEnum):
    ACTIVE = "ACTIVE"
    WITHDRAWAL_HALTED = "WITHDRAWAL_HALTED"
    FROZEN = "FROZEN"
    UNCONFIRMED_DEPOSIT = "UNCONFIRMED_DEPOSIT"


@dataclass(frozen=True, slots=True)
class VenueLiquidityBuffer:
    venue_id: str
    account_id: str
    scale: AssetScaleSpec
    min_buffer_quanta: int
    target_buffer_quanta: int
    status: VenueOperationalStatus = VenueOperationalStatus.ACTIVE

    def __post_init__(self) -> None:
        if type(self.scale) is not AssetScaleSpec or not self.venue_id or not self.account_id:
            raise ValueError("venue buffer requires explicit scope and AssetScaleSpec")
        if any(type(q) is not int or q < 0 for q in (self.min_buffer_quanta, self.target_buffer_quanta)):
            raise ValueError("buffer quanta must be nonnegative integers")
        if self.target_buffer_quanta < self.min_buffer_quanta:
            raise ValueError("target buffer cannot be below minimum buffer")


@dataclass(frozen=True, slots=True)
class IssuerExposureCap:
    """Bounds gross custody exposure across spendable, reserved, unsettled, and in-transit balances."""

    issuer_group: str
    assets: tuple[str, ...]
    max_nav_fraction: Decimal

    def __post_init__(self) -> None:
        if not self.issuer_group or not self.assets:
            raise ValueError("issuer cap requires group name and covered assets")
        if not isinstance(self.max_nav_fraction, Decimal) or not 0 < self.max_nav_fraction <= 1:
            raise ValueError("issuer max_nav_fraction must lie in (0, 1]")


@dataclass(frozen=True, slots=True)
class TransferIntent:
    transfer_id: str
    from_scope: LedgerScope
    to_scope: LedgerScope
    scale: AssetScaleSpec
    amount_quanta: int
    fee_quanta: int
    expected_settlement_seconds: int
    blocked_reason: str | None = None

    def to_initiate_postings(self):
        return external_withdrawal_initiate_postings(
            self.scale,
            self.amount_quanta,
            self.transfer_id,
            fee_quanta=self.fee_quanta,
        )


@dataclass(frozen=True, slots=True)
class TreasuryBufferPolicy:
    buffers: tuple[VenueLiquidityBuffer, ...]
    issuer_caps: tuple[IssuerExposureCap, ...] = ()
    default_transfer_fee_quanta: int = 0
    default_settlement_seconds: int = 1800


@dataclass(frozen=True, slots=True)
class TreasurySnapshot:
    as_of: datetime
    spendable_after_buffers: dict[tuple[str, str, str], int]
    restricted_by_status: dict[tuple[str, str, str], int]
    issuer_utilization: dict[str, Decimal]
    breached_issuers: tuple[str, ...]
    shortfall_requests: tuple[CapitalBudgetRequest, ...]
    suggested_transfers: tuple[TransferIntent, ...]


def _classify_balance(
    balances: tuple[tuple[LedgerAccount, int], ...],
    status_by_scope: dict[tuple[str, str, str], VenueOperationalStatus],
    venue_id: str,
    account_id: str,
) -> tuple[dict[str, int], dict[str, int]]:
    available: dict[str, int] = defaultdict(int)
    restricted: dict[str, int] = defaultdict(int)
    owned_classes = {
        AccountClass.ASSET_AVAILABLE,
        AccountClass.RESERVATION_HOLD,
        AccountClass.CLEARING_UNSETTLED,
        AccountClass.ASSET_IN_TRANSIT,
    }
    for acct, qty in balances:
        if not qty or acct.account_class not in owned_classes:
            continue
        asset = acct.scale.asset
        status = status_by_scope.get((venue_id, account_id, asset), VenueOperationalStatus.ACTIVE)
        if acct.account_class == AccountClass.ASSET_AVAILABLE and status in (
            VenueOperationalStatus.ACTIVE,
            VenueOperationalStatus.WITHDRAWAL_HALTED,
        ):
            available[asset] += qty
        else:
            restricted[asset] += qty
    return available, restricted


def _compute_issuer_utilization(
    total_nav_quote: Decimal,
    asset_totals_quote: dict[str, Decimal],
    issuer_caps: tuple[IssuerExposureCap, ...],
) -> tuple[dict[str, Decimal], tuple[str, ...]]:
    util: dict[str, Decimal] = {}
    breached: list[str] = []
    if total_nav_quote <= 0:
        return dict.fromkeys((c.issuer_group for c in issuer_caps), Decimal(0)), ()
    for cap in issuer_caps:
        gross = sum((asset_totals_quote.get(a, Decimal(0)) for a in cap.assets), Decimal(0))
        frac = gross / total_nav_quote
        util[cap.issuer_group] = frac
        if frac > cap.max_nav_fraction:
            breached.append(cap.issuer_group)
    return util, tuple(breached)


def evaluate_treasury_state(
    *,
    as_of: datetime,
    scoped_balances: dict[LedgerScope, tuple[tuple[LedgerAccount, int], ...]],
    policy: TreasuryBufferPolicy,
    marks_quote: dict[str, Decimal],
    total_nav_quote: Decimal,
    venue_statuses: dict[tuple[str, str, str], VenueOperationalStatus] | None = None,
) -> TreasurySnapshot:
    """Separate spendable headroom after liquidity buffers from restricted/frozen/in-transit holdings."""
    status_map = dict(venue_statuses or {})
    available_map: dict[tuple[str, str, str], int] = {}
    restricted_map: dict[tuple[str, str, str], int] = {}
    asset_totals_quote: dict[str, Decimal] = defaultdict(Decimal)
    surplus_sources: dict[str, list[tuple[LedgerScope, AssetScaleSpec, int]]] = defaultdict(list)

    for scope, rows in sorted(scoped_balances.items(), key=lambda kv: (kv[0].venue_id, kv[0].account_id)):
        avail, restr = _classify_balance(rows, status_map, scope.venue_id, scope.account_id)
        for acct, qty in rows:
            if qty > 0 and acct.account_class in {
                AccountClass.ASSET_AVAILABLE,
                AccountClass.RESERVATION_HOLD,
                AccountClass.CLEARING_UNSETTLED,
                AccountClass.ASSET_IN_TRANSIT,
            }:
                mark = marks_quote.get(acct.scale.asset, Decimal(0))
                asset_totals_quote[acct.scale.asset] += acct.scale.amount(qty) * mark
        for asset, qty in avail.items():
            available_map[(scope.venue_id, scope.account_id, asset)] = qty
        for asset, qty in restr.items():
            restricted_map[(scope.venue_id, scope.account_id, asset)] = qty

    spendable = dict(available_map)
    shortfalls: list[CapitalBudgetRequest] = []
    deficits: list[tuple[VenueLiquidityBuffer, int]] = []
    buffered_keys: set[tuple[str, str, str]] = set()

    for buf in policy.buffers:
        key = (buf.venue_id, buf.account_id, buf.scale.asset)
        buffered_keys.add(key)
        avail_qty = available_map.get(key, 0)
        spendable[key] = max(0, avail_qty - buf.min_buffer_quanta)
        if avail_qty < buf.min_buffer_quanta:
            need = buf.target_buffer_quanta - avail_qty
            deficits.append((buf, need))
            shortfalls.append(
                CapitalBudgetRequest(
                    engine_id="treasury",
                    pool_id="TREASURY_BUFFER",
                    venue_id=buf.venue_id,
                    account_id=buf.account_id,
                    asset=buf.scale.asset,
                    requested_quanta=need,
                    expected_lock_seconds=policy.default_settlement_seconds,
                    expected_net_wealth_quote=Decimal(0),
                    lease_ttl_seconds=max(60, policy.default_settlement_seconds),
                )
            )
        elif avail_qty > buf.target_buffer_quanta + policy.default_transfer_fee_quanta:
            scope = next(
                (s for s in scoped_balances if s.venue_id == buf.venue_id and s.account_id == buf.account_id),
                None,
            )
            if scope is not None and buf.status == VenueOperationalStatus.ACTIVE:
                surplus_sources[buf.scale.asset].append(
                    (scope, buf.scale, avail_qty - buf.target_buffer_quanta)
                )

    transfers: list[TransferIntent] = []
    for buf, need in deficits:
        asset = buf.scale.asset
        sources = surplus_sources.get(asset, [])
        if not sources:
            continue
        src_scope, scale, surplus = sources[0]
        src_status = status_map.get((src_scope.venue_id, src_scope.account_id, asset), VenueOperationalStatus.ACTIVE)
        send_qty = min(need, max(0, surplus - policy.default_transfer_fee_quanta))
        if send_qty <= 0:
            continue
        blocked = None if src_status == VenueOperationalStatus.ACTIVE else f"SOURCE_{src_status.value}"
        to_scope = next(
            (s for s in scoped_balances if s.venue_id == buf.venue_id and s.account_id == buf.account_id),
            LedgerScope(src_scope.environment, buf.venue_id, buf.account_id),
        )
        tid = f"treasury-{asset.lower()}-{src_scope.venue_id}-to-{buf.venue_id}-{int((as_of + timedelta(0)).timestamp())}"
        transfers.append(
            TransferIntent(
                transfer_id=tid,
                from_scope=src_scope,
                to_scope=to_scope,
                scale=scale,
                amount_quanta=send_qty,
                fee_quanta=policy.default_transfer_fee_quanta,
                expected_settlement_seconds=policy.default_settlement_seconds,
                blocked_reason=blocked,
            )
        )

    util, breached = _compute_issuer_utilization(total_nav_quote, asset_totals_quote, policy.issuer_caps)
    return TreasurySnapshot(
        as_of=as_of,
        spendable_after_buffers=spendable,
        restricted_by_status=restricted_map,
        issuer_utilization=util,
        breached_issuers=breached,
        shortfall_requests=tuple(shortfalls),
        suggested_transfers=tuple(transfers),
    )
