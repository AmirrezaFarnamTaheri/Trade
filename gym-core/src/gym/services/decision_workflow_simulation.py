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
from ..domain.accounting.order_attempt import OrderEvent, OrderEventKind, SpotOrderTerms
from ..domain.accounting.valuation import spot_interval_attribution
from ..domain.decision_workflow import BASE_EXPONENT, QUOTE, arbitrate
from ..domain.execution.feasibility import (
    FeasibilityBook,
    OrderFeasibilityRequest,
    OrderSide,
    PriceIntentMode,
    VenueInstrumentRules,
    evaluate_order_feasibility,
)
from ..domain.forecasts.proposals import CapitalBudgetRequest
from ..domain.instruments.lot_math import ceil_fraction
from ..domain.instruments.quanta import AssetScaleSpec
from ..domain.market_models import instant
from ..domain.paper_ledger import LedgerFill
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


class PaperDecisionSimulation:
    def __init__(self, path, request, pinned):
        self.request, self.pinned = request, pinned
        self.mandate = request["mandate"]
        self.at = instant(request["as_of"])
        self.scope = LedgerScope(FinancialEnvironment.PAPER, "paper", self.mandate["account_id"])
        self.store = FinancialStore(path)
        self.oms, self.capital = WorkflowOMS(self.store, self.scope), CapitalLeaseService(self.store, self.scope)
        self.cash = Decimal(self.mandate["opening_cash"])
        opening = AccountingTransaction(self.scope, "opening", "OPENING", transfer(
            QUOTE, QUOTE.quanta(self.cash), C.EQUITY_OPENING, C.ASSET_AVAILABLE), origin_frame_id=digest(request))
        self.opening = self.store.commit_transaction(opening, committed_at=self.at)
        self.markets = {row["symbol"]: row for row in request["markets"]}
        self.contexts = {row["proposal_id"]: decision_context(request, row, pinned, self.opening,
                         self.store.scope_sequence(self.scope)) for row in request["proposals"]}
        self.targets, self.arbitration = arbitrate(request["proposals"])
        self.quotes = {symbol: self._quote(row) for symbol, row in self.markets.items()}
        marks = {symbol[:-4]: Fraction(quote.mark) for symbol, quote in self.quotes.items()}
        self.risk = SpotGrossRiskPolicy("USDT", marks, Fraction(self.mandate["max_gross_weight"]),
                                       illustrative_spot_stresses(marks, "USDT"))
        self.fills, self.orders, self.pending = [], [], []
        self.spent_notional = Decimal(0)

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
        constraints = ExecutionConstraints(frozenset(self.markets), "USDT", maximum_fee, "quote", rules,
            max_order_quote=Decimal(self.mandate["max_order_quote"]),
            daily_notional_remaining=Decimal(self.mandate["max_total_notional"]),
            max_age_ms=self.mandate["max_quote_age_seconds"] * 1000,
            max_gross_weight=Decimal(self.mandate["max_gross_weight"]), min_trade_notional=Decimal("0.000001"),
            orders_remaining=len(self.markets), reuse_sale_proceeds=False)
        return plan_rebalance(DecisionSnapshot(self.at, AccountHoldings(self.cash, {}), self.quotes,
                                               self.targets, constraints))

    def balance(self, scale):
        return self.store.balance(self.scope, LedgerAccount(scale, C.ASSET_AVAILABLE))

    def planning_report(self, plan):
        return {"targets": {symbol: str(weight) for symbol, weight in sorted(self.targets.items())},
                "arbitration": self.arbitration, "planner_trace": [asdict(row) for row in plan.trace],
                "contexts": {key: {"sha256": value.sha256, "body": value.to_dict()} for key, value in self.contexts.items()},
                "opening_financial_head": asdict(self.opening), "risk_policy": self.risk.body()}

    def admit(self, intent, ordinal):
        if intent.side != "BUY":
            raise ValueError("cash-only paper scenarios cannot create a sale or short")
        market = self.markets[intent.symbol]
        base = AssetScaleSpec(intent.symbol[:-4], BASE_EXPONENT)
        fee = Decimal(market["fee_rate"])
        rules = VenueInstrumentRules("paper", "paper:" + intent.symbol, base.asset, "USDT", BASE_EXPONENT, 6, 1,
            Decimal("0.000001"), 1, None, Decimal("0.000001"), None, None, None, "quote", None, None, fee, fee, False, 1)
        quote = self.quotes[intent.symbol]
        book = FeasibilityBook(((quote.bid, quote.bid_qty),), ((quote.ask, quote.ask_qty),), quote.age_ms)
        envelope = evaluate_order_feasibility(OrderFeasibilityRequest(
            rules, self.scope.account_id, OrderSide.BUY, PriceIntentMode.MARKETABLE_LIMIT_BOUNDED,
            intent.price, intent.quantity, book, self.mandate["max_quote_age_seconds"] * 1000,
            {("paper", self.scope.account_id, scale.asset): self.balance(scale) for scale in (QUOTE, base)},
            max_order_quote=Decimal(self.mandate["max_order_quote"]),
            turnover_remaining_quote=Decimal(self.mandate["max_total_notional"]) - self.spent_notional))
        report = {"symbol": intent.symbol, "planned_quantity": str(intent.quantity), "status": "REJECTED",
                  "reason": envelope.rejection_code, "risk": None}
        if not envelope.feasible:
            self.orders.append(report)
            return
        terms = SpotOrderTerms(base, QUOTE, "BUY")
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
        budget = CapitalBudgetRequest("paper-decision", "paper-spot", "paper", self.scope.account_id, "USDT",
                                      reserve.total_quanta, 2, Decimal(0), 60)
        grant = self.capital.grant(RankedCapitalRequest(lease_id, 5, budget, QUOTE.amount(reserve.total_quanta)),
                                   QUOTE, context.sha256, self.store.scope_sequence(self.scope), at=self.at)
        admitted = self.oms.admit(order_id, context.sha256, self.store.scope_sequence(self.scope), terms, envelope,
                                  {"USDT": QUOTE, terms.base.asset: terms.base}, at=self.at,
                                  capital_lease_id=lease_id, risk_policy=self.risk)
        self.oms.observe(order_id + ":send", OrderEvent(order_id, OrderEventKind.BEGIN_SEND), at=self.at)
        self.spent_notional += envelope.policy_turnover_charge_quote
        report.update(status="ADMITTED", order_id=order_id, proposal_id=selected["proposal_id"],
                      context_sha256=context.sha256, lease_receipt=asdict(grant), admission_receipt=asdict(admitted),
                      executable_quantity=str(envelope.executable_qty), modeled_price=str(envelope.tick_valid_price))
        self.pending.append((report, lease_id, terms, envelope, rules))

    def fill(self, entry):
        report, _, terms, envelope, rules = entry
        key = report["order_id"]
        principal = Fraction(envelope.gross_trade_notional_quote) * 10**QUOTE.atomic_exponent
        quote_quanta = ceil_fraction(principal)
        fee_quanta = ceil_fraction(principal * Fraction(rules.taker_fee_rate))
        fill = SpotFill(key + ":fill", envelope.qty_quanta, quote_quanta, QUOTE, fee_quanta)
        lot = LotIdentity(key, "paper-decision", "paper-spot", report["proposal_id"], terms.base.asset,
                          "paper:" + report["symbol"], "USDT")
        event = LotEvent(lot, LotMutation.OPEN, envelope.qty_quanta, envelope.qty_quanta, quote_quanta + fee_quanta)
        at = self.at + timedelta(seconds=1)
        receipt = self.oms.fill(key, fill, at=at, lot_events=(event,))
        report.update(fill_receipt=asdict(receipt), fill=asdict(fill))
        self.fills.append(LedgerFill(at, report["symbol"], "BUY", envelope.tick_valid_price,
                                    envelope.executable_qty, QUOTE.amount(fee_quanta), "QUOTE", QUOTE.amount(quote_quanta)))

    def settle(self, entry):
        report, lease_id, _, envelope, _ = entry
        key, at = report["order_id"], self.at + timedelta(seconds=2)
        self.oms.observe(key + ":terminal", OrderEvent(key, OrderEventKind.TERMINAL, envelope.qty_quanta), at=at)
        residual = self.store.reservations(self.scope, key)
        balance_evidence = digest({"simulation": "FULL_FILL_AT_SUPPLIED_BOOK", "order_id": key,
                                   "residual": {scale.asset: quantity for scale, quantity in residual.items()}})
        event = OrderEvent(key, OrderEventKind.SETTLED, envelope.qty_quanta,
                           report["fill_receipt"]["tx_sha256"], balance_evidence)
        receipt = self.oms.settle(key + ":settlement", event, residual, at=at)
        self.capital.revoke(lease_id, at=at)
        released = self.capital.release(lease_id, residual.get(QUOTE, 0), at=at)
        report.update(status="SETTLED_SIMULATION", settlement_receipt=asdict(receipt),
                      lease_release_receipt=asdict(released), simulated_balance_evidence_sha256=balance_evidence)

    def run(self):
        plan = self.plan()
        for ordinal, intent in enumerate(plan.intents):
            self.admit(intent, ordinal)
        for entry in self.pending:
            self.fill(entry)
        for entry in self.pending:
            self.settle(entry)
        closing = self.store.verify()
        twin = AccountDigitalTwin(self.store.path, self.scope).project()
        if twin["reconciliation_breaks"] or any(self.store.reservations(self.scope, row["order_id"]) for row in self.orders if "order_id" in row):
            raise ValueError("paper workflow cannot report completion with unresolved financial obligations")
        units = {symbol: AssetScaleSpec(symbol[:-4], BASE_EXPONENT).amount(self.balance(AssetScaleSpec(symbol[:-4], BASE_EXPONENT)))
                 for symbol in self.markets}
        marks = {symbol: quote.mark for symbol, quote in self.quotes.items()}
        waterfall = spot_interval_attribution(self.cash, {}, QUOTE.amount(self.balance(QUOTE)), units, marks, marks, self.fills)
        attribution = {key: ({name: decimal_amount(value) for name, value in item.items()} if type(item) is dict
                             else decimal_amount(item)) for key, item in waterfall.items()}
        return {**self.planning_report(plan), "status": "SIMULATED" if self.fills else "NO_ACTION",
                "orders": self.orders, "financial_head": asdict(closing), "account": twin, "attribution": attribution}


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
