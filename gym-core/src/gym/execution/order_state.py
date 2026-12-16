"""Deterministic order state machine, idempotent intent ledger, and balance hold ledger (absorbed from executor/exec-core)."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum


class OrderStatus(StrEnum):
    PENDING = "PENDING"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    PARTIAL = "PARTIAL"
    FILLED = "FILLED"
    CANCELED = "CANCELED"
    REJECTED = "REJECTED"
    UNKNOWN = "UNKNOWN"


_VALID_TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.PENDING: frozenset({
        OrderStatus.ACKNOWLEDGED,
        OrderStatus.PARTIAL,
        OrderStatus.FILLED,
        OrderStatus.CANCELED,
        OrderStatus.REJECTED,
        OrderStatus.UNKNOWN,
    }),
    OrderStatus.ACKNOWLEDGED: frozenset({
        OrderStatus.PARTIAL,
        OrderStatus.FILLED,
        OrderStatus.CANCELED,
        OrderStatus.UNKNOWN,
    }),
    OrderStatus.PARTIAL: frozenset({
        OrderStatus.PARTIAL,
        OrderStatus.FILLED,
        OrderStatus.CANCELED,
        OrderStatus.UNKNOWN,
    }),
    OrderStatus.UNKNOWN: frozenset({
        OrderStatus.ACKNOWLEDGED,
        OrderStatus.PARTIAL,
        OrderStatus.FILLED,
        OrderStatus.CANCELED,
        OrderStatus.REJECTED,
    }),
    OrderStatus.FILLED: frozenset(),
    OrderStatus.CANCELED: frozenset(),
    OrderStatus.REJECTED: frozenset(),
}

TERMINAL_STATUSES = frozenset({OrderStatus.FILLED, OrderStatus.CANCELED, OrderStatus.REJECTED})


@dataclass
class OrderRecord:
    client_order_id: str
    symbol: str
    side: str
    requested_qty: Decimal
    filled_qty: Decimal = Decimal(0)
    status: OrderStatus = OrderStatus.PENDING

    def transition(self, next_status: OrderStatus, *, cumulative_filled: Decimal | None = None) -> None:
        if next_status not in _VALID_TRANSITIONS[self.status]:
            raise ValueError(f"Illegal order transition {self.status.value} -> {next_status.value}")
        if cumulative_filled is not None:
            if cumulative_filled < self.filled_qty or cumulative_filled > self.requested_qty:
                raise ValueError("Invalid cumulative fill progression")
            self.filled_qty = cumulative_filled
        if next_status == OrderStatus.FILLED:
            self.filled_qty = self.requested_qty
        self.status = next_status


class OrderIntentLedger:
    """Idempotent client_order_id ledger rejecting conflicting payload reuses."""

    def __init__(self) -> None:
        self._intents: dict[str, tuple[str, OrderRecord]] = {}

    @staticmethod
    def _digest(symbol: str, side: str, qty: Decimal, price_limit: Decimal | None) -> str:
        body = json.dumps(
            {"symbol": symbol, "side": side, "qty": str(qty), "limit": None if price_limit is None else str(price_limit)},
            sort_keys=True, separators=(",", ":"),
        )
        return hashlib.sha256(body.encode("ascii")).hexdigest()

    def register(
        self, client_order_id: str, symbol: str, side: str, qty: Decimal, price_limit: Decimal | None = None,
    ) -> tuple[OrderRecord, bool]:
        if qty <= 0:
            raise ValueError("Order quantity must be positive")
        digest = self._digest(symbol, side, qty, price_limit)
        if client_order_id in self._intents:
            prior_digest, record = self._intents[client_order_id]
            if prior_digest != digest:
                raise ValueError(f"Conflicting payload for idempotent client_order_id {client_order_id}")
            return record, False
        record = OrderRecord(client_order_id=client_order_id, symbol=symbol, side=side, requested_qty=qty)
        self._intents[client_order_id] = (digest, record)
        return record, True

    def get(self, client_order_id: str) -> OrderRecord | None:
        entry = self._intents.get(client_order_id)
        return None if entry is None else entry[1]


@dataclass
class AssetHoldState:
    observed_available: Decimal = Decimal(0)
    observed_seq: int = 0
    holds: dict[str, Decimal] = field(default_factory=dict)
    unobserved_spends: list[tuple[int, Decimal]] = field(default_factory=list)
    reconcile_locked: bool = False

    def committed(self) -> Decimal:
        return sum(self.holds.values(), Decimal(0)) + sum((amt for _, amt in self.unobserved_spends), Decimal(0))

    def free_available(self) -> Decimal:
        return self.observed_available - self.committed()


class BalanceHoldLedger:
    """Active reservation model preventing double-spend across concurrent intents."""

    def __init__(self) -> None:
        self._assets: dict[tuple[str, str], AssetHoldState] = {}

    def _state(self, account: str, asset: str) -> AssetHoldState:
        return self._assets.setdefault((account, asset), AssetHoldState())

    def observe(self, account: str, asset: str, available: Decimal, seq: int) -> None:
        st = self._state(account, asset)
        if seq <= st.observed_seq:
            raise ValueError("Stale balance observation sequence")
        st.observed_available = available
        st.observed_seq = seq
        st.unobserved_spends = [(s, amt) for s, amt in st.unobserved_spends if s > seq]
        st.reconcile_locked = False

    def reserve(self, account: str, asset: str, intent_id: str, amount: Decimal) -> None:
        if amount <= 0:
            raise ValueError("Hold amount must be positive")
        st = self._state(account, asset)
        if st.reconcile_locked:
            raise ValueError("Asset is in RECONCILE_LOCK")
        if intent_id in st.holds:
            raise ValueError(f"Duplicate hold for intent {intent_id}")
        if amount > st.free_available():
            raise ValueError("Insufficient free balance after active holds")
        st.holds[intent_id] = amount

    def release(self, account: str, asset: str, intent_id: str) -> Decimal:
        st = self._state(account, asset)
        if intent_id not in st.holds:
            raise ValueError(f"Unknown hold for intent {intent_id}")
        return st.holds.pop(intent_id)

    def consume(self, account: str, asset: str, intent_id: str, settled_spend: Decimal, *, tolerance: Decimal = Decimal(0)) -> None:
        held = self.release(account, asset, intent_id)
        st = self._state(account, asset)
        if settled_spend > held + tolerance:
            st.reconcile_locked = True
        if settled_spend > 0:
            st.unobserved_spends.append((st.observed_seq, settled_spend))
