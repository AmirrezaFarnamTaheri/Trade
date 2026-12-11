"""Explicit pending orders retain native money, FIFO and once-only lifecycle semantics."""

from datetime import timedelta
from fractions import Fraction

import pytest

from gym.domain.model import iso
from gym.domain.paper_order_actions import SCHEMA, validate_request
from gym.services import experiment_registry, paper_order_actions, persistent_paper
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.paper_controller_policy import rolling_budget
from tests.support import START
from tests.test_decision_workflow import proposal, source_fixture
from tests.test_paper_controller_contracts import plan
from tests.test_persistent_paper import decision, opening


def action(operation, *, revision=1, at=START, identity=None):
    identity = identity or f"order-step-{revision}"
    return {"schema": SCHEMA, "request_id": identity, "owner_id": "declared-owner",
        "mandate_id": "research-mandate", "account_id": "case-1", "expected_account_revision": revision,
        "as_of": iso(at), "expires_at": iso(at + timedelta(minutes=5)), "max_observation_age_seconds": 60,
        "evidence": {"basis": "DECLARED_PAPER_SCENARIO", "observation_id": identity,
                     "observed_at": iso(at), "known_at": iso(at), "source_ref": "local-test-scenario"},
        "operation": operation}


def admission(*, revision=1, at=START, identity=None, target="0.4", replacement=None):
    value = action({}, revision=revision, at=at, identity=identity)
    native = decision()
    native.update(request_id=value["request_id"], expected_account_revision=revision, as_of=value["as_of"],
                  expires_at=value["expires_at"], proposals=[{**proposal(), "target_weight": target}])
    native["markets"][0].update(bid="100" if target == "0" else "99", ask="101" if target == "0" else "100",
                                observed_at=iso(at), available_at=iso(at))
    value["operation"] = {"type": "ADMIT", "decision": native, "replaces_order_id": replacement,
                          "lease_seconds": 60, "max_fill_events": 4}
    return value


def setup(tmp_path, monkeypatch, initial=None):
    clock = [START]
    for module in (experiment_registry, paper_order_actions, persistent_paper):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    source_fixture(tmp_path / "evidence")
    root = tmp_path / "account"
    state = persistent_paper.initialize_paper_account(root, initial or opening())
    return root, clock, state


def submit(tmp_path, clock, previous, operation):
    clock[0] += timedelta(seconds=1)
    request = action(operation, revision=previous["revision"], at=clock[0])
    return paper_order_actions.apply_paper_order_action(tmp_path / "account", request), request


def observe(tmp_path, clock, previous, event, quantity=None):
    order_id = previous["pending_order_ids"][0]
    return submit(tmp_path, clock, previous, {"type": "OBSERVE", "order_id": order_id,
                                           "event": event, "quantity_quanta": quantity})[0]


def native_order(state, order_id=None):
    return next(row for row in state["order_continuity"]["orders"] if order_id is None or row["order_id"] == order_id)


def balance(state, asset, kind="ASSET_AVAILABLE"):
    return sum(int(row["quanta"]) for row in state["report"]["account"]["balances"]
               if row["asset"] == asset and row["class"] == kind)


def settle(tmp_path, clock, previous):
    order = native_order(previous, previous["pending_order_ids"][0])
    return submit(tmp_path, clock, previous, {"type": "SETTLE", "order_id": order["order_id"],
        "filled_quanta": order["filled_quanta"], "residual_holds": order["residual_holds"]})[0]


def test_strict_order_contract_keeps_scope_identity_and_explicit_paper_evidence():
    validate_request(admission())
    mutations = [lambda x: x["evidence"].update(basis="VENUE_CONFIRMED"),
                 lambda x: x["operation"].update(max_fill_events=33),
                 lambda x: x["operation"]["decision"].update(request_id="another"),
                 lambda x: x["operation"]["decision"]["mandate"].update(owner_id="another"),
                 lambda x: x["evidence"].update(known_at=iso(START + timedelta(seconds=1)))]
    for mutate in mutations:
        request = admission()
        mutate(request)
        with pytest.raises(ValueError):
            validate_request(request)


def test_pending_partial_cancel_ack_settlement_and_safe_replacement(tmp_path, monkeypatch):
    initial = opening()
    initial["treasury"] = {"minimum_buffer": "100", "liabilities": []}
    root, clock, _ = setup(tmp_path, monkeypatch, initial)
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    order_id = opened["pending_order_ids"][0]
    assert native_order(opened)["lifecycle"] == "SUBMITTING"
    assert balance(opened, "USDT", "RESERVATION_HOLD") > 100000000
    worked = observe(tmp_path, clock, opened, "WORKING")
    partial, request = submit(tmp_path, clock, worked, {"type": "FILL", "order_id": order_id, "quantity_quanta": 100000000})
    assert balance(partial, "BTC") == 100000000
    assert partial["report"]["orders"][0]["fills"][0]["fill"]["quote_quanta"] == 100000000
    assert partial["report"]["orders"][0]["fills"][0]["fill"]["fee_quanta"] == 100000
    assert paper_order_actions.apply_paper_order_action(root, request) == partial
    cancelling = observe(tmp_path, clock, partial, "BEGIN_CANCEL")
    cancelled = observe(tmp_path, clock, cancelling, "CANCEL_ACK")
    assert native_order(cancelled)["residual_holds"] == native_order(partial)["residual_holds"]
    assert native_order(cancelled)["cancellation"] == "ACKNOWLEDGED"
    with pytest.raises(ValueError, match="settlement"):
        paper_order_actions.apply_paper_order_action(root, admission(revision=cancelled["revision"], at=clock[0],
            identity="premature-replacement", replacement=order_id), evidence_root=tmp_path / "evidence")
    terminal = observe(tmp_path, clock, cancelled, "TERMINAL", 100000000)
    closed = settle(tmp_path, clock, terminal)
    assert not closed["pending_order_ids"]
    assert native_order(closed)["settlement"] == "SETTLED"
    assert balance(closed, "USDT") == 799900000
    assert balance(closed, "USDT", "RESERVATION_HOLD") == 100000000
    assert closed["report"]["account"]["lots"][0]["cost_basis_quanta"] == 100100000
    clock[0] += timedelta(seconds=1)
    replacement = paper_order_actions.apply_paper_order_action(root, admission(revision=closed["revision"], at=clock[0],
        identity="safe-replacement", replacement=order_id), evidence_root=tmp_path / "evidence")
    assert replacement["pending_order_ids"] != [order_id]
    assert replacement["report"]["order_contract"]["replaces_order_id"] == order_id


def test_sell_partial_fifo_clearing_and_settlement_are_exact(tmp_path, monkeypatch):
    initial = opening()
    initial["opening_positions"] = [{"symbol": "BTCUSDT", "quantity": "2", "cost_basis_quote": "150"}]
    root, clock, _ = setup(tmp_path, monkeypatch, initial)
    opened = paper_order_actions.apply_paper_order_action(root, admission(target="0"), evidence_root=tmp_path / "evidence")
    order_id = opened["pending_order_ids"][0]
    partial, _ = submit(tmp_path, clock, opened, {"type": "FILL", "order_id": order_id, "quantity_quanta": 75000000})
    assert balance(partial, "USDT") == 1000000000
    expected_proceeds = Fraction(3, 4) * 100 * Fraction(999, 1000)
    assert balance(partial, "USDT", "CLEARING_UNSETTLED") == expected_proceeds * 1000000
    lot = partial["report"]["account"]["lots"][0]
    assert lot["open_quanta"] == 125000000 and lot["cost_basis_quanta"] == 93750000
    terminal = observe(tmp_path, clock, partial, "TERMINAL", 75000000)
    closed = settle(tmp_path, clock, terminal)
    assert balance(closed, "USDT") == 1074925000
    assert balance(closed, "BTC") == 125000000
    assert balance(closed, "USDT", "CLEARING_UNSETTLED") == 0
    assert not native_order(closed)["residual_holds"]


def test_unknown_delivery_and_cancel_keep_holds_for_terminal_late_fill(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    order_id, holds = opened["pending_order_ids"][0], native_order(opened)["residual_holds"]
    state = opened
    for event in ("DELIVERY_UNKNOWN", "BEGIN_CANCEL", "CANCEL_UNKNOWN", "CANCEL_ACK"):
        state = observe(tmp_path, clock, state, event)
        assert native_order(state)["residual_holds"] == holds
    state, _ = submit(tmp_path, clock, state, {"type": "FILL", "order_id": order_id, "quantity_quanta": 100000000})
    state = observe(tmp_path, clock, state, "TERMINAL", 200000000)
    state, _ = submit(tmp_path, clock, state, {"type": "FILL", "order_id": order_id, "quantity_quanta": 100000000})
    state = settle(tmp_path, clock, state)
    assert balance(state, "BTC") == 200000000 and balance(state, "USDT") == 799800000
    assert persistent_paper.read_paper_account(root, "case-1") == state


def test_normal_decision_refuses_pending_order_before_durable_registration(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    request = decision()
    request.update(expected_account_revision=opened["revision"], request_id="normal-decision")
    with pytest.raises(ValueError, match="explicit order continuation"):
        persistent_paper.persistent_paper_decision(root, request, evidence_root=tmp_path / "evidence")
    with ExperimentRegistry(root, store="demo") as registry:
        assert not registry.conn.execute("SELECT id FROM events WHERE json_extract(body,'$.record_type')='DECISION'").fetchall()
    terminal = observe(tmp_path, clock, opened, "REJECTED")
    closed = settle(tmp_path, clock, terminal)
    assert not closed["pending_order_ids"] and balance(closed, "USDT") == 1000000000


def test_invalid_observed_fill_is_retained_and_freezes_new_admission(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    order = native_order(opened)
    quarantined, request = submit(tmp_path, clock, opened, {"type": "FILL", "order_id": order["order_id"],
        "quantity_quanta": order["requested_quanta"] + 100000000})
    assert quarantined["report"]["status"] == "ORDER_OBSERVATION_QUARANTINED"
    assert quarantined["report"]["account"]["reconciliation_breaks"] == 1
    assert quarantined["report"]["account"]["balances"] == opened["report"]["account"]["balances"]
    assert native_order(quarantined)["residual_holds"] == order["residual_holds"]
    assert paper_order_actions.apply_paper_order_action(root, request) == quarantined
    assert persistent_paper.read_paper_account(root, "case-1") == quarantined
    with pytest.raises(ValueError, match="quarantined"):
        paper_order_actions.apply_paper_order_action(root, admission(revision=quarantined["revision"], at=clock[0],
            identity="new-after-quarantine"), evidence_root=tmp_path / "evidence")


def test_rolling_budget_counts_admission_once_and_only_new_partial_fill_principal(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    order_id = opened["pending_order_ids"][0]
    partial, request = submit(tmp_path, clock, opened, {"type": "FILL", "order_id": order_id, "quantity_quanta": 100000000})
    assert paper_order_actions.apply_paper_order_action(root, request) == partial
    second, _ = submit(tmp_path, clock, partial, {"type": "FILL", "order_id": order_id, "quantity_quanta": 50000000})
    terminal = observe(tmp_path, clock, second, "TERMINAL", 150000000)
    closed = settle(tmp_path, clock, terminal)
    with ExperimentRegistry(root, store="demo") as registry:
        budget = rolling_budget(registry, {"request": plan()}, closed, clock[0])
    assert budget["committed_decisions"] == 1
    assert budget["committed_principal_quote_quanta"] == 150000000
    assert budget["included_state_ids"] == [opened["state_id"], partial["state_id"], second["state_id"]]
    assert budget["remaining_principal_quote_quanta"] == 550000000
