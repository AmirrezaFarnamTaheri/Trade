"""Non-alpha Shared Treasury: venue liquidity buffers, transfer windows, issuer caps & freezes."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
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
    spendable_after_buffers: dict[tuple[str, str, str, str], int]
    restricted_by_status: dict[tuple[str, str, str, str], int]
    issuer_utilization: dict[str, Decimal]
    breached_issuers: tuple[str, ...]
    shortfall_requests: tuple[CapitalBudgetRequest, ...]
    suggested_transfers: tuple[TransferIntent, ...]
    valuation_state: str = "COMPLETE"
    unpriced_exposure: dict[str, int] = field(default_factory=dict)
    issuers_with_unknown_coverage: tuple[str, ...] = ()
    planned_source_debits: dict[tuple[str, str, str], int] = field(default_factory=dict)
    unmet_needs: dict[tuple[str, str, str], int] = field(default_factory=dict)
    local_close_allowed: dict[tuple[str, str, str], bool] = field(default_factory=dict)


_LOCALLY_REDUCIBLE = frozenset({VenueOperationalStatus.ACTIVE, VenueOperationalStatus.WITHDRAWAL_HALTED})


def _usable_mark(mark: Decimal | None) -> Decimal | None:
    """A mark is usable only when it is a finite positive Decimal."""
    if not isinstance(mark, Decimal) or not mark.is_finite() or mark <= 0:
        return None
    return mark


def transfer_plan_id(
    index: int,
    from_scope: LedgerScope,
    to_scope: LedgerScope,
    scale: AssetScaleSpec,
    amount_quanta: int,
    fee_quanta: int,
) -> str:
    """Deterministic identity for a planned transfer so an identical retry reuses its ID."""
    material = "|".join(
        (
            from_scope.environment.value,
            from_scope.venue_id,
            from_scope.account_id,
            to_scope.environment.value,
            to_scope.venue_id,
            to_scope.account_id,
            scale.asset,
            str(scale.atomic_exponent),
            str(amount_quanta),
            str(fee_quanta),
        )
    )
    return f"treasury-transfer-{index:02d}-{hashlib.sha256(material.encode('utf-8')).hexdigest()[:16]}"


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


def _valuation_state(total_nav_quote: Decimal, unpriced_assets: set[str]) -> str:
    if not isinstance(total_nav_quote, Decimal) or not total_nav_quote.is_finite() or total_nav_quote <= 0:
        return "NAV_INVALID"
    return "PARTIAL_UNPRICED" if unpriced_assets else "COMPLETE"


def _plan_buffers_and_transfers(
    *,
    policy: TreasuryBufferPolicy,
    scopes: list[LedgerScope],
    available_map: dict[tuple[str, str, str, str], int],
    status_map: dict[tuple[str, str, str], VenueOperationalStatus],
    spendable: dict[tuple[str, str, str, str], int],
) -> tuple[list[CapitalBudgetRequest], list[TransferIntent], dict[tuple[str, str, str, str], int], dict[tuple[str, str, str, str], int]]:
    """Plan buffer shortfalls and transfers without spending the same surplus unit twice.

    Each recommendation debits its source surplus by the transfer amount plus its fee, so two
    competing deficits cannot both be funded from one surplus. A blocked source keeps its surplus
    and leaves the need recorded as unmet.
    """
    shortfalls: list[CapitalBudgetRequest] = []
    deficits: list[tuple[LedgerScope, VenueLiquidityBuffer, int]] = []
    surplus_sources: dict[str, list[tuple[LedgerScope, AssetScaleSpec, int]]] = defaultdict(list)

    for buf in policy.buffers:
        # A buffer policy names a venue/account; every environment holding that account is planned
        # separately so paper and shadow balances can never overwrite one another.
        for scope in [s for s in scopes if s.venue_id == buf.venue_id and s.account_id == buf.account_id]:
            key = (scope.environment.value, buf.venue_id, buf.account_id, buf.scale.asset)
            avail_qty = available_map.get(key, 0)
            spendable[key] = max(0, avail_qty - buf.min_buffer_quanta)
            if avail_qty < buf.min_buffer_quanta:
                need = buf.target_buffer_quanta - avail_qty
                deficits.append((scope, buf, need))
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
                if buf.status == VenueOperationalStatus.ACTIVE:
                    surplus_sources[buf.scale.asset].append(
                        (scope, buf.scale, avail_qty - buf.target_buffer_quanta)
                    )
    for asset in surplus_sources:
        surplus_sources[asset].sort(
            key=lambda entry: (entry[0].environment.value, entry[0].venue_id, entry[0].account_id)
        )

    transfers: list[TransferIntent] = []
    planned_source_debits: dict[tuple[str, str, str, str], int] = defaultdict(int)
    unmet_needs: dict[tuple[str, str, str, str], int] = {}
    remaining = {asset: [surplus for _, _, surplus in sources] for asset, sources in surplus_sources.items()}
    deficits.sort(
        key=lambda item: (item[0].environment.value, item[0].venue_id, item[0].account_id, item[1].scale.asset)
    )

    for index, (to_scope, buf, need) in enumerate(deficits, start=1):
        asset = buf.scale.asset
        sources = surplus_sources.get(asset, [])
        unmet = need
        for source_index, (src_scope, scale, _) in enumerate(sources):
            if unmet <= 0:
                break
            fee = policy.default_transfer_fee_quanta
            send_qty = min(unmet, max(0, remaining[asset][source_index] - fee))
            if send_qty <= 0:
                continue
            src_status = status_map.get(
                (src_scope.venue_id, src_scope.account_id, asset), VenueOperationalStatus.ACTIVE
            )
            blocked = None if src_status == VenueOperationalStatus.ACTIVE else f"SOURCE_{src_status.value}"
            transfers.append(
                TransferIntent(
                    transfer_id=transfer_plan_id(index, src_scope, to_scope, scale, send_qty, fee),
                    from_scope=src_scope,
                    to_scope=to_scope,
                    scale=scale,
                    amount_quanta=send_qty,
                    fee_quanta=fee,
                    expected_settlement_seconds=policy.default_settlement_seconds,
                    blocked_reason=blocked,
                )
            )
            if blocked is None:
                remaining[asset][source_index] -= send_qty + fee
                planned_source_debits[
                    (src_scope.environment.value, src_scope.venue_id, src_scope.account_id, asset)
                ] += send_qty + fee
                unmet -= send_qty
        if unmet > 0:
            unmet_needs[(to_scope.environment.value, buf.venue_id, buf.account_id, asset)] = unmet
    return shortfalls, transfers, dict(planned_source_debits), unmet_needs


def evaluate_treasury_state(
    *,
    as_of: datetime,
    scoped_balances: dict[LedgerScope, tuple[tuple[LedgerAccount, int], ...]],
    policy: TreasuryBufferPolicy,
    marks_quote: dict[str, Decimal],
    total_nav_quote: Decimal,
    venue_statuses: dict[tuple[str, str, str], VenueOperationalStatus] | None = None,
) -> TreasurySnapshot:
    """Separate spendable headroom after liquidity buffers from restricted/frozen/in-transit holdings.

    Every recommended transfer is debited from the source surplus together with its fee, so a plan
    with two deficits cannot spend the same unit twice. Unusable marks and nonpositive NAV are
    reported as explicit coverage states instead of silently contributing zero exposure.
    """
    status_map = dict(venue_statuses or {})
    available_map: dict[tuple[str, str, str, str], int] = {}
    restricted_map: dict[tuple[str, str, str, str], int] = {}
    asset_totals_quote: dict[str, Decimal] = defaultdict(Decimal)
    unpriced_exposure: dict[str, int] = defaultdict(int)
    local_close_allowed: dict[tuple[str, str, str, str], bool] = {}
    scope_order = sorted(
        scoped_balances.items(),
        key=lambda kv: (kv[0].environment.value, kv[0].venue_id, kv[0].account_id),
    )
    scopes = [scope for scope, _ in scope_order]

    for scope, rows in scope_order:
        avail, restr = _classify_balance(rows, status_map, scope.venue_id, scope.account_id)
        for acct, qty in rows:
            if qty <= 0 or acct.account_class not in {
                AccountClass.ASSET_AVAILABLE,
                AccountClass.RESERVATION_HOLD,
                AccountClass.CLEARING_UNSETTLED,
                AccountClass.ASSET_IN_TRANSIT,
            }:
                continue
            mark = _usable_mark(marks_quote.get(acct.scale.asset))
            if mark is None:
                unpriced_exposure[acct.scale.asset] += qty
            else:
                asset_totals_quote[acct.scale.asset] += acct.scale.amount(qty) * mark
        for asset, qty in avail.items():
            available_map[(scope.environment.value, scope.venue_id, scope.account_id, asset)] = qty
        for asset, qty in restr.items():
            restricted_map[(scope.environment.value, scope.venue_id, scope.account_id, asset)] = qty
        for asset in set(avail) | set(restr):
            status = status_map.get((scope.venue_id, scope.account_id, asset), VenueOperationalStatus.ACTIVE)
            key = (scope.environment.value, scope.venue_id, scope.account_id, asset)
            local_close_allowed[key] = status in _LOCALLY_REDUCIBLE

    spendable = dict(available_map)
    shortfalls, transfers, planned_source_debits, unmet_needs = _plan_buffers_and_transfers(
        policy=policy,
        scopes=scopes,
        available_map=available_map,
        status_map=status_map,
        spendable=spendable,
    )

    util, breached = _compute_issuer_utilization(total_nav_quote, asset_totals_quote, policy.issuer_caps)
    unpriced_assets = {asset for asset, qty in unpriced_exposure.items() if qty > 0}
    valuation_state = _valuation_state(total_nav_quote, unpriced_assets)
    return TreasurySnapshot(
        as_of=as_of,
        spendable_after_buffers=spendable,
        restricted_by_status=restricted_map,
        issuer_utilization=util,
        breached_issuers=breached,
        shortfall_requests=tuple(shortfalls),
        suggested_transfers=tuple(transfers),
        valuation_state=valuation_state,
        unpriced_exposure={asset: qty for asset, qty in sorted(unpriced_exposure.items())},
        issuers_with_unknown_coverage=tuple(
            cap.issuer_group for cap in policy.issuer_caps if unpriced_assets & set(cap.assets)
        ),
        planned_source_debits=dict(planned_source_debits),
        unmet_needs=unmet_needs,
        local_close_allowed=local_close_allowed,
    )
