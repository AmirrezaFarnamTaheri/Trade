import json
import sqlite3
from contextlib import closing
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction

import pytest

from gym.adapters.persistence.financial_store import FinancialStore
from gym.cli import main
from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import AccountingTransaction, transfer
from gym.domain.accounting.valuation import (
    VALUATION_COMPONENTS,
    CashFlowMark,
    cash_flow_metrics,
    reconcile_waterfall,
)
from gym.domain.model import iso
from gym.services.trading.account_twin import AccountDigitalTwin

from .support import START
from .test_workflow_oms import BTC, SCOPE, USDT


def setup_account(path, *, suspense=False):
    store = FinancialStore(path)
    for key, postings in (
        ("opening-usdt", transfer(USDT, 10_000, C.EQUITY_OPENING, C.ASSET_AVAILABLE)),
        ("opening-btc", transfer(BTC, 2_000, C.EQUITY_OPENING, C.ASSET_AVAILABLE)),
        ("flight", transfer(BTC, 500, C.ASSET_AVAILABLE, C.ASSET_IN_TRANSIT, destination_key="transfer-1")),
        ("debt", transfer(BTC, 250, C.LIABILITY_PRINCIPAL, C.ASSET_AVAILABLE, source_key="margin-1")),
        ("trade-control", transfer(USDT, 100, C.EQUITY_RETAINED, C.CLEARING_EXCHANGE_SWAP, destination_key="trade-1")),
    ):
        store.commit_transaction(AccountingTransaction(SCOPE, key, key, postings), committed_at=START)
    if suspense:
        postings = transfer(BTC, 500, C.SUSPENSE_UNRECONCILED, C.ASSET_AVAILABLE, source_key="break-1")
        store.commit_transaction(AccountingTransaction(SCOPE, "unknown", "unknown", postings), committed_at=START)
    return store


def mark(asset, mid, bid, ask, stress_bid, stress_ask, *, at=START):
    return {"asset": asset, "observed_at": iso(at), "available_at": iso(at), "mid": mid, "bid": bid, "ask": ask,
            "stress_bid": stress_bid, "stress_ask": stress_ask, "source_ref": "test-quote"}


def test_account_twin_cli_reads_verified_projection_and_preserves_scoped_balances(tmp_path, capsys):
    path = tmp_path / "financial.sqlite3"
    store = setup_account(path)
    source = tmp_path / "scenario.json"
    request = {"numeraire": "USDT", "at": iso(START), "max_age_seconds": 60,
               "marks": [mark("BTC", "10", "9", "11", "7", "13")]}
    source.write_text(json.dumps(request), encoding="utf-8")
    before = store.verify()
    assert main(["account-twin", str(path), "--environment", "paper", "--venue", "wallex", "--account", "paper",
                 "--valuation", str(source)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["head"]["tx_sha256"] == before.tx_sha256 and not report["funded_authority"]
    valuation = report["valuation"]
    assert valuation["marked_nav"] == "120"
    assert valuation["encumbered_marked"] == "5"
    assert valuation["executable_nav"] == "113"
    assert valuation["stress_nav"] == "109"
    assert store.verify() == before


def test_nav_translation_future_marks_and_reconciliation_state(tmp_path):
    path = tmp_path / "financial.sqlite3"
    setup_account(path, suspense=True)
    twin = AccountDigitalTwin(path, SCOPE)
    for numeraire, fx in (("USD", 1), ("TMN", 100_000), ("IRR", 1_000_000)):
        rates = [mark("BTC", *(str(price * fx) for price in (10, 9, 11, 7, 13))),
                 mark("USDT", *(str(fx) for _ in range(5)))]
        request = {"numeraire": numeraire, "at": iso(START), "max_age_seconds": 60, "marks": rates}
        priced = twin.project(request)["valuation"]
        assert Decimal(priced["marked_nav"]) == 120 * fx
        assert priced["status"] == "UNRECONCILED"
        assert priced["executable_nav"] is None and priced["stress_nav"] is None
        rates[0]["available_at"] = iso(START + timedelta(seconds=1))
        rejected = twin.project(request)["valuation"]
        assert rejected["marked_nav"] is None and rejected["missing_assets"] == ("BTC",)
    request["at"] = iso(START - timedelta(seconds=1))
    with pytest.raises(ValueError, match="precedes the verified journal"):
        twin.project(request)


def test_twin_rejects_projection_tampering_and_missing_journal(tmp_path):
    path = tmp_path / "financial.sqlite3"
    with pytest.raises(sqlite3.OperationalError):
        AccountDigitalTwin(path, SCOPE)
    assert not path.exists()
    setup_account(path)
    with closing(sqlite3.connect(path)) as conn:
        with conn:
            conn.execute("UPDATE ledger_balances SET balance_quanta='1' WHERE asset='USDT'")
    with pytest.raises(ValueError, match="balance projection"):
        AccountDigitalTwin(path, SCOPE)


def test_return_and_explicit_pnl_attribution_reconcile():
    marks = [CashFlowMark(START, 100, 0, 50), CashFlowMark(START + timedelta(days=1), 110, 100, 90),
             CashFlowMark(START + timedelta(days=2), 231, 0, 100)]
    result = cash_flow_metrics(marks)
    assert result["twr"] == Fraction(21, 100)
    assert abs(result["mwr_period"] - Decimal("0.21")) < Decimal("1e-30")
    assert result["average_committed_capital"] == 70
    assert result["rocc"] == Fraction(31, 70)
    contributions = dict.fromkeys(VALUATION_COMPONENTS, 0)
    contributions.update(mid_price_appreciation=33, exchange_fees=-2)
    assert reconcile_waterfall(100, 231, 100, contributions) == 31
    with pytest.raises(ValueError, match="do not reconcile"):
        reconcile_waterfall(100, 232, 100, contributions)
