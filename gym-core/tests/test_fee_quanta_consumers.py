"""Every consumer of a receipt's fee quanta, pinned against a mixed-asset receipt.

On a Wallex BUY the pilot charges its taker fee in the RECEIVED (base) asset, so an order row's
`fee_quanta` is in that row's own `fee_asset` units. `fee_quote_quanta` and `fee_base_quanta` spell
the split, and the receipt's `fees` block carries one complete figure, `posted_fees_total_quote`,
built from the recorded `valuation_mark_quote`. A reader that sums `fee_quanta` across orders and
calls the total quote is adding BTC quanta to USDT quanta: the demo receipt really charges 0.002 BTC
and 0.11 USDT, so that sum (0.31 read as quote) understates the complete 0.33 by 0.02 USDT.

These tests pin what each surface must report — the desk projection, the desk route that forwards
the stored slot, and the statement the receipt itself publishes — plus the two cases where the old
and the new reading coincide (a single-asset receipt and a zero-fee receipt), where nothing may move.
Payloads are the ones `run_receipt` really produces from the `_demo` fixture.
"""

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gym.api.desk import _paper_operations
from gym.commands.paper_pilot import _demo, run_receipt
from gym.domain.execution.fill_policy import EXECUTABLE_BID_ASK, FillPolicy
from gym.services.trading.desk_projections import (
    FEE_TOTAL_COMPLETE,
    FEE_TOTAL_QUOTE_ONLY,
    build_live_operations_projection,
)

AT = datetime(2026, 12, 4, tzinfo=UTC)
SLOT = AT.date().isoformat()
MARK = Decimal("110")
QUANTUM = Decimal("0.000001")  # one USDT quantum
BASE_QUANTUM = Decimal("0.00000001")  # one BTC quantum


def receipt(root, venue=None):
    """One slot exactly as `run_receipt` builds it; `venue` selects the fee denomination."""
    payload = _demo(SLOT, AT) if venue is None else {**_demo(SLOT, AT), "venue": venue}
    record = run_receipt(root, payload, AT)
    assert record["status"] == "RECONCILED"
    return record


def legacy(record):
    """The same slot as written before the receipt carried the additive `fees` block."""
    older = {key: value for key, value in record.items() if key != "fees"}
    assert "fees" in record and "fees" not in older
    return older


def project(record, fees=None):
    return build_live_operations_projection(
        generation=record["generation"],
        statement=record["statement"],
        facts_obtained_at="2026-12-04T00:00:05+00:00",
        fees=fees,
    )


def publish(tmp_path, record, *, with_fees=True):
    """Write a stored slot the way the pilot publishes it, then read it back through the desk route."""
    cohort = tmp_path / "data" / "paper-pilot-demo"
    cohort.mkdir(parents=True, exist_ok=True)
    stored = {**record, "status": "RECONCILED"}
    if not with_fees:
        stored.pop("fees", None)
    (cohort / "latest.json").write_text(json.dumps(stored), encoding="utf-8")
    runs = tmp_path / "data" / "demo" / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    return _paper_operations(runs)


def quotes(quanta):
    """One asset-local quanta figure in its own units — never applied to another asset's figure."""
    return Decimal(quanta) * QUANTUM


def raw_total(record):
    """The wrong reading: every order's `fee_quanta` added together as if one unit meant quote."""
    return Decimal(sum(row["fee_quanta"] for row in record["orders"])) * QUANTUM


def test_the_mixed_asset_receipt_splits_its_fees_per_asset(tmp_path):
    record = receipt(tmp_path / "pilot")
    buy, sell = record["orders"]

    assert [buy["fee_asset"], sell["fee_asset"]] == ["BTC", "USDT"]
    assert (buy["fee_quote_quanta"], buy["fee_base_quanta"]) == (0, 200_000)
    assert (sell["fee_quote_quanta"], sell["fee_base_quanta"]) == (110_000, 0)
    # `fee_quanta` is each row's own asset, so the per-asset sums are the only meaningful totals.
    assert sum(row["fee_quote_quanta"] for row in record["orders"]) == 110_000
    assert sum(row["fee_base_quanta"] for row in record["orders"]) == 200_000
    assert Decimal(buy["fee_base_quanta"]) * BASE_QUANTUM == Decimal("0.002")
    assert quotes(sell["fee_quote_quanta"]) == Decimal("0.11")


def test_a_mixed_asset_receipt_is_not_totalled_as_if_every_fee_were_quote(tmp_path):
    """The complete figure and the cross-asset sum are different numbers, and the sum is short."""
    record = receipt(tmp_path / "pilot")
    fees = record["fees"]

    assert Decimal(fees["posted_fees_total_quote"]) == Decimal("0.33")
    assert Decimal(fees["posted_fees_base_quote_quanta"]) * QUANTUM == Decimal("0.22")
    assert raw_total(record) == Decimal("0.31"), "0.002 BTC added to 0.11 USDT as raw quanta"
    assert raw_total(record) != Decimal(fees["posted_fees_total_quote"])
    assert Decimal(fees["posted_fees_total_quote"]) - raw_total(record) == Decimal("0.02")
    # The valuation is the receipt's own mark, not a price this reader invents.
    assert Decimal(fees["valuation_mark_quote"]) == MARK
    assert Decimal(fees["posted_fees_base_quanta"]) * BASE_QUANTUM * MARK == Decimal("0.22")


def test_the_desk_projection_reports_the_complete_total_and_the_per_asset_split(tmp_path):
    record = receipt(tmp_path / "pilot")
    statement = project(record, fees=record["fees"])["statement"]

    assert statement["posted_fees_total_scope"] == FEE_TOTAL_COMPLETE
    assert statement["posted_fees_total_reason"] is None
    assert Decimal(statement["posted_fees_total_quote"]) == Decimal("0.33")
    assert Decimal(statement["posted_fees_quote"]) == Decimal("0.11"), "the quote leg keeps its meaning"
    assert Decimal(statement["posted_fees_total_quote"]) != raw_total(record)
    assert statement["posted_fees_base_quanta"] == 200_000
    assert statement["posted_fees_base_asset"] == "BTC"
    assert Decimal(statement["posted_fees_base_quote_quanta"]) * QUANTUM == Decimal("0.22")
    assert Decimal(statement["posted_fees_valuation_mark_quote"]) == MARK
    assert "ceil_to_quote_quantum" in statement["posted_fees_valuation_rule"]


def test_a_legacy_slot_is_never_upgraded_to_a_complete_total(tmp_path):
    """A slot stored before the block existed reports the quote leg and says so."""
    record = receipt(tmp_path / "pilot")
    statement = project(legacy(record))["statement"]

    assert statement["posted_fees_total_scope"] == FEE_TOTAL_QUOTE_ONLY
    assert "quote leg only" in statement["posted_fees_total_reason"]
    assert Decimal(statement["posted_fees_total_quote"]) == Decimal("0.11")
    # The understatement the label exists to expose: 0.11 reported as the whole cost, not 0.33.
    assert Decimal(record["fees"]["posted_fees_total_quote"]) - Decimal(statement["posted_fees_total_quote"]) == (
        Decimal("0.22")
    )
    for key in ("posted_fees_base_quanta", "posted_fees_base_asset", "posted_fees_base_quote_quanta",
                "posted_fees_valuation_mark_quote", "posted_fees_valuation_rule"):
        assert statement[key] is None, f"{key} must not be invented for a slot that never recorded it"


def test_the_desk_route_forwards_the_stored_fee_block(tmp_path):
    record = receipt(tmp_path / "pilot")
    statement = publish(tmp_path, record)["statement"]

    assert statement["posted_fees_total_scope"] == FEE_TOTAL_COMPLETE
    assert Decimal(statement["posted_fees_total_quote"]) == Decimal("0.33")
    assert statement["posted_fees_base_asset"] == "BTC"


def test_the_desk_route_labels_a_stored_slot_without_the_block_quote_only(tmp_path):
    record = receipt(tmp_path / "pilot")
    statement = publish(tmp_path / "older", record, with_fees=False)["statement"]

    assert statement["posted_fees_total_scope"] == FEE_TOTAL_QUOTE_ONLY
    assert Decimal(statement["posted_fees_total_quote"]) == Decimal("0.11")


def test_a_single_asset_receipt_reads_the_same_before_and_after(tmp_path):
    """Quote-only venue: every fee is quote, so the sum, the quote leg and the total agree."""
    record = receipt(tmp_path / "pilot", venue="nobitex")

    assert [row["fee_asset"] for row in record["orders"]] == ["USDT", "USDT"]
    assert all(row["fee_base_quanta"] == 0 for row in record["orders"])
    assert all(row["fee_quanta"] == row["fee_quote_quanta"] for row in record["orders"])
    per_asset_quotes = quotes(sum(row["fee_quote_quanta"] for row in record["orders"]))
    assert raw_total(record) == per_asset_quotes == Decimal("0.31"), "one unit, so the sum is meaningful"
    assert Decimal(record["statement"]["posted_fees_quote"]) == Decimal("0.31")
    assert Decimal(record["fees"]["posted_fees_total_quote"]) == Decimal("0.31")
    assert record["fees"]["posted_fees_base_quanta"] == 0

    complete = project(record, fees=record["fees"])["statement"]
    quote_only = project(legacy(record))["statement"]
    assert Decimal(complete["posted_fees_total_quote"]) == Decimal("0.31")
    assert Decimal(quote_only["posted_fees_total_quote"]) == Decimal("0.31"), "the old reading was already right"
    assert complete["posted_fees_base_quanta"] == 0, "there is no base leg to value"
    assert quote_only["posted_fees_base_quanta"] is None, "a legacy slot never recorded one"


def test_a_zero_fee_receipt_reads_the_same_before_and_after(tmp_path):
    """A slot whose quotes had expired posts no fee at all, so both readings must report zero."""
    policy = FillPolicy(scenario=EXECUTABLE_BID_ASK, max_quote_age_s=1)
    record = run_receipt(tmp_path / "pilot", _demo(SLOT, AT), AT + timedelta(hours=5), fill_policy=policy)

    assert [row["status"] for row in record["orders"]] == ["EXPIRED", "EXPIRED"]
    assert all(row["fee_quanta"] == row["fee_quote_quanta"] == row["fee_base_quanta"] == 0
               for row in record["orders"])
    assert raw_total(record) == Decimal(0)
    assert Decimal(record["statement"]["posted_fees_quote"]) == Decimal(0)
    assert Decimal(record["fees"]["posted_fees_total_quote"]) == Decimal(0)

    complete = project(record, fees=record["fees"])["statement"]
    quote_only = project(legacy(record))["statement"]
    for statement in (complete, quote_only):
        assert Decimal(statement["posted_fees_total_quote"]) == Decimal(0)
        assert Decimal(statement["posted_fees_total_quote"]) == Decimal(statement["posted_fees_quote"])
    assert complete["posted_fees_base_quanta"] == 0


def test_the_published_statement_stays_quote_only_so_no_reader_may_call_it_complete(tmp_path):
    """`portfolio_statement` is deliberately untouched: it carries the quote leg, never a total."""
    record = receipt(tmp_path / "pilot")
    statement = record["statement"]

    assert Decimal(statement["posted_fees_quote"]) == Decimal("0.11")
    assert "posted_fees_total_quote" not in statement
    assert "posted_fees_base_quanta" not in statement
    # Reading the statement alone under-reports the cost, which is why the total lives in `fees`.
    with pytest.raises(KeyError):
        statement["posted_fees_total_quote"]
    assert Decimal(record["fees"]["posted_fees_total_quote"]) != Decimal(statement["posted_fees_quote"])
