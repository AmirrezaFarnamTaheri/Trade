"""Non-alpha Shared Treasury: venue liquidity buffers, transfer windows, issuer caps & freezes."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from hashlib import sha256

from ...domain.accounting.double_entry_ledger import (
    AccountClass,
    LedgerAccount,
    LedgerScope,
)
from ...domain.accounting.templates import external_withdrawal_initiate_postings
from ...domain.accounting.valuation import ValuationMark, value_account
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
        if type(self.status) is not VenueOperationalStatus:
            raise ValueError("typed venue operational status required")


@dataclass(frozen=True, slots=True)
class IssuerExposureCap:
    """Bounds gross custody exposure across spendable, reserved, unsettled, and in-transit balances."""

    issuer_group: str
    assets: tuple[str, ...]
    max_nav_fraction: Decimal

    def __post_init__(self) -> None:
        if not self.issuer_group or not self.assets:
            raise ValueError("issuer cap requires group name and covered assets")
        if (type(self.max_nav_fraction) is not Decimal or not self.max_nav_fraction.is_finite()
                or not 0 < self.max_nav_fraction <= 1):
            raise ValueError("issuer max_nav_fraction must lie in (0, 1]")
        if len(set(self.assets)) != len(self.assets):
            raise ValueError("issuer assets must not repeat")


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
        if self.blocked_reason is not None:
            raise ValueError("blocked transfer cannot produce initiation postings")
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

    def __post_init__(self) -> None:
        if (type(self.default_transfer_fee_quanta) is not int or self.default_transfer_fee_quanta < 0
                or type(self.default_settlement_seconds) is not int or self.default_settlement_seconds < 0):
            raise ValueError("transfer fee and settlement time must be nonnegative integers")
        keys = [(b.venue_id, b.account_id, b.scale.asset) for b in self.buffers]
        if len(set(keys)) != len(keys):
            raise ValueError("duplicate treasury buffer scope")
        if len({c.issuer_group for c in self.issuer_caps}) != len(self.issuer_caps):
            raise ValueError("duplicate issuer cap group")


@dataclass(frozen=True, slots=True)
class TreasurySnapshot:
    as_of: datetime
    spendable_after_buffers: dict[tuple[str, str, str], int]
    restricted_by_status: dict[tuple[str, str, str], int]
    issuer_utilization: dict[str, Decimal | None]
    breached_issuers: tuple[str, ...]
    shortfall_requests: tuple[CapitalBudgetRequest, ...]
    suggested_transfers: tuple[TransferIntent, ...]
    spendable_after_suggested_transfers: dict[tuple[str, str, str], int]
    unfunded_shortfalls: dict[tuple[str, str, str], int]
    unavailable_issuers: tuple[str, ...]
    valuation_status: str
    valuation_issues: tuple[str, ...]
    suggestions_reserved: bool = False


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
    asset_totals_quote: dict[str, Fraction],
    issuer_caps: tuple[IssuerExposureCap, ...],
) -> tuple[dict[str, Decimal], tuple[str, ...]]:
    if type(total_nav_quote) is not Decimal or not total_nav_quote.is_finite() or total_nav_quote <= 0:
        raise ValueError("issuer utilization requires positive finite reconciled NAV")
    util: dict[str, Decimal] = {}
    breached: list[str] = []
    for cap in issuer_caps:
        gross = sum((asset_totals_quote.get(a, Fraction(0)) for a in cap.assets), Fraction(0))
        frac = gross / Fraction(total_nav_quote)
        util[cap.issuer_group] = Decimal(frac.numerator) / Decimal(frac.denominator)
        if frac > Fraction(cap.max_nav_fraction):
            breached.append(cap.issuer_group)
    return util, tuple(breached)


def _validate_scopes(scoped_balances, buffers):
    if any(type(scope) is not LedgerScope for scope in scoped_balances):
        raise ValueError("treasury requires typed ledger scopes")
    environments = {s.environment for s in scoped_balances}
    if len(environments) > 1:
        raise ValueError("treasury snapshot cannot mix financial environments")
    scales = {}
    for rows in scoped_balances.values():
        seen = set()
        for account, quantity in rows:
            if type(account) is not LedgerAccount or type(quantity) is not int or account in seen:
                raise ValueError("treasury requires unique scoped accounts and integer balances")
            seen.add(account)
            scale = account.scale
            if scale.asset in scales and scales[scale.asset] != scale:
                raise ValueError("treasury asset scales disagree across scopes")
            scales[scale.asset] = scale
            if account.account_class in {
                AccountClass.ASSET_AVAILABLE, AccountClass.RESERVATION_HOLD,
                AccountClass.CLEARING_UNSETTLED, AccountClass.ASSET_IN_TRANSIT,
            } and quantity < 0:
                raise ValueError("owned treasury holdings cannot be negative")
            if account.account_class in {
                AccountClass.LIABILITY_PRINCIPAL, AccountClass.LIABILITY_INTEREST, AccountClass.LIABILITY_DEFICIT,
            } and quantity > 0:
                raise ValueError("ledger liabilities require nonpositive signed balances")
    for buf in buffers:
        if buf.scale.asset in scales and scales[buf.scale.asset] != buf.scale:
            raise ValueError("treasury buffer scale disagrees with balances")


def _issuer_values(*, rows, caps, marks_quote, total_nav_quote, valuation_marks, numeraire, as_of, max_mark_age):
    """Use canonical dated valuation; bare legacy prices cannot qualify issuer headroom."""
    issues = []
    if type(total_nav_quote) is not Decimal or not total_nav_quote.is_finite() or total_nav_quote <= 0:
        issues.append("INVALID_NAV")
    if valuation_marks is None or not isinstance(numeraire, str) or not numeraire:
        issues.append("MISSING_VALUATION_PROVENANCE")
    elif any(type(mark) is not ValuationMark or mark.observed_at.utcoffset() is None
             or mark.available_at.utcoffset() is None for mark in valuation_marks.values()):
        issues.append("INVALID_VALUATION_PROVENANCE")
    if max_mark_age <= timedelta(0):
        raise ValueError("positive maximum mark age required")
    if any(type(mark) is not Decimal or not mark.is_finite() or mark <= 0 for mark in marks_quote.values()):
        issues.append("INVALID_LEGACY_MARK")
    gross = defaultdict(Fraction)
    if not issues:
        valuation = value_account(rows, numeraire, valuation_marks, as_of, max_mark_age)
        if valuation.missing_assets:
            issues.extend("MISSING_OR_STALE_MARK:" + asset for asset in valuation.missing_assets)
        elif valuation.executable is None:
            issues.append("UNRECONCILED_BALANCES")
        elif valuation.marked != Fraction(total_nav_quote):
            issues.append("NAV_DOES_NOT_RECONCILE")
        for account, quantity in rows:
            if quantity <= 0 or account.account_class not in {
                AccountClass.ASSET_AVAILABLE, AccountClass.RESERVATION_HOLD,
                AccountClass.CLEARING_UNSETTLED, AccountClass.ASSET_IN_TRANSIT,
                AccountClass.SUSPENSE_UNRECONCILED,
            }:
                continue
            asset = account.scale.asset
            if asset == numeraire:
                price = Decimal(1)
            else:
                mark = valuation_marks.get(asset)
                if mark is None or mark.asset != asset:
                    continue  # Canonical valuation already reports unavailable.
                price = mark.mid
            if asset in marks_quote and marks_quote[asset] != price:
                issues.append("MARK_REPRESENTATIONS_DISAGREE:" + asset)
            gross[asset] += Fraction(account.scale.amount(quantity)) * Fraction(price)
    if issues:
        unknown = tuple(c.issuer_group for c in caps)
        return dict.fromkeys(unknown), (), unknown, "UNAVAILABLE", tuple(sorted(set(issues)))
    util, breached = _compute_issuer_utilization(total_nav_quote, gross, caps)
    return util, breached, (), "AVAILABLE_FROM_SUPPLIED_SNAPSHOT", ()


def evaluate_treasury_state(
    *,
    as_of: datetime,
    scoped_balances: dict[LedgerScope, tuple[tuple[LedgerAccount, int], ...]],
    policy: TreasuryBufferPolicy,
    marks_quote: dict[str, Decimal],
    total_nav_quote: Decimal,
    venue_statuses: dict[tuple[str, str, str], VenueOperationalStatus] | None = None,
    valuation_marks: dict[str, ValuationMark] | None = None,
    numeraire: str | None = None,
    max_mark_age: timedelta = timedelta(minutes=5),
) -> TreasurySnapshot:
    """Plan non-reserved transfers and report dated, scoped issuer valuation.

    The caller supplies one reconciled simulation snapshot and explicit quote
    numeraire. Legacy bare marks remain accepted input, but cannot establish
    usable issuer utilization without the canonical timestamped marks.
    """
    if as_of.utcoffset() is None:
        raise ValueError("treasury snapshot requires an aware cutoff")
    _validate_scopes(scoped_balances, policy.buffers)
    status_map = {(b.venue_id, b.account_id, b.scale.asset): b.status for b in policy.buffers}
    status_map.update(venue_statuses or {})
    if any(type(status) is not VenueOperationalStatus for status in status_map.values()):
        raise ValueError("typed venue operational statuses required")
    available_map: dict[tuple[str, str, str], int] = {}
    restricted_map: dict[tuple[str, str, str], int] = {}
    surplus_sources: dict[str, list[tuple[LedgerScope, AssetScaleSpec, int]]] = defaultdict(list)

    for scope, rows in sorted(scoped_balances.items(), key=lambda kv: (kv[0].venue_id, kv[0].account_id)):
        avail, restr = _classify_balance(rows, status_map, scope.venue_id, scope.account_id)
        for asset, qty in avail.items():
            available_map[(scope.venue_id, scope.account_id, asset)] = qty
        for asset, qty in restr.items():
            restricted_map[(scope.venue_id, scope.account_id, asset)] = qty

    spendable = dict(available_map)
    shortfalls: list[CapitalBudgetRequest] = []
    deficits: list[tuple[VenueLiquidityBuffer, int]] = []

    for buf in sorted(policy.buffers, key=lambda b: (b.venue_id, b.account_id, b.scale.asset)):
        key = (buf.venue_id, buf.account_id, buf.scale.asset)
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
            if scope is not None:
                surplus_sources[buf.scale.asset].append(
                    (scope, buf.scale, avail_qty - buf.target_buffer_quanta)
                )

    transfers: list[TransferIntent] = []
    projected_spendable = dict(spendable)
    remaining_budgets = {
        (scope, scale.asset): surplus
        for sources in surplus_sources.values() for scope, scale, surplus in sources
    }
    unfunded = {}
    for buf, need in deficits:
        asset = buf.scale.asset
        dest_key = (buf.venue_id, buf.account_id, asset)
        for src_scope, scale, _ in surplus_sources.get(asset, []):
            budget_key = (src_scope, asset)
            send_qty = min(need, max(0, remaining_budgets[budget_key] - policy.default_transfer_fee_quanta))
            if send_qty <= 0:
                continue
            src_key = (src_scope.venue_id, src_scope.account_id, asset)
            src_status = status_map.get(src_key, VenueOperationalStatus.ACTIVE)
            dst_status = status_map.get(dest_key, VenueOperationalStatus.ACTIVE)
            blocked = None
            if src_status != VenueOperationalStatus.ACTIVE:
                blocked = f"SOURCE_{src_status.value}"
            elif dst_status != VenueOperationalStatus.ACTIVE:
                blocked = f"DESTINATION_{dst_status.value}"
            to_scope = LedgerScope(src_scope.environment, buf.venue_id, buf.account_id)
            identity = repr((src_scope, to_scope, asset, as_of.isoformat(), len(transfers))).encode()
            transfers.append(TransferIntent(
                transfer_id="treasury-" + sha256(identity).hexdigest()[:24],
                from_scope=src_scope, to_scope=to_scope, scale=scale,
                amount_quanta=send_qty, fee_quanta=policy.default_transfer_fee_quanta,
                expected_settlement_seconds=policy.default_settlement_seconds, blocked_reason=blocked,
            ))
            debit = send_qty + policy.default_transfer_fee_quanta
            remaining_budgets[budget_key] -= debit
            if blocked is None:
                projected_spendable[src_key] -= debit
                need -= send_qty
            if need == 0:
                break
        if need:
            unfunded[dest_key] = need

    util, breached, unavailable, valuation_status, issues = _issuer_values(
        rows=tuple(row for rows in scoped_balances.values() for row in rows),
        caps=policy.issuer_caps, marks_quote=marks_quote, total_nav_quote=total_nav_quote,
        valuation_marks=valuation_marks, numeraire=numeraire, as_of=as_of, max_mark_age=max_mark_age,
    )
    return TreasurySnapshot(
        as_of=as_of,
        spendable_after_buffers=spendable,
        restricted_by_status=restricted_map,
        issuer_utilization=util,
        breached_issuers=breached,
        shortfall_requests=tuple(shortfalls),
        suggested_transfers=tuple(transfers),
        spendable_after_suggested_transfers=projected_spendable,
        unfunded_shortfalls=unfunded,
        unavailable_issuers=unavailable,
        valuation_status=valuation_status,
        valuation_issues=issues,
    )
