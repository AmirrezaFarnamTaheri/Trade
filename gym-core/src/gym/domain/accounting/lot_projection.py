"""Immutable thesis lots derived from ordered economic events."""

from dataclasses import asdict, dataclass
from enum import StrEnum

from ..execution.workflows import BarrierSpec


class LotMutation(StrEnum):
    OPEN = "OPEN"
    ADD = "ADD"
    REDUCE_FIFO = "REDUCE_FIFO"
    REDUCE_STRICT = "REDUCE_STRICT"
    REDUCE_PRO_RATA = "REDUCE_PRO_RATA"
    INTERNAL_XFER_OUT = "INTERNAL_XFER_OUT"
    INTERNAL_XFER_IN = "INTERNAL_XFER_IN"
    CLOSE = "CLOSE"


_INCREASE = {LotMutation.OPEN, LotMutation.ADD, LotMutation.INTERNAL_XFER_IN}
_TRANSFER = {LotMutation.INTERNAL_XFER_OUT, LotMutation.INTERNAL_XFER_IN}


@dataclass(frozen=True, slots=True)
class LotIdentity:
    lot_id: str
    strategy_id: str
    engine_id: str
    thesis_id: str
    holding_asset: str
    origin_instrument_id: str
    cost_basis_asset: str
    position_side: str = "LONG"
    barrier: BarrierSpec | None = None

    def __post_init__(self):
        if self.position_side not in {"LONG", "SHORT"} or any(
            not isinstance(value, str) or not value or value.strip() != value
            for value in (self.lot_id, self.strategy_id, self.engine_id, self.thesis_id,
                          self.holding_asset, self.origin_instrument_id, self.cost_basis_asset)
        ):
            raise ValueError("incomplete thesis lot identity")
        if self.barrier is not None and (
            type(self.barrier) is not BarrierSpec or self.position_side != "LONG"
            or self.barrier.stop_price >= self.barrier.target_price
        ):
            raise ValueError("a spot position barrier requires a long lot with an ordered stop and target")

    def body(self):
        body = asdict(self)
        if self.barrier is None:
            del body["barrier"]
        else:
            body["barrier"] = self.barrier.body()
        return body


@dataclass(frozen=True, slots=True)
class LotEvent:
    identity: LotIdentity
    mutation: LotMutation
    delta_quanta: int
    post_open_quanta: int
    cost_basis_delta_quanta: int
    realized_pnl_quanta: int = 0

    def __post_init__(self):
        if type(self.identity) is not LotIdentity or type(self.mutation) is not LotMutation:
            raise ValueError("typed lot identity and mutation required")
        if any(type(value) is not int for value in (
            self.delta_quanta, self.post_open_quanta, self.cost_basis_delta_quanta, self.realized_pnl_quanta,
        )):
            raise ValueError("lot events require exact integer quanta")
        increasing = self.mutation in _INCREASE
        if self.post_open_quanta < 0 or not self.delta_quanta or increasing != (self.delta_quanta > 0):
            raise ValueError("invalid lot quantity transition")
        if ((increasing and self.cost_basis_delta_quanta < 0)
                or (not increasing and self.cost_basis_delta_quanta > 0)
                or ((increasing or self.mutation in _TRANSFER) and self.realized_pnl_quanta)):
            raise ValueError("invalid lot basis or realized P&L transition")


@dataclass(frozen=True, slots=True)
class ThesisLot:
    identity: LotIdentity
    open_quanta: int
    cost_basis_quanta: int
    realized_pnl_quanta: int
    opened_tx_seq: int
    last_tx_seq: int


def protective_exit_lot_event(lot, removed_quanta, net_quote_quanta):
    if lot is None or not 0 < removed_quanta <= lot.open_quanta or net_quote_quanta < 0:
        raise ValueError("protective fill exceeds its open lot or has invalid proceeds")
    remaining = lot.open_quanta - removed_quanta
    basis = lot.cost_basis_quanta * removed_quanta // lot.open_quanta
    return LotEvent(lot.identity, LotMutation.REDUCE_STRICT if remaining else LotMutation.CLOSE,
                    -removed_quanta, remaining, -basis, net_quote_quanta - basis)


class ThesisLotProjection:
    @staticmethod
    def validate_internal_transfer(events: tuple[LotEvent, ...]) -> bool:
        movements = [event for event in events if event.mutation in _TRANSFER]
        if not movements:
            return False
        if len(movements) != len(events):
            raise ValueError("internal transfer requires a dedicated lot transaction")
        totals: dict[tuple[str, str, str], tuple[int, int]] = {}
        for event in movements:
            lot = event.identity
            key = lot.holding_asset, lot.cost_basis_asset, lot.position_side
            units, basis = totals.get(key, (0, 0))
            totals[key] = units + event.delta_quanta, basis + event.cost_basis_delta_quanta
        if any(units or basis for units, basis in totals.values()):
            raise ValueError("internal transfer must preserve physical units and original basis")
        return True

    @staticmethod
    def apply(previous: ThesisLot | None, event: LotEvent, seq: int) -> ThesisLot:
        opening = event.mutation in (LotMutation.OPEN, LotMutation.INTERNAL_XFER_IN)
        if previous is None:
            if not opening:
                raise ValueError("first lot event must open an immutable lot")
            previous = ThesisLot(event.identity, 0, 0, 0, seq, seq)
        elif opening or previous.identity != event.identity or not previous.open_quanta:
            raise ValueError("lot identity cannot change or reopen")
        units = previous.open_quanta + event.delta_quanta
        basis = previous.cost_basis_quanta + event.cost_basis_delta_quanta
        if units != event.post_open_quanta or units < 0 or basis < 0 or (units == 0 and basis != 0):
            raise ValueError("lot balance disagrees with event or retains basis after closure")
        if event.mutation == LotMutation.CLOSE and units:
            raise ValueError("closing event leaves an open lot")
        return ThesisLot(event.identity, units, basis, previous.realized_pnl_quanta + event.realized_pnl_quanta,
                         previous.opened_tx_seq, seq)
