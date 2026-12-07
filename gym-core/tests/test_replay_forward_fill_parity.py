"""C1/C3: one economic input driven through the replay fill and the forward paper fill.

C1's "done when" is that identical fill events give identical cash, holdings, fees and valuation in
replay and forward paper. Only the forward side had that. The replay side
(`promoted_portfolio._simulate_reference_arm` -> `portfolio_engine.HistoricalPortfolioLedger
.rebalance_to_targets`) had never been driven from the same fixture as the forward side
(`commands/paper_pilot.run_receipt` with a declared `FillPolicy`).

One deterministic fixture carries both: a `MarketDB` under `tmp_path` (instruments, 1d and 1h candle
vintages, one `book_top` row) plus a paper receipt whose quote *is* that stored top. The replay path
fills at the daily bar open, capped at one tenth of the recorded 00:00-01:00 volume; the forward path
crosses the ask, capped at the displayed size.

What this harness records, field by field:

| Field            | Verdict                                    | Cause when it differs                        |
|------------------|--------------------------------------------|----------------------------------------------|
| filled quantity  | MATCH (2 units each)                       | two different caps, aligned on purpose here   |
| fill price       | MATCH (100 each)                            | daily open vs crossed ask, aligned here       |
| fee asset        | MATCH (both debit the received asset)      | — closed: the pilot reads its venue contract  |
| fee amount       | MATCH (0.002 BTC each)                     | the same rate on the same quantity            |
| fee in quote     | MATCH (0.2 USDT each)                      | both value the base fee; see the basis below  |
| cash movement    | MATCH (1000 -> 800: the notional only)     | — closed: neither path pays a quote fee       |
| ending holdings  | MATCH (2 - 0.002 = 1.998 BTC)              | — closed: both credit `qty - fee`             |
| ending valuation | MATCH (999.8 each)                         | one mark, so identical inputs give it         |
| unfilled quantity| DIFFERS BY DESIGN (3 units, forward only)  | the replay clamp drops the residual           |
| fill declaration | DIFFERS BY DESIGN                          | forward records scenario + digest; replay none|

The denomination difference this file used to document is **closed**. It was: the replay builds
`HistoricalPortfolioLedger(..., fee_in_received_asset=True)` (`promoted_portfolio.py:189-193`) and so
takes its fee from the base asset, while the pilot posted a quote fee; cash and holdings then
differed by exactly the fee, and only the valuation agreed. `commands/paper_pilot.py` now derives
`fee_mode` from `venue_contracts.venue_fee_mode` exactly as the replay does, so both paths debit the
received asset and the cash and holdings differences are gone, not merely explained.

`statement["posted_fees_quote"]` is still the quote `EXPENSE_FEE` total — here zero, because no fee
is posted in quote — and that is by contract. The complete figure is now
`result["fees"]["posted_fees_total_quote"]`: the quote leg plus the base fee valued at the receipt's
*mark*, ceilinged to the quote quantum. In this fixture that total equals the replay ledger's
`total_fees_quote_equiv` (0.2), because the mark and the replay's fill price are both 100. They are
two declared valuation bases — mark versus fill price — and the fixture makes them the same number on
purpose; with a mark away from the fill price the two totals would separate while the fee *amounts*
still matched. The second half of the file stops aligning the two fill rules so each cap and each
price basis is shown to be its own rule rather than one shared one.

No production seam was added. `run_reference_portfolio_arm` derives its target from the slow sleeves,
so the fill input cannot be pinned through it; this harness calls `_simulate_reference_arm` — the
function that owns the replay fill — with an explicit `target_provider` and the capacity map that
`promoted_portfolio._load_opening_capacity` builds from the fixture's 1h rows.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from decimal import Decimal

from gym.adapters.candle_reader import load_keyed_candles, open_readonly_market_db
from gym.adapters.store import MarketDB
from gym.commands.paper_pilot import run_receipt
from gym.domain.execution.fill_policy import DETERMINISTIC_FIXTURE, FillPolicy
from gym.domain.model import UTC, BookTop
from gym.domain.promoted_strategies import SlowCorePolicy
from gym.domain.strategies.forward_signals import BASE_13_SYMBOLS
from gym.services.trading.portfolio_engine import HistoricalPortfolioLedger
from gym.services.trading.promoted_portfolio import (
    _load_opening_capacity,
    _simulate_reference_arm,
)

SYMBOL = "BTCUSDT"
#: The decision instant of the receipt and the fill instant of the replay: the next daily bar opens now.
DECISION = datetime(2026, 1, 2, tzinfo=UTC)
PRIOR_DAY = DECISION - timedelta(days=1)
SLOT = DECISION.date().isoformat()
WINDOW_DAYS = 5
#: The replay runs a window of daily decisions. Five is the smallest window whose summary expresses a
#: NAV at all: `domain/portfolio_diagnostics.portfolio_metrics` returns a hard-coded `ending_nav` of
#: 1000.0 whenever there are fewer than five dates (`portfolio_diagnostics.py:232-233`), so a
#: one-decision replay would report the opening cash as its ending NAV no matter what it filled.
WIN_TS = [DECISION + timedelta(days=day) for day in range(WINDOW_DAYS)]

OPENING_CASH = Decimal("1000")
MARK = Decimal("100")               # the mark both paths value the book at
BID = Decimal("99")
DAILY_OPEN = Decimal("100")         # replay fills here: the open of the bar starting at DECISION
ASK = Decimal("100")                # forward crosses here
FIRST_HOUR_VOLUME = Decimal("20")   # 00:00-01:00 volume; replay cap = volume / 10 = 2
DISPLAYED = Decimal("2")            # top-of-book size; forward cap = displayed size = 2
REQUESTED = Decimal("5")            # both paths are asked for five units, so both caps bite
TARGET_WEIGHT = 0.5                 # 0.5 * 1000 / 100 = the same five units for the replay path
FEE_RATE = "0.001"

BTC_DECIMALS = 8                    # the pilot's base scale (paper_pilot.BASE)


def _market_db(tmp_path, *, daily_open=DAILY_OPEN, first_hour_volume=FIRST_HOUR_VOLUME,
               ask=ASK, displayed=DISPLAYED):
    """The one store the replay path reads: instruments, 1d/1h vintages and a single stored top."""
    path = tmp_path / "live" / "market.db"
    db = MarketDB(path)
    try:
        db.c.execute(
            "INSERT INTO instruments(instrument_id, venue, symbol, base, quote, kind)"
            " VALUES(?,?,?,?,?,?)", (f"wallex:{SYMBOL}", "wallex", SYMBOL, "BTC", "USDT", "spot"),
        )
        # Six daily bars: the one closing at DECISION (its volume is what makes the symbol tradable),
        # the one opening at DECISION (whose open is the replay's fill price) and four mark-only days.
        db.upsert_candles(SYMBOL, "1d", [
            {"t": PRIOR_DAY + timedelta(days=day), "o": daily_open, "h": daily_open,
             "l": daily_open, "c": daily_open, "v": Decimal("1000")}
            for day in range(WINDOW_DAYS + 1)
        ], fetched_at=PRIOR_DAY)
        # The opening hour of the fill day: this volume alone sets the replay quantity cap.
        db.upsert_candles(SYMBOL, "1h", [
            {"t": DECISION, "o": daily_open, "h": daily_open, "l": daily_open, "c": daily_open,
             "v": first_hour_volume},
        ], fetched_at=DECISION)
        db.add_book_top(BookTop(SYMBOL, DECISION, BID, ask, displayed, displayed, frozenset()), None)
    finally:
        db.c.close()
    return path


def _receipt(*, ask=ASK, displayed=DISPLAYED, requested=REQUESTED, fee_rate=FEE_RATE):
    """The forward input: same symbol, decision time, price, quantity and fee rate as the store."""
    return {
        "slot": SLOT,
        "observed_at": DECISION.isoformat(),
        "symbol": SYMBOL,
        "opening_cash": str(OPENING_CASH),
        "taker_fee_rate": fee_rate,
        "mark": str(MARK),
        "bid": str(BID),
        "bid_qty": str(displayed),
        "orders": [{
            "side": "BUY", "bid": str(BID), "ask": str(ask), "quantity": str(requested),
            "bid_qty": str(displayed), "ask_qty": str(displayed),
        }],
    }


def _replay(db_path, *, fee_rate=FEE_RATE):
    """Drive the replay fill: `_simulate_reference_arm` daily branch -> `rebalance_to_targets`."""
    con = open_readonly_market_db(db_path)
    try:
        # The production capacity rule, read from the fixture: one tenth of each archived opening hour.
        limits = _load_opening_capacity(con, None)
        panel = {symbol: load_keyed_candles(con, symbol, "1d") for symbol in BASE_13_SYMBOLS}
    finally:
        con.close()

    held = {}

    def ledger_factory(*args, **kwargs):
        held["ledger"] = HistoricalPortfolioLedger(*args, **kwargs)
        return held["ledger"]

    arm = _simulate_reference_arm(
        panel, {ts: {SYMBOL: TARGET_WEIGHT} for ts in WIN_TS}, WIN_TS,
        arm_name="REFERENCE_SPOT_V1",
        policy=SlowCorePolicy(leg_fee_rate=float(fee_rate)),
        target_provider=lambda _ts, _current: {SYMBOL: TARGET_WEIGHT},
        starting_cash=OPENING_CASH,
        use_cost_aware_band=False,
        fill_limits=limits,
        ledger_factory=ledger_factory,
        include_nav=True,
    )
    return arm, held["ledger"], limits


def _forward(root, payload):
    return run_receipt(root, payload, DECISION,
                       fill_policy=FillPolicy(scenario=DETERMINISTIC_FIXTURE))


def _posted_fees_quote(root):
    """What the forward account actually posted to EXPENSE_FEE, in quote units."""
    with closing(sqlite3.connect(root / "ledger.sqlite3")) as con:
        (posted,) = con.execute(
            "SELECT coalesce(sum(delta_quanta), 0) FROM ledger_postings"
            " WHERE account_class='EXPENSE_FEE'").fetchone()
    return Decimal(posted).scaleb(-6)


def _units(quanta):
    return Decimal(quanta).scaleb(-BTC_DECIMALS)


def test_the_same_fill_event_gives_the_same_quantity_price_fee_and_valuation(tmp_path):
    payload = _receipt()
    db_path = _market_db(tmp_path)
    arm, ledger, limits = _replay(db_path)
    result = _forward(tmp_path / "forward", payload)

    replay_fill, = ledger.fills
    order, = result["orders"]
    statement = result["statement"]
    (btc_line,) = [line for line in statement["lines"] if line["asset"] == "BTC"]
    filled = _units(order["filled_quanta"])
    fee = Decimal(statement["posted_fees_quote"])
    cash = Decimal(statement["cash_quote"])
    nav = Decimal(statement["nav_marked"])
    # The forward record carries no fill price, so recover it from the account it moved:
    # gross spend = opening cash - ending cash - posted fee.
    forward_price = (OPENING_CASH - cash - fee) / filled

    # The fixture is one input, not two: the receipt quote is the stored top, and the vintages the
    # replay reads are archived for both resolutions before the decision.
    with closing(sqlite3.connect(db_path)) as con:
        assert con.execute("SELECT ask, ask_qty FROM book_top").fetchone() == (str(ASK), str(DISPLAYED))
        assert con.execute(
            "SELECT count(*) FROM candle_vintages WHERE resolution='1d'").fetchone() == (
                WINDOW_DAYS + 1,)
        assert con.execute(
            "SELECT count(*) FROM candle_vintages WHERE resolution='1h'").fetchone() == (1,)
    assert payload["observed_at"] == DECISION.isoformat()

    # --- filled quantity: MATCH, from two caps that are not the same rule ------------------------
    assert limits[DECISION][SYMBOL] == FIRST_HOUR_VOLUME / 10 == Decimal("2"), \
        "replay capacity is one tenth of the recorded 00:00-01:00 volume"
    assert replay_fill.gross_qty == limits[DECISION][SYMBOL], \
        "replay clamps the order at that capacity instead of the requested five units"
    assert filled == DISPLAYED == Decimal("2"), "forward caps at the displayed size"
    assert replay_fill.gross_qty == filled, \
        ("MATCH: two different caps land on 2 in this fixture on purpose; they are still two rules, "
         "which test_the_cap_and_price_rules_diverge shows by pulling them apart")
    assert _units(order["unfilled_quanta"]) == REQUESTED - filled == Decimal("3"), \
        "forward records the quantity both caps discarded"
    assert "unfilled" not in arm and not hasattr(ledger, "unfilled_quanta"), \
        ("DIFFERS BY DESIGN: the replay record has no unfilled quantity at all — "
         "rebalance_to_targets clamps delta_qty to the cap and never reports the residual "
         "(domain/paper_ledger.py is hash-frozen; rebalance_planner.py:254-284 drops it)")

    # --- fill price: MATCH, from two different bases -------------------------------------------
    assert replay_fill.price == DAILY_OPEN == Decimal("100"), \
        "replay fills at the open of the daily bar that starts at the decision"
    assert Decimal(payload["orders"][0]["ask"]) == ASK
    assert forward_price == ASK == Decimal("100"), "forward crosses the ask the receipt carries"
    assert replay_fill.price == forward_price, \
        ("MATCH: the bar open and the crossed ask are the same number here by construction; "
         "the replay never sees the ask and the forward run never sees the bar")

    # --- fee: MATCH, including the denomination ------------------------------------------------
    assert replay_fill.fee_asset == "BASE" and replay_fill.fee_amount == Decimal("0.002"), \
        "the replay ledger takes the fee out of the received asset, as the Wallex contract says"
    assert _units(order["fee_base_quanta"]) == replay_fill.fee_amount, \
        ("MATCH: the forward path charges the same base quantity, because the pilot now derives its "
         "fee mode from the venue contract instead of hardcoding quote")
    assert Decimal(result["statement"]["posted_fees_quote"]) == Decimal("0"), \
        "no quote fee is posted, so the statement's quote-fee line is zero by construction"
    # The complete figure the statement cannot carry: the quote leg plus the base leg valued at the
    # receipt's mark, which is the same 100 the replay fills at here.
    fees = result["fees"]
    assert fees["posted_fees_base_quanta"] == 200_000 and fees["posted_fees_quote"] == "0.000000"
    assert Decimal(fees["posted_fees_total_quote"]) == ledger.total_fees_quote_equiv == Decimal("0.2"), \
        ("MATCH: the forward total is the base fee valued at the receipt's mark and the replay's is the "
         "same fee valued at its fill price; the fixture sets both to 100, so the two bases coincide "
         "and the totals are one number")
    assert Decimal(fees["posted_fees_total_quote"]) - Decimal(result["statement"]["posted_fees_quote"]) \
        == Decimal("0.2"), \
        "the receipt costs 0.2 USDT in fees, and only the new total says so on this venue"

    # --- cash movement: MATCH -------------------------------------------------------------------
    assert cash == OPENING_CASH - filled * forward_price == ledger.cash == Decimal("800"), \
        "both paths pay the notional only, and take the fee from the received asset"

    # --- ending holdings: MATCH -----------------------------------------------------------------
    assert Decimal(btc_line["units"]) == ledger.units[SYMBOL] == Decimal("2") - Decimal("0.002"), \
        "both paths credit the received quantity minus the base-denominated fee"

    # --- ending valuation: MATCH ---------------------------------------------------------------
    assert ledger.mark_nav({SYMBOL: MARK}) == nav == Decimal("999.8"), \
        "with one fill price and one fee asset the two accounts are the same account at this mark"
    assert Decimal(str(arm["ending_nav"])) == ledger.mark_nav({SYMBOL: MARK}), \
        "the replay arm's recorded ending NAV is the ledger's own mark"

    # --- the declaration differs too -----------------------------------------------------------
    assert "fill_policy" not in arm and "fill_model" not in arm, \
        ("DIFFERS BY DESIGN: the replay arm carries no declared fill rule; its rule is only named "
         "by the runner payload (promoted_portfolio.py:516), while the forward run records "
         "generation['fill_policy'] and its digest")
    assert result["generation"]["fill_policy"]["scenario"] == DETERMINISTIC_FIXTURE
    assert result["generation"]["fill_policy_sha256"] == result["fill_policy_sha256"]
    assert len(result["fill_policy_sha256"]) == 64


def test_with_no_fee_every_economic_field_matches(tmp_path):
    """With no fee there is nothing left to differ: both paths are one record.

    The fee denomination itself now MATCHES (see `test_the_same_fill_event_...`), so this case no
    longer isolates a declared difference — it confirms that the match does not rest on the fee being
    present, and that a zero-fee receipt values nothing in the new `fees` block.
    """
    db_path = _market_db(tmp_path)
    _, ledger, _ = _replay(db_path, fee_rate="0")
    result = _forward(tmp_path / "forward", _receipt(fee_rate="0"))

    replay_fill, = ledger.fills
    order, = result["orders"]
    statement = result["statement"]
    (btc_line,) = [line for line in statement["lines"] if line["asset"] == "BTC"]

    assert _units(order["filled_quanta"]) == replay_fill.gross_qty == Decimal("2"), \
        "quantity matches with no fee"
    assert replay_fill.price == Decimal(_receipt()["orders"][0]["ask"]), "price matches"
    assert ledger.total_fees_quote_equiv == Decimal(statement["posted_fees_quote"]) == Decimal("0")
    assert Decimal(result["fees"]["posted_fees_total_quote"]) == Decimal("0")
    assert result["fees"]["posted_fees_base_quanta"] == 0
    assert ledger.cash == Decimal(statement["cash_quote"]) == Decimal("800"), \
        "with the fee routing removed the cash movement is identical"
    assert ledger.units[SYMBOL] == Decimal(btc_line["units"]) == Decimal("2"), \
        "and so is the ending holding"
    assert ledger.mark_nav({SYMBOL: MARK}) == Decimal(statement["nav_marked"]) == Decimal("1000"), \
        "and the ending valuation"


def test_the_cap_and_price_rules_diverge(tmp_path):
    """Stop aligning the two rules: each cap and each price basis shows up as its own rule."""
    volume, displayed, ask = Decimal("30"), Decimal("1"), Decimal("100.6")
    db_path = _market_db(tmp_path, first_hour_volume=volume, displayed=displayed, ask=ask)
    arm, ledger, limits = _replay(db_path)
    result = _forward(tmp_path / "forward", _receipt(ask=ask, displayed=displayed))

    replay_fill, = ledger.fills
    order, = result["orders"]
    statement = result["statement"]
    (btc_line,) = [line for line in statement["lines"] if line["asset"] == "BTC"]
    filled = _units(order["filled_quanta"])
    fee = Decimal(statement["posted_fees_quote"])
    cash = Decimal(statement["cash_quote"])
    forward_price = (OPENING_CASH - cash - fee) / filled

    assert limits[DECISION][SYMBOL] == volume / 10 == Decimal("3")
    assert replay_fill.gross_qty == Decimal("3"), \
        "replay fills the first-hour 10% capacity, not the displayed size"
    assert filled == displayed == Decimal("1"), \
        "forward fills the displayed size, not the first-hour capacity"
    assert _units(order["unfilled_quanta"]) == REQUESTED - displayed == Decimal("4")
    assert replay_fill.gross_qty != filled, "the two caps are separate rules, and here they disagree"

    assert replay_fill.price == DAILY_OPEN == Decimal("100"), "replay fills at the daily open"
    assert forward_price == ask == Decimal("100.6"), "forward crosses the ask the receipt carries"
    assert replay_fill.gross_qty * replay_fill.price == Decimal("300")
    assert filled * forward_price == Decimal("100.6")

    # Each side's record is exactly its own arithmetic: no unexplained residual anywhere.
    assert ledger.cash == Decimal("700") and ledger.units[SYMBOL] == Decimal("3") - Decimal("0.003")
    assert ledger.total_fees_quote_equiv == Decimal("0.3")
    assert ledger.mark_nav({SYMBOL: MARK}) == Decimal("999.7"), \
        "replay retires only 0.3 of base-denominated fee, so its NAV is 1000 - 0.3"
    assert cash == Decimal("899.4") and fee == Decimal("0"), \
        "the forward fee leaves in base, so no quote fee reduces cash"
    assert Decimal(btc_line["units"]) == Decimal("0.999"), \
        "one unit received, less the 0.001 base fee"
    assert Decimal(statement["nav_marked"]) == Decimal("999.3")
    # The forward's complete fee, in one asset: 0.001 BTC valued at the 100 mark, with no quote leg.
    assert Decimal(result["fees"]["posted_fees_total_quote"]) == Decimal("0.1"), \
        "0.001 BTC at the mark; the replay's own total is 0.3 because it filled three times as much"

    # Both sides value at the same mark, so each valuation is the opening cash minus that path's own
    # execution cost. The replay fills at the mark, so its only cost is the fee; the forward crosses
    # 0.6 above the mark for the one unit it was allowed, and pays its fee in base.
    base_fee_value = Decimal(result["fees"]["posted_fees_total_quote"])
    replay_cost = OPENING_CASH - ledger.mark_nav({SYMBOL: MARK})
    forward_cost = OPENING_CASH - Decimal(statement["nav_marked"])
    assert replay_cost == ledger.total_fees_quote_equiv == Decimal("0.3")
    assert forward_cost == filled * (forward_price - MARK) + fee + base_fee_value == Decimal("0.7")
    assert forward_cost - replay_cost == Decimal("0.4"), \
        "the valuation gap is fully explained by the two fill rules the fixture pulled apart"
    assert Decimal(str(arm["ending_nav"])) == Decimal("999.7"), \
        "the replay arm record still reports its own marked NAV"
