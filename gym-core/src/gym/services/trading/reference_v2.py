"""Venue-denominated daily reference challenger backed by the simulated order journal."""

import json
from collections import deque
from dataclasses import asdict, dataclass, replace
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from ...adapters.instrument_timeline import InstrumentRealityTimeline
from ...adapters.persistence.financial_store import FinancialStore
from ...domain.accounting.capital import RankedCapitalRequest
from ...domain.accounting.double_entry_ledger import AccountClass as C
from ...domain.accounting.double_entry_ledger import (
    AccountingTransaction,
    LedgerAccount,
    transfer,
)
from ...domain.accounting.lot_projection import LotEvent, LotIdentity, LotMutation
from ...domain.accounting.order_attempt import (
    OrderEvent,
    OrderEventKind,
    SpotOrderTerms,
)
from ...domain.accounting.valuation import (
    CashFlowMark,
    cash_flow_metrics,
    spot_interval_attribution,
)
from ...domain.execution.feasibility import (
    FeasibilityBook,
    OrderFeasibilityRequest,
    OrderSide,
    PriceIntentMode,
    QuoteFloor,
    VenueInstrumentRules,
    evaluate_order_feasibility,
)
from ...domain.forecasts.proposals import CapitalBudgetRequest
from ...domain.instruments.lot_math import ceil_fraction, floor_fraction
from ...domain.instruments.quanta import AssetScaleSpec
from ...domain.model import iso, parse_ts
from ...domain.paper_ledger import LedgerFill
from ...domain.spot_risk import (
    SpotGrossRiskPolicy,
    SpotRiskInputsUnavailable,
    illustrative_spot_stresses,
)
from ...domain.strategy import digest
from ...domain.target_portfolio_planner import TargetPortfolioPlanner
from .account_twin import AccountDigitalTwin, decimal_amount
from .capital_arbiter import CapitalLeaseService
from .portfolio_engine import HistoricalPortfolioLedger, plan_rebalance
from .reference_audit import _decision_frame, _sell_lots, claim_journal, journal_scope
from .reference_target_inputs import ReferenceTargetInputs
from .reference_target_schedule import (
    ReferenceTargetSchedule,
    assemble_reference_target,
)
from .workflow_oms import SpotFill, WorkflowOMS

_COHORT = "REFERENCE_SPOT_V2_AUDIT"
_TARGET_COHORT = "REFERENCE_SPOT_V2_NORMALIZED_TARGET"
#: Default identity of the journal this replay writes. It is a default an account owner replaces
#: (`journal_account`), not a fact the module imposes: `claim_journal` refuses a second ledger on one
#: path. The value also feeds decision-frame digests (`ScopeKey` -> `scope_component_ref`), so it must
#: not be renamed in place without re-baselining the recorded frame ids.
DEFAULT_JOURNAL_ACCOUNT = "reference-spot-v2"
_USDT = AssetScaleSpec("USDT", 6)


class _SaleFunding:
    def __init__(self, opening_cash, *, reuse_sales=True):
        self.liquidity = deque([(None, opening_cash)] if opening_cash else [])
        self.reuse_sales = reuse_sales

    def credit(self, receipt, value):
        if self.reuse_sales and value > 0:
            if receipt is None:
                raise ValueError("sale proceeds lack a settlement transaction digest")
            self.liquidity.append((receipt, value))

    def prerequisites(self, reserve):
        parents = []
        for receipt, value in self.liquidity:
            if not reserve:
                break
            if receipt is not None:
                parents.append(receipt)
            reserve -= min(reserve, value)
        if reserve:
            raise ValueError("available cash disagrees with settled funding sources")
        return tuple(sorted(parents, key=lambda parent: parent.order_id))

    def spend(self, value):
        if value < 0:
            raise ValueError("buy increased the available cash balance")
        while value:
            receipt, available = self.liquidity.popleft()
            used = min(value, available)
            value -= used
            if available > used:
                self.liquidity.appendleft((receipt, available - used))


@dataclass(frozen=True, slots=True)
class _DecisionRules:
    rules: VenueInstrumentRules | None
    status: str
    vintage_sha256: str | None = None
    denomination_epoch: str | None = None


def rules_history(conn, symbols):
    """Keep source validity intervals, including rows missing exchange lot terms."""
    present = conn.execute("SELECT 1 FROM sqlite_schema WHERE name='instrument_specs'").fetchone()
    history = {}
    for symbol in symbols:
        instrument = f"wallex:{symbol}"
        rows = conn.execute(
            "SELECT valid_from,valid_to,spec FROM instrument_specs WHERE instrument_id=? ORDER BY valid_from",
            (instrument,),
        ) if present else ()
        legacy = tuple((parse_ts(lo), parse_ts(hi) if hi else None, json.loads(body)) for lo, hi, body in rows)
        history[symbol] = legacy, InstrumentRealityTimeline.capture(conn, instrument, "DEFAULT")
    return history


def _rules(symbol, source, limits, reality=None):
    if not isinstance(source, dict) or not {"stepSize", "tickSize", "minQty", "minNotional"} <= source.keys():
        return None
    try:
        qty_places, tick_places = (int(source[k]) for k in ("stepSize", "tickSize"))
        if (not 0 <= qty_places <= 18 or not 0 <= tick_places <= 18 or
                str(qty_places) != str(source["stepSize"]) or str(tick_places) != str(source["tickSize"])):
            return None
        base = AssetScaleSpec(symbol.removesuffix("USDT"), qty_places)
        if reality is not None:
            if (reality.quote != _USDT or reality.base.asset != base.asset
                    or not qty_places <= reality.base.atomic_exponent <= 18):
                return None
            base = reality.base
        minimum = base.quanta(Decimal(source["minQty"]))
        notional = Decimal(source["minNotional"])
        if minimum < 0 or not notional.is_finite() or notional < 0:
            return None
    except (ValueError, TypeError, ArithmeticError):
        return None
    step = 10 ** (base.atomic_exponent - qty_places)
    return VenueInstrumentRules("wallex", f"wallex:{symbol}", base.asset, "USDT", base.atomic_exponent, 6, step,
                                Decimal(1).scaleb(-tick_places), minimum, None, notional, None, None, None,
                                limits.fee_mode, None, None, limits.fee_rate, limits.fee_rate, False, 1)


def _active_rules(history, at, limits):
    return {symbol: _select_rules(symbol, legacy, timeline, at, limits)
            for symbol, (legacy, timeline) in history.items()}


def _select_rules(symbol, legacy, timeline, at, limits):
    selection = timeline.select(effective_at=at, known_at=at)
    bundle = selection.bundle
    if selection.declared and bundle is None:
        return _DecisionRules(None, "RULE_VINTAGE_UNAVAILABLE")
    digest, epoch = selection.digest, bundle.denomination_epoch if bundle else None
    if bundle is not None and bundle.market_status != "ACTIVE":
        return _DecisionRules(None, "MARKET_STATUS_" + bundle.market_status, digest, epoch)
    matches = [source for lo, hi, source in legacy if lo <= at and (hi is None or at < hi)]
    rules = _rules(symbol, matches[0], limits, bundle) if len(matches) == 1 else None
    if rules is not None:
        return _DecisionRules(rules, "KNOWN", digest, epoch)
    return _DecisionRules(None, "RULE_VINTAGE_UNKNOWN" if bundle is None else "RULE_VINTAGE_INCOMPLETE", digest, epoch)


def _bar_book(mark, depth, side, tick):
    ratio = Fraction(mark) / Fraction(tick)
    count = ceil_fraction(ratio) if side == OrderSide.BUY else floor_fraction(ratio)
    price = tick * count
    if price <= 0:
        return None
    # The opposite side exists solely to label this as a marketable bar-open simulation.
    bid, ask = ((price / 2, price) if side == OrderSide.BUY else (price, price + tick))
    return price, FeasibilityBook(((bid, depth),), ((ask, depth),), 0)


class ReferenceV2Ledger(HistoricalPortfolioLedger):
    def __init__(self, *args, path, history, opening_liquidity_bps=None, opening_price_gap=None,
                 target_schedule=None, journal_account=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.scope = journal_scope(DEFAULT_JOURNAL_ACCOUNT if journal_account is None else journal_account)
        self.journal_account = self.scope.account_id
        claim_journal(path, self.journal_account)
        self.history = history
        self.simulation = {} if opening_liquidity_bps is None else {"opening_liquidity_bps": opening_liquidity_bps}
        self.opening_price_gap = opening_price_gap
        if target_schedule is not None and not isinstance(target_schedule, (ReferenceTargetSchedule, ReferenceTargetInputs)):
            raise ValueError("a typed reference target schedule or research and market inputs are required")
        self.target_schedule = target_schedule
        self.cohort = _COHORT if target_schedule is None else _TARGET_COHORT
        self.base_scales = {}
        self.denomination_epochs = {}
        self.transitions = []
        self.store = FinancialStore(path)
        self.oms = WorkflowOMS(self.store, self.scope)
        self.capital = CapitalLeaseService(self.store, self.scope)
        self.head = None
        self.previous_marks = None

    def execute_snapshot(self, snapshot):
        with localcontext() as exact:
            exact.prec = 128
            if self.target_schedule is not None:
                return self._execute_scheduled_target(snapshot)
            return self._execute(snapshot)

    def _execute_scheduled_target(self, snapshot):
        vintage = self.target_schedule.select(snapshot.at)
        if vintage is None:
            evidence = {}
            reason = "TARGET_MODEL_VINTAGE_UNAVAILABLE"
        else:
            evidence = vintage.evidence()
            problem = assemble_reference_target(vintage, snapshot)
            if problem is not None:
                return self._execute_normalized_target(snapshot, problem, vintage.available_at, evidence)
            reason = "TARGET_MARKED_INVENTORY_UNAVAILABLE"
        evidence.update(status="HOLD_CURRENT_OR_MONOTONE_REDUCE", reason=reason,
                        certificate=None, opening_buy_cash="0")
        return self._execute(replace(snapshot, target_weights={}), target_evidence=evidence)

    def execute_target_snapshot(self, snapshot, problem, *, available_at):
        """Replay a normalized target using an explicitly available input vintage."""
        if available_at.utcoffset() is None or available_at > snapshot.at:
            raise ValueError("target inputs must be available by the decision time")
        with localcontext() as exact:
            exact.prec = 128
            return self._execute_normalized_target(snapshot, problem, available_at, {})

    def _execute_normalized_target(self, snapshot, problem, available_at, vintage_evidence):
        symbols = self._target_symbols(snapshot, problem)
        plan = TargetPortfolioPlanner().plan(problem)
        weights = {symbol: Decimal(str(weight)) for symbol, weight in zip(symbols, plan.weights, strict=True)}
        evidence = {
            **vintage_evidence, "available_at": iso(available_at), "problem_sha256": digest(asdict(problem)),
            "status": plan.status, "reason": plan.reason, "weights": {s: str(w) for s, w in weights.items()},
            "certificate": None if plan.certificate is None else asdict(plan.certificate),
            "relaxation_gap": plan.relaxation_gap, "opening_buy_cash": str(problem.venue_cash_quote[0][1]),
        }
        constraints = replace(snapshot.constraints, reuse_sale_proceeds=False)
        return self._execute(replace(snapshot, target_weights=weights, constraints=constraints), target_evidence=evidence)

    def _target_symbols(self, snapshot, problem):
        venue = self.scope.venue_id
        symbols = tuple(asset.instrument_id.removeprefix(venue + ":") for asset in problem.assets)
        if (snapshot.constraints.quote_asset != "USDT"
                or any(asset.venue != venue or not asset.instrument_id.startswith(venue + ":") for asset in problem.assets)
                or any(not symbol.endswith("USDT") or symbol == "USDT" or symbol not in snapshot.quotes for symbol in symbols)):
            raise ValueError("target instruments must match the reference spot account and quotes")
        if any(snapshot.quotes[symbol].venue not in (venue, "paper") for symbol in symbols):
            raise ValueError("target quotes do not match the reference venue")
        if min(problem.max_gross_weight, 1 - problem.min_cash_weight) > float(snapshot.constraints.max_gross_weight):
            raise ValueError("target gross limit exceeds the reference policy")
        if any(asset.taker_fee < float(snapshot.constraints.fee_rate) for asset in problem.assets):
            raise ValueError("target fees do not cover the reference fee schedule")
        if snapshot.holdings.cash != self.cash or dict(snapshot.holdings.units) != dict(self.units):
            raise ValueError("target snapshot holdings do not match the journal")
        if {symbol for symbol, qty in self.units.items() if qty} - set(symbols):
            raise ValueError("target is missing journal inventory")
        marked = {symbol: self.units.get(symbol, Decimal(0)) * snapshot.quotes[symbol].mark for symbol in symbols}
        nav = self.cash + sum(marked.values())
        if nav <= 0 or problem.nav_quote != float(nav) or problem.venue_cash_quote[0][1] > float(self.cash):
            raise ValueError("target NAV or cash does not match the journal")
        if any(asset.current_weight != float(marked[symbol] / nav) for symbol, asset in zip(symbols, problem.assets, strict=True)):
            raise ValueError("target current weights do not match marked inventory")
        return symbols

    def _execute(self, snapshot, *, target_evidence=None):
        if self.head is None:
            self.head = self.store.commit_transaction(AccountingTransaction(
                self.scope, "opening", "OPENING", transfer(
                    _USDT, _USDT.quanta(self.cash), C.EQUITY_OPENING, C.ASSET_AVAILABLE,
                ),
            ), committed_at=snapshot.at)
        ordinal = len(self.transitions) + 1
        rules = _active_rules(self.history, snapshot.at, snapshot.constraints)
        risk_marks = {symbol.removesuffix("USDT"): Fraction(quote.mark) for symbol, quote in snapshot.quotes.items()
                      if symbol.endswith("USDT") and symbol != "USDT"}
        risk = SpotGrossRiskPolicy("USDT", risk_marks, Fraction(snapshot.constraints.max_gross_weight),
                                   illustrative_spot_stresses(risk_marks, "USDT"))
        assets = {"USDT", *self.base_scales, *(row.rules.base_asset for row in rules.values() if row.rules)}
        simulation = self.simulation
        if self.opening_price_gap is not None and self.opening_price_gap.applies(snapshot.at):
            simulation = {**simulation, "opening_price_gap": self.opening_price_gap.body()}
        frame = _decision_frame(snapshot, self.head.seq, assets, ordinal, scope=self.scope,
                                reality={key: asdict(value) for key, value in rules.items()
                                         if value.rules or value.status != "RULE_VINTAGE_UNKNOWN"},
                                risk_policy=risk.body(), simulation=simulation or "NO_STOCHASTIC_FILLS",
                                target_evidence=target_evidence)
        fills, changes = [], []
        opening_cash, opening_units = self.cash, dict(self.units)
        marks = {symbol: quote.mark for symbol, quote in snapshot.quotes.items()}
        opening_buy_cash = _USDT.quanta(self.cash) if target_evidence is None else min(
            _USDT.quanta(self.cash), floor_fraction(Fraction(target_evidence["opening_buy_cash"]) * 10 ** _USDT.atomic_exponent),
        )
        funding = _SaleFunding(opening_buy_cash, reuse_sales=target_evidence is None)
        intents = () if target_evidence is not None and target_evidence["certificate"] is None else plan_rebalance(snapshot).intents
        for index, intent in enumerate(intents):
            fill, result = self._execute_intent(intent, snapshot, rules.get(intent.symbol), frame.frame_id,
                                                f"{ordinal:09}:{index:03}", funding, risk)
            changes.append(result)
            if fill is not None:
                fills.append(fill)
        attribution = spot_interval_attribution(opening_cash, opening_units, self.cash, self.units,
                                                self.previous_marks if self.previous_marks is not None else marks,
                                                marks, fills)
        self.previous_marks = marks
        self.transitions.append({
            "at": iso(snapshot.at), "frame_id": frame.frame_id, "journal_head": asdict(self.head),
            "decision_frame": {"header": asdict(frame.header), "scopes": [
                {"key": asdict(key), "version": asdict(version)}
                for key, version in sorted(frame.scopes.items(), key=lambda row: row[0].asset_or_instrument_id)
            ]},
            "cash_usdt": _USDT.encode(_USDT.quanta(self.cash)),
            "units": {asset: str(qty) for asset, qty in sorted(self.units.items()) if qty},
            "intents": changes,
            **({} if target_evidence is None else {"target_decision": target_evidence}),
            "pnl_waterfall": _waterfall_report(attribution),
        })
        self.fills.extend(fills)
        return fills

    def _execute_intent(self, intent, snapshot, market, frame_id, order_id, funding, policy):
        row = {"symbol": intent.symbol, "side": intent.side, "planned_qty": str(intent.quantity)}
        if market is None:
            return None, {**row, "status": "RULE_VINTAGE_UNKNOWN"}
        if market.vintage_sha256 is not None:
            row["vintage_sha256"] = market.vintage_sha256
            row["denomination_epoch"] = market.denomination_epoch
        rules = market.rules
        if rules is None:
            return None, {**row, "status": market.status}
        base = AssetScaleSpec(rules.base_asset, rules.base_exponent)
        epoch = market.denomination_epoch
        known_epoch = self.denomination_epochs.get(base.asset)
        if self.base_scales.get(base.asset, base) != base or (epoch and known_epoch and epoch != known_epoch):
            return None, {**row, "status": "DENOMINATION_EPOCH_CHANGE"}
        side = OrderSide(intent.side)
        book = _bar_book(intent.price, intent.quantity, side, rules.price_tick)
        if book is None:
            return None, {**row, "status": "BAR_PRICE_BELOW_TICK"}
        price, book = book
        request = OrderFeasibilityRequest(
            rules, self.scope.account_id, side, PriceIntentMode.MARKETABLE_LIMIT_BOUNDED,
            price, intent.quantity, book, snapshot.constraints.max_age_ms,
            {("wallex", self.scope.account_id, scale.asset): self.store.balance(self.scope, LedgerAccount(scale, C.ASSET_AVAILABLE))
             for scale in (_USDT, base)},
            strategy_floor=QuoteFloor("USDT", snapshot.constraints.min_trade_notional),
            max_order_quote=snapshot.constraints.max_order_quote,
        )
        result = evaluate_order_feasibility(request)
        if not result.feasible:
            return None, {**row, "status": result.rejection_code}
        terms = SpotOrderTerms(base, _USDT, side.value)
        try:
            risk = self.oms.assess_risk(self.head.seq, terms, result, policy)
        except SpotRiskInputsUnavailable as error:
            return None, {**row, "status": "RISK_INPUT_UNAVAILABLE", "detail": str(error)}
        row["risk"] = {
            "reason": risk.reason,
            "bounds": [{field: str(getattr(bound, field)) for field in (
                "scenario", "name", "previous", "worst", "completed",
            )} for bound in risk.bounds],
        }
        if not risk.allowed:
            return None, {**row, "status": risk.reason}
        reserve, = result.reservations
        if side == OrderSide.BUY and not funding.reuse_sales and reserve.total_quanta > sum(value for _, value in funding.liquidity):
            return None, {**row, "status": "TARGET_OPENING_CASH_LIMIT"}
        prerequisites = funding.prerequisites(reserve.total_quanta) if side == OrderSide.BUY else ()
        before = _USDT.quanta(self.cash)
        fill = self._commit_fill(intent.symbol, base, rules, frame_id, order_id, result, snapshot.at, prerequisites,
                                 policy)
        self.base_scales.setdefault(base.asset, base)
        if epoch is not None:
            self.denomination_epochs.setdefault(base.asset, epoch)
        change = _USDT.quanta(self.cash) - before
        if side == OrderSide.BUY:
            funding.spend(-change)
        else:
            funding.credit(self.store.settled_parent(self.scope, order_id), change)
        return fill, {**row, "status": "SETTLED", "executed_qty": str(fill.gross_qty), "executed_price": str(fill.price),
                      "capital_lease_id": _lease_id(order_id), "adjustments": _reasons(intent, fill),
                      "parent_settlements": [asdict(parent) for parent in prerequisites]}

    def _commit_fill(self, symbol, base, rules, frame_id, order_id, result, at, prerequisites, risk_policy):
        buy = result.side == OrderSide.BUY
        quote_cost = Fraction(result.gross_trade_notional_quote) * 10**_USDT.atomic_exponent
        quote_quanta = ceil_fraction(quote_cost) if buy else floor_fraction(quote_cost)
        fee_asset = base if buy and rules.fee_mode == "received" else _USDT
        # Fee is rounded once on the actual simulated fill, while the reservation caps the worst case.
        fee_basis = result.qty_quanta if fee_asset == base else quote_cost
        fee = ceil_fraction(fee_basis * Fraction(rules.taker_fee_rate))
        observed = SpotFill(order_id, result.qty_quanta, quote_quanta, fee_asset, fee)
        lots = self._lot_events(symbol, base, order_id, observed, buy)
        scales = {"USDT": _USDT, base.asset: base}
        reserve, = result.reservations
        lease_id = _lease_id(order_id)
        budget = CapitalBudgetRequest("reference-spot-v2", "daily-spot", self.scope.venue_id, self.scope.account_id,
                                      reserve.asset, reserve.total_quanta, 1, Decimal(0), 1)
        locked = scales[reserve.asset].amount(reserve.total_quanta)
        if not buy:
            locked *= result.tick_valid_price
        grant = self.capital.grant(RankedCapitalRequest(lease_id, 5, budget, locked),
                                   scales[reserve.asset], frame_id, self.head.seq, at=at)
        self.oms.admit(order_id, frame_id, grant.seq, SpotOrderTerms(base, _USDT, result.side.value),
                       result, scales, at=at, capital_lease_id=lease_id, parent_settlements=prerequisites,
                       risk_policy=risk_policy)
        self.oms.observe(f"{order_id}:send", OrderEvent(order_id, OrderEventKind.BEGIN_SEND), at=at)
        fill_receipt = self.oms.fill(order_id, observed, at=at, lot_events=lots)
        self.oms.observe(f"{order_id}:terminal", OrderEvent(order_id, OrderEventKind.TERMINAL, result.qty_quanta), at=at)
        residual = self.store.reservations(self.scope, order_id)
        balance_digest = digest(["simulated-balance", order_id, {scale.asset: qty for scale, qty in residual.items()}])
        self.oms.settle(f"{order_id}:settlement", OrderEvent(
            order_id, OrderEventKind.SETTLED, result.qty_quanta, fill_receipt.tx_sha256, balance_digest,
        ), residual, at=at)
        self.capital.revoke(lease_id, at=at)
        self.head = self.capital.release(lease_id, residual.get(scales[reserve.asset], 0), at=at)
        self.cash = _USDT.amount(self.store.balance(self.scope, LedgerAccount(_USDT, C.ASSET_AVAILABLE)))
        self.units[symbol] = base.amount(self.store.balance(self.scope, LedgerAccount(base, C.ASSET_AVAILABLE)))
        amount = fee_asset.amount(fee)
        quote_amount = _USDT.amount(quote_quanta)
        self.total_fees_quote_equiv += amount * (result.tick_valid_price if fee_asset == base else 1)
        self.cumulative_turnover_quote += quote_amount
        return LedgerFill(at, symbol, result.side.value, result.tick_valid_price, result.executable_qty, amount,
                          "BASE" if fee_asset == base else "QUOTE", quote_amount)

    def _lot_events(self, symbol, base, key, fill, buy):
        if buy:
            net = fill.base_quanta - (fill.fee_quanta if fill.fee_asset == base else 0)
            paid = fill.quote_quanta + (fill.fee_quanta if fill.fee_asset == _USDT else 0)
            lot = LotIdentity(key, self.cohort, "daily-spot", symbol, base.asset, f"wallex:{symbol}", "USDT")
            return (LotEvent(lot, LotMutation.OPEN, net, net, paid),)
        lots = sorted((lot for lot in self.store.lots(self.scope) if lot.identity.holding_asset == base.asset),
                      key=lambda lot: (lot.opened_tx_seq, lot.identity.lot_id))
        return tuple(_sell_lots(lots, base, fill.base_quanta, fill.quote_quanta - fill.fee_quanta))


def _lease_id(order_id):
    return "ref-" + order_id.replace(":", "-")


def _waterfall_report(attribution):
    if "missing_assets" in attribution:
        return {"status": "MISSING_MARKS", **attribution}
    amounts = {key: decimal_amount(attribution[key])
               for key in ("opening_nav", "closing_nav", "net_pnl", "committed_capital")}
    return {"status": "RECONCILED", **amounts,
            "components": {key: decimal_amount(value) for key, value in attribution["components"].items()}}


def _reference_performance(transitions):
    if len(transitions) < 2 or any(row["pnl_waterfall"]["status"] != "RECONCILED" for row in transitions):
        return {"status": "NOT_ESTABLISHED", "basis": "POST_DECISION_USDT_MARKS"}
    marks = [
        CashFlowMark(parse_ts(row["at"]), Decimal(row["pnl_waterfall"]["closing_nav"]), 0,
                     Decimal(row["pnl_waterfall"]["committed_capital"]))
        for row in transitions
    ]
    if any(mark.nav_before_flow <= 0 for mark in marks):
        return {"status": "NOT_ESTABLISHED", "basis": "POST_DECISION_USDT_MARKS"}
    metrics = cash_flow_metrics(marks)
    return {"status": "SIMULATED", "basis": "POST_DECISION_USDT_MARKS",
            "from": iso(marks[0].at), "through": iso(marks[-1].at),
            "metrics": {name: str(value) if value is not None else None for name, value in metrics.items()}}


def _reasons(intent, fill):
    return [label for label, left, right in (
        ("VENUE_QUANTITY_AND_AVAILABLE_RESERVE", intent.quantity, fill.gross_qty),
        ("VENUE_PRICE_TICK", intent.price, fill.price),
        ("ATOMIC_FEE_ROUNDING", intent.fee_amount, fill.fee_amount),
        ("ATOMIC_QUOTE_ROUNDING", intent.notional_quote, fill.notional_quote),
    ) if left != right]


def run_reference_v2(run, *args, history, fill_limits, opening_liquidity_bps=None, opening_price_gap=None,
                     target_schedule=None):
    with TemporaryDirectory(prefix="gym-reference-v2-") as folder:
        ledgers = []

        def create(*ledger_args, **kwargs):
            ledger = ReferenceV2Ledger(*ledger_args, path=Path(folder) / "financial.db", history=history,
                                       opening_liquidity_bps=opening_liquidity_bps,
                                       opening_price_gap=opening_price_gap, target_schedule=target_schedule, **kwargs)
            ledgers.append(ledger)
            return ledger

        gap_options = {"opening_price_gap": opening_price_gap} if opening_price_gap is not None else {}
        metrics = run(*args, ledger_factory=create, fill_limits=fill_limits, **gap_options)
        ledger, = ledgers
        twin = AccountDigitalTwin(ledger.store.path, ledger.scope)
        receipt = twin.snapshot.head
        if ledger.head is not None and ledger.head != receipt:
            raise ValueError("venue-quanta reference did not reconcile")
        cohort = ledger.cohort
        return {"cohort": cohort, "metrics": {**metrics, "arm": cohort},
                "scope": "WALLEX_BAR_OPEN_SIMULATED", "status": "SIMULATED" if ledger.fills else "NO_SETTLEMENT_TRANSITIONS",
                "ledger_head": asdict(receipt), "transitions": ledger.transitions, "account_twin": twin.project(),
                "cash_flow_performance": _reference_performance(ledger.transitions),
                "funded_authority": False}
