"""A carried slot opens from the previous slot's committed book -- or refuses by name.

`run_receipt` used to seed every slot with `opening_cash` and zero base units, so a held book was
never carried across days and the producer could not emit a SELL. Carrying is opt-in: `--carry-from`
(or a `carry` block in the receipt) names the slot whose *settled* book this one opens with, read
from that slot's committed result and ledger. These tests pin the carried book, the SELL it makes
possible, every named refusal, and that nothing moves without the flag.

Everything runs in `tmp_path`; no test writes outside it.
"""

import json
from datetime import UTC, datetime
from decimal import Decimal

from gym.adapters.persistence.financial_store import FinancialStore
from gym.commands.paper_pilot import (
    CARRY_RESULT_ABSENT,
    CARRY_SLOT_NOT_ADJACENT,
    REFUSED,
    _demo,
    main,
    run_receipt,
    store_slot_result,
)

SLOT1 = "2026-12-04"
SLOT2 = "2026-12-05"
AT1 = datetime(2026, 12, 4, tzinfo=UTC)
AT2 = datetime(2026, 12, 5, tzinfo=UTC)
COHORT = "paper-pilot"

#: The flat result of `_demo(SLOT1, AT1)`, measured on the code before the carry option existed. A
#: slot that names no carried book must still produce exactly this dict -- every key, every string.
MEASURED_FLAT = {
    "fees": {
        "posted_fees_base_asset": "BTC",
        "posted_fees_base_quanta": 200000,
        "posted_fees_base_quote_quanta": 220000,
        "posted_fees_quote": "0.110000",
        "posted_fees_total_quote": "0.330000",
        "valuation_mark_quote": "110",
        "valuation_rule": "posted_fees_total_quote = posted_fees_quote + "
                          "ceil_to_quote_quantum(posted_fees_base_quanta / "
                          "10**BASE.atomic_exponent * mark)",
    },
    "fill_policy_sha256": "dbe45a14f2fcbeaa3c4c9e69a82c54fdea3dea45f58654c692b39fbe886ac4c5",
    "frame_id": "19414145a3c952760a900788ac23522b7210523554762ee24a95474f8d118a25",
    "generation": {
        "as_of": "2026-12-04T00:00:00+00:00",
        "books": {"BTCUSDT": {"ask": None, "bid": "108", "qualified": True}},
        "fill_policy": {"max_quote_age_s": 120, "partial_fill": "SPLIT_TWO_HALVES",
                        "scenario": "DETERMINISTIC_FIXTURE"},
        "fill_policy_sha256": "dbe45a14f2fcbeaa3c4c9e69a82c54fdea3dea45f58654c692b39fbe886ac4c5",
        "owner": "PAPER",
        "source": "PILOT_RECEIPT",
    },
    "input_identity": {
        "configuration_hash": None,
        "configuration_hash_key": None,
        "cutoff": None,
        "cutoff_key": None,
        "engine_digest": None,
        "engine_digest_key": None,
        "observed_at": "2026-12-04T00:00:00+00:00",
        "received_at": "2026-12-04T00:00:00+00:00",
        "state": "ABSENT",
    },
    "orders": [
        {
            "fee_asset": "BTC",
            "fee_base_quanta": 200000,
            "fee_quanta": 200000,
            "fee_quote_quanta": 0,
            "filled_quanta": 200000000,
            "fills": 2,
            "order_id": "19414145a3c952760a900788ac23522b7210523554762ee24a95474f8d118a25:0",
            "requested_quanta": 300000000,
            "side": "BUY",
            "status": "SETTLED",
            "unfilled_quanta": 100000000,
        },
        {
            "fee_asset": "USDT",
            "fee_base_quanta": 0,
            "fee_quanta": 110000,
            "fee_quote_quanta": 110000,
            "filled_quanta": 100000000,
            "fills": 2,
            "order_id": "19414145a3c952760a900788ac23522b7210523554762ee24a95474f8d118a25:1",
            "requested_quanta": 100000000,
            "side": "SELL",
            "status": "SETTLED",
            "unfilled_quanta": 0,
        },
    ],
    "quote_age_seconds": 0.0,
    "slot": SLOT1,
    "statement": {
        "as_of": "2026-12-04T00:00:00+00:00",
        "cash_quote": "909.890000",
        "drawdown_state": "EVALUABLE",
        "lines": [
            {
                "asset": "BTC",
                "liquidation_value_quote": "107.67621600000",
                "mark_age_seconds": 0.0,
                "mark_price": "110",
                "mark_quality": "LAST_TRADE",
                "marked_value_quote": "109.78000000",
                "units": "0.99800000",
            },
        ],
        "liquidation_state": "COMPLETE",
        "nav_liquidation": "1017.56621600000",
        "nav_marked": "1019.67000000",
        "nav_state": "COMPLETE",
        "posted_fees_quote": "0.110000",
        "quote_asset": "USDT",
        "reconciliation_state": "RECONCILED",
        "residual_quote": "0.000000",
        "schema": "portfolio-statement/1",
        "stale_assets": [],
        "unpriced_assets": [],
    },
    "status": "RECONCILED",
}


def settled_slot(data, slot=SLOT1, at=AT1, payload=None, **kwargs):
    """One reconciled slot, committed to exactly where `main` commits it: `<slots>/<slot>/`."""
    root = data / COHORT / "slots" / slot
    result = run_receipt(root, _demo(slot, at) if payload is None else payload, at, **kwargs)
    assert result["status"] == "RECONCILED"
    assert result["statement"]["reconciliation_state"] == "RECONCILED"
    store_slot_result(root, slot, result)
    return root, result


def test_slot_two_opens_from_the_book_slot_one_settled_to(tmp_path):
    """(a) The carried slot starts with slot 1's ending units and cash, not the flat opening."""
    first_root, first = settled_slot(tmp_path)
    second_root = tmp_path / COHORT / "slots" / SLOT2

    second = run_receipt(second_root, _demo(SLOT2, AT2), AT2, carry_from=SLOT1)

    assert second["status"] == "RECONCILED"
    assert second["statement"]["reconciliation_state"] == "RECONCILED"
    carry = second["carry"]
    # Which slot was carried, from where, and the opening book it produced.
    assert carry["from_slot"] == SLOT1
    assert carry["source"] == "PREVIOUS_SLOT_DURABLE_RECORD"
    assert carry["record"] == str(first_root / "result.json")
    assert carry["ledger"] == str(first_root / "ledger.sqlite3")
    assert carry["result_status"] == "RECONCILED"
    # Slot 1 ended with 0.998 BTC and 909.89 USDT (its own statement); that is the opening book.
    assert first["statement"]["lines"][0]["units"] == "0.99800000"
    assert first["statement"]["cash_quote"] == "909.890000"
    assert carry["opening_book"] == {"BTC": "0.99800000", "USDT": "909.890000"}
    assert carry["opening_quanta"] == {"BTC": 99_800_000, "USDT": 909_890_000}
    # `_demo`'s flat seed is recorded but never posted: the ledger opened with the carried cash.
    assert carry["payload_opening_cash_not_used"] == "1000"
    # The demo receipt itself trades the carried book: +2 BTC bought, -1 BTC sold, from 0.998.
    assert [row["status"] for row in second["orders"]] == ["SETTLED", "SETTLED"]
    assert second["statement"]["cash_quote"] == "819.780000"
    assert second["statement"]["lines"][0]["units"] == "1.99600000"
    assert Decimal(second["statement"]["nav_marked"]) == Decimal("1039.34000000")
    # Reconciliation is exactly as strict as on a flat slot.
    receipt = FinancialStore(second_root / "ledger.sqlite3").verify()
    assert receipt.seq > 0
    assert second["statement"]["residual_quote"] == "0.000000"


def test_a_carried_slot_sells_when_the_forecast_asks_for_less_than_the_book(tmp_path):
    """(b) A SELL against a carried book settles; the same receipt flat cannot fill at all."""
    settled_slot(tmp_path)
    sell = [{"side": "SELL", "bid": "110", "ask": "110.01", "quantity": "0.5",
             "bid_qty": "1", "ask_qty": "1"}]
    second_root = tmp_path / COHORT / "slots" / SLOT2

    carried = run_receipt(second_root, {**_demo(SLOT2, AT2), "orders": sell}, AT2, carry_from=SLOT1)

    settled, = carried["orders"]
    assert (settled["side"], settled["status"]) == ("SELL", "SETTLED")
    assert settled["filled_quanta"] == 50_000_000
    assert settled["unfilled_quanta"] == 0 and settled["fills"] == 2
    assert settled["fee_asset"] == "USDT" and settled["fee_quote_quanta"] == 55_000
    # 909.89 + 0.5 * 110 - 0.055 fee = 964.835 USDT; 0.998 - 0.5 = 0.498 BTC.
    assert carried["statement"]["cash_quote"] == "964.835000"
    assert carried["statement"]["lines"][0]["units"] == "0.49800000"
    assert carried["statement"]["reconciliation_state"] == "RECONCILED"
    assert Decimal(carried["statement"]["posted_fees_quote"]) == Decimal("0.055000")
    assert FinancialStore(second_root / "ledger.sqlite3").verify().seq > 0

    # The same SELL on a flat slot is refused by the feasibility envelope: nothing is held, which is
    # exactly the case that could not happen before a book could be carried.
    flat = run_receipt(tmp_path / COHORT / "slots" / "2026-12-06",
                       {**_demo("2026-12-06", datetime(2026, 12, 6, tzinfo=UTC)), "orders": sell},
                       datetime(2026, 12, 6, tzinfo=UTC))
    rejected, = flat["orders"]
    assert (rejected["side"], rejected["status"]) == ("SELL", "BELOW_MIN_LOT_OR_NOTIONAL")
    assert rejected["filled_quanta"] == 0
    assert flat["statement"]["cash_quote"] == "1000.000000"


def accepted_receipt(data, *, slot=SLOT2, at=AT2):
    """Freeze a receipt where `main` looks for one, so only the carry decision is under test."""
    root = data / COHORT / "slots" / slot
    root.mkdir(parents=True, exist_ok=True)
    (root / "accepted.json").write_text(
        json.dumps({"payload": _demo(slot, at), "received_at": at.isoformat()}), encoding="utf-8")
    return root


def test_carry_from_a_slot_with_no_committed_result_is_refused_by_name(tmp_path, capsys):
    """(c) An adjacent slot that was never committed is refused, and nothing is posted."""
    root = accepted_receipt(tmp_path)

    assert main(["--data", str(tmp_path), "--slot", SLOT2, "--carry-from", SLOT1]) == 1
    refused = json.loads(capsys.readouterr().out)

    assert refused["status"] == REFUSED
    assert refused["reason"] == CARRY_RESULT_ABSENT
    assert refused["carry_from"] == SLOT1
    assert refused["ledger_effect"] == "NONE"
    assert "holds no committed result" in refused["detail"]
    # No ledger effect at all, and the named refusal is the slot's durable result.
    assert not (root / "ledger.sqlite3").exists()
    stored = json.loads((root / "result.json").read_text(encoding="utf-8"))
    assert stored[SLOT2] == refused


def test_carry_from_a_committed_but_non_adjacent_slot_is_refused_by_name(tmp_path, capsys):
    """(c) A committed, reconciled slot that is not the one immediately before is also refused."""
    settled_slot(tmp_path, slot="2026-12-03", at=datetime(2026, 12, 3, tzinfo=UTC))
    root = accepted_receipt(tmp_path)

    assert main(["--data", str(tmp_path), "--slot", SLOT2, "--carry-from", "2026-12-03"]) == 1
    refused = json.loads(capsys.readouterr().out)

    assert refused["status"] == REFUSED
    assert refused["reason"] == CARRY_SLOT_NOT_ADJACENT
    assert refused["ledger_effect"] == "NONE"
    assert "immediately before" in refused["detail"]
    assert not (root / "ledger.sqlite3").exists()


def test_without_the_flag_a_slot_is_exactly_what_it_was_before(tmp_path):
    """(d) No carried book is named: the slot computes the measured flat result, key for key."""
    _, result = settled_slot(tmp_path)

    assert result == MEASURED_FLAT
    assert "carry" not in result

    # Even with a committed previous slot sitting on disk, an un-flagged slot stays flat: carrying is
    # an explicit decision, not something a neighbour's presence can switch on. It re-opens the
    # payload's own `opening_cash` and reaches the same flat book, not the carried one.
    flat = run_receipt(tmp_path / COHORT / "slots" / SLOT2, _demo(SLOT2, AT2), AT2)
    assert "carry" not in flat
    assert flat["statement"]["cash_quote"] == MEASURED_FLAT["statement"]["cash_quote"]
    assert flat["statement"]["nav_marked"] == MEASURED_FLAT["statement"]["nav_marked"]
    assert flat["statement"]["lines"] == MEASURED_FLAT["statement"]["lines"]


def test_a_receipt_that_declares_its_carried_book_is_opened_from_it(tmp_path):
    """The payload's own `carry` block is the explicit decision; a disagreement is refused."""
    _, first = settled_slot(tmp_path)
    declared = {**_demo(SLOT2, AT2), "carry": {"from_slot": SLOT1, "opening_book":
                                               {"BTC": "0.99800000", "USDT": "909.890000"}}}

    carried = run_receipt(tmp_path / COHORT / "slots" / SLOT2, declared, AT2)

    assert carried["status"] == "RECONCILED"
    assert carried["carry"]["from_slot"] == SLOT1
    assert carried["carry"]["opening_quanta"] == {"BTC": 99_800_000, "USDT": 909_890_000}
    assert first["statement"]["cash_quote"] == carried["carry"]["opening_book"]["USDT"]

    # The receipt was sized against the book of 2026-12-04 while this run names 2026-12-05: the slot
    # would not open with the book it was sized against, so it is refused rather than reconciled.
    mismatched = run_receipt(tmp_path / COHORT / "slots" / SLOT2, declared, AT2, carry_from=SLOT2)
    assert mismatched["status"] == REFUSED
    assert mismatched["reason"] == "CARRY_DECLARATION_MISMATCH"
    assert mismatched["ledger_effect"] == "NONE"
    assert mismatched["carry_from"] == SLOT2
    assert "2026-12-04" in mismatched["detail"]
