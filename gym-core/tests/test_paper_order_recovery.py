"""Recovery, access and exact arithmetic for explicit cross-revision native orders."""

import copy
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest

from gym.domain.model import iso
from gym.services import paper_order_actions, paper_treasury_actions, persistent_paper
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.trading.workflow_oms import WorkflowOMS
from tests.test_paper_order_actions import (
    action,
    admission,
    balance,
    native_order,
    observe,
    settle,
    setup,
    submit,
)
from tests.test_paper_treasury_actions_contract import request as treasury_request


def test_observation_and_request_identities_cannot_be_rebound_or_counted_twice(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    value = action({"type": "FILL", "order_id": opened["pending_order_ids"][0], "quantity_quanta": 100000000}, revision=2)
    result = paper_order_actions.apply_paper_order_action(root, value)
    changed = copy.deepcopy(value)
    changed["operation"]["quantity_quanta"] += 1
    with pytest.raises(ValueError, match="immutable inputs"):
        paper_order_actions.apply_paper_order_action(root, changed)
    changed = copy.deepcopy(value)
    changed.update(request_id="second-use", expected_account_revision=3)
    with pytest.raises(ValueError, match="observation identity"):
        paper_order_actions.apply_paper_order_action(root, changed)
    clock[0] += timedelta(days=2)
    assert paper_order_actions.apply_paper_order_action(root, value) == result
    with pytest.raises(ValueError, match="expired"):
        paper_order_actions.apply_paper_order_action(root, action({"type": "FILL", "order_id": opened["pending_order_ids"][0],
            "quantity_quanta": 1}, revision=3, identity="expired-new"))
    assert persistent_paper.read_paper_account(root, "case-1") == result


def test_crash_after_private_fill_commit_recovers_original_registered_effect_once(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    original, calls = WorkflowOMS.fill, []

    def interrupt(self, *args, **kwargs):
        receipt = original(self, *args, **kwargs)
        calls.append(receipt)
        if len(calls) == 2:
            raise OSError("after private native commit, before canonical state promotion")
        return receipt

    monkeypatch.setattr(WorkflowOMS, "fill", interrupt)
    value = action({"type": "FILL", "order_id": opened["pending_order_ids"][0], "quantity_quanta": 100000000}, revision=2)
    with pytest.raises(OSError, match="private native commit"):
        paper_order_actions.apply_paper_order_action(root, value)
    assert persistent_paper.read_paper_account(root, "case-1") == opened
    with pytest.raises(ValueError, match="unfinished registered"):
        paper_order_actions.apply_paper_order_action(root, action({"type": "OBSERVE", "order_id": opened["pending_order_ids"][0],
            "event": "WORKING", "quantity_quanta": None}, revision=2, identity="different-operation"))
    monkeypatch.setattr(WorkflowOMS, "fill", original)
    clock[0] += timedelta(days=2)
    result = paper_order_actions.apply_paper_order_action(root, value)
    assert result["revision"] == 3 and balance(result, "BTC") == 100000000
    assert result["report"]["consumed_at"] == value["as_of"]
    assert paper_order_actions.apply_paper_order_action(root, value) == result


def test_lost_return_after_canonical_commit_recovers_without_engine_or_new_effect(tmp_path, monkeypatch):
    root, _, _ = setup(tmp_path, monkeypatch)
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    original = ExperimentRegistry.append

    def lose_return(self, kind, parent, value):
        record = original(self, kind, parent, value)
        if value.get("record_type") == "ACCOUNT_STATE" and value["revision"] == 3:
            self.conn.commit()
            raise OSError("lost canonical return")
        return record

    monkeypatch.setattr(ExperimentRegistry, "append", lose_return)
    request = action({"type": "FILL", "order_id": opened["pending_order_ids"][0], "quantity_quanta": 100000000}, revision=2)
    with pytest.raises(OSError, match="lost canonical return"):
        paper_order_actions.apply_paper_order_action(root, request)
    committed = persistent_paper.read_paper_account(root, "case-1")
    monkeypatch.setattr(paper_order_actions, "_engine_identity", lambda: pytest.fail("completed retry needs no engine"))
    assert paper_order_actions.apply_paper_order_action(root, request) == committed
    assert committed["revision"] == 3 and balance(committed, "BTC") == 100000000


def test_freeze_blocks_admission_but_native_fill_and_settlement_can_drain(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    clock[0] += timedelta(seconds=1)
    monkeypatch.setattr(paper_treasury_actions, "now_utc", lambda: clock[0])
    freeze = treasury_request({"type": "SET_RESERVE", "treasury": {"minimum_buffer": "0", "liabilities": []},
                               "reason_ref": "observed-freeze"})
    freeze.update(expected_account_revision=2, as_of=iso(clock[0]))
    freeze["facts"].update(status="FROZEN", observed_at=iso(clock[0]), known_at=iso(clock[0]))
    state = paper_treasury_actions.apply_paper_treasury_action(root, freeze)
    order_id = state["pending_order_ids"][0]
    state, _ = submit(tmp_path, clock, state, {"type": "FILL", "order_id": order_id, "quantity_quanta": 100000000})
    state = observe(tmp_path, clock, state, "TERMINAL", 100000000)
    closed = settle(tmp_path, clock, state)
    assert not closed["pending_order_ids"] and balance(closed, "USDT") == 899900000
    assert closed["treasury"]["access"]["facts"]["status"] == "FROZEN"
    with pytest.raises(ValueError, match="access"):
        paper_order_actions.apply_paper_order_action(root, admission(revision=closed["revision"], at=clock[0],
            identity="frozen-new-admission"), evidence_root=tmp_path / "evidence")


def test_fractional_split_principal_and_per_fill_fees_match_independent_integer_values(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    request = admission()
    request["operation"]["decision"]["markets"][0].update(bid="1", ask="1.000001")
    opened = paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence")
    order_id = opened["pending_order_ids"][0]
    first, _ = submit(tmp_path, clock, opened, {"type": "FILL", "order_id": order_id, "quantity_quanta": 25000000})
    second, _ = submit(tmp_path, clock, first, {"type": "FILL", "order_id": order_id, "quantity_quanta": 25000000})
    one = first["report"]["orders"][0]["fills"][0]["fill"]
    two = second["report"]["orders"][0]["fills"][0]["fill"]
    assert (one["quote_quanta"], two["quote_quanta"]) == (250001, 250000)
    assert (one["fee_quanta"], two["fee_quanta"]) == (251, 251)
    terminal = observe(tmp_path, clock, second, "TERMINAL", 50000000)
    closed = settle(tmp_path, clock, terminal)
    assert balance(closed, "USDT") == 999499497
    assert closed["report"]["account"]["lots"][0]["cost_basis_quanta"] == 500503


@pytest.mark.parametrize("lease_seconds,expected", [(1, "EXPIRED"), (60, "RETRIED")])
def test_known_not_sent_retry_respects_original_lease_then_safe_void(tmp_path, monkeypatch, lease_seconds, expected):
    root, clock, _ = setup(tmp_path, monkeypatch)
    request = admission()
    request["operation"]["lease_seconds"] = lease_seconds
    opened = paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence")
    assert opened["report"]["account"]["leases"][0]["expires_at"] == iso(clock[0] + timedelta(seconds=lease_seconds))
    state = observe(tmp_path, clock, opened, "NOT_SENT")
    if expected == "EXPIRED":
        with pytest.raises(ValueError):
            observe(tmp_path, clock, state, "BEGIN_SEND")
        assert persistent_paper.read_paper_account(root, "case-1") == state
    else:
        state = observe(tmp_path, clock, state, "BEGIN_SEND")
        assert native_order(state)["send_attempts"] == 2
        state = observe(tmp_path, clock, state, "NOT_SENT")
        with pytest.raises(ValueError, match="unsafe submission"):
            observe(tmp_path, clock, state, "BEGIN_SEND")
    closed, _ = submit(tmp_path, clock, state, {"type": "VOID_UNSENT", "order_id": state["pending_order_ids"][0]})
    assert not closed["pending_order_ids"] and balance(closed, "USDT") == 1000000000


@pytest.mark.parametrize("wrong", ["FILLS", "BALANCE"])
def test_mismatched_settlement_cannot_release_native_hold(tmp_path, monkeypatch, wrong):
    root, clock, _ = setup(tmp_path, monkeypatch)
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    terminal = observe(tmp_path, clock, opened, "TERMINAL", 0)
    order = native_order(terminal)
    operation = {"type": "SETTLE", "order_id": order["order_id"], "filled_quanta": 0,
                 "residual_holds": copy.deepcopy(order["residual_holds"])}
    if wrong == "FILLS":
        operation["filled_quanta"] = 1
    else:
        operation["residual_holds"]["USDT"] -= 1
    result, _ = submit(tmp_path, clock, terminal, operation)
    assert result["report"]["status"] == "ORDER_OBSERVATION_QUARANTINED"
    assert native_order(result)["residual_holds"] == order["residual_holds"]
    assert result["report"]["account"]["balances"] == terminal["report"]["account"]["balances"]


def test_revision_budget_preserves_room_for_explicit_native_closure(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_order_actions, "MAX_REVISIONS", 5)
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    fill = {"type": "FILL", "order_id": opened["pending_order_ids"][0], "quantity_quanta": 100000000}
    # A partial fill with an unknown terminal quantity must reserve terminal,
    # possible late fill and settlement, not just the two-step happy path.
    with pytest.raises(ValueError, match="retain room"):
        submit(tmp_path, clock, opened, fill)
    assert persistent_paper.read_paper_account(root, "case-1") == opened
    monkeypatch.setattr(paper_order_actions, "MAX_REVISIONS", 6)
    partial, _ = submit(tmp_path, clock, opened, fill)
    with pytest.raises(ValueError, match="retain room"):
        observe(tmp_path, clock, partial, "WORKING")
    assert persistent_paper.read_paper_account(root, "case-1") == partial
    terminal = observe(tmp_path, clock, partial, "TERMINAL", 100000000)
    closed = settle(tmp_path, clock, terminal)
    assert closed["revision"] == 5 and not closed["pending_order_ids"]


def test_admission_timing_does_not_claim_automatic_settlement(tmp_path, monkeypatch):
    root, _, _ = setup(tmp_path, monkeypatch)
    result = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    context = next(iter(result["report"]["order_transition"]["planner"]["contexts"].values()))["body"]
    settlement = next(row for row in context["timing"]["clocks"] if row["name"] == "settlement")
    assert "later explicit observations" in settlement["rule"]
    assert result["report"]["context_timing_scope"] == "PLANNED_SERVICE_WINDOWS_NOT_FILL_OR_SETTLEMENT_GUARANTEES"
    assert result["pending_order_ids"] and native_order(result)["filled_quanta"] == 0


@pytest.mark.parametrize("same_identity", [True, False])
def test_concurrent_order_actions_commit_one_revision_and_one_fill(tmp_path, monkeypatch, same_identity):
    root, _, _ = setup(tmp_path, monkeypatch)
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    first = action({"type": "FILL", "order_id": opened["pending_order_ids"][0], "quantity_quanta": 100000000}, revision=2)
    second = copy.deepcopy(first)
    if not same_identity:
        second["request_id"] = second["evidence"]["observation_id"] = "racing-fill"

    def invoke(request):
        try:
            return paper_order_actions.apply_paper_order_action(root, request)
        except ValueError as error:
            return str(error)

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(invoke, (first, second)))
    successes = [row for row in outcomes if type(row) is dict]
    assert len(successes) == (2 if same_identity else 1)
    state = persistent_paper.read_paper_account(root, "case-1")
    assert state["revision"] == 3 and balance(state, "BTC") == 100000000
    assert all(row == state for row in successes)
    if not same_identity:
        assert any(type(row) is str and "stale expected" in row for row in outcomes)


def test_noop_treasury_publication_prevents_backdated_order_observation(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    clock[0] += timedelta(seconds=6)
    monkeypatch.setattr(paper_treasury_actions, "now_utc", lambda: clock[0])
    request = treasury_request({"type": "SET_RESERVE", "treasury": {"minimum_buffer": "0", "liabilities": []},
                                "reason_ref": "actual-receipt-clock"})
    request.update(expected_account_revision=2, as_of=iso(clock[0] - timedelta(seconds=5)))
    state = paper_treasury_actions.apply_paper_treasury_action(root, request)
    assert state["report"]["financial_head"] == opened["report"]["financial_head"]
    earlier = action({"type": "OBSERVE", "order_id": state["pending_order_ids"][0], "event": "WORKING", "quantity_quanta": None},
                     revision=3, at=clock[0] - timedelta(seconds=4))
    with pytest.raises(ValueError, match="precedes authoritative"):
        paper_order_actions.apply_paper_order_action(root, earlier)
    assert persistent_paper.read_paper_account(root, "case-1") == state


def test_replacement_cannot_change_parent_side_implicitly(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    order_id = opened["pending_order_ids"][0]
    partial, _ = submit(tmp_path, clock, opened, {"type": "FILL", "order_id": order_id, "quantity_quanta": 100000000})
    terminal = observe(tmp_path, clock, partial, "TERMINAL", 100000000)
    closed = settle(tmp_path, clock, terminal)
    with pytest.raises(ValueError, match="instrument and side"):
        paper_order_actions.apply_paper_order_action(root, admission(revision=closed["revision"], at=clock[0],
            identity="changed-side", target="0", replacement=order_id), evidence_root=tmp_path / "evidence")
    assert persistent_paper.read_paper_account(root, "case-1") == closed


def test_maximum_fill_count_is_frozen_at_original_admission(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    request = admission()
    request["operation"]["max_fill_events"] = 1
    opened = paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence")
    order_id = opened["pending_order_ids"][0]
    partial, _ = submit(tmp_path, clock, opened, {"type": "FILL", "order_id": order_id, "quantity_quanta": 100000000})
    excess, _ = submit(tmp_path, clock, partial, {"type": "FILL", "order_id": order_id, "quantity_quanta": 100000000})
    assert excess["report"]["status"] == "ORDER_OBSERVATION_QUARANTINED"
    assert "maximum fill count" in excess["report"]["reason"]
    assert balance(excess, "BTC") == 100000000


@pytest.mark.parametrize("field", ["owner_id", "mandate_id"])
def test_order_observation_cannot_cross_immutable_account_scope(tmp_path, monkeypatch, field):
    root, _, _ = setup(tmp_path, monkeypatch)
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    request = action({"type": "FILL", "order_id": opened["pending_order_ids"][0], "quantity_quanta": 100000000}, revision=2)
    request[field] = "foreign"
    with pytest.raises(ValueError, match="initialized account mandate"):
        paper_order_actions.apply_paper_order_action(root, request)
    assert persistent_paper.read_paper_account(root, "case-1") == opened
