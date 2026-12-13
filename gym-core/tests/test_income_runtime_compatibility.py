"""Ledger event kinds must work on every supported Python runtime."""

from enum import Enum, EnumType

import pytest

from gym.domain.accounting.double_entry_ledger import (
    AccountClass,
    AccountingTransaction,
    transfer,
)
from gym.domain.accounting.investment_income import IncomePhase
from tests.test_cash_fx_settlement import ACCOUNT, USD


def test_plain_ledger_events_do_not_depend_on_enum_string_containment(monkeypatch):
    original = EnumType.__contains__

    def python_311_contains(cls, member):
        if cls is IncomePhase and not isinstance(member, Enum):
            raise TypeError("Python 3.11 requires an enum member")
        return original(cls, member)

    monkeypatch.setattr(EnumType, "__contains__", python_311_contains)
    postings = transfer(USD, 1, AccountClass.EQUITY_OPENING, AccountClass.ASSET_AVAILABLE)
    assert AccountingTransaction(ACCOUNT, "open", "OPENING", postings).event_kind == "OPENING"
    for phase in IncomePhase:
        with pytest.raises(ValueError, match="typed events"):
            AccountingTransaction(ACCOUNT, "untyped", phase.value, postings)
