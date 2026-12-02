"""Drive simulated workflows from the collector's committed SQLite book snapshots."""

from contextlib import ExitStack, closing, nullcontext
from dataclasses import asdict
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from ...adapters.market_vintages import instrument_reality_as_of
from ...adapters.persistence.barrier_triggers import barrier_instrument
from ...adapters.persistence.financial_store import (
    AdmissionsFrozenError,
    FinancialStore,
    StaleAdmissionError,
)
from ...adapters.public_venue_metadata import (
    FEE_SCHEDULE,
    MARKET_RULES,
    public_venue_metadata_as_of,
)
from ...adapters.store import MarketDB
from ...domain.accounting.capital import LEASE_PREFIX, validate_lease_id
from ...domain.accounting.double_entry_ledger import AccountClass, LedgerAccount
from ...domain.accounting.order_attempt import SpotOrderTerms
from ...domain.bars import qualified
from ...domain.execution.arbitrage_route_planner import ArbitrageMarketEdge
from ...domain.execution.depth_replay import ReplayLatencies
from ...domain.execution.feasibility import (
    FeasibilityBook,
    OrderFeasibilityRequest,
    OrderSide,
    PriceIntentMode,
)
from ...domain.forecasts.proposals import RouteLegSpec
from ...domain.instruments.public_spot import terms_from_public_spot_metadata
from ...domain.model import iso, parse_ts
from ...domain.spot_risk import SpotRiskDenied, SpotRiskInputsUnavailable
from ...domain.strategies.maker_quoting import (
    MakerSpecialistController,
    make_scheduled_maker_replanner,
)
from ...domain.strategy import digest
from ..data_portal import DataPortal
from ..l2_replay_inputs import FidelityUnavailable
from .arbitrage_workflow import MultiLegArbWorkflow
from .maker_queue_archive import MakerReplayWindow, load_maker_queue_episodes
from .scheduler import BarrierExitIntent, PositionBarrierScheduler
from .settlement_buy import SettlementBuyWorkflow
from .workflow_oms import maker_midpoint


class MarketWorkflowRunner:
    def __init__(self, oms, market_path, account_tier, *, start_at, max_book_age_ms=5000, exit_leases=None, risk_policy=None,
                 maker_replanner=None, arbitrage_unwinder=None):
        if type(account_tier) is not str or not account_tier.strip() or len(account_tier) > 80:
            raise ValueError("bounded account tier required for point-in-time instrument rules")
        if type(max_book_age_ms) is not int or not 1 <= max_book_age_ms <= 60_000:
            raise ValueError("market workflow book age must be one to 60,000 milliseconds")
        self.oms, self.market_path, self.tier = oms, market_path, account_tier
        self.max_book_age_ms, self.risk_policy = max_book_age_ms, risk_policy
        self.exit_leases = dict(exit_leases or {})
        for lease in self.exit_leases.values():
            validate_lease_id(lease)
        self._exit_terms = None
        self.protection = PositionBarrierScheduler(oms, start_at=start_at, plan_exit=self._plan_exit)
        self.buys = SettlementBuyWorkflow(oms)
        self.maker_replanner = maker_replanner
        self.arbitrage_unwinder = arbitrage_unwinder
        self._market_reader = None

    def __enter__(self):
        with ExitStack() as readers:
            market = MarketDB(self.market_path, readonly=True)
            readers.callback(market.c.close)
            readers.enter_context(self.oms.store.workflow_reader())
            self._market_reader = market
            self._readers = readers.pop_all()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self._market_reader = None
        self._readers.close()

    def poll(self, at):
        clock, protective = self.protection.clock_and_instruments()
        report = {"status": "RUNNING", "publication": None, "barriers": [], "buys": [], "deferred": [], "sources": [], "makers": [], "arbitrage": []}
        if at < clock:
            return dict(report, status="ACCOUNT_CLOCK_AHEAD")
        self._advance_arbitrage(report, at)
        for action in self.protection.on_timer(at):
            report["barriers"].append(_barrier_row(action))
        contingent = self.oms.store.contingent_buy_instruments(self.oms.scope, at=at)
        makers = {}
        for instrument, ladder_id in self.oms.store.maker_refresh_groups(self.oms.scope, at=at):
            makers.setdefault(instrument, []).append(ladder_id)
        instruments = sorted(protective | contingent | makers.keys())
        if len(instruments) > 1000:
            raise ValueError("market workflow subscription budget exceeded")
        status, through, books = self._market_snapshot(at, instruments)
        report.update(status=status, publication=through)
        for instrument, book, bundle, terms in books:
            self._dispatch(report, instrument, book, bundle, terms, at, protective, contingent)
            if book is not None and qualified(book):
                for ladder_id in makers.get(instrument, ()):
                    self._refresh_maker(report, instrument, ladder_id, book, terms[0], at)
        return report

    def _advance_arbitrage(self, report, at):
        store, scope = self.oms.store, self.oms.scope
        for attempt_id in store.scoped_arbitrage_attempts(scope, at=at):
            try:
                progress = store.advance_arbitrage(scope.environment, attempt_id, at=at)
            except StaleAdmissionError:
                continue
            exposure, breach = progress.exposure, progress.exposure.breach
            if exposure.notional_quote or breach is not None:
                unwind_status = None
                if breach is not None and not progress.pending_order_ids and self.arbitrage_unwinder is not None:
                    unwind_status = self.arbitrage_unwinder(attempt_id, at=at)
                report["arbitrage"].append({
                    "attempt_id": attempt_id, "notional_quote": str(exposure.notional_quote),
                    "opened_at": iso(exposure.opened_at), "deadline": iso(exposure.deadline),
                    "breach": breach.reason if breach else None,
                    "breach_due_at": iso(breach.due_at) if breach else None,
                    "pending_order_ids": progress.pending_order_ids,
                    **({"unwind": unwind_status} if unwind_status is not None else {}),
                })

    def _refresh_maker(self, report, instrument, ladder_id, book, rules, at):
        row = {"instrument_id": instrument, "ladder_id": ladder_id}
        try:
            store = self.oms.store
            progress = store.pending_maker_refresh(self.oms.scope, ladder_id, instrument, at=at)
            if progress is False:
                return
            if progress is None:
                if not store.trigger_maker_refresh(
                    self.oms.scope, ladder_id, instrument, maker_midpoint(book.bid, book.ask), book.ts_avail, at=at,
                ):
                    return
                progress = self.oms.cancel_maker_ladder(ladder_id, at=at)
            if not progress.ready_to_replace:
                row.update(status="AWAITING_SETTLEMENT", pending_order_ids=progress.pending_order_ids)
            else:
                row.update(self._replace_maker(instrument, ladder_id, book, rules, at))
        except (AdmissionsFrozenError, StaleAdmissionError, SpotRiskDenied, SpotRiskInputsUnavailable) as error:
            row.update(status="DEFERRED", reason=type(error).__name__)
        report["makers"].append(row)

    def _replace_maker(self, instrument, ladder_id, book, rules, at):
        if self.maker_replanner is None or rules is None:
            return {"status": "AWAITING_REPLAN"}
        preview = self.maker_replanner(ladder_id, instrument, book, rules, at)
        if preview is None or not preview.workflow.orders:
            return {"status": "AWAITING_REPLAN"}
        if (preview.workflow.instrument_id != instrument or preview.planned_at != at
                or preview.reference_mid != maker_midpoint(book.bid, book.ask)):
            raise ValueError("maker replanner must return a preview for the triggering book and clock")
        if any(order.tick_valid_price >= book.ask if order.side == OrderSide.BUY else order.tick_valid_price <= book.bid
               for order in preview.workflow.orders):
            raise ValueError("replacement prices must rest on the triggering book")
        successor = "refresh-" + digest((ladder_id, instrument))[:32]
        receipts = self.oms.admit_maker_ladder(
            successor, preview, at=at, replaces=ladder_id, risk_policy=self.risk_policy, skip_if_replaced=True,
        )
        if not receipts:
            return {"status": "ALREADY_REPLACED"}
        return {"status": "REPLACED", "successor": successor, "sequences": tuple(row.seq for row in receipts)}

    def _market_snapshot(self, at, instruments):
        scope = self.oms.scope
        db = self._market_reader or MarketDB(self.market_path, readonly=True)
        lifetime = nullcontext() if self._market_reader is not None else closing(db.c)
        with lifetime, db.c:
            db.c.execute("BEGIN")
            portal = DataPortal(db, venue=scope.venue_id)
            through = portal.publication()
            if through is None or through > at:
                return "WAITING_FOR_COMMITTED_MARKET" if through is None else "MARKET_CLOCK_AHEAD", through, ()
            not_before = at - timedelta(milliseconds=self.max_book_age_ms)
            books = []
            public = None
            for instrument in instruments:
                symbol = instrument.partition(":")[2]
                top = portal.latest_published_top(symbol, through=through, not_before=not_before)
                reality = (instrument_reality_as_of(db.c, instrument, self.tier, effective_at=at, known_at=at)
                           if top is not None and db.schema_version >= 8 else None)
                if (public is None and reality is not None and reality.market_status == "ACTIVE"
                        and reality.public_spot_policy is not None and scope.venue_id == "wallex"):
                    public = tuple(public_venue_metadata_as_of(db.c, scope.venue_id, kind, known_at=at)
                                   for kind in (MARKET_RULES, FEE_SCHEDULE))
                books.append((instrument, top, reality, _rules(reality, public)))
            return "RUNNING", through, books

    def _dispatch(self, report, instrument, book, bundle, terms, at, protective, contingent):
        if book is None:
            report["deferred"].append({"instrument_id": instrument, "reason": "NO_FRESH_COMMITTED_BOOK"})
            return
        rules, reason, sources = terms
        if sources:
            report["sources"].append({
                "instrument_id": instrument, "basis": "PUBLIC_SCHEDULE_FOR_DECLARED_PAPER_TIER",
                "rules_observation_sha256": sources[0], "fee_observation_sha256": sources[1],
            })
        if instrument in protective:
            self._exit_terms = (bundle, rules, sources) if rules is not None else None
            try:
                actions = self.protection.on_book(instrument, book, at=at)
                report["barriers"].extend(_barrier_row(action) for action in actions)
            except (AdmissionsFrozenError, StaleAdmissionError) as error:
                report["deferred"].append({"instrument_id": instrument, "reason": type(error).__name__})
            finally:
                self._exit_terms = None
        if reason is not None:
            report["deferred"].append({"instrument_id": instrument, "reason": reason})
        elif instrument in contingent:
            request = self._request(rules, OrderSide.BUY, book.ask, Decimal(1), {})
            actions = self.buys.on_book(instrument, book, request, at=at, risk_policy=self.risk_policy)
            report["buys"].extend(asdict(action) for action in actions)

    def _request(self, rules, side, price, quantity, balances):
        return OrderFeasibilityRequest(
            rules, self.oms.scope.account_id, side, PriceIntentMode.MARKETABLE_LIMIT_BOUNDED, price, quantity,
            FeasibilityBook((), (), 0), self.max_book_age_ms, balances,
        )

    def _plan_exit(self, state, trigger, book, at):
        scope, store = self.oms.scope, self.oms.store
        lot, stop = state.lot, state.stop
        lease_id = self.exit_leases.get(lot.identity.lot_id)
        if self._exit_terms is None or lease_id is None or stop is None:
            return None
        bundle, rules, sources = self._exit_terms
        lease = store.capital_lease(scope, lease_id)
        if (lease is None or not lease.usable_at(at) or lease.grant.rank != stop.protective_rank
                or lease.grant.engine_id != stop.protective_engine_id or lease.grant.owner_strategy != stop.strategy_id):
            return None
        if bundle.instrument_id != barrier_instrument(scope, lot.identity):
            return None
        balances = {allocation.scale: store.balance(scope, LedgerAccount(
            allocation.scale, AccountClass.RESERVATION_HOLD, LEASE_PREFIX + lease_id,
        )) for allocation in lease.grant.allocations}
        base, quote = bundle.base, bundle.quote
        amount = min(lot.open_quanta, balances.get(base, 0))
        if not amount:
            return None
        balances[base] = amount
        available = {(scope.venue_id, scope.account_id, scale.asset): qty for scale, qty in balances.items()}
        count = store.protective_attempt_count(scope, lot.identity.lot_id)
        order_id = f"market-exit:{digest(trigger.body())}:{count + 1}"
        frame = digest(["market-exit/1", bundle.instrument_id, bundle.source_ref, book.ts_avail, trigger.body(), *sources])
        request = self._request(rules, OrderSide.SELL, book.bid, base.amount(amount), available)
        return BarrierExitIntent(order_id, frame, lease_id, SpotOrderTerms(base, quote, "SELL"), request,
                                 {scale.asset: scale for scale in balances}, self.risk_policy)


def _rules(bundle, public):
    if bundle is None:
        return None, "NO_CAUSAL_INSTRUMENT_REALITY", ()
    if bundle.market_status != "ACTIVE":
        return None, "MARKET_STATUS_" + bundle.market_status, ()
    rules = bundle.execution_rules
    if rules is not None:
        if rules.fee_mode == "third_asset":
            return None, "THIRD_FEE_CONVERSION_UNAVAILABLE", ()
        return rules, None, ()
    if bundle.public_spot_policy is None or public is None:
        return None, "EXECUTION_TERMS_UNAVAILABLE", ()
    market, fees = public
    if market is None:
        return None, "PUBLIC_MARKET_RULES_UNAVAILABLE", ()
    if fees is None:
        return None, "PUBLIC_FEE_SCHEDULE_UNAVAILABLE", ()
    rules, reason = terms_from_public_spot_metadata(bundle, market.body, fees.body)
    return rules, reason, (market.observation_sha256, fees.observation_sha256)


def _barrier_row(action):
    return {"trigger": action.trigger.body(), "status": action.status,
            "receipt": asdict(action.receipt) if action.receipt is not None else None,
            "rejection_code": action.rejection_code}


def _unwind_summary(progress):
    return {
        "status": progress.status,
        "orders": list(progress.orders),
        "deferred": [list(row) for row in progress.deferred],
    }


def _ready_recovery_edges(snapshot, market_path, account_tier, at, max_book_age_ms):
    slots = [slot for slot in snapshot.slots if slot.status == "READY"]
    if not slots:
        return {}
    db = MarketDB(market_path, readonly=True)
    with closing(db.c):
        db.c.execute("BEGIN")
        edges = {}
        public_cache = {}
        for slot in slots:
            arb = slot.primary.terms.arbitrage
            venue = slot.scope.venue_id
            portal = DataPortal(db, venue=venue)
            through = portal.publication()
            if through is None or through > at:
                continue
            instrument = arb.instrument_id
            symbol = instrument.partition(":")[2]
            not_before = at - timedelta(milliseconds=max_book_age_ms)
            top = portal.latest_published_top(symbol, through=through, not_before=not_before)
            if top is None or not qualified(top):
                continue
            fbook = _recovery_book(top, at)
            if fbook is None:
                continue
            reality = instrument_reality_as_of(db.c, instrument, account_tier, effective_at=at, known_at=at) if db.schema_version >= 8 else None
            if venue == "wallex" and venue not in public_cache and reality is not None and reality.market_status == "ACTIVE" and reality.public_spot_policy is not None:
                public_cache[venue] = tuple(public_venue_metadata_as_of(db.c, venue, kind, known_at=at) for kind in (MARKET_RULES, FEE_SCHEDULE))
            rules, reason, _ = _rules(reality, public_cache.get(venue))
            if rules is None or reason is not None:
                continue
            side = OrderSide.BUY if slot.primary.terms.side == "SELL" else OrderSide.SELL
            leg = RouteLegSpec(venue, slot.scope.account_id, instrument, side, arb.recovery_limit_price, slot.remaining_base_quanta)
            edges[arb.leg_index] = ArbitrageMarketEdge(leg, rules, fbook, top.ts_avail, 0, Decimal(0), Decimal(0))
        return edges


def _recovery_book(top, at):
    bids, asks = top.depth if top.depth is not None and len(top.depth) == 2 else (
        ((top.bid, top.bid_qty),), ((top.ask, top.ask_qty),),
    )
    for levels in (bids, asks):
        if not levels or any(
            not isinstance(value, Decimal) or not value.is_finite() or value <= 0
            for level in levels for value in level
        ) or len({price for price, _ in levels}) != len(levels):
            return None
    if max(price for price, _ in bids) != top.bid or min(price for price, _ in asks) != top.ask:
        return None
    age_ms = (at - top.ts_avail) // timedelta(milliseconds=1)
    return FeasibilityBook(bids, asks, age_ms)


def committed_arbitrage_unwinder(
    oms, market_path, account_tier, *, max_book_age_ms=5000, risk_policy=None,
):
    """Build a committed-market arbitrage unwind callback for MarketWorkflowRunner."""
    workflow = MultiLegArbWorkflow(oms.store, oms.scope.environment)

    def _unwind(attempt_id, *, at):
        snapshot = oms.store.arbitrage_recovery_snapshot(oms.scope.environment, attempt_id, at=at)
        if snapshot.status != "OPEN_EXPOSURE":
            return _unwind_summary(workflow.unwind(attempt_id, {}, at=at, max_book_age_ms=max_book_age_ms))
        markets = _ready_recovery_edges(snapshot, market_path, account_tier, at, max_book_age_ms)
        policies = {slot.scope: risk_policy for slot in snapshot.slots} if risk_policy is not None else {}
        return _unwind_summary(
            workflow.unwind(attempt_id, markets, at=at, max_book_age_ms=max_book_age_ms, risk_policies=policies)
        )

    return _unwind


def _resolve_maker_lease(oms, ladder_id, explicit_lease_id, at):
    lease_id = explicit_lease_id
    if lease_id is None:
        orders = FinancialStore.scope_snapshot(oms.store.path, oms.scope).orders
        for order in orders:
            if order.terms.maker is not None and order.terms.maker.ladder_id == ladder_id:
                lease_id = oms.store.order_funding_lease(oms.scope, order.order_id)
                break
    if lease_id is None:
        return None
    lease = oms.store.capital_lease(oms.scope, lease_id)
    return lease_id if lease is not None and lease.usable_at(at) else None


def committed_maker_replanner(
    oms,
    market_path,
    *,
    max_book_age_ms=5000,
    maker_lease_id=None,
    raw_root=None,
    controller=None,
    qualification_sha256=None,
):
    """Build a committed-market, pinned-L2 maker replanner callback for MarketWorkflowRunner."""
    specialist = controller or MakerSpecialistController()
    config_sha = digest(asdict(specialist.config))
    qual_sha = qualification_sha256 or ("0" * 64)
    raw_dir = Path(raw_root) if raw_root is not None else Path(market_path).parent

    def _replan(ladder_id, instrument_id, book, rules, at):
        lease_id = _resolve_maker_lease(oms, ladder_id, maker_lease_id, at)
        if lease_id is None:
            return None
        venue, symbol = instrument_id.split(":", 1)
        db = MarketDB(market_path, readonly=True)
        with closing(db.c):
            db.c.execute("BEGIN")
            pinned = db.l2_windows(venue=venue, symbol=symbol, through=at)
            if not pinned:
                return None
            latencies = ReplayLatencies(0, 0, 0, 0, 0, 0)

            def _archive_builder(proposal, arg_rules, fbook, arch_at):
                lifetime = timedelta(milliseconds=proposal.min_quote_lifetime_ms)
                windows = []
                for row in pinned[-4:]:
                    w_start, w_end = parse_ts(row["start"]), parse_ts(row["end_exclusive"])
                    decision_at = w_start + timedelta(milliseconds=1)
                    if decision_at + lifetime < w_end:
                        windows.append(MakerReplayWindow(row["dataset_id"], decision_at, w_end))
                if not windows:
                    raise FidelityUnavailable("MAKER_WINDOW_SHORTER_THAN_LIFETIME")
                return load_maker_queue_episodes(
                    db, raw_dir, proposal, arg_rules, fbook, tuple(windows), latencies,
                    known_at=arch_at, max_book_age=timedelta(milliseconds=max_book_age_ms),
                )

            inner = make_scheduled_maker_replanner(
                oms=oms,
                lease_id=lease_id,
                controller=specialist,
                archive_builder=_archive_builder,
                config_sha256=config_sha,
                feature_sha256=digest([row["dataset_id"] for row in pinned[-4:]]),
                qualification_sha256=qual_sha,
            )
            try:
                return inner(ladder_id, instrument_id, book, rules, at)
            except FidelityUnavailable:
                return None

    return _replan
