"""C4 scheduler contract and C5 live projection."""

from datetime import UTC, datetime, timedelta

import pytest

from gym.services.scheduled_job_gate import (
    INPUT_UNAVAILABLE,
    STALE_RULE_VERSION,
    InputReceipt,
    JobResults,
    RuleChange,
    SlotState,
    apply_rule_change,
    await_required_input,
)
from gym.services.trading.desk_projections import build_live_operations_projection

START = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
CUTOFF = START + timedelta(minutes=5)


def _clock(start: datetime):
    state = {"now": start}

    def clock() -> datetime:
        return state["now"]

    def sleeper(seconds: float) -> None:
        state["now"] = state["now"] + timedelta(seconds=seconds)

    return clock, sleeper, state


def test_a_late_input_waits_then_decides_within_the_cutoff():
    clock, sleeper, state = _clock(START)
    arrivals = [None, None, InputReceipt("slot-1", START + timedelta(minutes=2), "a" * 64)]

    def poll():
        return arrivals.pop(0) if arrivals else None

    outcome = await_required_input(slot_key="slot-1", cutoff=CUTOFF, poll=poll, clock=clock, sleeper=sleeper, interval_seconds=60)

    assert outcome.state is SlotState.READY and outcome.may_decide is True
    assert outcome.receipt is not None and outcome.receipt.digest == "a" * 64
    assert outcome.record()["reason"] is None
    assert state["now"] == START + timedelta(minutes=2)


def test_a_missing_input_records_a_missed_slot_instead_of_deciding():
    clock, sleeper, _ = _clock(START)
    outcome = await_required_input(
        slot_key="slot-2", cutoff=CUTOFF, poll=lambda: None, clock=clock, sleeper=sleeper, interval_seconds=60
    )
    assert outcome.state is SlotState.MISSED
    assert outcome.may_decide is False
    assert outcome.reason == INPUT_UNAVAILABLE
    assert outcome.receipt is None


def test_an_input_that_arrives_after_the_cutoff_is_still_missed_and_a_stuck_clock_blocks():
    clock, sleeper, _ = _clock(START)
    late = InputReceipt("slot-3", CUTOFF + timedelta(minutes=1), "b" * 64)
    outcome = await_required_input(
        slot_key="slot-3", cutoff=CUTOFF, poll=lambda: late, clock=clock, sleeper=sleeper
    )
    assert outcome.state is SlotState.MISSED and outcome.reason == INPUT_UNAVAILABLE

    stuck = await_required_input(
        slot_key="slot-4", cutoff=CUTOFF, poll=lambda: None, clock=lambda: START, sleeper=lambda _s: None
    )
    assert stuck.state is SlotState.BLOCKED and stuck.reason == "CLOCK_DID_NOT_ADVANCE"


def test_a_rule_edit_must_name_the_revision_it_was_computed_against():
    assert apply_rule_change(current_version=3, change=RuleChange("treasury", 3, 4)) == 4
    with pytest.raises(ValueError, match=STALE_RULE_VERSION):
        apply_rule_change(current_version=4, change=RuleChange("treasury", 3, 4))
    with pytest.raises(ValueError):
        apply_rule_change(current_version=3, change=RuleChange("treasury", 3, 3))


def test_an_interrupted_job_resumes_from_its_durable_command_identity():
    results = JobResults()
    calls = {"n": 0}

    def run() -> dict:
        calls["n"] += 1
        return {"statement": "balanced", "fills": 1}

    payload, executed = results.deliver("cmd-1", run)
    assert executed is True and calls["n"] == 1
    again, executed_again = results.deliver("cmd-1", run)
    assert executed_again is False and again == payload and calls["n"] == 1
    assert results.reconcile("cmd-1") == "DELIVERED"
    assert results.reconcile("cmd-2") == "UNRESOLVED"
    assert results.result_digest("cmd-1") is not None


def test_the_live_projection_labels_every_field_and_refuses_to_invent_a_market():
    empty = build_live_operations_projection(generation=None, statement=None, facts_obtained_at="2026-12-03T12:00:00+00:00")
    assert empty["state"] == "NO_MARKET_GENERATION" and empty["markets"] == []
    assert not empty["funded_authority"]

    generation = {
        "as_of": "2026-12-03T11:59:00+00:00",
        "owner": "collector-primary",
        "source": "wallex-ws",
        "books": {
            "BTCUSDT": {"bid": "100", "ask": "101", "qualified": True},
            "ETHUSDT": {"bid": None, "ask": None, "qualified": False, "reason": "STALE_FEED"},
        },
    }
    statement = {
        "as_of": "2026-12-03T12:00:00+00:00",
        "nav_marked": "1018",
        "nav_liquidation": "1015",
        "liquidation_state": "PARTIAL",
        "nav_state": "PARTIAL_UNPRICED",
        "unpriced_assets": ["XAUT"],
        "stale_assets": [],
        "reconciliation_state": "RECONCILED",
        "drawdown_state": "PARTIAL_NAV_ABSTAIN",
        "posted_fees_quote": "2",
    }
    projection = build_live_operations_projection(
        generation=generation, statement=statement, facts_obtained_at="2026-12-03T12:00:05+00:00"
    )
    markets = {market["symbol"]: market for market in projection["markets"]}
    assert markets["BTCUSDT"]["observation"] == "observed"
    assert markets["ETHUSDT"]["observation"] == "missing" and markets["ETHUSDT"]["reason"] == "STALE_FEED"
    assert projection["missing_market_count"] == 1
    assert projection["statement"]["state"] == "PROVISIONAL", "a partial NAV is provisional, never observed"
    assert projection["statement"]["drawdown_state"] == "PARTIAL_NAV_ABSTAIN"
    assert projection["generation_owner"] == "collector-primary"

    without_statement = build_live_operations_projection(
        generation=generation, statement=None, facts_obtained_at="2026-12-03T12:00:05+00:00"
    )
    assert without_statement["statement"] == {
        "state": "MISSING",
        "reason": "no reconciled statement for this generation",
    }
