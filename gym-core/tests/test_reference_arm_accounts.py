"""C1 step 1: one account per comparison arm; every strategy inside an arm shares that account.

Plan task C1 step 1 (`docs/architecture/tradinggym-consolidation-and-profitability-plan.md:133`)
asks for two things at once: "Give each comparison arm its own account. Within each account every
strategy shares cash and inventory."

What the code did before this file existed: `promoted_portfolio._simulate_reference_arm` built a
fresh `HistoricalPortfolioLedger` per call, so the four arms of `run_promoted_reference_portfolio`
(`promoted_portfolio.py`, the `ref_band` / `ref_raw` / `slow_40` / `ref_v3_gated` calls) already had
separate `cash` and `units` — but nothing on the account said *which* account it was. `SelfFinancingLedger`
(`domain/paper_ledger.py:23-44`) carries no account identity at all, and the journal-backed ledgers
hardcode one module constant (`reference_v2.py:67` `"reference-spot-v2"`, `reference_audit.py:41`
`"reference-spot-audit"`) regardless of which arm is running. Separation was an accident of object
allocation: a caller-supplied `ledger_factory` returning one ledger, or one journal store, would have
silently put two arms in one account with no way to notice.

What changed: `HistoricalPortfolioLedger` now carries an `account_id` (`portfolio_engine.py`), and
`_simulate_reference_arm` claims the arm's own account (`promoted_portfolio.arm_account_id`) before
any decision, refusing an account that another arm opened or already traded in. The four tests below
cover (a) distinct identities, (b) cross-arm isolation under a drain, (c) sharing inside one account,
and (d) the untouched single-arm replay economics.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from gym.domain.promoted_strategies import SlowCorePolicy
from gym.domain.timeframe_panel import build_bar_points_from_rows
from gym.services.trading.portfolio_engine import HistoricalPortfolioLedger
from gym.services.trading.promoted_portfolio import (
    ACCOUNT_PREFIX,
    _simulate_reference_arm,
    arm_account_id,
)

START = datetime(2026, 1, 1, tzinfo=UTC)
DAYS = 12
#: A zigzag tape: every target change forces a real buy or sell, so fees and inventory move.
BTC_OPEN = [100, 110, 90, 120, 80, 130, 95, 105, 85, 115, 100, 100]
ETH_OPEN = [50, 55, 45, 60, 40, 65, 48, 52, 42, 58, 50, 50]
WIN_TS = [START + timedelta(days=day) for day in range(DAYS)]
OPENING_CASH = Decimal("1000")


def _panel():
    def bars(symbol, opens):
        rows = [((START + timedelta(days=i)).isoformat(), o, o, o, o, 1000) for i, o in enumerate(opens)]
        return build_bar_points_from_rows(symbol, "1d", rows)

    return {"BTCUSDT": bars("BTCUSDT", BTC_OPEN), "ETHUSDT": bars("ETHUSDT", ETH_OPEN)}


def _slow_targets():
    """Three regimes over the window: 0.5/0.3, then 0.2/0.5, then 0.6/0.2."""
    out = {}
    for i, ts in enumerate(WIN_TS):
        out[ts] = ({"BTCUSDT": 0.2, "ETHUSDT": 0.5} if 4 <= i < 8
                   else {"BTCUSDT": 0.6, "ETHUSDT": 0.2} if i >= 8
                   else {"BTCUSDT": 0.5, "ETHUSDT": 0.3})
    return out


class _ObservedAccount(HistoricalPortfolioLedger):
    """Records the account state handed to the planner at every decision, and the state left after."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.opening = []
        self.closing = []

    def execute_snapshot(self, snapshot):
        self.opening.append((snapshot.at, snapshot.holdings.cash, dict(snapshot.holdings.units)))
        fills = super().execute_snapshot(snapshot)
        self.closing.append((snapshot.at, self.cash, dict(self.units)))
        return fills


def _run(arm_name, *, policy=None, use_cost_aware_band=True, exposure_scale=1.0,
         targets=None, target_provider=None, ledger_class=HistoricalPortfolioLedger,
         recycle=None):
    """Run one arm through the production seam and hand back (arm record, the account it opened).

    `recycle` simulates a caller whose factory returns an account that is already open — the case
    the per-arm account claim has to refuse.
    """
    held = {}

    def factory(*args, **kwargs):
        if recycle is not None:
            return recycle
        held["ledger"] = ledger_class(*args, **kwargs)
        return held["ledger"]

    arm = _simulate_reference_arm(
        _panel(), targets if targets is not None else _slow_targets(), WIN_TS,
        arm_name=arm_name,
        policy=policy or SlowCorePolicy(),
        exposure_scale=exposure_scale,
        use_cost_aware_band=use_cost_aware_band,
        starting_cash=OPENING_CASH,
        target_provider=target_provider,
        ledger_factory=factory,
    )
    return arm, held["ledger"]


# --- (a) every arm owns a distinct account ----------------------------------------------------


def test_each_arm_owns_a_distinct_account():
    """The four promoted arms are four accounts, not four views of one."""
    accounts = {}
    for arm_name in ("REFERENCE_SPOT_V1", "SLOW_S1_S5_IMMEDIATE_CONTROL",
                     "SLOW_40PCT_PLUS_CASH_CONTROL", "PROMOTED_SLOW_S1_S5_V3_GATED"):
        _, ledger = _run(arm_name, use_cost_aware_band=False)
        accounts[arm_name] = ledger

    identities = {name: ledger.account_id for name, ledger in accounts.items()}
    assert identities == {name: f"{ACCOUNT_PREFIX}:{name}" for name in accounts}, \
        "each arm's account identity is derived from its own arm name"
    assert len(set(identities.values())) == len(accounts) == 4, "four arms, four account identities"
    assert len({id(ledger) for ledger in accounts.values()}) == 4, \
        "four arms, four account objects: no arm trades through another arm's ledger"


def test_an_account_identity_is_only_claimed_by_its_own_arm():
    assert arm_account_id("REFERENCE_SPOT_V1") == arm_account_id("REFERENCE_SPOT_V1")
    assert arm_account_id("REFERENCE_SPOT_V1") != arm_account_id("SLOW_40PCT_PLUS_CASH_CONTROL")
    for rejected in ("", "   ", None, 7):
        with pytest.raises(ValueError, match="non-empty string"):
            arm_account_id(rejected)

    # A ledger built directly (audits, unit tests) claims nothing: the arm's claim is what names it.
    assert HistoricalPortfolioLedger(OPENING_CASH).account_id == "REFERENCE_ACCOUNT_UNASSIGNED"
    assert HistoricalPortfolioLedger(OPENING_CASH, account_id="reference-arm:X").account_id == "reference-arm:X"
    with pytest.raises(ValueError, match="non-empty string"):
        HistoricalPortfolioLedger(OPENING_CASH, account_id="")


def test_an_arm_refuses_an_account_another_arm_already_opened():
    """Handing one open account to a second arm is an error, not a silent shared book."""
    _, first = _run("REFERENCE_SPOT_V1", use_cost_aware_band=False)
    with pytest.raises(ValueError, match="must run in its own account"):
        _run("SLOW_40PCT_PLUS_CASH_CONTROL", use_cost_aware_band=False, recycle=first)


def test_an_arm_refuses_an_account_that_has_already_traded():
    """The same arm may not resume a book that has cash missing or fills behind it."""
    _, ledger = _run("REFERENCE_SPOT_V1", use_cost_aware_band=False)
    assert ledger.fills, "the fixture must actually trade"
    with pytest.raises(ValueError, match="already funded or has traded"):
        _run("REFERENCE_SPOT_V1", use_cost_aware_band=False, recycle=ledger)


# --- (b) a drain in one arm leaves the other arm untouched --------------------------------------


def test_a_drain_in_one_arm_leaves_the_other_arms_cash_and_holdings_untouched():
    baseline_arm, baseline = _run("SURVIVOR", use_cost_aware_band=False)
    drained_arm, drained = _run(
        "DRAIN", policy=SlowCorePolicy(leg_fee_rate=0.05), use_cost_aware_band=False,
    )
    after_arm, after = _run("SURVIVOR", use_cost_aware_band=False)

    assert drained.account_id == arm_account_id("DRAIN")
    assert drained.cash < Decimal("300"), "the drain arm really spends its account down"
    assert drained.units != baseline.units, "and it ends with a different inventory"
    assert after.cash == baseline.cash, "the survivor's cash is the number it produced on its own"
    assert after.units == baseline.units, "and so is its inventory"
    assert after.fills == baseline.fills and after.total_fees_quote_equiv == baseline.total_fees_quote_equiv
    assert after.starting_cash == baseline.starting_cash == OPENING_CASH, \
        "the survivor still opens with the full cash, not the drain arm's leftovers"
    assert after_arm == baseline_arm, "the whole arm record is reproducible across the drain"
    assert id(after) != id(drained) and after.account_id != drained.account_id


# --- (c) two strategies inside one arm share that account ---------------------------------------

STRATEGY_A = {"BTCUSDT": 0.5, "ETHUSDT": 0.3}
STRATEGY_B = {"BTCUSDT": 0.2, "ETHUSDT": 0.6}
SWITCH_DAY = 6


def _two_strategy_provider(deciding):
    def provider(ts, cur_w):
        strategy = "A" if WIN_TS.index(ts) < SWITCH_DAY else "B"
        deciding.append((ts, strategy))
        return STRATEGY_A if strategy == "A" else STRATEGY_B
    return provider


def _b_only_targets():
    """Strategy B on its own: nothing to do before its own switch day."""
    return {ts: (STRATEGY_B if i >= SWITCH_DAY else {}) for i, ts in enumerate(WIN_TS)}


def test_two_strategies_in_one_account_see_the_same_cash_and_inventory():
    deciding = []
    _, shared = _run(
        "TWO_STRATEGIES_ONE_ACCOUNT", use_cost_aware_band=False, ledger_class=_ObservedAccount,
        target_provider=_two_strategy_provider(deciding),
    )

    assert [s for _, s in deciding] == ["A"] * SWITCH_DAY + ["B"] * (DAYS - SWITCH_DAY)
    assert len(shared.opening) == len(shared.closing) == DAYS
    assert shared.account_id == arm_account_id("TWO_STRATEGIES_ONE_ACCOUNT"), \
        "both strategies decide inside one account"

    # Strategy B's first decision is handed exactly what strategy A's last settlement left behind.
    with pytest.raises(IndexError):
        shared.opening[DAYS]
    a_last_cash, a_last_units = shared.closing[SWITCH_DAY - 1][1], shared.closing[SWITCH_DAY - 1][2]
    b_first_cash, b_first_units = shared.opening[SWITCH_DAY][1], shared.opening[SWITCH_DAY][2]
    assert b_first_cash == a_last_cash, "B sees A's cash, not a fresh 1000"
    assert b_first_units == a_last_units, "B sees A's inventory, not an empty book"
    assert b_first_cash != OPENING_CASH and a_last_units, "A actually moved money and inventory first"

    # The account carries across the whole window: no decision ever starts from a reset book.
    for day in range(1, DAYS):
        assert shared.opening[day][1] == shared.closing[day - 1][1], f"cash carried into day {day}"
        assert shared.opening[day][2] == shared.closing[day - 1][2], f"inventory carried into day {day}"
    assert shared.starting_cash == OPENING_CASH


def test_a_strategy_in_its_own_account_sees_a_different_book():
    """The control for the test above: B alone starts from the opening cash, so sharing is observable."""
    _, alone = _run(
        "B_ALONE", use_cost_aware_band=False, ledger_class=_ObservedAccount,
        targets=_b_only_targets(),
    )
    _, shared = _run(
        "TWO_STRATEGIES_ONE_ACCOUNT", use_cost_aware_band=False, ledger_class=_ObservedAccount,
        target_provider=_two_strategy_provider([]),
    )

    assert alone.opening[SWITCH_DAY][1] == OPENING_CASH, "a fresh account is still whole on day 6"
    assert alone.opening[SWITCH_DAY][2] == {}
    assert shared.opening[SWITCH_DAY][1] != alone.opening[SWITCH_DAY][1], \
        "sharing A's account changes the book B trades against"
    assert shared.opening[SWITCH_DAY][2] != alone.opening[SWITCH_DAY][2]


# --- (d) the single-arm replay economics are unchanged ------------------------------------------

#: Measured on the tree *before* the per-arm account claim, by running the four promoted arm
#: configurations over the fixture panel above. Every number below is reproduced bit-for-bit after
#: the change: giving an arm an identity must not move its economics.
PINNED_ARMS = {
    # arm configuration: (ending_nav, ret_pct, ann_sharpe, max_dd_pct, fills, fees_usdt, days)
    "REFERENCE_SPOT_V1": (948.75, -5.13, 1.413, 27.21, 8, 2.97, DAYS),
    "PROMOTED_SLOW_S1_S5_COST_AWARE": (948.75, -5.13, 1.413, 27.21, 8, 2.97, DAYS),
    "SLOW_S1_S5_IMMEDIATE_CONTROL": (982.41, -1.76, 1.668, 26.73, 20, 3.35, DAYS),
    "SLOW_40PCT_PLUS_CASH_CONTROL": (1011.0, 1.1, 0.969, 11.4, 9, 1.46, DAYS),
}


def test_the_reference_arm_economics_are_unchanged_by_owning_an_account():
    measured = {
        "REFERENCE_SPOT_V1": dict(use_cost_aware_band=True),
        "PROMOTED_SLOW_S1_S5_COST_AWARE": dict(use_cost_aware_band=True),
        "SLOW_S1_S5_IMMEDIATE_CONTROL": dict(use_cost_aware_band=False),
        "SLOW_40PCT_PLUS_CASH_CONTROL": dict(use_cost_aware_band=True, exposure_scale=0.40),
    }
    for arm_name, options in measured.items():
        arm, ledger = _run(arm_name, **options)
        ending_nav, ret_pct, ann_sharpe, max_dd_pct, fills, fees, days = PINNED_ARMS[arm_name]
        assert (arm["ending_nav"], arm["ret_pct"], arm["ann_sharpe"], arm["max_dd_pct"],
                arm["fills"], arm["fees_usdt"], arm["days"]) == (
            ending_nav, ret_pct, ann_sharpe, max_dd_pct, fills, fees, days), arm_name
        assert arm["arm"] == arm_name and ledger.account_id == arm_account_id(arm_name)


def test_the_reference_arm_ledger_state_is_unchanged():
    """The same claim at full Decimal precision, which the rounded arm record hides."""
    arm, ledger = _run("REFERENCE_SPOT_V1")

    assert ledger.cash == Decimal("165.12459983106816658999200")
    assert ledger.units == {
        "BTCUSDT": Decimal("5.8597340608730073783152"),
        "ETHUSDT": Decimal("3.9529951997952827560704"),
    }
    assert ledger.total_fees_quote_equiv == Decimal("2.97132813739765364084320")
    assert ledger.cumulative_turnover_quote == Decimal("1857.0800858735335255270")
    assert len(ledger.fills) == arm["fills"] == 8
    assert ledger.mark_nav({"BTCUSDT": Decimal("100"), "ETHUSDT": Decimal("50")}) == Decimal(
        "165.12459983106816658999200") + Decimal("5.8597340608730073783152") * 100 + Decimal(
        "3.9529951997952827560704") * 50
