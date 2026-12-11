"""Resume queued simulated buys on book events after their named sales settle."""

from dataclasses import dataclass, replace
from decimal import Decimal

from ...adapters.persistence.financial_store import (
    AdmissionsFrozenError,
    LedgerReceipt,
    StaleAdmissionError,
)
from ...domain.accounting.order_attempt import SpotOrderTerms
from ...domain.bars import qualified
from ...domain.execution.feasibility import (
    FeasibilityBook,
    OrderSide,
    PriceIntentMode,
    evaluate_order_feasibility,
)
from ...domain.execution.workflows import epoch_ns
from ...domain.model import BookTop
from ...domain.spot_risk import SpotRiskDenied, SpotRiskInputsUnavailable
from .workflow_oms import WorkflowOMS


@dataclass(frozen=True, slots=True)
class SettlementBuyAction:
    order_id: str
    status: str
    receipt: LedgerReceipt | None = None


class SettlementBuyWorkflow:
    def __init__(self, oms: WorkflowOMS):
        self.oms = oms

    def queue(self, plan, expected_seq, *, at):
        return self.oms.store.queue_contingent_buy(self.oms.scope, plan, expected_seq, at=at)

    def on_book(self, instrument_id, book, request, *, at, risk_policy=None, portfolio_scope_revisions=()):
        ids = self.oms.store.pending_contingent_buys(self.oms.scope, instrument_id, at=at)
        revisions, actions = portfolio_scope_revisions, []
        for order_id in ids:
            action = self.evaluate(order_id, instrument_id, book, request, at=at, risk_policy=risk_policy,
                                   portfolio_scope_revisions=revisions)
            actions.append(action)
            if action.status == "ADMITTED" and revisions:
                revisions = tuple((scope, action.receipt.seq if scope == self.oms.scope else seq)
                                  for scope, seq in revisions)
        return tuple(actions)

    def evaluate(self, order_id, instrument_id, book, request, *, at, risk_policy=None, portfolio_scope_revisions=()):
        state = self.oms.store.contingent_buy_state(self.oms.scope, order_id)
        if state is None:
            raise ValueError("contingent buy was not queued in this account")
        if state.admitted is not None:
            return SettlementBuyAction(order_id, "ALREADY_ADMITTED", state.admitted)
        blocked = _waiting_reason(state, epoch_ns(at))
        if blocked is not None:
            return SettlementBuyAction(order_id, blocked)
        plan = state.plan
        if instrument_id != plan.instrument_id or not _matching_contract(self.oms.scope, plan, request):
            return SettlementBuyAction(order_id, "INSTRUMENT_CONTRACT_CHANGED")
        rejection = _check_book(plan, state, book, epoch_ns(at))
        if rejection is not None:
            return SettlementBuyAction(order_id, rejection)
        envelope, scales = _resize(self.oms.scope, state, request, book, at)
        if not envelope.feasible:
            return SettlementBuyAction(order_id, envelope.rejection_code)
        if portfolio_scope_revisions and dict(portfolio_scope_revisions).get(self.oms.scope) != state.seq:
            return SettlementBuyAction(order_id, "SCOPED_STATE_CHANGED")
        return self._admit(state, envelope, scales, book, at, risk_policy, portfolio_scope_revisions)

    def _admit(self, state, envelope, scales, book, at, risk_policy, portfolio_scope_revisions=()):
        plan = state.plan
        try:
            receipt = self.oms.admit(
                plan.order_id, plan.frame_id, state.seq, SpotOrderTerms(plan.base, plan.quote, "BUY"),
                envelope, scales, at=at, parent_settlements=tuple(sale.proof for sale in state.sales),
                risk_policy=risk_policy, contingent_buy_sha256=plan.sha256, quote_available_at_ns=epoch_ns(book.ts_avail),
                portfolio_scope_revisions=portfolio_scope_revisions,
            )
        except StaleAdmissionError:
            return SettlementBuyAction(plan.order_id, "SCOPED_STATE_CHANGED")
        except AdmissionsFrozenError:
            return SettlementBuyAction(plan.order_id, "ACCOUNT_FROZEN")
        except (SpotRiskDenied, SpotRiskInputsUnavailable):
            return SettlementBuyAction(plan.order_id, "RISK_REVALIDATION_FAILED")
        return SettlementBuyAction(plan.order_id, "ADMITTED", receipt)


def _waiting_reason(state, at_ns):
    if at_ns >= state.plan.deadline_ns:
        return "EXPIRED"
    if at_ns < state.known_ns:
        return "EVENT_BEFORE_ACCOUNT_CLOCK"
    if any(sale is None for sale in state.sales):
        return "WAITING_FOR_SALE_SETTLEMENT"
    if any(sale.net_quote_quanta <= 0 for sale in state.sales):
        return "NO_NET_SALE_PROCEEDS"
    return None


def _matching_contract(scope, plan, request):
    rules = request.rules
    return ((rules.venue_id, rules.instrument_id, request.account_id) == (scope.venue_id, plan.instrument_id, scope.account_id)
            and (rules.base_asset, rules.base_exponent) == (plan.base.asset, plan.base.atomic_exponent)
            and (rules.quote_asset, rules.quote_exponent) == (plan.quote.asset, plan.quote.atomic_exponent))


def _check_book(plan, state, book, at_ns):
    if (type(book) is not BookTop or book.symbol != plan.instrument_id.partition(":")[2] or not qualified(book)
            or any(type(qty) is not Decimal or not qty.is_finite() or qty <= 0 for qty in (book.bid_qty, book.ask_qty))):
        return "INVALID_BOOK"
    quote_ns = epoch_ns(book.ts_avail)
    after = max(state.created_ns, *(sale.settled_at_ns for sale in state.sales))
    if quote_ns < after:
        return "BOOK_BEFORE_SETTLEMENT"
    if quote_ns > at_ns or at_ns - quote_ns > plan.max_book_age_ms * 1_000_000:
        return "STALE_OR_FUTURE_BOOK"
    return None


def _resize(scope, state, request, book, at):
    plan = state.plan
    available = dict(state.available)
    cap = min(available.get(plan.quote, 0), plan.original_cash_quanta + sum(sale.net_quote_quanta for sale in state.sales))
    available[plan.quote] = cap
    age_ms = (epoch_ns(at) - epoch_ns(book.ts_avail) + 999_999) // 1_000_000
    snapshot = FeasibilityBook(((book.bid, book.bid_qty),), ((book.ask, book.ask_qty),), age_ms)
    balances = {(scope.venue_id, scope.account_id, scale.asset): qty for scale, qty in available.items()}
    result = evaluate_order_feasibility(replace(
        request, side=OrderSide.BUY, price_intent=PriceIntentMode.MARKETABLE_LIMIT_BOUNDED,
        desired_qty=plan.base.amount(plan.desired_quanta), limit_price=min(plan.price_limit, request.limit_price, book.ask),
        book=snapshot, max_book_age_ms=min(plan.max_book_age_ms, request.max_book_age_ms), available_balances=balances,
    ))
    scales = {scale.asset: scale for scale in available}
    scales[plan.base.asset] = plan.base
    return result, scales
