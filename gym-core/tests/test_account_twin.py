import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from fractions import Fraction
from zoneinfo import ZoneInfo

import pytest

from gym.adapters.persistence.financial_store import FinancialStore
from gym.cli import main
from gym.domain.accounting.double_entry_ledger import AccountClass as C
from gym.domain.accounting.double_entry_ledger import (
    AccountingTransaction,
    LedgerAccount,
    transfer,
)
from gym.domain.accounting.valuation import (
    VALUATION_COMPONENTS,
    CashFlowMark,
    ValuationMark,
    cash_flow_metrics,
    reconcile_waterfall,
    value_account,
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


@pytest.mark.parametrize("zone,first,last", [
    ("Europe/Berlin", (2026, 3, 29, 1, 30), (2026, 3, 29, 3, 30)),
    ("Australia/Lord_Howe", (2026, 10, 4, 1, 45), (2026, 10, 4, 2, 45)),
])
def test_cash_flow_capital_occupancy_uses_elapsed_time(zone, first, last):
    start = datetime(*first, tzinfo=ZoneInfo(zone))
    end = datetime(*last, tzinfo=ZoneInfo(zone))
    marks = [CashFlowMark(start, 100, 0, 40), CashFlowMark(end, 120, 0, 40)]
    elapsed = (end.astimezone(UTC) - start.astimezone(UTC)).total_seconds()
    result = cash_flow_metrics(marks)
    assert result["capital_seconds"] == 40 * int(elapsed)
    assert result["average_committed_capital"] == 40


def test_repeated_hour_cash_flow_order_and_money_weighted_return_use_instants():
    zone = ZoneInfo("Europe/Berlin")
    first = datetime(2026, 10, 25, 2, 30, tzinfo=zone, fold=0)
    second = datetime(2026, 10, 25, 2, 15, tzinfo=zone, fold=1)
    last = datetime(2026, 10, 25, 3, 0, tzinfo=zone)
    local = [CashFlowMark(first, 100, 0, 40), CashFlowMark(second, 110, 50, 80),
             CashFlowMark(last, 176, 0, 80)]
    utc = [CashFlowMark(row.at.astimezone(UTC), row.nav_before_flow, row.external_flow,
                        row.capital_committed_after) for row in local]
    result = cash_flow_metrics(local)
    assert result == cash_flow_metrics(utc)
    assert result["capital_seconds"] == 324000
    with pytest.raises(ValueError, match="strictly increasing"):
        cash_flow_metrics([local[1], local[0], local[2]])


def _clock_mark(observed, available):
    return ValuationMark("BTC", observed, available, *(Decimal(10),) * 5, "clock-test")


def test_valuation_rejects_later_receipt_in_repeated_hour_and_stale_price():
    zone = ZoneInfo("Europe/Berlin")
    observed = datetime(2026, 10, 25, 2, 10, tzinfo=zone, fold=0)
    cutoff = datetime(2026, 10, 25, 2, 40, tzinfo=zone, fold=0)
    future = datetime(2026, 10, 25, 2, 20, tzinfo=zone, fold=1)
    balances = [(LedgerAccount(BTC, C.ASSET_AVAILABLE), 1000)]
    mark = _clock_mark(observed, future)
    assert value_account(balances, "USDT", {"BTC": mark}, cutoff, timedelta(hours=2)).missing_assets == ("BTC",)
    mark = _clock_mark(observed, observed)
    assert value_account(balances, "USDT", {"BTC": mark}, future, timedelta(minutes=30)).missing_assets == ("BTC",)
    assert value_account(balances, "USDT", {"BTC": mark}, cutoff, timedelta(minutes=30)).missing_assets == ()


def test_valuation_mark_clocks_require_aware_causal_instants():
    zone = ZoneInfo("Europe/Berlin")
    first = datetime(2026, 10, 25, 2, 40, tzinfo=zone, fold=0)
    second = datetime(2026, 10, 25, 2, 10, tzinfo=zone, fold=1)
    mark = _clock_mark(first, second)
    assert mark.observed_at == first.astimezone(UTC)
    assert mark.available_at == second.astimezone(UTC)
    with pytest.raises(ValueError, match="causal clocks"):
        _clock_mark(second, first)
    with pytest.raises(ValueError, match="aware"):
        _clock_mark(first.replace(tzinfo=None), second.replace(tzinfo=None))
