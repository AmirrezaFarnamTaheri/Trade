"""Replay spot decisions through exact postings and compare economic transitions."""

from dataclasses import asdict, fields
from datetime import UTC, datetime
from decimal import localcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from ...adapters.persistence.financial_store import (
    FinancialStore,
    ProposalAdmissionCommand,
)
from ...domain.accounting.double_entry_ledger import AccountClass as C
from ...domain.accounting.double_entry_ledger import (
    AccountingTransaction,
    FinancialEnvironment,
    LedgerAccount,
    LedgerScope,
    transfer,
)
from ...domain.accounting.lot_projection import LotEvent, LotIdentity, LotMutation
from ...domain.forecasts.decision_frame import (
    DecisionFrame,
    DecisionFrameHeader,
    ScopeKey,
    ScopeVersion,
    StateComponentRef,
    scope_component_ref,
)
from ...domain.instruments.quanta import AssetScaleSpec, allocate_quanta
from ...domain.model import iso
from ...domain.paper_ledger import LedgerFill
from ...domain.strategy import digest
from .portfolio_engine import (
    HistoricalPortfolioLedger,
    plan_rebalance,
    settle_paper_plan,
)

_QUOTE = AssetScaleSpec("USDT", 48)
#: A journal belongs to one account, so its identity is a default a caller may replace, never a
#: constant the module imposes. It stays the default because the account id is digested into every
#: decision frame (`_decision_frame` -> `ScopeKey` -> `scope_component_ref`), so renaming it in place
#: would move recorded frame ids; an owner that owns its journal passes `journal_account` instead.
DEFAULT_JOURNAL_ACCOUNT = "reference-spot-audit"
_OPENING = datetime(1970, 1, 1, tzinfo=UTC)
_NAMED_COHORT = "REFERENCE_SPOT_LEDGER_PARITY"


class ReferenceJournalClaimError(ValueError):
    """A journal path already holds one account's state: two accounts may not share one journal."""


def journal_scope(account_id: str) -> LedgerScope:
    """Return the one journal scope an account of that name reads and writes."""
    return LedgerScope(FinancialEnvironment.BACKTEST, "wallex", account_id)


_SCOPE = journal_scope(DEFAULT_JOURNAL_ACCOUNT)


def claim_journal(path, account_id: str) -> None:
    """Refuse a journal that already holds state: one journal path belongs to one account.

    The same shape as `promoted_portfolio._claim_account` — the second owner is refused instead of
    silently inheriting the first account's cash, lots and NAV. Both reference ledgers open with an
    `OPENING` transaction, so reusing a journal would fund one account twice; a fresh path is the only
    claimable journal, which each run used to get by accident and now gets by rule.
    """
    resolved = Path(path).resolve()
    if resolved.exists():
        raise ReferenceJournalClaimError(
            f"journal {str(resolved)!r} already holds another account's state; "
            f"account {account_id!r} must open its own journal"
        )


def _amount_text(amount):
    raw = format(amount, "f")
    return raw.rstrip("0").rstrip(".") if "." in raw else raw


def _transition(snapshot, cash, units, fills):
    return {
        "at": iso(snapshot.at),
        "cash": _QUOTE.encode(_QUOTE.quanta(cash)),
        "units": {symbol: _asset(symbol).encode(_asset(symbol).quanta(qty)) for symbol, qty in sorted(units.items())},
        "fills": [{
            "symbol": fill.symbol, "side": fill.side, "price": _amount_text(fill.price),
            "quantity": _amount_text(fill.gross_qty), "fee": _amount_text(fill.fee_amount), "fee_asset": fill.fee_asset,
            "notional": _amount_text(fill.notional_quote),
        } for fill in fills],
    }


def _asset(symbol):
    if not symbol.endswith(_QUOTE.asset) or symbol == _QUOTE.asset:
        raise ValueError("reference ledger audit requires USDT spot instruments")
    # Historical synthetic fills retain extra subquantum digits for parity.
    return AssetScaleSpec(symbol.removesuffix(_QUOTE.asset), 32)


class FrozenReferenceTrace(HistoricalPortfolioLedger):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.transitions = []

    def execute_snapshot(self, snapshot):
        fills = settle_paper_plan(self, plan_rebalance(snapshot))
        self.transitions.append(_transition(snapshot, self.cash, self.units, fills))
        return fills


def _decision_frame(snapshot, sequence, assets, ordinal, *, scope=_SCOPE, reality=None, risk_policy=None,
                    simulation="NO_STOCHASTIC_FILLS", target_evidence=None):
    def ref(data):
        return StateComponentRef(ordinal, digest(data))

    policy = {
        f.name: getattr(snapshot.constraints, f.name)
        for f in fields(snapshot.constraints) if f.name not in {"allowlist", "rules"}
    }
    policy["allowlist"] = sorted(snapshot.constraints.allowlist)
    if risk_policy is not None:
        policy["spot_risk"] = risk_policy
    rules = {symbol: asdict(rule) for symbol, rule in snapshot.constraints.rules.items()} if reality is None else reality
    policy_ref = ref(policy)
    versions = {ScopeKey(scope.venue_id, scope.account_id, asset): ScopeVersion(
        sequence, 0, ordinal, policy_ref.digest_sha256,
    ) for asset in assets}
    elapsed = snapshot.at - _OPENING
    at_ns = ((elapsed.days * 86400 + elapsed.seconds) * 10**6 + elapsed.microseconds) * 1000
    header = DecisionFrameHeader(
        "backtest", "BAR_OPEN_INSTANT", at_ns, ordinal,
        ref({symbol: asdict(quote) for symbol, quote in snapshot.quotes.items()}),
        StateComponentRef(sequence, digest([str(snapshot.holdings.cash), dict(snapshot.holdings.units)])),
        ref("BAR_OPEN_NO_RESTING_ORDERS"), ref(rules), ref("EXPLORATORY_UNQUALIFIED"), policy_ref,
        ref(dict(snapshot.target_weights) if target_evidence is None else target_evidence),
        ref(simulation), scope_component_ref(ordinal, versions),
    )
    return DecisionFrame(header, versions)


def _sell_lots(positions, base, quantity, net_credit):
    remaining = quantity
    consumed = []
    for lot in positions:
        take = min(remaining, lot.open_quanta)
        if not take:
            continue
        consumed.append((lot, take))
        remaining -= take
        if not remaining:
            break
    if remaining:
        raise ValueError(f"reference audit cannot sell unallocated {base.asset} quanta")
    credits = allocate_quanta(net_credit, {
        (lot.opened_tx_seq, lot.identity.lot_id): take for lot, take in consumed
    })
    events = []
    for lot, take in consumed:
        left = lot.open_quanta - take
        basis = allocate_quanta(lot.cost_basis_quanta, {(0, "dispose"): take, (1, "keep"): left})[(0, "dispose")]
        proceeds = credits[(lot.opened_tx_seq, lot.identity.lot_id)]
        events.append(LotEvent(lot.identity, LotMutation.REDUCE_FIFO, -take, left, -basis, proceeds - basis))
    return events


def _spot_effect(intent, key, lots, scope=_SCOPE):
    base = _asset(intent.symbol)
    gross = _QUOTE.quanta(intent.notional_quote)
    units = base.quanta(intent.quantity)
    buy = intent.side == "BUY"
    sent, received = (_QUOTE, base) if buy else (base, _QUOTE)
    sent_qty, received_qty = (gross, units) if buy else (units, gross)
    postings = [
        *transfer(sent, sent_qty, C.ASSET_AVAILABLE, C.CLEARING_EXCHANGE_SWAP, destination_key=key),
        *transfer(received, received_qty, C.CLEARING_EXCHANGE_SWAP, C.ASSET_AVAILABLE, source_key=key),
    ]
    fee_asset = _QUOTE if intent.fee_asset == _QUOTE.asset else base
    fee_qty = fee_asset.quanta(intent.fee_amount)
    if fee_qty:
        postings.extend(transfer(fee_asset, fee_qty, C.ASSET_AVAILABLE, C.EXPENSE_FEE))
    if buy:
        net_qty = base.quanta(intent.net_units_delta)
        lot = LotIdentity(key, _NAMED_COHORT, "daily-spot", intent.symbol, base.asset,
                          f"{scope.venue_id}:{intent.symbol}", _QUOTE.asset)
        events = [LotEvent(lot, LotMutation.OPEN, net_qty, net_qty, _QUOTE.quanta(-intent.cash_delta))]
    else:
        positions = sorted((lot for lot in lots if lot.identity.holding_asset == base.asset),
                           key=lambda lot: (lot.opened_tx_seq, lot.identity.lot_id))
        events = _sell_lots(positions, base, units, _QUOTE.quanta(intent.cash_delta))
    return postings, events


class ReferenceAuditLedger(HistoricalPortfolioLedger):
    """Historical immediate simulation backed by the SQLite financial journal."""

    def __init__(self, *args, path: Path, journal_account: str | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.scope = journal_scope(DEFAULT_JOURNAL_ACCOUNT if journal_account is None else journal_account)
        self.journal_account = self.scope.account_id
        claim_journal(path, self.journal_account)
        self.store = FinancialStore(path)
        self.transitions = []
        self.head = self.store.commit_transaction(AccountingTransaction(
            self.scope, "opening", "OPENING",
            transfer(_QUOTE, _QUOTE.quanta(self.cash), C.EQUITY_OPENING, C.ASSET_AVAILABLE),
        ), committed_at=_OPENING)

    def execute_snapshot(self, snapshot):
        plan = plan_rebalance(snapshot)
        if not plan.intents:
            self.transitions.append(_transition(snapshot, self.cash, self.units, ()))
            return []
        return self._settle(plan)

    def _settle(self, plan):
        snapshot = plan.snapshot
        ordinal = len(self.transitions) + 1
        symbols = set(snapshot.holdings.units) | {intent.symbol for intent in plan.intents}
        frame = _decision_frame(snapshot, self.head.seq, {_QUOTE.asset, *(_asset(s).asset for s in symbols)}, ordinal,
                                scope=self.scope)
        lots = self.store.lots(self.scope)
        postings, events = [], []
        if len({intent.symbol for intent in plan.intents}) != len(plan.intents):
            raise ValueError("reference audit accepts at most one fill per instrument per slot")
        for index, intent in enumerate(plan.intents):
            order_postings, lot_events = _spot_effect(intent, f"{ordinal:09}:{index:03}", lots, self.scope)
            postings.extend(order_postings)
            events.extend(lot_events)
        transaction = AccountingTransaction(self.scope, f"settle:{frame.frame_id}", "SIMULATED_IMMEDIATE_SPOT_BATCH",
                                            tuple(postings), frame.frame_id, frame.frame_id, tuple(events))
        self.head = self.store.commit_transaction(ProposalAdmissionCommand(transaction, self.head.seq),
                                                  committed_at=snapshot.at)
        return self._project(plan)

    def _project(self, plan):
        self.cash = _QUOTE.amount(self.store.balance(self.scope, LedgerAccount(_QUOTE, C.ASSET_AVAILABLE)))
        fills = []
        with localcontext() as exact:
            exact.prec = 128
            for intent in plan.intents:
                base = _asset(intent.symbol)
                self.units[intent.symbol] = base.amount(self.store.balance(
                    self.scope, LedgerAccount(base, C.ASSET_AVAILABLE)))
                quote_fee = intent.fee_asset == _QUOTE.asset
                self.total_fees_quote_equiv += intent.fee_amount * (1 if quote_fee else intent.price)
                self.cumulative_turnover_quote += intent.notional_quote
                fills.append(LedgerFill(plan.snapshot.at, intent.symbol, intent.side, intent.price, intent.quantity,
                                        intent.fee_amount, "QUOTE" if quote_fee else "BASE", intent.notional_quote))
        self.fills.extend(fills)
        self.transitions.append(_transition(plan.snapshot, self.cash, self.units, fills))
        return fills


def compare_reference_ledgers(control, audited):
    head = audited.store.verify()
    if head != audited.head or len(control.transitions) != len(audited.transitions):
        raise ValueError("reference audit transition count or verified ledger head disagrees")
    rows = []
    for old, new in zip(control.transitions, audited.transitions, strict=True):
        differences = sorted(key for key in old if old[key] != new[key])
        rows.append({"at": old["at"], "v1_sha256": digest(old), "audit_sha256": digest(new), "differences": differences})
    matched = sum(not row["differences"] for row in rows)
    status = "DIFF" if matched != len(rows) else "MATCH" if head.seq > 1 else "NO_SETTLEMENT_TRANSITIONS"
    return {
        "cohort": _NAMED_COHORT, "scope": "RESEARCH_BAR_OPEN_EXACT_PARITY",
        "status": status, "transition_count": len(rows),
        "matched": matched, "ledger_head": asdict(head), "transitions": rows, "funded_authority": False,
    }


def run_paired_reference_audit(run, *args, **kwargs):
    ledgers = []
    with TemporaryDirectory(prefix="gym-reference-ledger-audit-") as scratch:
        def create_audit(*ledger_args, **ledger_kwargs):
            return ReferenceAuditLedger(*ledger_args, path=Path(scratch) / "financial.db", **ledger_kwargs)

        for construct in (FrozenReferenceTrace, create_audit):
            def capture(*ledger_args, constructor=construct, **ledger_kwargs):
                ledger = constructor(*ledger_args, **ledger_kwargs)
                ledgers.append(ledger)
                return ledger

            run(*args, **kwargs, ledger_factory=capture)
        return compare_reference_ledgers(*ledgers)
