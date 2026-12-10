"""Compose existing spot planning, independent risk and OMS in an isolated journal."""

import base64
import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from ..adapters.persistence.financial_store import FinancialStore
from ..domain.accounting.capital import RankedCapitalRequest
from ..domain.accounting.double_entry_ledger import AccountClass as C
from ..domain.accounting.double_entry_ledger import (
    AccountingTransaction,
    FinancialEnvironment,
    LedgerAccount,
    LedgerScope,
    transfer,
)
from ..domain.accounting.lot_projection import LotEvent, LotIdentity, LotMutation
from ..domain.accounting.order_attempt import (
    OrderEvent,
    OrderEventKind,
    OrderLifecycle,
    SpotOrderTerms,
)
from ..domain.accounting.valuation import spot_interval_attribution
from ..domain.decision_workflow import BASE_EXPONENT, QUOTE, SIMULATIONS, arbitrate
from ..domain.execution.feasibility import (
    FeasibilityBook,
    OrderFeasibilityRequest,
    OrderSide,
    PriceIntentMode,
    VenueInstrumentRules,
    evaluate_order_feasibility,
)
from ..domain.forecasts.proposals import CapitalBudgetRequest
from ..domain.instruments.lot_math import ceil_fraction, floor_fraction
from ..domain.instruments.quanta import AssetScaleSpec
from ..domain.market_models import instant
from ..domain.model import iso
from ..domain.paper_ledger import LedgerFill
from ..domain.persistent_paper import TREASURY_HOLD
from ..domain.rebalance_planner import (
    AccountHoldings,
    DecisionSnapshot,
    ExecutionConstraints,
    LotRule,
    MarketQuoteSnapshot,
)
from ..domain.research_arithmetic import research_decimal_context
from ..domain.spot_risk import SpotGrossRiskPolicy, illustrative_spot_stresses
from ..domain.strategy import digest
from .decision_workflow_sources import decision_context
from .trading.account_twin import AccountDigitalTwin, decimal_amount
from .trading.capital_arbiter import CapitalLeaseService
from .trading.portfolio_engine import plan_rebalance
from .trading.workflow_oms import SpotFill, WorkflowOMS


def _fill_amounts(envelope, scenario, part, fee_rate):
    quantities = ((envelope.qty_quanta,) if scenario == "FULL_FILL_AT_SUPPLIED_BOOK" else
                  (envelope.qty_quanta // 2, envelope.qty_quanta - envelope.qty_quanta // 2))
    quantity, previous = quantities[part], sum(quantities[:part])
    per_quantum = Fraction(envelope.tick_valid_price) * Fraction(10**QUOTE.atomic_exponent, 10**BASE_EXPONENT)
    # Cumulative principal rounding keeps split executions inside the canonical
    # principal reserve; fees have their own per-fill ceiling and reserve padding.
    rounding = ceil_fraction if envelope.side == "BUY" else floor_fraction
    quote_quanta = rounding((previous + quantity) * per_quantum) - rounding(previous * per_quantum)
    return quantity, quote_quanta, ceil_fraction(quantity * per_quantum * Fraction(fee_rate))


class PaperDecisionSimulation:
    def __init__(self, path, request, pinned, *, existing_account=False, protected_quote_quanta=0):
        self.request, self.pinned = request, pinned
        self.existing_account = existing_account
        if (type(protected_quote_quanta) is not int or protected_quote_quanta < 0
                or (protected_quote_quanta and not existing_account)):
            raise ValueError("protected treasury quanta require an existing canonical paper account")
        self.protected_quote_quanta = protected_quote_quanta
        self.scenario = request["simulation"]
        self.mandate = request["mandate"]
        self.at = instant(request["as_of"])
        self.scope = LedgerScope(FinancialEnvironment.PAPER, "paper", self.mandate["account_id"])
        self.store = FinancialStore(path)
        self.oms, self.capital = WorkflowOMS(self.store, self.scope), CapitalLeaseService(self.store, self.scope)
        self.markets = {row["symbol"]: row for row in request["markets"]}
        self.opening_positions = {}
        if existing_account:
            self._continue_account()
        else:
            self.cash = Decimal(self.mandate["opening_cash"])
            opening = AccountingTransaction(self.scope, "opening", "OPENING", transfer(
                QUOTE, QUOTE.quanta(self.cash), C.EQUITY_OPENING, C.ASSET_AVAILABLE), origin_frame_id=digest(request))
            self.opening = self.store.commit_transaction(opening, committed_at=self.at)
        self.contexts = {row["proposal_id"]: decision_context(request, row, pinned, self.opening,
                         self.store.scope_sequence(self.scope)) for row in request["proposals"]}
        self.targets, self.arbitration = arbitrate(request["proposals"])
        self.quotes = {symbol: self._quote(row) for symbol, row in self.markets.items()}
        marks = {symbol[:-4]: Fraction(quote.mark) for symbol, quote in self.quotes.items()}
        self.risk = SpotGrossRiskPolicy("USDT", marks, Fraction(self.mandate["max_gross_weight"]),
                                       illustrative_spot_stresses(marks, "USDT"))
        self.fills, self.orders, self.pending, self.trace = [], [], [], []
        self.spent_notional = Decimal(0)

    def _continue_account(self):
        state = FinancialStore.scope_snapshot(self.store.path, self.scope)
        if not state.scope_seq or state.reconciliation_breaks or self.at < state.through:
            raise ValueError("continuation requires a verified account and a nondecreasing decision clock")
        protected = LedgerAccount(QUOTE, C.RESERVATION_HOLD, TREASURY_HOLD)
        if self.store.balance(self.scope, protected) != self.protected_quote_quanta:
            raise ValueError("canonical treasury reserve differs from the immutable opening declaration")
        if (any(order.lifecycle != OrderLifecycle.CLOSED for order in state.orders)
                or any(account != protected and account.account_class in (C.RESERVATION_HOLD, C.CLEARING_UNSETTLED,
                       C.ASSET_IN_TRANSIT, C.SUSPENSE_UNRECONCILED) and quantity for account, quantity in state.balances)):
            raise ValueError("persistent paper continuation cannot hide unresolved account obligations")
        self.opening = state.head
        self.cash = QUOTE.amount(self.balance(QUOTE))
        for account, quantity in state.balances:
            if account.account_class == C.ASSET_AVAILABLE and account.scale != QUOTE and quantity:
                symbol = account.scale.asset + "USDT"
                if symbol not in self.markets or account.scale != AssetScaleSpec(account.scale.asset, BASE_EXPONENT):
                    raise ValueError("every existing position requires its supported current decision quote")
                self.opening_positions[symbol] = account.scale.amount(quantity)

    def _quote(self, row):
        bid, ask = Decimal(row["bid"]), Decimal(row["ask"])
        age = self.at - instant(row["observed_at"])
        milliseconds = (age.days * 86400 + age.seconds) * 1000 + (age.microseconds + 999) // 1000
        return MarketQuoteSnapshot((bid + ask) / 2, bid, ask, Decimal(row["bid_size"]), Decimal(row["ask_size"]),
                                   milliseconds, "paper", True)

    def plan(self):
        maximum_fee = max(Decimal(row["fee_rate"]) for row in self.markets.values())
        rules = {symbol: LotRule(BASE_EXPONENT, Decimal("0.00000001"), Decimal("0.000001"))
                 for symbol in self.markets}
        eligible = self.targets if self.existing_account else self.markets
        constraints = ExecutionConstraints(frozenset(eligible), "USDT", maximum_fee, "quote", rules,
            max_order_quote=Decimal(self.mandate["max_order_quote"]),
            daily_notional_remaining=Decimal(self.mandate["max_total_notional"]),
            max_age_ms=self.mandate["max_quote_age_seconds"] * 1000,
            max_gross_weight=Decimal(self.mandate["max_gross_weight"]), min_trade_notional=Decimal("0.000001"),
            orders_remaining=len(self.markets), reuse_sale_proceeds=False)
        return plan_rebalance(DecisionSnapshot(self.at, AccountHoldings(self.cash, self.opening_positions), self.quotes,
                                               self.targets, constraints))

    def balance(self, scale):
        return self.store.balance(self.scope, LedgerAccount(scale, C.ASSET_AVAILABLE))

    def planning_report(self, plan):
        return {"targets": {symbol: str(weight) for symbol, weight in sorted(self.targets.items())},
                "arbitration": self.arbitration, "planner_trace": [asdict(row) for row in plan.trace],
                "contexts": {key: {"sha256": value.sha256, "body": value.to_dict()} for key, value in self.contexts.items()},
                "opening_financial_head": asdict(self.opening), "risk_policy": self.risk.body()}

    def admit(self, intent, ordinal):
        if intent.side != "BUY" and not self.existing_account:
            raise ValueError("cash-only paper scenarios cannot create a sale or short")
        market = self.markets[intent.symbol]
        base = AssetScaleSpec(intent.symbol[:-4], BASE_EXPONENT)
        fee = Decimal(market["fee_rate"])
        rules = VenueInstrumentRules("paper", "paper:" + intent.symbol, base.asset, "USDT", BASE_EXPONENT, 6, 1,
            Decimal("0.000001"), 1, None, Decimal("0.000001"), None, None, None, "quote", None, None, fee, fee, False,
            1 if self.scenario == "FULL_FILL_AT_SUPPLIED_BOOK" else 2)
        quote = self.quotes[intent.symbol]
        book = FeasibilityBook(((quote.bid, quote.bid_qty),), ((quote.ask, quote.ask_qty),), quote.age_ms)
        envelope = evaluate_order_feasibility(OrderFeasibilityRequest(
            rules, self.scope.account_id, OrderSide(intent.side), PriceIntentMode.MARKETABLE_LIMIT_BOUNDED,
            intent.price, intent.quantity, book, self.mandate["max_quote_age_seconds"] * 1000,
            {("paper", self.scope.account_id, scale.asset): self.balance(scale) for scale in (QUOTE, base)},
            max_order_quote=Decimal(self.mandate["max_order_quote"]),
            turnover_remaining_quote=Decimal(self.mandate["max_total_notional"]) - self.spent_notional))
        report = {"symbol": intent.symbol, "side": intent.side, "planned_quantity": str(intent.quantity), "status": "REJECTED",
                  "reason": envelope.rejection_code, "risk": None}
        if not envelope.feasible:
            self.orders.append(report)
            return
        if (self.scenario == "UNKNOWN_DELIVERY_LATE_FILL"
                and any(min(_fill_amounts(envelope, self.scenario, part, fee)[:2]) <= 0 for part in (0, 1))):
            report["reason"] = "PARTIAL_SCENARIO_REQUIRES_TWO_POSITIVE_FILLS"
            self.orders.append(report)
            return
        terms = SpotOrderTerms(base, QUOTE, intent.side)
        risk = self.oms.assess_risk(self.store.scope_sequence(self.scope), terms, envelope, self.risk)
        report["risk"] = {"allowed": risk.allowed, "reason": risk.reason,
                          "bounds": [{key: str(value) for key, value in asdict(bound).items()} for bound in risk.bounds]}
        report["reason"] = risk.reason
        if risk.allowed:
            self._grant_and_admit(intent, ordinal, rules, terms, envelope, report)
        self.orders.append(report)

    def _grant_and_admit(self, intent, ordinal, rules, terms, envelope, report):
        key = digest(self.request)[:32] + f"-{ordinal}"
        lease_id, order_id = "paper-lease-" + key, "paper-order-" + key
        selected = next(row for row in self.arbitration
                        if row["instrument_id"] == "paper:" + intent.symbol and row["status"] == "SELECTED")
        context = self.contexts[selected["proposal_id"]]
        reserve, = envelope.reservations
        scale = QUOTE if reserve.asset == "USDT" else terms.base
        budget = CapitalBudgetRequest("paper-decision", "paper-spot", "paper", self.scope.account_id, reserve.asset,
                                      reserve.total_quanta, SIMULATIONS[self.scenario][1], Decimal(0), 60)
        grant = self.capital.grant(RankedCapitalRequest(lease_id, 5, budget, envelope.policy_turnover_charge_quote),
                                   scale, context.sha256, self.store.scope_sequence(self.scope), at=self.at)
        admitted = self.oms.admit(order_id, context.sha256, self.store.scope_sequence(self.scope), terms, envelope,
                                  {"USDT": QUOTE, terms.base.asset: terms.base}, at=self.at,
                                  capital_lease_id=lease_id, risk_policy=self.risk)
        self.oms.observe(order_id + ":send", OrderEvent(order_id, OrderEventKind.BEGIN_SEND), at=self.at)
        self.spent_notional += envelope.policy_turnover_charge_quote
        report.update(status="ADMITTED", order_id=order_id, proposal_id=selected["proposal_id"],
                      context_sha256=context.sha256, lease_receipt=asdict(grant), admission_receipt=asdict(admitted),
                      executable_quantity=str(envelope.executable_qty), modeled_price=str(envelope.tick_valid_price),
                      fills=[])
        self.pending.append((report, lease_id, terms, envelope, rules))
        self.record_state(report, "BEGIN_SEND", self.at)

    def record_state(self, report, event, at):
        key = report["order_id"]
        state = self.store.attempt(self.scope, key)
        self.trace.append({"event": event, "at": iso(at), "order_id": key,
            "lifecycle": state.lifecycle, "cancellation": state.cancellation, "settlement": state.settlement,
            "effect": state.effect, "requested_quanta": state.requested_quanta, "filled_quanta": state.filled_quanta,
            "terminal_reported_quanta": state.terminal_reported_quanta,
            "order_holds": {scale.asset: quantity for scale, quantity in self.store.reservations(self.scope, key).items()},
            "available_quote_quanta": self.balance(QUOTE), "financial_head": asdict(self.store.verify())})

    def observe_stage(self, entry, kind, seconds):
        report, _, _, envelope, _ = entry
        key, at = report["order_id"], self.at + timedelta(seconds=seconds)
        quantity = envelope.qty_quanta if kind == OrderEventKind.TERMINAL else None
        self.oms.observe(key + ":" + kind.value, OrderEvent(key, kind, quantity), at=at)
        self.record_state(report, kind.value, at)

    def fill(self, entry, part=0):
        report, _, terms, envelope, rules = entry
        key = report["order_id"]
        quantity, quote_quanta, fee_quanta = _fill_amounts(envelope, self.scenario, part, rules.taker_fee_rate)
        fill = SpotFill(key + f":fill-{part}", quantity, quote_quanta, QUOTE, fee_quanta)
        events = self._fill_lots(report, terms, quantity, quote_quanta, fee_quanta, part)
        at = self.at + timedelta(seconds=SIMULATIONS[self.scenario][0] + part * 2)
        receipt = self.oms.fill(key, fill, at=at, lot_events=events)
        report.update(fill_receipt=asdict(receipt), fill=asdict(fill))
        report["fills"].append({"at": iso(at), "fill": asdict(fill), "receipt": asdict(receipt)})
        self.fills.append(LedgerFill(at, report["symbol"], terms.side, envelope.tick_valid_price,
                                    terms.base.amount(quantity), QUOTE.amount(fee_quanta), "QUOTE", QUOTE.amount(quote_quanta)))
        self.record_state(report, "LATE_FILL" if part else "FILL", at)

    def _fill_lots(self, report, terms, quantity, quote_quanta, fee_quanta, part):
        key = report["order_id"]
        if terms.side == "SELL":
            return _sell_fifo_lots(self.store.lots(self.scope), terms.base.asset, quantity, quote_quanta - fee_quanta)
        lot = LotIdentity(key, "paper-decision", "paper-spot", report["proposal_id"], terms.base.asset,
                          "paper:" + report["symbol"], "USDT")
        previous = self.store.attempt(self.scope, key).filled_quanta
        return (LotEvent(lot, LotMutation.ADD if part else LotMutation.OPEN, quantity, previous + quantity,
                         quote_quanta + fee_quanta),)

    def settle(self, entry):
        report, lease_id, _, envelope, _ = entry
        key, at = report["order_id"], self.at + timedelta(seconds=SIMULATIONS[self.scenario][1])
        residual = self.store.reservations(self.scope, key)
        balance_evidence = digest({"simulation": self.scenario, "order_id": key, "fills": report["fills"],
                                   "residual": {scale.asset: quantity for scale, quantity in residual.items()}})
        event = OrderEvent(key, OrderEventKind.SETTLED, envelope.qty_quanta,
                           report["fill_receipt"]["tx_sha256"], balance_evidence)
        receipt = self.oms.settle(key + ":settlement", event, residual, at=at)
        self.record_state(report, "SETTLED", at)
        self.capital.revoke(lease_id, at=at)
        scale = self.store.capital_lease(self.scope, lease_id).grant.scale
        released = self.capital.release(lease_id, residual.get(scale, 0), at=at)
        report.update(status="SETTLED_SIMULATION", settlement_receipt=asdict(receipt),
                      lease_release_receipt=asdict(released), simulated_balance_evidence_sha256=balance_evidence)
        self.record_state(report, "LEASE_RELEASED", at)

    def execute(self):
        if self.scenario == "UNKNOWN_DELIVERY_LATE_FILL":
            for kind, seconds in ((OrderEventKind.DELIVERY_UNKNOWN, 0), (OrderEventKind.BEGIN_CANCEL, 1),
                                  (OrderEventKind.CANCEL_UNKNOWN, 1), (OrderEventKind.CANCEL_ACK, 1)):
                for entry in self.pending:
                    self.observe_stage(entry, kind, seconds)
        for entry in self.pending:
            self.fill(entry)
        for entry in self.pending:
            self.observe_stage(entry, OrderEventKind.TERMINAL,
                               3 if self.scenario == "UNKNOWN_DELIVERY_LATE_FILL" else 2)
        if self.scenario == "UNKNOWN_DELIVERY_LATE_FILL":
            for entry in self.pending:
                self.fill(entry, part=1)
        for entry in self.pending:
            self.settle(entry)

    def run(self):
        plan = self.plan()
        for ordinal, intent in enumerate(plan.intents):
            self.admit(intent, ordinal)
        self.execute()
        closing = self.store.verify()
        twin = AccountDigitalTwin(self.store.path, self.scope).project()
        if twin["reconciliation_breaks"] or any(self.store.reservations(self.scope, row["order_id"]) for row in self.orders if "order_id" in row):
            raise ValueError("paper workflow cannot report completion with unresolved financial obligations")
        units = {symbol: AssetScaleSpec(symbol[:-4], BASE_EXPONENT).amount(self.balance(AssetScaleSpec(symbol[:-4], BASE_EXPONENT)))
                 for symbol in self.markets}
        marks = {symbol: quote.mark for symbol, quote in self.quotes.items()}
        protected = QUOTE.amount(self.protected_quote_quanta)
        waterfall = spot_interval_attribution(self.cash + protected, self.opening_positions, QUOTE.amount(self.balance(QUOTE)) + protected,
                                              units, marks, marks, self.fills)
        attribution = {key: ({name: decimal_amount(value) for name, value in item.items()} if type(item) is dict
                             else decimal_amount(item)) for key, item in waterfall.items()}
        return {**self.planning_report(plan), "status": "SIMULATED" if self.fills else "NO_ACTION",
                "orders": self.orders, "execution_trace": self.trace, "unresolved_order_holds": [],
                "execution_assumptions": {"price": "SUPPLIED_BOOK_LIMIT", "principal_rounding": "BUY_CEILING_SELL_FLOOR",
                                          "fee_rounding": "PER_FILL_CEILING", "empirical_fill_model": False},
                "financial_head": asdict(closing), "account": twin, "attribution": attribution}


def _sell_fifo_lots(lots, asset, quantity, proceeds):
    remaining, allocated, events = quantity, 0, []
    for lot in sorted(lots, key=lambda value: (value.opened_tx_seq, value.identity.lot_id)):
        if not remaining or lot.identity.holding_asset != asset or not lot.open_quanta:
            continue
        removed = min(remaining, lot.open_quanta)
        basis = lot.cost_basis_quanta * removed // lot.open_quanta
        received = proceeds * (allocated + removed) // quantity - proceeds * allocated // quantity
        after = lot.open_quanta - removed
        events.append(LotEvent(lot.identity, LotMutation.REDUCE_FIFO if after else LotMutation.CLOSE,
                               -removed, after, -basis, received - basis))
        remaining -= removed
        allocated += removed
    if remaining:
        raise ValueError("paper sale requires explicit owned lots for its full quantity")
    return tuple(events)


def simulate_paper_decision(request, pinned):
    with TemporaryDirectory(prefix="tradinggym-paper-decision-") as temporary, research_decimal_context(160):
        simulation = PaperDecisionSimulation(Path(temporary) / "financial.sqlite3", request, pinned)
        result = simulation.run()
        artifact = _journal_artifact(simulation, Path(temporary) / "snapshot.sqlite3")
        result["financial_journal"] = {key: value for key, value in artifact.items() if key != "base64"}
        return json.loads(json.dumps(result, default=str, allow_nan=False)), artifact


def _journal_artifact(simulation, destination):
    with closing(sqlite3.connect(simulation.store.path)) as source, closing(sqlite3.connect(destination)) as copied:
        source.backup(copied)
    snapshot = FinancialStore.scope_snapshot(destination, simulation.scope)
    if snapshot.head != simulation.store.verify() or snapshot.reconciliation_breaks:
        raise ValueError("copied paper journal failed independent verification")
    raw = destination.read_bytes()
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("paper financial artifact exceeds the two-MiB bound")
    return {"format": "SQLITE3", "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
            "head": asdict(snapshot.head), "scope": asdict(simulation.scope),
            "base64": base64.b64encode(raw).decode("ascii")}
