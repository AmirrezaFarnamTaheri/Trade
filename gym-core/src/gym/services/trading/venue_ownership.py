"""Venue-scoped paper ownership (B6).

Paper balances are per venue, not one shared pot. A sale can only consume units that are settled at
the quoting venue: inventory bought elsewhere stays unusable until a transfer is recorded, settles,
and is credited there. An in-transit amount is spendable nowhere, so an unknown outcome holds the
capital instead of inventing a destination balance.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from ...domain.instruments.quanta import AssetScaleSpec

NO_SETTLED_INVENTORY = "NO_SETTLED_INVENTORY_AT_VENUE"
INSUFFICIENT_SETTLED_UNITS = "INSUFFICIENT_SETTLED_UNITS"
UNKNOWN_ASSET_SCALE = "UNKNOWN_ASSET_SCALE"
INSUFFICIENT_SOURCE_FOR_TRANSFER = "INSUFFICIENT_SOURCE_FOR_TRANSFER"
TRANSFER_ALREADY_RECORDED = "TRANSFER_ALREADY_RECORDED"
UNKNOWN_TRANSFER = "UNKNOWN_TRANSFER"
WRONG_DENOMINATION = "WRONG_DENOMINATION"


class TransferState(StrEnum):
    IN_TRANSIT = "IN_TRANSIT"
    SETTLED = "SETTLED"
    REJECTED = "REJECTED"


@dataclass(frozen=True, slots=True)
class VenuePosition:
    venue: str
    asset: str
    settled_quanta: int
    reserved_quanta: int
    in_transit_quanta: int

    @property
    def spendable_quanta(self) -> int:
        return max(0, self.settled_quanta - self.reserved_quanta)


@dataclass(frozen=True, slots=True)
class TransferRecord:
    transfer_id: str
    asset: str
    from_venue: str
    to_venue: str
    amount_quanta: int
    fee_quanta: int
    state: TransferState
    rejection: str | None = None


class VenueOwnershipLedger:
    """Explicit per-venue inventory with a settled transfer path and fail-closed sales."""

    def __init__(self, scales: dict[str, AssetScaleSpec]) -> None:
        for asset, scale in scales.items():
            if not isinstance(scale, AssetScaleSpec) or scale.asset != asset:
                raise ValueError(f"scale for {asset!r} must be an AssetScaleSpec for that asset")
        self._scales = dict(scales)
        self._settled: dict[tuple[str, str], int] = {}
        self._reserved: dict[tuple[str, str], int] = {}
        self._transit: dict[tuple[str, str], int] = {}
        self._transfers: dict[str, TransferRecord] = {}
        self._fees_charged: dict[str, int] = {}

    # -- helpers -----------------------------------------------------------------
    def _check_asset(self, asset: str) -> None:
        if asset not in self._scales:
            raise ValueError(UNKNOWN_ASSET_SCALE)

    def _key(self, venue: str, asset: str) -> tuple[str, str]:
        if not venue:
            raise ValueError("venue required")
        self._check_asset(asset)
        return (venue, asset)

    def position(self, venue: str, asset: str) -> VenuePosition:
        key = self._key(venue, asset)
        return VenuePosition(
            venue=venue,
            asset=asset,
            settled_quanta=self._settled.get(key, 0),
            reserved_quanta=self._reserved.get(key, 0),
            in_transit_quanta=self._transit.get(key, 0),
        )

    def spendable(self, venue: str, asset: str) -> int:
        return self.position(venue, asset).spendable_quanta

    def total_quanta(self, asset: str) -> int:
        self._check_asset(asset)
        return sum(
            self._settled.get((venue, asset), 0) + self._transit.get((venue, asset), 0)
            for venue, held in self._settled.keys() | self._transit.keys()
            if held == asset
        )

    def fees_charged(self, asset: str) -> int:
        self._check_asset(asset)
        return self._fees_charged.get(asset, 0)

    # -- balances ----------------------------------------------------------------
    def deposit(self, venue: str, asset: str, quanta: int) -> VenuePosition:
        """An external deposit is the only way new units enter a venue without a transfer."""
        key = self._key(venue, asset)
        if type(quanta) is not int or quanta <= 0:
            raise ValueError("deposit requires a positive integer quantity")
        self._settled[key] = self._settled.get(key, 0) + quanta
        return self.position(venue, asset)

    def reserve(self, venue: str, asset: str, quanta: int) -> str | None:
        """Hold units for a working order; returns a reason when the hold is impossible."""
        key = self._key(venue, asset)
        if type(quanta) is not int or quanta <= 0:
            raise ValueError("reserve requires a positive integer quantity")
        if self.spendable(venue, asset) < quanta:
            return INSUFFICIENT_SETTLED_UNITS
        self._reserved[key] = self._reserved.get(key, 0) + quanta
        return None

    def release(self, venue: str, asset: str, quanta: int) -> None:
        key = self._key(venue, asset)
        self._reserved[key] = max(0, self._reserved.get(key, 0) - quanta)

    def can_sell(self, venue: str, asset: str, quanta: int) -> str | None:
        """A sale at a venue may only consume units settled at that venue."""
        self._check_asset(asset)
        position = self.position(venue, asset)
        if position.settled_quanta <= 0:
            return NO_SETTLED_INVENTORY
        if position.spendable_quanta < quanta:
            return INSUFFICIENT_SETTLED_UNITS
        return None

    def sell(self, venue: str, asset: str, quanta: int) -> str | None:
        """Consume settled units at the quoting venue, or return the blocking reason unchanged."""
        reason = self.can_sell(venue, asset, quanta)
        if reason is not None:
            return reason
        key = self._key(venue, asset)
        self._settled[key] -= quanta
        return None

    # -- transfers ---------------------------------------------------------------
    def begin_transfer(
        self,
        transfer_id: str,
        *,
        asset: str,
        from_venue: str,
        to_venue: str,
        amount_quanta: int,
        fee_quanta: int = 0,
    ) -> TransferRecord:
        """Debit the source, put the amount in transit and charge the fee once."""
        if not transfer_id:
            raise ValueError("transfer requires an identity")
        if transfer_id in self._transfers:
            raise ValueError(TRANSFER_ALREADY_RECORDED)
        if from_venue == to_venue:
            raise ValueError("a transfer needs two distinct venues")
        if type(amount_quanta) is not int or amount_quanta <= 0:
            raise ValueError("transfer requires a positive integer amount")
        if type(fee_quanta) is not int or fee_quanta < 0:
            raise ValueError("transfer fee must be a nonnegative integer")
        source = self._key(from_venue, asset)
        destination = self._key(to_venue, asset)
        if self.spendable(from_venue, asset) < amount_quanta + fee_quanta:
            reason = INSUFFICIENT_SOURCE_FOR_TRANSFER
            record = TransferRecord(
                transfer_id, asset, from_venue, to_venue, amount_quanta, fee_quanta, TransferState.REJECTED, reason
            )
            self._transfers[transfer_id] = record
            return record
        self._settled[source] -= amount_quanta + fee_quanta
        self._fees_charged[asset] = self._fees_charged.get(asset, 0) + fee_quanta
        self._transit[destination] = self._transit.get(destination, 0) + amount_quanta
        record = TransferRecord(
            transfer_id, asset, from_venue, to_venue, amount_quanta, fee_quanta, TransferState.IN_TRANSIT
        )
        self._transfers[transfer_id] = record
        return record

    def settle_transfer(self, transfer_id: str) -> TransferRecord:
        """Credit the destination once settlement evidence arrives."""
        record = self._transfers.get(transfer_id)
        if record is None:
            raise ValueError(UNKNOWN_TRANSFER)
        if record.state is not TransferState.IN_TRANSIT:
            return record
        destination = (record.to_venue, record.asset)
        self._transit[destination] = max(0, self._transit.get(destination, 0) - record.amount_quanta)
        self._settled[destination] = self._settled.get(destination, 0) + record.amount_quanta
        settled = TransferRecord(
            record.transfer_id,
            record.asset,
            record.from_venue,
            record.to_venue,
            record.amount_quanta,
            record.fee_quanta,
            TransferState.SETTLED,
        )
        self._transfers[transfer_id] = settled
        return settled

    def reject_transfer(self, transfer_id: str, reason: str) -> TransferRecord:
        """Return an in-transit amount to the source when the transfer cannot complete."""
        record = self._transfers.get(transfer_id)
        if record is None:
            raise ValueError(UNKNOWN_TRANSFER)
        if record.state is not TransferState.IN_TRANSIT:
            return record
        destination = (record.to_venue, record.asset)
        self._transit[destination] = max(0, self._transit.get(destination, 0) - record.amount_quanta)
        source = (record.from_venue, record.asset)
        self._settled[source] = self._settled.get(source, 0) + record.amount_quanta
        rejected = TransferRecord(
            record.transfer_id,
            record.asset,
            record.from_venue,
            record.to_venue,
            record.amount_quanta,
            record.fee_quanta,
            TransferState.REJECTED,
            reason,
        )
        self._transfers[transfer_id] = rejected
        return rejected

    def transfer(self, transfer_id: str) -> TransferRecord | None:
        return self._transfers.get(transfer_id)

    def snapshot(self) -> dict[str, tuple[VenuePosition, ...]]:
        """Per-asset positions by venue, for a statement or a parity comparison."""
        out: dict[str, list[VenuePosition]] = {}
        seats = {venue for venue, _ in set(self._settled) | set(self._transit) | set(self._reserved)}
        for asset in sorted(self._scales):
            positions = [
                self.position(venue, asset) for venue in sorted(seats)
                if any((venue, asset) in table for table in (self._settled, self._transit, self._reserved))
            ]
            if positions:
                out[asset] = positions
        return {asset: tuple(positions) for asset, positions in out.items()}
