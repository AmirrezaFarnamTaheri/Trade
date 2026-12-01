from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from gym.adapters.persistence.financial_store import (
    FinancialStore,
    ProposalAdmissionCommand,
)
from gym.domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingTransaction,
    transfer,
)
from tests.test_financial_store import HOLD, QUOTE, USDT, WALLEX, opening

stateful = pytest.importorskip("hypothesis.stateful")
hypothesis = pytest.importorskip("hypothesis")
strategies = pytest.importorskip("hypothesis.strategies")


class LedgerMachine(stateful.RuleBasedStateMachine):
    def __init__(self):
        super().__init__()
        self.temp = TemporaryDirectory()
        self.path = Path(self.temp.name) / "financial.db"
        self.store = FinancialStore(self.path)
        self.available, self.held = 100, 0
        self.seq = self.store.commit_transaction(opening(WALLEX, self.available)).seq
        self.commands = []

    @stateful.precondition(lambda self: self.available > 0)
    @stateful.rule(amount=strategies.integers(min_value=1, max_value=100))
    def reserve_cash(self, amount):
        qty = min(amount, self.available)
        tx = AccountingTransaction(
            WALLEX, f"reserve-{self.seq}", "RESERVE_CREATE",
            transfer(USDT, qty, AccountClass.ASSET_AVAILABLE, AccountClass.RESERVATION_HOLD,
                     destination_key="order-1"),
            origin_frame_id=f"frame-{self.seq}",
        )
        command = ProposalAdmissionCommand(tx, self.seq)
        receipt = self.store.commit_transaction(command)
        self.seq = receipt.seq
        self.commands.append((command, receipt))
        self.available -= qty
        self.held += qty

    @stateful.precondition(lambda self: self.held > 0)
    @stateful.rule(amount=strategies.integers(min_value=1, max_value=100))
    def release_cash(self, amount):
        qty = min(amount, self.held)
        tx = AccountingTransaction(
            WALLEX, f"release-{self.seq}", "RESERVE_RELEASE",
            transfer(USDT, qty, AccountClass.RESERVATION_HOLD, AccountClass.ASSET_AVAILABLE,
                     source_key="order-1"),
        )
        receipt = self.store.commit_transaction(tx)
        self.seq = receipt.seq
        self.commands.append((tx, receipt))
        self.available += qty
        self.held -= qty

    @stateful.precondition(lambda self: bool(self.commands))
    @stateful.rule(data=strategies.data())
    def restart_and_retry(self, data):
        command, expected = data.draw(strategies.sampled_from(self.commands))
        self.store = FinancialStore(self.path)
        assert self.store.commit_transaction(command) == expected

    @stateful.invariant()
    def balances_conserve_opening_cash(self):
        assert self.store.scope_sequence(WALLEX) == self.seq
        assert self.store.balance(WALLEX, QUOTE) == self.available
        assert self.store.balance(WALLEX, HOLD) == self.held
        assert self.available + self.held == 100

    def teardown(self):
        self.temp.cleanup()


TestFinancialStore = LedgerMachine.TestCase
TestFinancialStore.settings = hypothesis.settings(max_examples=24, stateful_step_count=25, deadline=None)
