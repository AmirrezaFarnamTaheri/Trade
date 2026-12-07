"""C1: one declared fill policy, recorded and digests, with an expiring stale quote.

The pilot used to have exactly one implicit behaviour — cross at the far side of the top of book, split
the quantity into two halves — and never said so in its output. Two runs under different assumptions
were indistinguishable. These tests pin the declaration, the expiry refusal, and the fact that a policy
change is visible in the run inputs and in the policy digest while identical fill events stay identical.
"""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

import gym.commands.paper_pilot as pilot_cmd
from gym.adapters.persistence.financial_store import FinancialStore
from gym.commands.paper_pilot import _demo, run_receipt
from gym.domain.execution.fill_policy import (
    DEFAULT_FILL_POLICY,
    DETERMINISTIC_FIXTURE,
    EXECUTABLE_BID_ASK,
    HISTORICAL_NEXT_OPEN,
    SINGLE_FILL,
    SPLIT_TWO_HALVES,
    FillPolicy,
)

AT = datetime(2026, 12, 4, tzinfo=UTC)
SLOT = "2026-12-04"


def ledger_digest(root) -> str:
    return FinancialStore(root / "ledger.sqlite3").verify()


def test_the_declared_policy_is_recorded_in_the_run_inputs(tmp_path):
    result = run_receipt(tmp_path, _demo(SLOT, AT), AT)
    generation = result["generation"]
    assert generation["fill_policy"] == DEFAULT_FILL_POLICY.record()
    assert generation["fill_policy_sha256"] == DEFAULT_FILL_POLICY.policy_id
    assert result["fill_policy_sha256"] == DEFAULT_FILL_POLICY.policy_id


def test_a_policy_difference_is_visible_in_the_digest_and_the_economics_are_unchanged(tmp_path):
    split = FillPolicy(scenario=DETERMINISTIC_FIXTURE, partial_fill=SPLIT_TWO_HALVES)
    single = FillPolicy(scenario=DETERMINISTIC_FIXTURE, partial_fill=SINGLE_FILL)
    assert split.policy_id != single.policy_id
    for side in ("split", "single"):
        (tmp_path / side).mkdir(parents=True, exist_ok=True)
    left = run_receipt(tmp_path / "split", _demo(SLOT, AT), AT, fill_policy=split)
    right = run_receipt(tmp_path / "single", _demo(SLOT, AT), AT, fill_policy=single)

    assert left["fill_policy_sha256"] != right["fill_policy_sha256"], "the policy is visible in the output"
    assert [row["fills"] for row in left["orders"]] == [2, 2]
    assert [row["fills"] for row in right["orders"]] == [1, 1]
    assert Decimal(left["statement"]["cash_quote"]) == Decimal(right["statement"]["cash_quote"])
    assert Decimal(left["statement"]["posted_fees_quote"]) == Decimal(right["statement"]["posted_fees_quote"])
    assert Decimal(left["statement"]["nav_marked"]) == Decimal(right["statement"]["nav_marked"])


def test_a_stale_quote_expires_every_order_without_an_economic_effect(tmp_path):
    policy = FillPolicy(scenario=EXECUTABLE_BID_ASK, max_quote_age_s=120)
    stale = AT + timedelta(hours=1)
    result = run_receipt(tmp_path, _demo(SLOT, AT), stale, fill_policy=policy)

    assert result["quote_age_seconds"] == pytest.approx(3600.0)
    assert [row["status"] for row in result["orders"]] == ["EXPIRED", "EXPIRED"]
    assert {row["reason"] for row in result["orders"]} == {"QUOTE_AGE_EXCEEDED"}
    assert all(row["filled_quanta"] == 0 and row["fills"] == 0 and row["fee_quanta"] == 0
               for row in result["orders"])
    statement = result["statement"]
    assert Decimal(statement["cash_quote"]) == Decimal("1000")
    assert Decimal(statement["posted_fees_quote"]) == Decimal("0")
    assert statement["reconciliation_state"] == "RECONCILED", "a refusal still reconciles"
    with closing(sqlite3.connect(tmp_path / "ledger.sqlite3")) as con:
        (fee_rows,) = con.execute(
            "SELECT count(*) FROM ledger_postings WHERE account_class='EXPENSE_FEE'").fetchone()
    assert fee_rows == 0, "an expired order posts no fee"


def test_a_fresh_quote_still_fills_under_the_executable_scenario(tmp_path):
    policy = FillPolicy(scenario=EXECUTABLE_BID_ASK, max_quote_age_s=120)
    result = run_receipt(tmp_path, _demo(SLOT, AT), AT + timedelta(seconds=30), fill_policy=policy)
    assert [row["status"] for row in result["orders"]] == ["SETTLED", "SETTLED"]
    assert result["quote_age_seconds"] == pytest.approx(30.0)


def test_the_fixture_scenario_ignores_the_market_by_declaration(tmp_path):
    policy = FillPolicy(scenario=DETERMINISTIC_FIXTURE, max_quote_age_s=1)
    result = run_receipt(tmp_path, _demo(SLOT, AT), AT + timedelta(hours=5), fill_policy=policy)
    assert [row["status"] for row in result["orders"]] == ["SETTLED", "SETTLED"]


def test_the_unfilled_quantity_is_recorded_and_adds_up(tmp_path):
    result = run_receipt(tmp_path, _demo(SLOT, AT), AT)
    buy = result["orders"][0]
    assert buy["requested_quanta"] == 300_000_000, "three units were asked for"
    assert buy["filled_quanta"] == 200_000_000, "the displayed ask size caps the fill at two"
    assert buy["unfilled_quanta"] == 100_000_000
    assert buy["filled_quanta"] + buy["unfilled_quanta"] == buy["requested_quanta"]


def test_each_fee_is_posted_exactly_once_and_matches_the_order(tmp_path):
    payload = _demo(SLOT, AT)
    result = run_receipt(tmp_path, payload, AT)
    orders = result["orders"]
    assert all(row["fee_quanta"] > 0 for row in orders)
    with closing(sqlite3.connect(tmp_path / "ledger.sqlite3")) as con:
        (posted,) = con.execute(
            "SELECT coalesce(sum(delta_quanta), 0) FROM ledger_postings WHERE account_class='EXPENSE_FEE'"
        ).fetchone()
    assert abs(posted) == sum(row["fee_quanta"] for row in orders), "each fee is posted exactly once"


def test_repeating_the_same_slot_posts_exactly_one_economic_effect(tmp_path):
    payload = _demo(SLOT, AT)
    first = run_receipt(tmp_path, payload, AT)
    digest = ledger_digest(tmp_path)
    second = run_receipt(tmp_path, payload, AT)
    assert second == first
    assert ledger_digest(tmp_path) == digest, "a repeat must not post a second fill or fee"
    assert Decimal(second["statement"]["posted_fees_quote"]) == Decimal(first["statement"]["posted_fees_quote"])


def test_an_unknown_or_malformed_policy_is_refused():
    with pytest.raises(ValueError, match="unknown fill scenario"):
        FillPolicy(scenario="MADE_UP")
    with pytest.raises(ValueError, match="unknown partial-fill rule"):
        FillPolicy(partial_fill="MADE_UP")
    with pytest.raises(ValueError, match="nonnegative"):
        FillPolicy(max_quote_age_s=-1)


def test_every_declared_scenario_is_addressable():
    for scenario in (DETERMINISTIC_FIXTURE, EXECUTABLE_BID_ASK, HISTORICAL_NEXT_OPEN):
        policy = FillPolicy(scenario=scenario)
        assert json.loads(json.dumps(policy.record()))["scenario"] == scenario
        assert len(policy.policy_id) == 64


class _Ready:
    """Minimal stand-in for a gate outcome that decided the slot may proceed."""

    state = "READY"
    may_decide = True

    def record(self):
        return {}


def test_the_ordinary_job_defaults_to_the_executable_policy(tmp_path, monkeypatch):
    """Defect found in review: the real job used the fixture policy and settled on a stale quote."""
    captured = {}
    real = pilot_cmd.run_receipt

    def spy(root, payload, received_at, *, fill_policy=pilot_cmd.DEFAULT_FILL_POLICY, expected_identity=None):
        captured["policy"] = fill_policy
        return real(root, payload, received_at, fill_policy=fill_policy, expected_identity=None)

    monkeypatch.setattr(pilot_cmd, "run_receipt", spy)
    def fake_gate(*, slot_key, cutoff, poll, clock, sleeper):
        poll()
        return _Ready()

    monkeypatch.setattr(pilot_cmd, "await_required_input", fake_gate)
    cohort = tmp_path / "paper-pilot"
    (cohort / "inputs").mkdir(parents=True)
    (cohort / "inputs" / f"{SLOT}.json").write_text(json.dumps(_demo(SLOT, AT)), encoding="utf-8")

    assert pilot_cmd.main(["--data", str(tmp_path), "--slot", SLOT]) == 0
    assert captured["policy"].scenario == EXECUTABLE_BID_ASK, "the operational default must enforce quote age"
    published = json.loads((cohort / "latest.json").read_text(encoding="utf-8"))
    assert [row["status"] for row in published["orders"]] == ["EXPIRED", "EXPIRED"], \
        "an observation older than the budget must not settle"
    assert published["generation"]["fill_policy"]["scenario"] == EXECUTABLE_BID_ASK


def test_the_demo_path_declares_the_fixture_scenario(tmp_path, monkeypatch):
    captured = {}
    real = pilot_cmd.run_receipt

    def spy(root, payload, received_at, *, fill_policy=pilot_cmd.DEFAULT_FILL_POLICY, expected_identity=None):
        captured["policy"] = fill_policy
        return real(root, payload, received_at, fill_policy=fill_policy, expected_identity=None)

    monkeypatch.setattr(pilot_cmd, "run_receipt", spy)
    assert pilot_cmd.main(["--data", str(tmp_path), "--slot", SLOT, "--demo"]) == 0
    assert captured["policy"].scenario == DETERMINISTIC_FIXTURE


def test_two_orders_cannot_consume_the_same_displayed_quantity(tmp_path):
    """Defect found in review: two 2-BTC buys against 2 BTC displayed filled 4 BTC between them."""
    payload = _demo(SLOT, AT)
    order = {"side": "BUY", "bid": "99", "ask": "100", "quantity": "2", "bid_qty": "2", "ask_qty": "2"}
    payload["orders"] = [dict(order), dict(order)]
    policy = FillPolicy(scenario=EXECUTABLE_BID_ASK, max_quote_age_s=3600)
    result = run_receipt(tmp_path, payload, AT, fill_policy=policy)
    filled = sum(row["filled_quanta"] for row in result["orders"])
    assert filled <= 200_000_000, "the displayed two units are shared, not handed to each order"
    assert result["orders"][1]["filled_quanta"] == 0, "the book is exhausted after the first order"
