import json
import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gym.adapters.persistence.financial_store import FinancialStore
from gym.api.desk import _paper_operations
from gym.commands.maintenance import _checkpoint_wal
from gym.commands.paper_pilot import BASE, QUOTE, _demo, main, run_receipt
from gym.services.forward.io_utils import (
    CommitOutcome,
    commit_journal_record,
    commit_journal_records,
    read_jsonl_records,
)
from gym.services.scheduled_job_gate import (
    InputReceipt,
    JobResults,
    SlotState,
    await_required_input,
)
from gym.services.trading.portfolio_statement import (
    Holding,
    MarkObservation,
    build_statement,
)
from gym.services.trading.workflow_oms import WorkflowOMS

AT = datetime(2026, 12, 4, tzinfo=UTC)
SLOT = AT.date().isoformat()


def test_paper_command_publishes_and_retries_the_same_reconciled_result(tmp_path, capsys):
    args = ["--data", str(tmp_path), "--slot", SLOT, "--demo"]
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert [row["status"] for row in result["orders"]] == ["SETTLED", "SETTLED"]
    assert [row["fills"] for row in result["orders"]] == [2, 2]
    assert [row["filled_quanta"] for row in result["orders"]] == [200_000_000, 100_000_000]
    statement = result["statement"]
    assert Decimal(statement["cash_quote"]) == Decimal("909.89")
    assert Decimal(statement["nav_marked"]) == Decimal("1019.67")
    # Wallex takes its taker fee from the received asset, so the BUY fee is charged in base and only
    # the SELL fee is in quote; `posted_fees_quote` therefore reports the quote leg alone.
    assert [row["fee_asset"] for row in result["orders"]] == ["BTC", "USDT"]
    assert Decimal(statement["posted_fees_quote"]) == Decimal("0.11")
    # The complete cost is the new `fees` block, not a reinterpretation of the statement: the quote
    # leg as posted, the base leg in its own quanta, and that base leg valued at the receipt's mark
    # (0.002 BTC * 110 = 0.22 USDT, a whole quantum here, so the ceiling changes nothing).
    fees = result["fees"]
    assert Decimal(fees["posted_fees_quote"]) == Decimal("0.11") == Decimal(statement["posted_fees_quote"])
    assert fees["posted_fees_base_quanta"] == 200_000
    assert Decimal(fees["posted_fees_base_quote_quanta"]).scaleb(-6) == Decimal("0.22")
    assert Decimal(fees["posted_fees_total_quote"]) == Decimal("0.33")
    assert statement["reconciliation_state"] == "RECONCILED"
    ledger = FinancialStore(tmp_path / "paper-pilot-demo" / "slots" / SLOT / "ledger.sqlite3")
    before = ledger.verify()
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out) == result
    assert ledger.verify() == before
    projection = _paper_operations(tmp_path / "demo" / "runs")
    assert projection["statement"]["nav_marked"] == statement["nav_marked"]
    assert projection["generation_published_at"] == statement["as_of"]


def test_retry_through_partial_fill_resumes_by_economic_id(tmp_path, monkeypatch):
    fill = WorkflowOMS.fill

    def interrupt(self, *args, **kwargs):
        fill(self, *args, **kwargs)
        raise RuntimeError("interrupted after committing a fill")

    payload = _demo(SLOT, AT)
    with monkeypatch.context() as patch:
        patch.setattr(WorkflowOMS, "fill", interrupt)
        with pytest.raises(RuntimeError, match="interrupted"):
            run_receipt(tmp_path, payload, AT)
    result = run_receipt(tmp_path, payload, AT)
    store = FinancialStore(tmp_path / "ledger.sqlite3")
    done = store.verify()
    assert Decimal(result["statement"]["posted_fees_quote"]) == Decimal("0.11")
    # A resumed run values the same fee: the retry did not post the base fee twice or lose it.
    assert result["fees"]["posted_fees_base_quanta"] == 200_000
    assert Decimal(result["fees"]["posted_fees_total_quote"]) == Decimal("0.33")
    assert run_receipt(tmp_path, payload, AT) == result
    assert store.verify() == done


def test_old_file_timestamp_does_not_make_a_late_receipt_eligible(tmp_path, capsys):
    day = datetime.now(UTC).date() - timedelta(days=1)
    at = datetime.combine(day, datetime.min.time(), tzinfo=UTC)
    slot = day.isoformat()
    receipt = tmp_path / "paper-pilot" / "inputs" / f"{slot}.json"
    receipt.parent.mkdir(parents=True)
    receipt.write_text(json.dumps(_demo(slot, at)), encoding="utf-8")
    os.utime(receipt, (at.timestamp(), at.timestamp()))
    assert main(["--data", str(tmp_path), "--slot", slot]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "MISSED"
    assert not (tmp_path / "paper-pilot" / "slots" / slot / "ledger.sqlite3").exists()


def test_empty_head_precondition_and_matching_batch_prefix(tmp_path):
    path = tmp_path / "slots.jsonl"
    first, second = {"slot_key": "one"}, {"slot_key": "two"}
    assert commit_journal_record(path, first, expected_head=None).outcome is CommitOutcome.APPENDED
    assert commit_journal_record(path, second, expected_head=None).outcome is CommitOutcome.STALE_PREDECESSOR
    assert commit_journal_records(path, [first, second], expected_head=None).appended == 1
    assert read_jsonl_records(path)[0] == [first, second]
    assert commit_journal_records(path, [second, first]).outcome is CommitOutcome.CONFLICT_DIFFERENT_PAYLOAD


def test_restart_returns_completed_result_and_refuses_wrong_slot(tmp_path):
    store = tmp_path / "results.json"
    assert JobResults(store).deliver("one", lambda: {"amount": 12})[1]
    assert JobResults(store).deliver("one", lambda: pytest.fail("ran again")) == ({"amount": 12}, False)
    outcome = await_required_input(slot_key="one", cutoff=AT + timedelta(minutes=5), clock=lambda: AT,
                                   poll=lambda: InputReceipt("two", AT, "receipt"))
    assert outcome.state is SlotState.BLOCKED and outcome.reason == "RECEIPT_SLOT_MISMATCH"


def test_in_transit_assets_count_in_marked_nav_only():
    holdings = {"USDT": Holding("USDT", QUOTE, 0, 0, QUOTE.quanta(Decimal(200))),
                "BTC": Holding("BTC", BASE, 0, 0, BASE.quanta(Decimal(1)))}
    statement = build_statement(as_of=AT, holdings=holdings, marks={
        "BTC": MarkObservation("BTC", AT, Decimal(110), bid=Decimal(100), bid_depth=Decimal(2)),
    })
    assert statement.nav_marked == 310
    assert statement.nav_liquidation == 0
    assert statement.liquidation_state == "PARTIAL"


def test_checkpoint_only_reclaims_sqlite_log_without_removing_rows(tmp_path, capsys):
    path = tmp_path / "market.db"
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        db.execute("CREATE TABLE books (price TEXT)")
        db.execute("INSERT INTO books VALUES ('100.02000000')")
        assert _checkpoint_wal(path) == 0
        outcome = json.loads(capsys.readouterr().out)
        assert outcome["wal_bytes_before"] > 0 and outcome["wal_bytes_after"] == 0
        assert db.execute("SELECT price FROM books").fetchall() == [("100.02000000",)]
