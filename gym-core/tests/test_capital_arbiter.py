from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest

from gym.adapters.persistence.financial_store import FinancialStore, StaleAdmissionError
from gym.domain.accounting.capital import (
    CapitalAdmissionDenied,
    CapitalArbiter,
    LeaseAllocation,
    LeaseState,
    RankedCapitalRequest,
)
from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import (
    AccountingInvariantError,
    AccountingTransaction,
    LedgerAccount,
    transfer,
)
from gym.domain.accounting.order_attempt import (
    OrderEvent,
    OrderEventKind,
    SpotOrderTerms,
)
from gym.domain.execution.feasibility import evaluate_order_feasibility
from gym.domain.forecasts.proposals import CapitalBudgetRequest
from gym.domain.instruments.quanta import AssetScaleSpec
from gym.services.trading.account_twin import AccountDigitalTwin
from gym.services.trading.capital_arbiter import CapitalLeaseService
from gym.services.trading.workflow_oms import SpotFill, WorkflowOMS

from .support import START
from .test_v51_contracts import request
from .test_workflow_oms import AVAILABLE, BTC, HELD, SCOPE, USDT, step


def candidate(key, rank=5, value="10", quantity=10_000):
    return RankedCapitalRequest(
        key, rank, CapitalBudgetRequest("engine", "spot", "wallex", "paper", "USDT", quantity,
                                        30, Decimal(value), 60), Decimal("100"),
    )


def funded(tmp_path):
    store = FinancialStore(tmp_path / "financial.db")
    opening = store.commit_transaction(AccountingTransaction(
        SCOPE, "cash", "OPENING", transfer(USDT, 10_000, C.EQUITY_OPENING, C.ASSET_AVAILABLE),
    ), committed_at=START)
    return store, CapitalLeaseService(store, SCOPE), opening.seq


def admit(oms, lease_id, seq, *, at=START):
    return oms.admit("order-1", "frame-1", seq, SpotOrderTerms(BTC, USDT, "BUY"),
                     evaluate_order_feasibility(request()), {"USDT": USDT}, at=at, capital_lease_id=lease_id)


def test_priority_precedes_return_and_exact_score_breaks_equal_priority():
    arbiter = CapitalArbiter(capital_floor_quote=Decimal("1"), lock_floor_seconds=60)
    candidates = [candidate("z", 5, "10"), candidate("a", 5, "10"),
                  candidate("protective", 3, "-3"), candidate("high-roich", 5, "15")]
    assert [row.lease_id for row in arbiter.rank(candidates)] == ["protective", "high-roich", "a", "z"]


def test_concurrent_leases_cannot_double_allocate_the_same_cash(tmp_path):
    store, arbiter, opening = funded(tmp_path)

    def claim(key):
        try:
            return arbiter.grant(candidate(key, quantity=7000), USDT, "initial-frame", opening, at=START)
        except StaleAdmissionError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(claim, ("first", "second")))
    assert sum(result is not None for result in outcomes) == 1
    assert store.balance(SCOPE, AVAILABLE) == 3000
    assert store.verify().seq == 2


def test_lease_revoke_preserves_ambiguous_order_until_settlement(tmp_path):
    store, arbiter, opening = funded(tmp_path)
    grant = arbiter.grant(candidate("swing"), USDT, "capital-frame", opening, at=START)
    oms = WorkflowOMS(store, SCOPE)
    admitted = admit(oms, "swing", grant.seq)
    assert admit(oms, "swing", grant.seq) == admitted
    assert store.reservations(SCOPE, "capital:swing") == {USDT: 32}
    assert store.balance(SCOPE, HELD) == 9968 and store.balance(SCOPE, AVAILABLE) == 0
    for kind in (OrderEventKind.BEGIN_SEND, OrderEventKind.DELIVERY_UNKNOWN, OrderEventKind.BEGIN_CANCEL,
                 OrderEventKind.CANCEL_UNKNOWN, OrderEventKind.CANCEL_ACK):
        step(oms, kind)
    arbiter.revoke("swing", at=START)
    with pytest.raises(AccountingInvariantError, match="unsettled"):
        arbiter.release("swing", 32, at=START)
    with pytest.raises(AccountingInvariantError, match="matching live order"):
        oms.void_unsent("order-1", {USDT: 9968}, at=START)
    assert store.balance(SCOPE, HELD) == 9968
    oms.fill("order-1", SpotFill("late-fill", 500, 5000, USDT, 7), at=START)
    step(oms, OrderEventKind.TERMINAL, 500)
    store = FinancialStore(store.path)
    oms = WorkflowOMS(store, SCOPE)
    settled = OrderEvent("order-1", OrderEventKind.SETTLED, 500, "a" * 64, "b" * 64)
    oms.settle("dual-receipt", settled, {USDT: 4961}, at=START)
    assert store.reservations(SCOPE, "capital:swing") == {USDT: 4993}
    assert store.balance(SCOPE, AVAILABLE) == 0
    arbiter = CapitalLeaseService(store, SCOPE)
    released = arbiter.release("swing", 4993, at=START)
    assert arbiter.release("swing", 4993, at=START) == released
    assert store.capital_lease(SCOPE, "swing").state == LeaseState.EXPIRED_RELEASED
    assert store.balance(SCOPE, AVAILABLE) == 4993
    assert store.verify() == released


def test_expiry_blocks_admission_and_transmission_and_unsent_order_can_drain(tmp_path):
    store, arbiter, opening = funded(tmp_path)
    grant = arbiter.grant(candidate("swing"), USDT, "capital-frame", opening, at=START)
    oms = WorkflowOMS(store, SCOPE)
    expiry = START + timedelta(seconds=60)
    with pytest.raises(AccountingInvariantError, match="active capital lease"):
        admit(oms, "swing", grant.seq, at=expiry)
    admit(oms, "swing", grant.seq)
    with pytest.raises(CapitalAdmissionDenied, match="before order transmission"):
        oms.observe("begin", OrderEvent("order-1", OrderEventKind.BEGIN_SEND), at=expiry)
    assert store.balance(SCOPE, HELD) == 9968
    arbiter.revoke("swing", at=expiry)
    oms.void_unsent("order-1", {USDT: 9968}, at=expiry)
    released = arbiter.release("swing", 10_000, at=expiry)
    assert store.balance(SCOPE, AVAILABLE) == 10_000
    assert store.verify() == released


def test_multi_asset_lease_reserves_third_asset_fee_and_replays_late_settlement(tmp_path):
    store, arbiter, opening = funded(tmp_path)
    bnb = AssetScaleSpec("BNB", 3)
    available_bnb = LedgerAccount(bnb, C.ASSET_AVAILABLE)
    funded_bnb = store.commit_transaction(AccountingTransaction(
        SCOPE, "fee-cash", "OPENING", transfer(bnb, 12, C.EQUITY_OPENING, C.ASSET_AVAILABLE),
    ), committed_at=START)
    old_grant = arbiter.grant(candidate("legacy", quantity=1), USDT, "legacy-frame", funded_bnb.seq, at=START)
    arbiter.revoke("legacy", at=START)
    head = arbiter.release("legacy", 1, at=START)
    assert old_grant.seq > opening
    assert store.verify() == head
    with pytest.raises(AccountingInvariantError):
        arbiter.grant(candidate("fee-bundle"), USDT, "frame", head.seq, at=START,
                      additional_allocations=(LeaseAllocation(bnb, 13),))
    assert store.scope_sequence(SCOPE) == head.seq
    assert store.balance(SCOPE, AVAILABLE) == 10_000
    assert store.balance(SCOPE, available_bnb) == 12
    grant = arbiter.grant(candidate("fee-bundle"), USDT, "frame", head.seq, at=START,
                         additional_allocations=(LeaseAllocation(bnb, 12),))
    assert store.reservations(SCOPE, "capital:fee-bundle") == {USDT: 10_000, bnb: 12}
    assert store.balance(SCOPE, available_bnb) == 0
    projection = AccountDigitalTwin(store.path, SCOPE).project()
    leases = {lease["id"]: lease for lease in projection["leases"]}
    assert "allocations" not in leases["legacy"]
    assert leases["fee-bundle"]["allocations"] == [
        {"asset": "USDT", "atomic_exponent": 2, "granted_quanta": "10000"},
        {"asset": "BNB", "atomic_exponent": 3, "granted_quanta": "12"},
    ]

    base = request()
    third = replace(base, rules=replace(base.rules, fee_mode="third_asset", third_fee_asset="BNB",
                                       third_fee_exponent=3), third_fee_quote_per_unit=Decimal(20),
                    available_balances={**base.available_balances, ("wallex", "paper", "BNB"): 12})
    envelope = evaluate_order_feasibility(third)
    expected_reserve = {{"USDT": USDT, "BNB": bnb}[row.asset]: row.total_quanta for row in envelope.reservations}
    assert envelope.feasible and expected_reserve[bnb] > 4
    oms = WorkflowOMS(store, SCOPE)
    oms.admit("order-1", "frame-1", grant.seq, SpotOrderTerms(BTC, USDT, "BUY"), envelope,
              {"USDT": USDT, "BNB": bnb}, at=START, capital_lease_id="fee-bundle")
    assert store.reservations(SCOPE, "order-1") == expected_reserve
    for kind in (OrderEventKind.BEGIN_SEND, OrderEventKind.DELIVERY_UNKNOWN, OrderEventKind.BEGIN_CANCEL,
                 OrderEventKind.CANCEL_UNKNOWN, OrderEventKind.CANCEL_ACK):
        step(oms, kind)
    arbiter.revoke("fee-bundle", at=START)
    initial_residual = {"USDT": 10_000 - expected_reserve[USDT], "BNB": 12 - expected_reserve[bnb]}
    with pytest.raises(AccountingInvariantError, match="unsettled"):
        arbiter.release("fee-bundle", initial_residual, at=START)
    oms.fill("order-1", SpotFill("late-fee", 500, 5000, bnb, 4), at=START)
    step(oms, OrderEventKind.TERMINAL, 500)
    store = FinancialStore(store.path)
    oms = WorkflowOMS(store, SCOPE)
    settled = OrderEvent("order-1", OrderEventKind.SETTLED, 500, "a" * 64, "b" * 64)
    oms.settle("dual-receipt", settled, {USDT: expected_reserve[USDT] - 5000, bnb: expected_reserve[bnb] - 4}, at=START)
    assert store.reservations(SCOPE, "capital:fee-bundle") == {USDT: 5000, bnb: 8}
    arbiter = CapitalLeaseService(store, SCOPE)
    with pytest.raises(AccountingInvariantError, match="postings disagree"):
        arbiter.release("fee-bundle", {"USDT": 5000, "BNB": 7}, at=START)
    released = arbiter.release("fee-bundle", {"USDT": 5000, "BNB": 8}, at=START)
    assert arbiter.release("fee-bundle", {"BNB": 8, "USDT": 5000}, at=START) == released
    assert store.capital_lease(SCOPE, "fee-bundle").state == LeaseState.EXPIRED_RELEASED
    assert store.balance(SCOPE, AVAILABLE) == 5000
    assert store.balance(SCOPE, available_bnb) == 8
    assert store.verify() == released


def test_concurrent_multi_asset_leases_cannot_both_take_a_shared_fee_asset(tmp_path):
    store, arbiter, _ = funded(tmp_path)
    bnb = AssetScaleSpec("BNB", 3)
    opening = store.commit_transaction(AccountingTransaction(
        SCOPE, "fee-cash", "OPENING", transfer(bnb, 12, C.EQUITY_OPENING, C.ASSET_AVAILABLE),
    ), committed_at=START)

    def claim(key, sequence):
        return arbiter.grant(candidate(key, quantity=3000), USDT, "frame", sequence, at=START,
                             additional_allocations=(LeaseAllocation(bnb, 12),))

    def try_claim(key):
        try:
            return claim(key, opening.seq)
        except StaleAdmissionError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(try_claim, ("first", "second"))
    assert (first is None) != (second is None)
    granted, denied = (second, "first") if first is None else (first, "second")
    with pytest.raises(AccountingInvariantError):
        claim(denied, granted.seq)
    assert store.balance(SCOPE, AVAILABLE) == 7000
    assert store.capital_lease(SCOPE, denied) is None
    assert store.verify() == granted
