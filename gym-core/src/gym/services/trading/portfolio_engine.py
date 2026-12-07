"""Shared application entrypoint for planning and settling simulated portfolio intents."""

from dataclasses import replace
from datetime import UTC
from decimal import Decimal, localcontext

from ...domain.paper_ledger import LedgerFill, SelfFinancingLedger
from ...domain.rebalance_planner import (
    DecisionSnapshot,
    RebalancePlan,
    RebalancePlanner,
)


def plan_rebalance(snapshot: DecisionSnapshot) -> RebalancePlan:
    return RebalancePlanner.plan(snapshot)


def settle_paper_plan(ledger, plan):
    """Apply signed deltas exactly once to the snapshot account, without re-sizing orders."""
    holdings = plan.snapshot.holdings
    if ledger.cash != holdings.cash or dict(ledger.units) != dict(holdings.units):
        raise ValueError("portfolio holdings changed since decision")
    fills = []
    with localcontext() as ctx:
        ctx.prec = 128
        for item in plan.intents:
            ledger.cash += item.cash_delta
            ledger.units[item.symbol] = (
                ledger.units.get(item.symbol, Decimal(0)) + item.net_units_delta
            )
            quote_fee = item.fee_asset == plan.snapshot.constraints.quote_asset
            ledger.total_fees_quote_equiv += item.fee_amount * (
                1 if quote_fee else item.price
            )
            ledger.cumulative_turnover_quote += item.notional_quote
            fills.append(
                LedgerFill(
                    plan.snapshot.at,
                    item.symbol,
                    item.side,
                    item.price,
                    item.quantity,
                    item.fee_amount,
                    "QUOTE" if quote_fee else "BASE",
                    item.notional_quote,
                )
            )
    ledger.fills.extend(fills)
    return fills


def apply_owner_policy(limits, policy, rules, fills, at, *, max_age_ms=None, admitted_orders_today=None):
    """Map the executor ticket cap and count limit into a planner snapshot."""
    day = at.astimezone(UTC).date()
    used = admitted_orders_today
    if used is None:
        # Frozen candle replays used one instantaneous fill per admission.
        used = sum(fill.ts.astimezone(UTC).date() == day for fill in fills)
    max_orders = policy.get("max_orders_per_day")
    return replace(
        limits,
        allowlist=limits.allowlist.intersection(policy["symbols"]),
        quote_asset=policy["quote_asset"],
        max_order_quote=Decimal(str(policy["max_order_quote"])),
        orders_remaining=None if max_orders is None else max(0, max_orders - used),
        rules=rules,
        max_age_ms=limits.max_age_ms if max_age_ms is None else max_age_ms,
    )


class HistoricalPortfolioLedger(SelfFinancingLedger):
    """Adapt candle participation to the same decision contract as live quotes."""

    max_gross_weight = Decimal("0.95")
    #: One comparison arm owns one account. A ledger built directly (audits, unit tests) stays unnamed
    #: until an owner hands it an identity; `promoted_portfolio.arm_account_id` is that owner.
    account_id = "REFERENCE_ACCOUNT_UNASSIGNED"

    def __init__(self, *args, account_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        if account_id is not None:
            if not isinstance(account_id, str) or not account_id.strip():
                raise ValueError("account_id must be a non-empty string")
            self.account_id = account_id.strip()

    def execute_snapshot(self,snapshot):
        return settle_paper_plan(self,plan_rebalance(snapshot))

    def rebalance_to_targets(
        self,
        ts,
        target_weights,
        exec_prices,
        *,
        tradable_symbols=None,
        max_fill_units=None,
    ):
        from ...domain.rebalance_planner import (
            AccountHoldings,
            ExecutionConstraints,
            LotRule,
            MarketQuoteSnapshot,
        )

        allowed = (
            set(exec_prices) if tradable_symbols is None else set(tradable_symbols)
        )
        nav = self.mark_nav(exec_prices)
        books = {}
        for symbol, price in exec_prices.items():
            depth = (
                max_fill_units.get(symbol, Decimal(0))
                if max_fill_units is not None
                else self.units.get(symbol, Decimal(0)) + nav / price
            )
            books[symbol] = MarketQuoteSnapshot(
                price, price, price, depth, depth, 0, "paper", symbol in allowed
            )
        rules = {s: LotRule(18, Decimal(0), self.min_trade_notional) for s in allowed}
        limits = ExecutionConstraints(
            frozenset(allowed),
            "USDT",
            self.fee_rate,
            "received" if self.fee_in_received_asset else "quote",
            rules,
            max_gross_weight=self.max_gross_weight,
            min_trade_notional=self.min_trade_notional,
        )
        if getattr(self,"pilot_constraints",None) is not None:
            policy,history = self.pilot_constraints
            rules = {s:rule for s,versions in history.items() for lo,hi,rule in versions
                     if lo<=ts and (hi is None or ts<hi) and rule is not None}
            limits = apply_owner_policy(limits, policy, rules, self.fills, ts)
        snap = DecisionSnapshot(
            ts, AccountHoldings(self.cash, self.units), books, target_weights, limits
        )
        return self.execute_snapshot(snap)
