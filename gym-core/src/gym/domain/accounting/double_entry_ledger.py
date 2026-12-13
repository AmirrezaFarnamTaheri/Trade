"""Scoped, per-commodity accounting for simulation and shadow accounts."""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from ..execution.workflows import PROTECTIVE_BARRIER_TRIGGER, BarrierTrigger
from ..instruments.quanta import AssetScaleSpec
from .arbitrage_exposure import ARBITRAGE_HEDGE_BREACH
from .capital import STRATEGY_STOP, LeaseEvent, StrategyStop, validate_lease_id
from .cash_fx import CASH_FX_PREFIX, CashFXEvent, CashFXPhase
from .investment_income import PREFIX as INCOME_PREFIX
from .investment_income import IncomeEvent, IncomePhase
from .lot_projection import LotEvent, ThesisLotProjection
from .order_attempt import (
    MAKER_REFRESH_TRIGGERED,
    OrderEvent,
    OrderEventKind,
    ParentSettlement,
)
from .settlement_buy import CONTINGENT_BUY_PLAN, PLAN_PREFIX, ContingentBuyPlan

PORTFOLIO_RISK_MANDATE = "PORTFOLIO_RISK_MANDATE"
_INCOME_EVENT_KINDS = frozenset(phase.value for phase in IncomePhase)

class AccountClass(StrEnum):
    ASSET_AVAILABLE = "ASSET_AVAILABLE"
    ASSET_IN_TRANSIT = "ASSET_IN_TRANSIT"
    RESERVATION_HOLD = "RESERVATION_HOLD"
    CLEARING_EXCHANGE_SWAP = "CLEARING_EXCHANGE_SWAP"
    CLEARING_UNSETTLED = "CLEARING_UNSETTLED"
    SUSPENSE_UNRECONCILED = "SUSPENSE_UNRECONCILED"
    LIABILITY_PRINCIPAL = "LIABILITY_PRINCIPAL"
    LIABILITY_INTEREST = "LIABILITY_INTEREST"
    LIABILITY_DEFICIT = "LIABILITY_DEFICIT"
    EQUITY_OPENING = "EQUITY_OPENING"
    EQUITY_EXTERNAL_FLOW = "EQUITY_EXTERNAL_FLOW"
    EQUITY_RETAINED = "EQUITY_RETAINED"
    INCOME_REBATE = "INCOME_REBATE"
    INCOME_YIELD = "INCOME_YIELD"
    EXPENSE_FEE = "EXPENSE_FEE"
    EXPENSE_BORROW = "EXPENSE_BORROW"
    EXPENSE_TRANSFER = "EXPENSE_TRANSFER"
    EXPENSE_WRITEOFF = "EXPENSE_WRITEOFF"


class FinancialEnvironment(StrEnum):
    BACKTEST = "backtest"
    PAPER = "paper"
    SHADOW = "shadow"
    DIGITAL_TWIN = "digital_twin"


class AccountingInvariantError(ValueError):
    """An economic effect would violate a balance or scope invariant."""


@dataclass(frozen=True, slots=True)
class LedgerScope:
    environment: FinancialEnvironment
    venue_id: str
    account_id: str

    def __post_init__(self):
        if type(self.environment) is not FinancialEnvironment:
            raise ValueError("writable simulation environment required")
        if not all(isinstance(v, str) and v and v.strip() == v for v in (self.venue_id, self.account_id)):
            raise ValueError("venue and account scope required")


_NONNEGATIVE = {
    AccountClass.ASSET_AVAILABLE, AccountClass.ASSET_IN_TRANSIT,
    AccountClass.RESERVATION_HOLD, AccountClass.CLEARING_UNSETTLED,
    AccountClass.EXPENSE_FEE, AccountClass.EXPENSE_BORROW,
    AccountClass.EXPENSE_TRANSFER, AccountClass.EXPENSE_WRITEOFF,
}
_NONPOSITIVE = {AccountClass.LIABILITY_PRINCIPAL, AccountClass.LIABILITY_INTEREST, AccountClass.LIABILITY_DEFICIT}
_REQUIRES_SUB_KEY = {
    AccountClass.RESERVATION_HOLD, AccountClass.ASSET_IN_TRANSIT, AccountClass.CLEARING_EXCHANGE_SWAP,
    AccountClass.CLEARING_UNSETTLED, AccountClass.SUSPENSE_UNRECONCILED, *_NONPOSITIVE,
}


@dataclass(frozen=True, slots=True)
class LedgerAccount:
    scale: AssetScaleSpec
    account_class: AccountClass
    sub_key: str = ""

    def __post_init__(self):
        if type(self.scale) is not AssetScaleSpec or type(self.account_class) is not AccountClass:
            raise ValueError("asset scale and account class required")
        if not isinstance(self.sub_key, str) or (self.account_class in _REQUIRES_SUB_KEY and not self.sub_key):
            raise ValueError("scoped ledger sub-key required")
        if self.account_class == AccountClass.ASSET_AVAILABLE and self.sub_key:
            raise ValueError("available cash has a single account per venue, account and asset")


@dataclass(frozen=True, slots=True)
class JournalPosting:
    account: LedgerAccount
    delta_quanta: int

    def __post_init__(self):
        if type(self.account) is not LedgerAccount or type(self.delta_quanta) is not int or not self.delta_quanta:
            raise ValueError("posting requires an account and nonzero integer quanta")


@dataclass(frozen=True, slots=True)
class AccountingTransaction:
    scope: LedgerScope
    idempotency_key: str
    event_kind: str
    postings: tuple[JournalPosting, ...]
    decision_id: str | None = None
    origin_frame_id: str | None = None
    lot_events: tuple[LotEvent, ...] = ()
    order_event: OrderEvent | None = None
    lease_event: LeaseEvent | None = None
    capital_lease_id: str | None = None
    parent_settlements: tuple[ParentSettlement, ...] = ()
    strategy_stop: StrategyStop | None = None
    barrier_trigger: BarrierTrigger | None = None
    contingent_buy: ContingentBuyPlan | None = None
    fx_event: CashFXEvent | None = None
    income_event: IncomeEvent | None = None

    def __post_init__(self):
        if type(self.scope) is not LedgerScope or not all(
            isinstance(v, str) and v and len(v) <= 256 for v in (self.idempotency_key, self.event_kind)
        ):
            raise ValueError("transaction scope, event kind and idempotency key required")
        if type(self.postings) is not tuple or any(type(p) is not JournalPosting for p in self.postings):
            raise ValueError("immutable posting tuple required")
        if type(self.lot_events) is not tuple or any(type(event) is not LotEvent for event in self.lot_events):
            raise ValueError("immutable lot event tuple required")
        if self.order_event is not None and type(self.order_event) is not OrderEvent:
            raise ValueError("typed order lifecycle event required")
        if self.lease_event is not None and (type(self.lease_event) is not LeaseEvent
                                             or self.order_event is not None or self.lot_events):
            raise ValueError("lease changes require a dedicated typed event")
        if self.strategy_stop is not None:
            if (type(self.strategy_stop) is not StrategyStop or self.event_kind != STRATEGY_STOP
                    or self.idempotency_key != self.strategy_stop.key or self.postings or self.lot_events
                    or self.order_event is not None or self.lease_event is not None):
                raise ValueError("strategy stop requires a dedicated posting-free event")
        elif self.event_kind == STRATEGY_STOP or self.idempotency_key.startswith("strategy-stop:"):
            raise ValueError("strategy stop requires a typed event")
        if self.barrier_trigger is not None:
            if (type(self.barrier_trigger) is not BarrierTrigger or self.event_kind != PROTECTIVE_BARRIER_TRIGGER
                    or self.idempotency_key != self.barrier_trigger.key or self.postings or self.lot_events
                    or self.order_event is not None or self.lease_event is not None or self.strategy_stop is not None):
                raise ValueError("protective barrier trigger requires a dedicated posting-free event")
        elif self.event_kind == PROTECTIVE_BARRIER_TRIGGER or self.idempotency_key.startswith("protective-barrier:"):
            raise ValueError("protective barrier trigger requires a typed event")
        self._validate_contingent_plan()
        self._validate_cash_fx()
        self._validate_income()
        if self.capital_lease_id is not None:
            validate_lease_id(self.capital_lease_id)
            if self.order_event is None or self.order_event.kind != OrderEventKind.ADMIT:
                raise ValueError("lease funding is only linked on order admission")
        parents = self.parent_settlements
        if type(parents) is not tuple or any(type(parent) is not ParentSettlement for parent in parents):
            raise ValueError("typed immutable settlement prerequisites required")
        if parents:
            if self.order_event is None or self.order_event.kind != OrderEventKind.ADMIT or len(parents) > 128:
                raise ValueError("settlement prerequisites belong to order admission")
            identities = tuple(parent.order_id for parent in parents)
            if tuple(sorted(set(identities))) != identities or self.order_event.order_id in identities:
                raise ValueError("settlement prerequisites must be ordered, unique, and refer to different orders")
        for identifier in (self.decision_id, self.origin_frame_id):
            if identifier is not None and (not isinstance(identifier, str) or not identifier or len(identifier) > 256):
                raise ValueError("invalid transaction provenance identifier")

    def _validate_cash_fx(self):
        event = self.fx_event
        if event is None:
            if (self.idempotency_key.startswith(CASH_FX_PREFIX) or self.event_kind in (CashFXPhase.EXECUTE, CashFXPhase.SETTLE)
                    or any(p.account.sub_key.startswith(CASH_FX_PREFIX) for p in self.postings)):
                raise ValueError("cash FX namespace is reserved for typed settlement events")
            return
        if (type(event) is not CashFXEvent or self.event_kind != event.phase.value
                or self.idempotency_key != event.key or self.lot_events or self.parent_settlements
                or any(value is not None for value in (self.order_event, self.lease_event, self.capital_lease_id,
                                                       self.strategy_stop, self.barrier_trigger, self.contingent_buy))):
            raise ValueError("cash FX requires a dedicated typed event")
        if self.scope.environment not in (FinancialEnvironment.PAPER, FinancialEnvironment.BACKTEST):
            raise ValueError("cash FX is restricted to paper/backtest simulation")
        if self.postings != cash_fx_postings(event):
            raise ValueError("cash FX postings disagree with exact settlement terms")

    def _validate_income(self):
        event = self.income_event
        if event is None:
            if (self.idempotency_key.startswith(INCOME_PREFIX) or self.event_kind in _INCOME_EVENT_KINDS
                    or any(p.account.sub_key.startswith(INCOME_PREFIX) for p in self.postings)):
                raise ValueError("investment income namespace requires typed events")
            return
        if (type(event) is not IncomeEvent or self.event_kind != event.phase.value
                or self.idempotency_key != event.key or self.lot_events or self.parent_settlements
                or any(value is not None for value in (self.order_event, self.lease_event, self.capital_lease_id,
                    self.strategy_stop, self.barrier_trigger, self.contingent_buy, self.fx_event))
                or self.scope.environment not in (FinancialEnvironment.PAPER, FinancialEnvironment.BACKTEST)
                or self.postings != investment_income_postings(event)):
            raise ValueError("investment income requires dedicated exact PAPER or BACKTEST postings")

    def _validate_contingent_plan(self):
        if self.contingent_buy is None:
            if self.event_kind == CONTINGENT_BUY_PLAN or self.idempotency_key.startswith(PLAN_PREFIX):
                raise ValueError("contingent buy plan requires a typed event")
        elif (type(self.contingent_buy) is not ContingentBuyPlan or self.event_kind != CONTINGENT_BUY_PLAN
              or self.idempotency_key != self.contingent_buy.key or self.postings or self.lot_events
              or self.order_event is not None or self.lease_event is not None):
            raise ValueError("contingent buy plan requires a dedicated posting-free event")


class DoubleEntryLedger:
    """Validate the final state of an atomic simulated transaction."""

    @staticmethod
    def apply(
        transaction: AccountingTransaction, prior: Mapping[LedgerAccount, int],
    ) -> dict[LedgerAccount, int]:
        try:
            internal = ThesisLotProjection.validate_internal_transfer(transaction.lot_events)
        except ValueError as error:
            raise AccountingInvariantError(str(error)) from error
        if internal and transaction.postings:
            raise AccountingInvariantError("internal lot crossing cannot post financial balances")
        if (not transaction.postings and not internal and transaction.order_event is None
                and transaction.lease_event is None and transaction.strategy_stop is None and transaction.barrier_trigger is None
                and transaction.contingent_buy is None and transaction.event_kind not in (MAKER_REFRESH_TRIGGERED, ARBITRAGE_HEDGE_BREACH, PORTFOLIO_RISK_MANDATE)):
            raise AccountingInvariantError("transaction requires postings")
        by_asset: dict[str, int] = defaultdict(int)
        by_account: dict[LedgerAccount, int] = defaultdict(int)
        scales: dict[str, int] = {}
        for posting in transaction.postings:
            account = posting.account
            asset, exponent = account.scale.asset, account.scale.atomic_exponent
            if scales.setdefault(asset, exponent) != exponent:
                raise AccountingInvariantError("asset scale changed within transaction")
            by_asset[asset] += posting.delta_quanta
            by_account[account] += posting.delta_quanta
        if any(by_asset.values()):
            raise AccountingInvariantError("transaction does not balance by commodity")
        changed = {account: prior.get(account, 0) + delta for account, delta in by_account.items()}
        for account, balance in changed.items():
            cls = account.account_class
            if (cls in _NONNEGATIVE and balance < 0) or (cls in _NONPOSITIVE and balance > 0):
                raise AccountingInvariantError(f"invalid resulting {cls} balance for {account.scale.asset}")
        return changed


def transfer(scale: AssetScaleSpec, quantity: int, source: AccountClass, destination: AccountClass, *,
             source_key: str = "", destination_key: str = "") -> tuple[JournalPosting, JournalPosting]:
    """Build a balanced move within one commodity. Callers supply template-specific guards."""
    if type(quantity) is not int or quantity <= 0 or (source, source_key) == (destination, destination_key):
        raise ValueError("positive transfer between different accounts required")
    return (
        JournalPosting(LedgerAccount(scale, source, source_key), -quantity),
        JournalPosting(LedgerAccount(scale, destination, destination_key), quantity),
    )


def cash_fx_postings(event: CashFXEvent) -> tuple[JournalPosting, ...]:
    """Convert free cash into an unsettled claim; release only on settlement."""
    quote, key = event.terms, event.clearing_key
    cls = AccountClass
    if event.phase == CashFXPhase.SETTLE:
        return transfer(quote.destination_scale, quote.destination_credit_quanta, cls.CLEARING_UNSETTLED,
                        cls.ASSET_AVAILABLE, source_key=key)
    rows = transfer(quote.source_scale, quote.source_quanta, cls.ASSET_AVAILABLE, cls.CLEARING_EXCHANGE_SWAP,
                    destination_key=key)
    rows += transfer(quote.destination_scale, quote.gross_destination_quanta, cls.CLEARING_EXCHANGE_SWAP,
                     cls.CLEARING_UNSETTLED, source_key=key, destination_key=key)
    if quote.source_fee_quanta:
        rows += transfer(quote.source_scale, quote.source_fee_quanta, cls.ASSET_AVAILABLE, cls.EXPENSE_FEE)
    if quote.destination_fee_quanta:
        rows += transfer(quote.destination_scale, quote.destination_fee_quanta, cls.CLEARING_UNSETTLED,
                         cls.EXPENSE_FEE, source_key=key)
    return rows


def cash_fx_transaction(scope: LedgerScope, event: CashFXEvent, origin_frame_id: str | None = None):
    """Build the only admissible posting pattern for a typed FX phase."""
    return AccountingTransaction(scope, event.key, event.phase.value, cash_fx_postings(event),
                                 origin_frame_id=origin_frame_id, fx_event=event)


def investment_income_postings(event: IncomeEvent) -> tuple[JournalPosting, ...]:
    terms, key, cls = event.terms, event.clearing_key, AccountClass
    if event.phase == IncomePhase.ACCRUE:
        rows = transfer(terms.cash, terms.gross_quanta, cls.INCOME_YIELD, cls.CLEARING_UNSETTLED, destination_key=key)
        if terms.fee_quanta:
            rows += transfer(terms.cash, terms.fee_quanta, cls.CLEARING_UNSETTLED, cls.EXPENSE_FEE, source_key=key)
        return rows
    target = cls.ASSET_AVAILABLE if event.phase == IncomePhase.PAY else cls.EXPENSE_WRITEOFF
    return transfer(terms.cash, terms.net_quanta, cls.CLEARING_UNSETTLED, target, source_key=key)


def investment_income_transaction(scope: LedgerScope, event: IncomeEvent):
    return AccountingTransaction(scope, event.key, event.phase.value, investment_income_postings(event), income_event=event)
