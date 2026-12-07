"""C1: the pilot charges its taker fee in the asset its venue contract says it debits.

The disagreement this pins: `domain/venue_contracts.py` declares the Wallex spot schedule with
`fee_in_received_asset=True` — the base is debited on a BUY, the quote on a SELL — while
`commands/paper_pilot.py` hardcoded `fee_mode="quote"`, priced the fee on the quote notional and
declared `SpotFill(..., QUOTE, fee)`, so a Wallex BUY took its fee out of the wrong asset. The
vocabulary already existed (`domain/execution/feasibility.py`: `fee_mode in {"quote", "received",
"third_asset"}`, with the `"received"` branch for a BUY); the pilot now resolves the mode from the
contract and reconciles each asset against that asset's own expense.

The follow-up those tests then exposed: a base-asset fee makes `statement["posted_fees_quote"]`
*under*-report the cost of the receipt, because that field is (and stays) the quote `EXPENSE_FEE`
total. `result["fees"]` (`_fee_valuation`) now reports the base legs next to it and one quote total
that values them at the receipt's own mark, rounded **up** to the quote quantum. The tests below pin
both numbers, both the exact case and one where the ceiling actually bites.
"""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from decimal import Decimal

from gym.commands.paper_pilot import _demo, run_receipt
from gym.domain.venue_contracts import venue_fee_mode, wallex_l1_fee_schedule

AT = datetime(2026, 12, 4, tzinfo=UTC)
SLOT = "2026-12-04"


def ledger_fees(root) -> dict:
    """Fees the journal posted, per asset. They are never summed across assets: base != quote."""
    with closing(sqlite3.connect(root / "ledger.sqlite3")) as con:
        rows = con.execute(
            "SELECT asset, coalesce(sum(cast(delta_quanta as integer)), 0) FROM ledger_postings"
            " WHERE account_class='EXPENSE_FEE' GROUP BY asset ORDER BY asset").fetchall()
    return dict(rows)


def units_of(statement, asset):
    (line,) = [line for line in statement["lines"] if line["asset"] == asset]
    return Decimal(line["units"])


def test_the_venue_contract_decides_the_fee_mode():
    """Read from the declared schedule; an undeclared venue keeps the conservative quote default."""
    assert wallex_l1_fee_schedule("USDT").fee_in_received_asset is True, "the contract being honoured"
    assert venue_fee_mode("wallex") == "received"
    assert venue_fee_mode("WALLEX") == "received"
    assert venue_fee_mode("nobitex") == "quote", "no schedule declared here, so no claim is made"
    assert venue_fee_mode("") == "quote"


def test_a_wallex_buy_charges_its_fee_in_base(tmp_path):
    """A BUY's fee is a base amount, so the cash it spends is the notional only."""
    result = run_receipt(tmp_path, _demo(SLOT, AT), AT)
    buy, sell = result["orders"]

    # Two halves of one BTC, ceilinged per fill: ceil(1e8 * 0.001) each.
    assert buy["fee_asset"] == "BTC"
    assert buy["fee_base_quanta"] == 200_000 and buy["fee_quote_quanta"] == 0
    # The same contract debits a SELL in quote, and that is unchanged.
    assert sell["fee_asset"] == "USDT"
    assert sell["fee_quote_quanta"] == 110_000 and sell["fee_base_quanta"] == 0
    assert ledger_fees(tmp_path) == {"BTC": 200_000, "USDT": 110_000}

    statement = result["statement"]
    assert Decimal(statement["cash_quote"]) == Decimal("909.89"), "1000 - 200 + 110 - 0.11 in quote"
    assert units_of(statement, "BTC") == Decimal("0.998"), "2 bought - 1 sold - the 0.002 base fee"
    assert Decimal(statement["nav_marked"]) == Decimal("1019.67")
    assert Decimal(statement["posted_fees_quote"]) == Decimal("0.11"), \
        "posted_fees_quote is quote-only: the base fee is reported as fee_base_quanta, not here"

    # The same receipt, reported honestly: the base leg in its own units and one quote total.
    fees = result["fees"]
    assert Decimal(fees["posted_fees_quote"]) == Decimal(statement["posted_fees_quote"]) == Decimal("0.11"), \
        "the fee block repeats the statement's own quote figure instead of re-deriving it"
    assert fees["posted_fees_base_quanta"] == 200_000 and fees["posted_fees_base_asset"] == "BTC"
    assert fees["posted_fees_base_quote_quanta"] == 220_000, "0.002 BTC at the 110 mark = 0.22 USDT"
    assert Decimal(fees["posted_fees_total_quote"]) == Decimal("0.33"), "0.11 quote + 0.22 base"
    assert Decimal(fees["valuation_mark_quote"]) == Decimal("110")
    assert "ceil_to_quote_quantum" in fees["valuation_rule"], "the rounding rule travels with the number"


def test_the_quote_total_rounds_the_base_fee_up_to_the_quote_quantum(tmp_path):
    """The one number that needs a rule: 0.002 BTC is not always a whole USDT quantum at the mark.

    At mark 110 the product is exactly 0.22, so the rule is invisible; at 110.0000001 it is
    220000.0002 quote quanta, and the pilot reports 220001. Up, never down: fees here are already
    ceilinged to the debited asset's quantum per fill, so a cost figure must not come out below what
    the ledger posted. The overshoot cannot exceed one quote quantum (0.000001 USDT).
    """
    result = run_receipt(tmp_path, {**_demo(SLOT, AT), "mark": "110.0000001"}, AT)

    fees = result["fees"]
    assert fees["posted_fees_base_quanta"] == 200_000
    assert fees["posted_fees_base_quote_quanta"] == 220_001, "220000.0002 quanta, ceilinged"
    assert Decimal(fees["posted_fees_total_quote"]) == Decimal("0.330001"), "0.11 + 0.220001"
    exact = Decimal(fees["posted_fees_quote"]) + Decimal(fees["posted_fees_base_quanta"]).scaleb(-8) \
        * Decimal("110.0000001")
    assert exact <= Decimal(fees["posted_fees_total_quote"]) < exact + Decimal("0.000001"), \
        "the ceiling never understates, and it overstates by less than one quote quantum"
    assert ledger_fees(tmp_path) == {"BTC": 200_000, "USDT": 110_000}, \
        "valuation adds no posting: the ledger still holds each fee in its own asset"


def test_a_venue_without_a_declared_schedule_charges_in_quote(tmp_path):
    """bybit/nobitex declare no schedule in venue_contracts, so the previous arithmetic stands."""
    payload = {**_demo(SLOT, AT), "venue": "nobitex", "instrument": "nobitex:BTCUSDT"}
    result = run_receipt(tmp_path, payload, AT)

    assert [row["fee_asset"] for row in result["orders"]] == ["USDT", "USDT"]
    assert [row["fee_base_quanta"] for row in result["orders"]] == [0, 0]
    assert ledger_fees(tmp_path) == {"USDT": 310_000}

    statement = result["statement"]
    assert Decimal(statement["cash_quote"]) == Decimal("909.69")
    assert units_of(statement, "BTC") == Decimal("1")
    assert Decimal(statement["nav_marked"]) == Decimal("1019.69")
    assert Decimal(statement["posted_fees_quote"]) == Decimal("0.31")
    # No base leg exists here, so the complete total collapses onto the statement's quote figure.
    fees = result["fees"]
    assert fees["posted_fees_base_quanta"] == 0 and fees["posted_fees_base_quote_quanta"] == 0
    assert Decimal(fees["posted_fees_total_quote"]) == Decimal("0.31") == \
        Decimal(statement["posted_fees_quote"])


def test_reconciliation_is_per_asset_and_exact(tmp_path):
    """Each asset's reported fee is compared with that asset's own expense, never with a mixed sum."""
    result = run_receipt(tmp_path, _demo(SLOT, AT), AT)
    posted = ledger_fees(tmp_path)

    assert result["status"] == "RECONCILED"
    assert sum(row["fee_quote_quanta"] for row in result["orders"]) == posted.get("USDT", 0)
    assert sum(row["fee_base_quanta"] for row in result["orders"]) == posted.get("BTC", 0)
    assert posted["BTC"] != posted["USDT"], "the two units are not interchangeable"
    # Valuation is reported, never posted: the fee block agrees with both assets' own expense and
    # adds nothing to the journal, so the per-asset identity above stays exact.
    fees = result["fees"]
    assert Decimal(fees["posted_fees_quote"]) == Decimal("0.11")
    assert fees["posted_fees_base_quanta"] == posted.get("BTC", 0) == 200_000
    assert Decimal(fees["posted_fees_total_quote"]) == \
        Decimal(fees["posted_fees_quote"]) + Decimal(fees["posted_fees_base_quote_quanta"]).scaleb(-6)


def test_a_zero_fee_rate_leaves_balances_unchanged(tmp_path):
    """No rate, no fee, and no asset is debited for one."""
    result = run_receipt(tmp_path, {**_demo(SLOT, AT), "taker_fee_rate": "0"}, AT)

    assert [row["fee_quanta"] for row in result["orders"]] == [0, 0]
    assert [row["fee_asset"] for row in result["orders"]] == ["BTC", "USDT"], \
        "the denomination still holds; there is simply nothing to debit"
    assert [row["fee_base_quanta"] for row in result["orders"]] == [0, 0]
    assert ledger_fees(tmp_path) == {}

    statement = result["statement"]
    assert Decimal(statement["cash_quote"]) == Decimal("910"), "the notional alone: 1000 - 200 + 110"
    assert units_of(statement, "BTC") == Decimal("1")
    assert Decimal(statement["nav_marked"]) == Decimal("1020")
    assert Decimal(statement["posted_fees_quote"]) == Decimal("0")
    assert result["fees"]["posted_fees_base_quanta"] == 0
    assert Decimal(result["fees"]["posted_fees_total_quote"]) == Decimal("0"), \
        "nothing was charged, so nothing is valued"
