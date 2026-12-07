"""The desk reports the complete posted fee, never the quote leg passed off as the whole cost.

`commands.paper_pilot.run_receipt` charges a Wallex BUY taker fee in the received (base) asset, so
`statement["posted_fees_quote"]` is only the quote `EXPENSE_FEE` leg. The receipt therefore returns
an additive `fees` block beside the statement, whose `posted_fees_total_quote` is the quote leg plus
the base leg valued at the receipt's mark. The desk projection read the quote field alone, which made
a base-asset fee invisible on that surface.

These tests pin the two readings: a slot that carries the block surfaces the complete total and the
base component it was built from, and a legacy slot without the block still surfaces the quote figure
while being labelled quote-only instead of being reported as a complete cost. Neither reading may move
any other projection field. Slot payloads are the real ones `run_receipt` produces from the `_demo`
pilot fixture, so no storage format is invented here.
"""

from datetime import UTC, datetime
from decimal import Decimal

from gym.commands.paper_pilot import _demo, run_receipt
from gym.services.trading.desk_projections import (
    FEE_TOTAL_COMPLETE,
    FEE_TOTAL_QUOTE_ONLY,
    build_live_operations_projection,
)

AT = datetime(2026, 12, 4, tzinfo=UTC)
SLOT = AT.date().isoformat()
OBTAINED_AT = "2026-12-04T00:00:05+00:00"
FEE_FIELDS = frozenset({
    "posted_fees_quote",
    "posted_fees_total_quote",
    "posted_fees_total_scope",
    "posted_fees_total_reason",
    "posted_fees_base_quanta",
    "posted_fees_base_asset",
    "posted_fees_base_quote_quanta",
    "posted_fees_valuation_mark_quote",
    "posted_fees_valuation_rule",
})


def slot(tmp_path, name="slot"):
    """One slot payload exactly as `run_receipt` builds it, and the same slot as an older one."""
    record = run_receipt(tmp_path / name, _demo(SLOT, AT), AT)
    assert record["status"] == "RECONCILED"
    return record


def legacy(record):
    """A slot written before the receipt carried the additive `fees` block."""
    older = {key: value for key, value in record.items() if key != "fees"}
    assert "fees" not in older and "fees" in record
    return older


def project(record, fees=None):
    """What the desk does with a stored slot: the published statement plus the receipt's fees block."""
    return build_live_operations_projection(
        generation=record["generation"],
        statement=record["statement"],
        facts_obtained_at=OBTAINED_AT,
        fees=fees,
    )


def other_fields(projection):
    """Everything the fee change is not allowed to touch."""
    block = {key: value for key, value in projection["statement"].items() if key not in FEE_FIELDS}
    return {**projection, "statement": block}


def test_a_slot_with_the_fees_block_surfaces_the_complete_total_and_its_base_component(tmp_path):
    record = slot(tmp_path)
    fees = record["fees"]
    block = project(record, fees=fees)["statement"]

    # Before: the quote leg alone, which is all this surface used to report.
    quote_leg = record["statement"]["posted_fees_quote"]
    assert block["posted_fees_quote"] == quote_leg
    assert Decimal(quote_leg) == Decimal("0.11")
    # After: the complete cost the receipt reconciled, not a replacement for the quote leg.
    assert block["posted_fees_total_quote"] == fees["posted_fees_total_quote"]
    assert Decimal(block["posted_fees_total_quote"]) == Decimal("0.33")
    assert block["posted_fees_total_scope"] == FEE_TOTAL_COMPLETE
    assert block["posted_fees_total_reason"] is None

    # The base leg is carried so the desk can show why the total exceeds the quote leg.
    assert block["posted_fees_base_quanta"] == fees["posted_fees_base_quanta"] == 200_000
    assert block["posted_fees_base_asset"] == fees["posted_fees_base_asset"] == "BTC"
    assert block["posted_fees_base_quote_quanta"] == fees["posted_fees_base_quote_quanta"]
    assert block["posted_fees_valuation_mark_quote"] == fees["valuation_mark_quote"]
    assert block["posted_fees_valuation_rule"] == fees["valuation_rule"]
    assert Decimal(block["posted_fees_total_quote"]) == (
        Decimal(block["posted_fees_quote"])
        + Decimal(block["posted_fees_base_quote_quanta"]).scaleb(-6)
    ), "a base-asset fee is never silently substituted for, or added to, the quote leg"


def test_a_legacy_slot_surfaces_the_quote_figure_and_is_marked_quote_only(tmp_path):
    record = slot(tmp_path)
    block = project(legacy(record))["statement"]

    # The quote leg keeps exactly the meaning it always had; it is not replaced by a total.
    assert Decimal(block["posted_fees_quote"]) == Decimal("0.11")
    assert block["posted_fees_total_quote"] == block["posted_fees_quote"], "there is no base leg to add"
    assert Decimal(block["posted_fees_total_quote"]) == Decimal("0.11")
    # Marked quote-only, so an older slot is never read as a complete cost.
    assert block["posted_fees_total_scope"] == FEE_TOTAL_QUOTE_ONLY
    assert block["posted_fees_total_scope"] != FEE_TOTAL_COMPLETE
    assert "quote leg only" in block["posted_fees_total_reason"]

    # Nothing is invented for the component the slot never stored.
    assert block["posted_fees_base_quanta"] is None
    assert block["posted_fees_base_asset"] is None
    assert block["posted_fees_base_quote_quanta"] is None
    assert block["posted_fees_valuation_mark_quote"] is None
    assert block["posted_fees_valuation_rule"] is None


def test_no_other_projection_field_changes_for_either_slot(tmp_path):
    record = slot(tmp_path)
    older = legacy(record)
    complete = project(record, fees=record["fees"])
    quote_only = project(record)
    legacy_only = project(older)

    assert other_fields(complete) == other_fields(quote_only) == other_fields(legacy_only)
    assert set(complete) == set(quote_only) == set(legacy_only), "no projection field appears or vanishes"
    assert complete["statement"]["posted_fees_total_quote"] != quote_only["statement"]["posted_fees_total_quote"], \
        "the two readings differ only in the fee total they are allowed to report"
    for projection in (complete, quote_only, legacy_only):
        assert projection["state"] == "LIVE"
        assert projection["statement"]["reconciliation_state"] == "RECONCILED"
        assert projection["statement"]["nav_marked"] == record["statement"]["nav_marked"]
        assert projection["statement"]["as_of"] == record["statement"]["as_of"]
        assert projection["generation_published_at"] == record["generation"]["as_of"]
        assert projection["missing_market_count"] == 0
        assert set(projection["statement"]) == set(quote_only["statement"])


def test_the_desk_route_forwards_the_fee_block(tmp_path):
    """The projection alone is not enough: `_paper_operations` must pass `fees` through or the total is unreachable."""
    import json

    from gym.api.desk import _paper_operations

    result = run_receipt(tmp_path / "pilot", _demo(SLOT, AT), AT)
    cohort = tmp_path / "x" / "paper-pilot-demo"
    cohort.mkdir(parents=True)
    (cohort / "latest.json").write_text(json.dumps({
        "slot": result["slot"], "status": "RECONCILED",
        "generation": result["generation"], "statement": result["statement"], "fees": result["fees"],
    }), encoding="utf-8")
    runs = tmp_path / "x" / "demo" / "runs"
    runs.mkdir(parents=True)

    projection = _paper_operations(runs)

    statement = projection["statement"]
    assert statement["posted_fees_total_scope"] == FEE_TOTAL_COMPLETE
    assert Decimal(statement["posted_fees_total_quote"]) == Decimal(result["fees"]["posted_fees_total_quote"])
    assert statement["posted_fees_base_asset"] == "BTC"
