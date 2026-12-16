"""Dual-venue Spot + Taahodi (<=2x) portfolio simulator wired to gym.risk and gym.execution."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from gym.execution.order_state import BalanceHoldLedger, OrderIntentLedger, OrderStatus
from gym.risk.guards import AdmissionPolicy, AdmissionRequest, ArmingState


@dataclass(frozen=True)
class VenueContract:
    venue: str
    spot_taker_bps: Decimal
    margin_open_bps: Decimal
    daily_financing_bps: Decimal
    max_leverage: Decimal = Decimal("2.0")
    maintenance_margin_ratio: Decimal = Decimal("0.20")
    collateral_haircut: Decimal = Decimal("0.90")
    max_child_order_usdt: Decimal = Decimal("500")


WALLEX_CONTRACT = VenueContract(
    venue="wallex",
    spot_taker_bps=Decimal("13"),
    margin_open_bps=Decimal("13"),
    daily_financing_bps=Decimal("6"),
)

NOBITEX_CONTRACT = VenueContract(
    venue="nobitex",
    spot_taker_bps=Decimal("13"),
    margin_open_bps=Decimal("5"),
    daily_financing_bps=Decimal("5"),
)


@dataclass
class MarginPosition:
    venue: str
    symbol: str
    side: str  # LONG | SHORT
    qty: Decimal
    entry_price: Decimal
    collateral_usdt: Decimal
    borrowed_usdt: Decimal
    accrued_financing_usdt: Decimal = Decimal(0)


@dataclass
class DualVenueAccount:
    arming: ArmingState
    cash_usdt: dict[str, Decimal] = field(default_factory=lambda: {"wallex": Decimal(0), "nobitex": Decimal(0)})
    positions: dict[tuple[str, str], MarginPosition] = field(default_factory=dict)
    intents: OrderIntentLedger = field(default_factory=OrderIntentLedger)
    holds: BalanceHoldLedger = field(default_factory=BalanceHoldLedger)
    admission: AdmissionPolicy = field(default_factory=AdmissionPolicy)
    max_aggregate_gross: Decimal = Decimal("2.0")
    seq: int = 0

    def deposit(self, venue: str, amount_usdt: Decimal) -> None:
        self.cash_usdt[venue] = self.cash_usdt.get(venue, Decimal(0)) + amount_usdt
        self.seq += 1
        self.holds.observe(venue, "USDT", self.cash_usdt[venue], self.seq)

    def equity_usdt(self, marks: dict[str, Decimal]) -> Decimal:
        eq = sum(self.cash_usdt.values(), Decimal(0))
        for (_, sym), pos in self.positions.items():
            px = marks[sym]
            pnl = (px - pos.entry_price) * pos.qty if pos.side == "LONG" else (pos.entry_price - px) * pos.qty
            eq += pos.collateral_usdt + pnl - pos.accrued_financing_usdt
        return eq

    def gross_notional_usdt(self, marks: dict[str, Decimal]) -> Decimal:
        return sum((pos.qty * marks[sym] for (_, sym), pos in self.positions.items()), Decimal(0))

    def gross_leverage(self, marks: dict[str, Decimal]) -> Decimal:
        eq = self.equity_usdt(marks)
        return Decimal(0) if eq <= 0 else self.gross_notional_usdt(marks) / eq

    def _effective_bps(self, contract: VenueContract, leverage: Decimal) -> Decimal:
        return contract.spot_taker_bps if leverage <= Decimal("1") else contract.margin_open_bps

    def open_position(
        self,
        *,
        client_order_id: str,
        contract: VenueContract,
        symbol: str,
        side: str,
        notional_usdt: Decimal,
        mark_price: Decimal,
        leverage: Decimal,
        marks: dict[str, Decimal],
        now: datetime,
        borrow_pool_available_usdt: Decimal | None = None,
    ) -> MarginPosition:
        if leverage <= 0 or leverage > min(contract.max_leverage, self.max_aggregate_gross):
            raise ValueError(f"Requested leverage {leverage} exceeds contract ceiling")
        if notional_usdt > contract.max_child_order_usdt:
            raise ValueError(f"Order {notional_usdt} exceeds max child order {contract.max_child_order_usdt}")
        collateral = notional_usdt / leverage
        borrowed = max(Decimal(0), notional_usdt - collateral)
        if borrow_pool_available_usdt is not None and borrowed > borrow_pool_available_usdt:
            raise ValueError("Insufficient venue liquidity pool borrow capacity")

        eq = self.equity_usdt(marks)
        proposed_gross = Decimal("999") if eq <= 0 else (self.gross_notional_usdt(marks) + notional_usdt) / eq
        if proposed_gross > self.max_aggregate_gross:
            raise ValueError(f"Aggregate gross leverage {proposed_gross:.2f} exceeds {self.max_aggregate_gross}")

        fee_usdt = notional_usdt * self._effective_bps(contract, leverage) / Decimal("10000")
        required_cash = collateral + fee_usdt
        req = AdmissionRequest(
            requested_quote=required_cash,
            available_quote=self.cash_usdt.get(contract.venue, Decimal(0)),
            proposed_gross_exposure=proposed_gross,
            epoch=self.arming.epoch,
            reconciled=True,
            quote_fresh=True,
            has_unknown_order=False,
            now=now,
        )
        blocker = self.admission.assess_entry(self.arming, req)
        if blocker is not None:
            raise ValueError(f"Admission blocked: {blocker}")

        qty = notional_usdt / mark_price
        rec, created = self.intents.register(client_order_id, symbol, side, qty, mark_price)
        if not created:
            raise ValueError(f"Duplicate order intent: {client_order_id}")
        self.holds.reserve(contract.venue, "USDT", client_order_id, required_cash)
        rec.transition(OrderStatus.ACKNOWLEDGED)
        rec.transition(OrderStatus.FILLED)
        self.holds.consume(contract.venue, "USDT", client_order_id, required_cash)
        self.cash_usdt[contract.venue] -= required_cash
        self.seq += 1
        self.holds.observe(contract.venue, "USDT", self.cash_usdt[contract.venue], self.seq)

        pos = MarginPosition(contract.venue, symbol, side, qty, mark_price, collateral, borrowed)
        self.positions[(contract.venue, symbol)] = pos
        return pos

    def accrue_daily_financing(self, contracts: dict[str, VenueContract], days: Decimal = Decimal(1)) -> Decimal:
        total = Decimal(0)
        for (venue, _), pos in self.positions.items():
            if pos.borrowed_usdt > 0:
                rate = contracts[venue].daily_financing_bps / Decimal("10000")
                charge = pos.borrowed_usdt * rate * days
                pos.accrued_financing_usdt += charge
                total += charge
        return total

    def check_liquidations(self, marks: dict[str, Decimal], contracts: dict[str, VenueContract]) -> list[tuple[str, str]]:
        liquidated: list[tuple[str, str]] = []
        for key, pos in list(self.positions.items()):
            venue, sym = key
            px = marks[sym]
            pnl = (px - pos.entry_price) * pos.qty if pos.side == "LONG" else (pos.entry_price - px) * pos.qty
            pos_eq = pos.collateral_usdt * contracts[venue].collateral_haircut + pnl - pos.accrued_financing_usdt
            notional = pos.qty * px
            if notional > 0 and pos_eq / notional < contracts[venue].maintenance_margin_ratio:
                liquidated.append(key)
                del self.positions[key]
        return liquidated
