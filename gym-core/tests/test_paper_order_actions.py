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


def guarded_fixture(tmp_path, monkeypatch, *, gross=Fraction(1, 2)):
    from gym.domain.spot_risk import (
        SpotAdmissionRisk,
        SpotGrossRiskPolicy,
        illustrative_spot_stresses,
    )
    from gym.domain.strategy import digest

    root, clock, initial = setup(tmp_path, monkeypatch)
    peer = tmp_path / "peer"
    other = persistent_paper.initialize_paper_account(peer, {
        **opening(), "account_id": "peer", "initialization_id": "peer-opening",
        "opening_cash": "100", "opening_positions": []})
    marks = {"BTC": Fraction(100), "ETH": Fraction(10)}
    policy = SpotGrossRiskPolicy("USDT", marks, gross, illustrative_spot_stresses(marks, "USDT"))
    guard = {"schema": "tradinggym-paper-order-portfolio-guard/1",
             "journal_refs": [digest(str((path / "experiments.sqlite3").resolve())) for path in (root, peer)],
             "members": [{"journal_index": index, "account_id": row["account_id"],
                          "expected_state_id": row["state_id"]} for index, row in enumerate((initial, other))],
             "risk": SpotAdmissionRisk(policy, 0).body()}
    return root, peer, clock, initial, other, {**admission(), "portfolio_guard": guard}


def test_guarded_order_checks_exact_native_order_and_preserves_peer(tmp_path, monkeypatch):
    root, peer, clock, initial, other, request = guarded_fixture(tmp_path, monkeypatch)
    peer_before = (peer / "experiments.sqlite3").read_bytes()
    result = paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence",
                                                        peer_roots=[peer])
    proof = result["report"]["portfolio_guard"]
    assert proof["allowed"] and proof["atomic_local_publication"] and not result["report"]["funded_authority"]
    assert proof["order_id"] == result["pending_order_ids"][0]
    assert proof["members"] == request["portfolio_guard"]["members"]
    assert proof["financial_head"] == result["report"]["financial_head"]
    assert persistent_paper.read_paper_account(peer, "peer") == other
    assert (peer / "experiments.sqlite3").read_bytes() == peer_before
    clock[0] += timedelta(minutes=10)
    assert paper_order_actions.apply_paper_order_action(root, request, peer_roots=[peer]) == result
    assert persistent_paper.read_paper_account(root, "case-1") == result


def test_guarded_order_denial_rolls_back_registration_and_financial_state(tmp_path, monkeypatch):
    root, peer, _, initial, other, request = guarded_fixture(tmp_path, monkeypatch, gross=Fraction(0))
    with pytest.raises(ValueError, match="RISK_LIMIT_BREACH"):
        paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence", peer_roots=[peer])
    assert persistent_paper.read_paper_account(root, "case-1") == initial
    assert persistent_paper.read_paper_account(peer, "peer") == other
    with ExperimentRegistry(root, store="demo") as registry:
        assert registry.conn.execute("SELECT count(*) FROM events WHERE json_extract(body,'$.record_type')='ORDER_ACTION'").fetchone()[0] == 0


@pytest.mark.parametrize("mutation", ["state", "path", "member", "missing_peer"])
def test_guarded_order_rejects_unbound_peer_inputs(tmp_path, monkeypatch, mutation):
    root, peer, _, initial, _, request = guarded_fixture(tmp_path, monkeypatch)
    guard = request["portfolio_guard"]
    peers = [peer]
    if mutation == "state":
        guard["members"][1]["expected_state_id"] = "0" * 64
    elif mutation == "path":
        guard["journal_refs"][1] = "0" * 64
    elif mutation == "member":
        guard["members"].pop(0)
    else:
        peers = []
    with pytest.raises(ValueError):
        paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence", peer_roots=peers)
    assert persistent_paper.read_paper_account(root, "case-1") == initial


def test_guarded_order_locks_peer_and_rolls_back_after_publication_failure(tmp_path, monkeypatch):
    import sqlite3
    from contextlib import closing

    root, peer, _, initial, other, request = guarded_fixture(tmp_path, monkeypatch)
    publish = paper_order_actions._publish

    def interrupted(registry, registration):
        with closing(sqlite3.connect(peer / "experiments.sqlite3", timeout=0)) as competing:
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                competing.execute("BEGIN IMMEDIATE")
        publish(registry, registration)
        raise RuntimeError("interrupted before atomic commit")

    with monkeypatch.context() as fault:
        fault.setattr(paper_order_actions, "_publish", interrupted)
        with pytest.raises(RuntimeError, match="before atomic commit"):
            paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence", peer_roots=[peer])
    assert persistent_paper.read_paper_account(root, "case-1") == initial
    assert persistent_paper.read_paper_account(peer, "peer") == other
    result = paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence", peer_roots=[peer])
    assert result["revision"] == 2


def test_guarded_order_resend_requires_same_group_and_policy(tmp_path, monkeypatch):
    import copy

    root, peer, clock, _, _, request = guarded_fixture(tmp_path, monkeypatch)
    opened = paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence", peer_roots=[peer])
    clock[0] += timedelta(seconds=1)
    order_id = opened["pending_order_ids"][0]
    not_sent = paper_order_actions.apply_paper_order_action(root, action({"type": "OBSERVE", "order_id": order_id,
        "event": "NOT_SENT", "quantity_quanta": None}, revision=2, at=clock[0]))
    clock[0] += timedelta(seconds=1)
    resend = action({"type": "OBSERVE", "order_id": order_id, "event": "BEGIN_SEND", "quantity_quanta": None},
                    revision=3, at=clock[0])
    with pytest.raises(ValueError, match="portfolio guard"):
        paper_order_actions.apply_paper_order_action(root, resend)
    resend["portfolio_guard"] = copy.deepcopy(request["portfolio_guard"])
    resend["portfolio_guard"]["members"][0]["expected_state_id"] = not_sent["state_id"]
    changed = copy.deepcopy(resend)
    changed["portfolio_guard"]["risk"]["max_gross_weight"] = "1"
    with pytest.raises(ValueError, match="same.*policy"):
        paper_order_actions.apply_paper_order_action(root, changed, peer_roots=[peer])
    sent = paper_order_actions.apply_paper_order_action(root, resend, peer_roots=[peer])
    assert sent["revision"] == 4 and sent["report"]["portfolio_guard"]["order_id"] == order_id
    assert native_order(sent)["send_attempts"] == 2


def test_guard_must_be_declared_at_original_admission(tmp_path, monkeypatch):
    root, peer, clock, _, _, request = guarded_fixture(tmp_path, monkeypatch)
    guard = request.pop("portfolio_guard")
    opened = paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence")
    clock[0] += timedelta(seconds=1)
    order_id = opened["pending_order_ids"][0]
    not_sent = paper_order_actions.apply_paper_order_action(root, action({"type": "OBSERVE", "order_id": order_id,
        "event": "NOT_SENT", "quantity_quanta": None}, revision=2, at=clock[0]))
    clock[0] += timedelta(seconds=1)
    resend = action({"type": "OBSERVE", "order_id": order_id, "event": "BEGIN_SEND", "quantity_quanta": None},
                    revision=3, at=clock[0])
    guard["members"][0]["expected_state_id"] = not_sent["state_id"]
    with pytest.raises(ValueError, match="original admission"):
        paper_order_actions.apply_paper_order_action(root, {**resend, "portfolio_guard": guard}, peer_roots=[peer])
    assert persistent_paper.read_paper_account(root, "case-1") == not_sent


@pytest.mark.parametrize("value", [None, 42, False])
def test_order_request_rejects_nonobjects(value):
    with pytest.raises(ValueError):
        validate_request(value)


def test_guarded_cli_and_retry_after_peer_state_changes(tmp_path, monkeypatch, capsys):
    import json

    from gym.cli import main
    from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
    from gym.domain.spot_risk import SpotAdmissionRisk
    from gym.services import paper_financial_actions
    from gym.services.persistent_paper_snapshots import account_scope
    from tests.test_persistent_financial_actions import instruction

    root, peer, clock, _, other, request = guarded_fixture(tmp_path, monkeypatch)
    request_path = tmp_path / "order.json"
    request_path.write_text(json.dumps(request), encoding="utf-8")
    args = ["workbench", "paper-order-action", str(root), str(request_path),
            "--evidence-root", str(tmp_path / "evidence"), "--peer-root", str(peer)]
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["report"]["portfolio_guard"]["allowed"]
    clock[0] += timedelta(seconds=1)
    monkeypatch.setattr(paper_financial_actions, "now_utc", lambda: clock[0])
    risk = SpotAdmissionRisk.from_body(request["portfolio_guard"]["risk"])
    mandate = PortfolioRiskMandate("peer-policy", (account_scope("peer"),), risk.policy, clock[0],
                                 clock[0] + timedelta(minutes=5), "declared-marks", "declared-rights")
    change = instruction(clock[0], 1, "REGISTER_PORTFOLIO_RISK", mandate.body(), account_id="peer")
    change.update(owner_id=other["owner_id"], mandate_id=other["mandate_id"])
    advanced = paper_financial_actions.apply_paper_financial_action(peer, change)
    assert advanced["state_id"] != other["state_id"]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out) == result


def multi_quote_opening():
    from tests.test_paper_instruments import instruments

    primary = instruments()[0]
    alternate = instruments()[0]
    alternate.update(symbol="ETHUSD", denomination_epoch="ETH-6-USD-2")
    alternate["rules"].update(instrument_id="paper:ETHUSD", base_asset="ETH", quote_asset="USD", quote_exponent=2)
    return {**opening(), "schema": "tradinggym-persistent-paper-account/3",
            "instruments": [primary, alternate], "opening_cash_balances": {"USD": "1000"},
            "treasury": {"minimum_buffer": "100", "liabilities": []}}


def multi_quote_admission(initial, quote, *, revision, at, target="0.4"):
    value = admission(revision=revision, at=at, target=target)
    native = value["operation"]["decision"]
    contracts = [row for row in initial["instruments"] if row["rules"]["quote_asset"] == quote]
    symbol = contracts[0]["symbol"]
    native.update(schema="tradinggym-persistent-paper-decision/2", instruments=contracts)
    native["mandate"]["quote_asset"] = quote
    native["markets"][0]["symbol"] = symbol
    native["proposals"][0]["instrument_id"] = "paper:" + symbol
    native["proposals"][0]["evidence"][0]["subject"] = "paper:" + symbol
    return value


def enroll_multi_quote(root, state, clock, monkeypatch, *, gross=Fraction(1, 2), foreign=True):
    from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
    from gym.domain.spot_risk import SpotGrossRiskPolicy, illustrative_spot_stresses
    from gym.services import paper_financial_actions
    from gym.services.persistent_paper_snapshots import account_scope
    from tests.test_persistent_financial_actions import instruction

    monkeypatch.setattr(paper_financial_actions, "now_utc", lambda: clock[0])
    marks = {row["rules"]["base_asset"]: Fraction(100) for row in state["instruments"]}
    cash = {row["rules"]["quote_asset"]: Fraction(1) for row in state["instruments"]
            if row["rules"]["quote_asset"] != "USDT"} if foreign else {}
    policy = SpotGrossRiskPolicy("USDT", marks, gross, illustrative_spot_stresses(marks, "USDT", cash), cash)
    mandate = PortfolioRiskMandate("mixed-quote", (account_scope("case-1"),), policy, clock[0],
                                 clock[0] + timedelta(minutes=10), "declared-marks", "declared-rights")
    value = instruction(clock[0], state["revision"], "REGISTER_PORTFOLIO_RISK", mandate.body(), account_id="case-1")
    value.update(owner_id=state["owner_id"], mandate_id=state["mandate_id"])
    return paper_financial_actions.apply_paper_financial_action(root, value)


def test_multi_quote_native_orders_preserve_cash_custody_and_lot_denomination(tmp_path, monkeypatch):
    initial = multi_quote_opening()
    root, clock, state = setup(tmp_path, monkeypatch, initial)
    source_fixture(tmp_path / "evidence", symbol="SOLUSDT")
    source_fixture(tmp_path / "evidence", symbol="ETHUSD")
    assert balance(state, "USDT") == 900_000_000 and balance(state, "USD") == 100_000
    state = enroll_multi_quote(root, state, clock, monkeypatch)
    for quote, base, factor, other in [("USDT", "SOL", 1_000_000, "USD"), ("USD", "ETH", 100, "USDT")]:
        clock[0] += timedelta(seconds=1)
        before_other = balance(state, other)
        request = multi_quote_admission(initial, quote, revision=state["revision"], at=clock[0])
        admitted = paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence")
        order_id = admitted["pending_order_ids"][0]
        filled, _ = submit(tmp_path, clock, admitted, {"type": "FILL", "order_id": order_id, "quantity_quanta": 1_000_000})
        terminal = observe(tmp_path, clock, filled, "TERMINAL", 1_000_000)
        state = settle(tmp_path, clock, terminal)
        assert balance(state, other) == before_other and balance(state, base) == 1_000_000
        assert state["report"]["principal_quote"] == {"asset": quote, "atomic_exponent": 6 if quote == "USDT" else 2}
        lot = next(row for row in state["report"]["account"]["lots"] if row["identity"]["holding_asset"] == base)
        assert lot["identity"]["cost_basis_asset"] == quote
        assert lot["cost_basis_quanta"] == 1001 * factor // 10
        assert paper_order_actions.apply_paper_order_action(root, request) == admitted
    assert balance(state, "USDT", "RESERVATION_HOLD") == 100_000_000
    assert persistent_paper.read_paper_account(root, "case-1") == state


@pytest.mark.parametrize("mutation", ["duplicate_base", "bad_cash", "primary_cash_duplicate", "cash_base"])
def test_multi_quote_opening_rejects_ambiguous_scales_and_cash_roles(tmp_path, mutation):
    value = multi_quote_opening()
    row = value["instruments"][1]
    if mutation == "duplicate_base":
        row.update(symbol="SOLUSD")
        row["rules"].update(instrument_id="paper:SOLUSD", base_asset="SOL")
    elif mutation == "bad_cash":
        value["opening_cash_balances"]["USD"] = "1.001"
    elif mutation == "primary_cash_duplicate":
        value["opening_cash_balances"]["USDT"] = "100"
    else:
        row.update(symbol="USDTUSD")
        row["rules"].update(instrument_id="paper:USDTUSD", base_asset="USDT")
    with pytest.raises(ValueError):
        persistent_paper.initialize_paper_account(tmp_path, value)
    assert not (tmp_path / "experiments.sqlite3").exists()


def test_multi_quote_requires_complete_current_mandate_and_pinned_sleeve(tmp_path, monkeypatch):
    initial = multi_quote_opening()
    root, clock, state = setup(tmp_path, monkeypatch, initial)
    source_fixture(tmp_path / "evidence", symbol="ETHUSD")
    request = multi_quote_admission(initial, "USD", revision=1, at=clock[0])
    with pytest.raises(ValueError, match="risk mandate"):
        paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence")
    with pytest.raises(ValueError, match="cash|quote"):
        enroll_multi_quote(root, state, clock, monkeypatch, foreign=False)
    state = enroll_multi_quote(root, state, clock, monkeypatch)
    request = multi_quote_admission(initial, "USD", revision=state["revision"], at=clock[0])
    request["operation"]["decision"]["instruments"][0] = {**initial["instruments"][1], "source_ref": "different"}
    with pytest.raises(ValueError, match="immutable.*instrument"):
        persistent_paper.persistent_paper_decision(root, request["operation"]["decision"], evidence_root=tmp_path / "evidence")
    with pytest.raises(ValueError, match="immutable.*instrument"):
        paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence")
    assert persistent_paper.read_paper_account(root, "case-1") == state


def test_multi_quote_risk_uses_all_holdings_and_not_only_selected_sleeve(tmp_path, monkeypatch):
    initial = multi_quote_opening()
    initial["opening_positions"] = [{"symbol": "SOLUSDT", "quantity": "8", "cost_basis_quote": "800"},
                                    {"symbol": "ETHUSD", "quantity": "1", "cost_basis_quote": "90.01"}]
    root, clock, state = setup(tmp_path, monkeypatch, initial)
    source_fixture(tmp_path / "evidence", symbol="ETHUSD")
    lots = {row["identity"]["holding_asset"]: row for row in state["report"]["account"]["lots"]}
    assert lots["SOL"]["cost_basis_quanta"] == 800_000_000
    assert lots["ETH"]["cost_basis_quanta"] == 9001 and lots["ETH"]["identity"]["cost_basis_asset"] == "USD"
    state = enroll_multi_quote(root, state, clock, monkeypatch, gross=Fraction(1, 10))
    request = multi_quote_admission(initial, "USD", revision=state["revision"], at=clock[0])
    with pytest.raises(ValueError, match="RISK_LIMIT_BREACH"):
        paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence")
    assert persistent_paper.read_paper_account(root, "case-1") == state
    request = multi_quote_admission(initial, "USD", revision=state["revision"], at=clock[0], target="0")
    admitted = paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence")
    filled, _ = submit(tmp_path, clock, admitted, {"type": "FILL", "order_id": admitted["pending_order_ids"][0],
                                                 "quantity_quanta": 1_000_000})
    closed = settle(tmp_path, clock, observe(tmp_path, clock, filled, "TERMINAL", 1_000_000))
    lot = next(row for row in closed["report"]["account"]["lots"] if row["identity"]["holding_asset"] == "ETH")
    assert lot["open_quanta"] == lot["cost_basis_quanta"] == 0
    assert lot["realized_pnl_quanta"] == 989 and balance(closed, "USD") == 109990
    assert balance(closed, "SOL") == 8_000_000 and balance(closed, "USDT") == 900_000_000


def test_multi_quote_controller_cannot_sum_incompatible_native_quanta(tmp_path, monkeypatch):
    from gym.services.paper_controller_records import register_plan

    root, clock, state = setup(tmp_path, monkeypatch, multi_quote_opening())
    with pytest.raises(ValueError, match="multi-quote.*controller"):
        register_plan(root, plan(), {}, "demo")
    with ExperimentRegistry(root, store="demo") as registry:
        budget = rolling_budget(registry, {"request": plan()}, state, clock[0])
        assert budget["quote_asset"] == "USDT" and budget["committed_principal_quote_quanta"] == 0
        assert budget["committed_principal_by_quote"] == {"USD": {"atomic_exponent": 2, "quanta": 0},
                                                           "USDT": {"atomic_exponent": 6, "quanta": 0}}
        with pytest.raises(ValueError, match="declared.*quote|quote.*declared"):
            rolling_budget(registry, {"request": {**plan(), "quote_asset": "TMN"}}, state, clock[0])


def test_multi_quote_controls_accept_encumbered_cash_without_available_balance(tmp_path, monkeypatch):
    from gym.domain.paper_financial_actions import require_spot_financial_controls

    initial = multi_quote_opening()
    root, clock, state = setup(tmp_path, monkeypatch, initial)
    state = enroll_multi_quote(root, state, clock, monkeypatch)
    account = state["report"]["account"]
    usd = next(row for row in account["balances"] if row["asset"] == "USD" and row["class"] == "ASSET_AVAILABLE")
    usd.update({"class": "RESERVATION_HOLD", "sub_key": "native-order"})
    require_spot_financial_controls(account, initial, clock[0])
    usd["atomic_exponent"] = 6
    with pytest.raises(ValueError, match="denomination"):
        require_spot_financial_controls(account, initial, clock[0])


def test_multi_quote_zero_decimal_cash_orders_settle_without_rounding_leak(tmp_path, monkeypatch):
    from tests.test_paper_instruments import instruments

    initial = multi_quote_opening()
    for asset, base in (("IRR", "BTC"), ("TMN", "XRP")):
        row = instruments()[0]
        symbol = base + asset
        row.update(symbol=symbol, denomination_epoch=base + "-6-" + asset + "-0")
        row["rules"].update(instrument_id="paper:" + symbol, base_asset=base, quote_asset=asset,
                            quote_exponent=0, price_tick="1")
        initial["instruments"].append(row)
        initial["opening_cash_balances"][asset] = "1000"
    root, clock, state = setup(tmp_path, monkeypatch, initial)
    state = enroll_multi_quote(root, state, clock, monkeypatch)
    for asset, base in (("IRR", "BTC"), ("TMN", "XRP")):
        source_fixture(tmp_path / "evidence", symbol=base + asset)
        clock[0] += timedelta(seconds=1)
        request = multi_quote_admission(initial, asset, revision=state["revision"], at=clock[0])
        admitted = paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence")
        filled, _ = submit(tmp_path, clock, admitted, {"type": "FILL", "order_id": admitted["pending_order_ids"][0],
                                                     "quantity_quanta": 1_000_000})
        state = settle(tmp_path, clock, observe(tmp_path, clock, filled, "TERMINAL", 1_000_000))
        assert balance(state, asset) == 899  # integer principal 100 and rounded-up fee 1
        assert state["report"]["principal_quote"] == {"asset": asset, "atomic_exponent": 0}
        lot = next(row for row in state["report"]["account"]["lots"] if row["identity"]["holding_asset"] == base)
        assert lot["identity"]["cost_basis_asset"] == asset and lot["cost_basis_quanta"] == 101
    assert balance(state, "USDT") == 900_000_000 and balance(state, "USD") == 100_000
    assert persistent_paper.read_paper_account(root, "case-1") == state


def test_multi_quote_distinct_pending_orders_interleave_without_cross_spending(tmp_path, monkeypatch):
    initial = multi_quote_opening()
    root, clock, state = setup(tmp_path, monkeypatch, initial)
    for symbol in ("SOLUSDT", "ETHUSD"):
        source_fixture(tmp_path / "evidence", symbol=symbol)
    state = enroll_multi_quote(root, state, clock, monkeypatch)
    requests, ids = [], []
    for asset in ("USDT", "USD"):
        clock[0] += timedelta(seconds=1)
        request = multi_quote_admission(initial, asset, revision=state["revision"], at=clock[0], target="0.2")
        other = "USD" if asset == "USDT" else "USDT"
        prior = balance(state, other)
        state = paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence")
        requests.append((request, state))
        ids.append(state["report"]["order_contract"]["order_id"])
        assert balance(state, other) == prior
        assert set(state["pending_order_ids"]) == set(ids)
    clock[0] += timedelta(seconds=1)
    request = multi_quote_admission(initial, "USD", revision=state["revision"], at=clock[0], target="0.2")
    with pytest.raises(ValueError, match="settlement|sleeve"):
        paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence")
    assert persistent_paper.read_paper_account(root, "case-1") == state
    # Interleave fills and close the second sleeve before the first.
    for order_id in ids:
        state, _ = submit(tmp_path, clock, state, {"type": "FILL", "order_id": order_id, "quantity_quanta": 1_000_000})
    usdt = native_order(state, ids[0])
    for order_id in reversed(ids):
        state, _ = submit(tmp_path, clock, state, {"type": "OBSERVE", "order_id": order_id,
                                                "event": "TERMINAL", "quantity_quanta": 1_000_000})
        order = native_order(state, order_id)
        state, _ = submit(tmp_path, clock, state, {"type": "SETTLE", "order_id": order_id,
            "filled_quanta": 1_000_000, "residual_holds": order["residual_holds"]})
        if order_id == ids[1]:
            assert native_order(state, ids[0]) == usdt
    assert state["pending_order_ids"] == []
    assert balance(state, "USDT") == 799_900_000 and balance(state, "USD") == 89_990
    assert balance(state, "USDT", "RESERVATION_HOLD") == 100_000_000
    assert balance(state, "SOL") == balance(state, "ETH") == 1_000_000
    with ExperimentRegistry(root, store="demo") as registry:
        for quote, exponent, spent, left in (("USDT", 6, 100_000_000, 600_000_000),
                                              ("USD", 2, 10_000, 60_000)):
            budget = rolling_budget(registry, {"request": {**plan(), "quote_asset": quote}}, state, clock[0])
            assert budget["quote_asset"] == quote and budget["quote_atomic_exponent"] == exponent
            assert budget["committed_principal_quote_quanta"] == spent
            assert budget["remaining_principal_quote_quanta"] == left
            assert budget["committed_decisions"] == 2 and budget["remaining_decisions"] == 3
            assert budget["committed_principal_by_quote"] == {"USD": {"atomic_exponent": 2, "quanta": 10_000},
                                                               "USDT": {"atomic_exponent": 6, "quanta": 100_000_000}}
            assert len(budget["included_state_ids"]) == 4
    for request, receipt in requests:
        assert paper_order_actions.apply_paper_order_action(root, request) == receipt
    assert persistent_paper.read_paper_account(root, "case-1") == state


def test_multi_quote_pending_exposure_counts_against_new_sleeve(tmp_path, monkeypatch):
    initial = multi_quote_opening()
    root, clock, state = setup(tmp_path, monkeypatch, initial)
    for symbol in ("SOLUSDT", "ETHUSD"):
        source_fixture(tmp_path / "evidence", symbol=symbol)
    state = enroll_multi_quote(root, state, clock, monkeypatch, gross=Fraction(1, 4))
    first = multi_quote_admission(initial, "USDT", revision=state["revision"], at=clock[0], target="0.4")
    state = paper_order_actions.apply_paper_order_action(root, first, evidence_root=tmp_path / "evidence")
    clock[0] += timedelta(seconds=1)
    second = multi_quote_admission(initial, "USD", revision=state["revision"], at=clock[0], target="0.4")
    with pytest.raises(ValueError, match="RISK_LIMIT_BREACH"):
        paper_order_actions.apply_paper_order_action(root, second, evidence_root=tmp_path / "evidence")
    assert persistent_paper.read_paper_account(root, "case-1") == state


def test_multi_quote_closure_budget_reserves_steps_for_every_pending_order():
    pending = {"lifecycle": "SUBMITTING", "filled_quanta": 0, "terminal_reported_quanta": None}
    planned = {"order_continuity": {"orders": [pending.copy(), pending.copy()]},
               "account": {"balances": []}}
    previous = {"revision": 10, "opening_declaration": opening()}
    with pytest.raises(ValueError, match="closure"):
        paper_order_actions._closure_headroom(previous, planned, limit=16)
    paper_order_actions._closure_headroom(previous, planned, limit=17)



def test_multi_quote_unsettled_sale_proceeds_cannot_fund_another_sleeve(tmp_path, monkeypatch):
    initial = multi_quote_opening()
    initial["opening_positions"] = [{"symbol": "ETHUSD", "quantity": "1", "cost_basis_quote": "90.01"}]
    root, clock, state = setup(tmp_path, monkeypatch, initial)
    for symbol in ("SOLUSDT", "ETHUSD"):
        source_fixture(tmp_path / "evidence", symbol=symbol)
    state = enroll_multi_quote(root, state, clock, monkeypatch)
    sale = multi_quote_admission(initial, "USD", revision=state["revision"], at=clock[0], target="0")
    opened = paper_order_actions.apply_paper_order_action(root, sale, evidence_root=tmp_path / "evidence")
    sale_id = opened["pending_order_ids"][0]
    filled, _ = submit(tmp_path, clock, opened, {"type": "FILL", "order_id": sale_id, "quantity_quanta": 1_000_000})
    assert balance(filled, "USD") == 100_000 and balance(filled, "USD", "CLEARING_UNSETTLED") == 9_990
    clock[0] += timedelta(seconds=1)
    purchase = multi_quote_admission(initial, "USDT", revision=filled["revision"], at=clock[0], target="0.2")
    admitted = paper_order_actions.apply_paper_order_action(root, purchase, evidence_root=tmp_path / "evidence")
    buy_id = admitted["report"]["order_contract"]["order_id"]
    assert balance(admitted, "USD") == 100_000 and balance(admitted, "USD", "CLEARING_UNSETTLED") == 9_990
    buy = native_order(admitted, buy_id)
    terminal, _ = submit(tmp_path, clock, admitted, {"type": "OBSERVE", "order_id": sale_id,
                                                     "event": "TERMINAL", "quantity_quanta": 1_000_000})
    closed, _ = submit(tmp_path, clock, terminal, {"type": "SETTLE", "order_id": sale_id, "filled_quanta": 1_000_000,
                                                    "residual_holds": native_order(terminal, sale_id)["residual_holds"]})
    assert closed["pending_order_ids"] == [buy_id] and native_order(closed, buy_id) == buy
    assert balance(closed, "USD") == 109_990 and balance(closed, "USD", "CLEARING_UNSETTLED") == 0
    assert balance(closed, "USDT") == balance(admitted, "USDT")
    assert persistent_paper.read_paper_account(root, "case-1") == closed


def test_multi_quote_atomic_decision_uses_sleeve_attribution_and_turnover(tmp_path, monkeypatch):
    initial = multi_quote_opening()
    root, clock, state = setup(tmp_path, monkeypatch, initial)
    source_fixture(tmp_path / "evidence", symbol="ETHUSD")
    state = enroll_multi_quote(root, state, clock, monkeypatch)
    request = multi_quote_admission(initial, "USD", revision=state["revision"], at=clock[0])["operation"]["decision"]
    result = persistent_paper.persistent_paper_decision(root, request, evidence_root=tmp_path / "evidence")
    assert result["report"]["status"] == "SIMULATED"
    assert result["report"]["principal_quote"] == {"asset": "USD", "atomic_exponent": 2}
    assert result["report"]["attribution"]["opening_nav"] == "1000"
    assert balance(result, "USDT") == balance(state, "USDT") == 900_000_000
    assert balance(result, "USDT", "RESERVATION_HOLD") == 100_000_000
    principal = sum(fill["fill"]["quote_quanta"] for order in result["report"]["orders"] for fill in order["fills"])
    assert principal > 0 and balance(result, "USD") < 100_000
    with ExperimentRegistry(root, store="demo") as registry:
        budget = rolling_budget(registry, {"request": {**plan(), "quote_asset": "USD"}}, result, clock[0])
        assert budget["committed_principal_quote_quanta"] == principal
        assert budget["committed_principal_by_quote"]["USDT"]["quanta"] == 0
        assert budget["committed_decisions"] == 1
    assert persistent_paper.persistent_paper_decision(root, request, evidence_root=tmp_path / "evidence") == result
    assert persistent_paper.read_paper_account(root, "case-1") == result


def test_managed_multi_quote_controller_uses_primary_risk_and_selected_budget(tmp_path, monkeypatch):
    from gym.services import (
        paper_controller,
        paper_controller_cycle,
        paper_controller_records,
    )
    from gym.services.paper_controller_inputs import publish_controller_input
    from tests.test_paper_controller import run
    from tests.test_paper_controller_contracts import envelope

    initial = multi_quote_opening()
    root, clock, state = setup(tmp_path, monkeypatch, initial)
    source_fixture(tmp_path / "evidence", symbol="ETHUSD")
    state = enroll_multi_quote(root, state, clock, monkeypatch)
    for module in (paper_controller, paper_controller_cycle, paper_controller_records):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    controls = {**plan(), "schema": "tradinggym-paper-controller/3", "quote_asset": "USD",
                "risk_numeraire": "USDT", "max_cycles": 2, "max_new_cycles": 1, "wall_seconds": 30,
                "risk_schedule": [state["report"]["account"]["portfolio_risk_mandate"]]}
    controls["rolling"]["max_notional_quote"] = "110"

    def input_for(sequence):
        native = multi_quote_admission(initial, "USD", revision=1, at=clock[0])["operation"]["decision"]
        del native["request_id"], native["expected_account_revision"]
        return {**envelope(sequence), "decision": native, "produced_at": iso(clock[0])}

    async def inline(root, _action, value, **_kwargs):
        return paper_controller_cycle.execute_controller_cycle(root, value["cycle_id"])

    monkeypatch.setattr(paper_controller, "calculate", inline)
    publish_controller_input(tmp_path / "inbox", input_for(1))
    first = run(root, controls, tmp_path)
    assert first["state"] == "PAUSED_CYCLE_BUDGET", first
    receipt = paper_controller_cycle.saved_controller_cycle(root, first["cycles"][0]["cycle_id"])
    assert receipt["report"]["state"] == "COMPLETED"
    bought = persistent_paper.read_paper_account(root, "case-1")
    assert bought["report"]["status"] == "SIMULATED" and balance(bought, "USD") < 100_000
    assert balance(bought, "USDT") == 900_000_000
    clock[0] += timedelta(seconds=10)
    publish_controller_input(tmp_path / "inbox", input_for(2))
    second = run(root, controls, tmp_path)
    assert second["state"] == "COMPLETED", second
    final = persistent_paper.read_paper_account(root, "case-1")
    with ExperimentRegistry(root, store="demo") as registry:
        budget = rolling_budget(registry, {"request": controls}, final, clock[0])
        assert 0 < budget["committed_principal_quote_quanta"] <= 11_000
        assert budget["committed_decisions"] == 2
        assert budget["committed_principal_by_quote"]["USDT"]["quanta"] == 0
    assert balance(final, "USDT") == 900_000_000
    assert run(root, controls, tmp_path)["workers_started"] == 0
    assert persistent_paper.read_paper_account(root, "case-1") == final


def test_multi_quote_atomic_decision_refuses_unresolved_orders_in_other_sleeve(tmp_path, monkeypatch):
    initial = multi_quote_opening()
    root, clock, state = setup(tmp_path, monkeypatch, initial)
    for symbol in ("SOLUSDT", "ETHUSD"):
        source_fixture(tmp_path / "evidence", symbol=symbol)
    state = enroll_multi_quote(root, state, clock, monkeypatch)
    admitted = paper_order_actions.apply_paper_order_action(root,
        multi_quote_admission(initial, "USDT", revision=state["revision"], at=clock[0]),
        evidence_root=tmp_path / "evidence")
    clock[0] += timedelta(seconds=1)
    native = multi_quote_admission(initial, "USD", revision=admitted["revision"], at=clock[0])["operation"]["decision"]
    with pytest.raises(ValueError, match="unresolved native orders"):
        persistent_paper.persistent_paper_decision(root, native, evidence_root=tmp_path / "evidence")
    assert persistent_paper.read_paper_account(root, "case-1") == admitted


def test_multi_quote_native_controller_uses_actual_sleeve_signal_and_retains_other_holdings(tmp_path, monkeypatch):
    from decimal import Decimal

    from gym.domain.model import BookTop, InstrumentId
    from gym.services import (
        paper_controller,
        paper_controller_cycle,
        paper_controller_records,
        paper_controller_source,
        paper_market_producer,
    )
    from tests.support import market_db
    from tests.test_paper_market_producer_source import request as producer_request
    from tests.test_paper_native_controller import inline, run

    initial = multi_quote_opening()
    initial["opening_positions"] = [{"symbol": "SOLUSDT", "quantity": "1", "cost_basis_quote": "100"}]
    root, clock, state = setup(tmp_path, monkeypatch, initial)
    state = enroll_multi_quote(root, state, clock, monkeypatch)
    for module in (paper_controller, paper_controller_cycle, paper_controller_records, paper_controller_source, paper_market_producer):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    seed = producer_request(state["state_id"])
    seed.update(schema="tradinggym-paper-market-producer/2", expected_account_revision=state["revision"],
                symbols=["ETHUSD"], instruments=[initial["instruments"][1]])
    seed["mandate"]["quote_asset"] = "USD"
    controls = {**plan(), "schema": "tradinggym-paper-controller/3", "quote_asset": "USD",
                "risk_numeraire": "USDT", "max_cycles": 2, "max_new_cycles": 2, "wall_seconds": 60,
                "execution_policy": "DECLARED_ENTRY_EXIT_V1",
                "risk_schedule": [state["report"]["account"]["portfolio_risk_mandate"]]}
    controls["rolling"]["max_notional_quote"] = "2000"
    db = market_db(tmp_path / "market", [])
    db.upsert_instrument(InstrumentId.wallex("ETHUSD", "ETH", "USD"), {},
                         {"stepSize": 6, "minQty": "0.001", "minNotional": "5"}, "SYNTHETIC_PRODUCER_TERMS", START)
    for i in range(31):
        bid = Decimal(100 + i)
        db.add_book_top(BookTop("ETHUSD", START + timedelta(seconds=i * 10), bid, bid + 1,
            Decimal(100), Decimal(100), frozenset()), "synthetic-multi-quote")
    clock[0] = START + timedelta(minutes=5)
    db.c.execute("INSERT INTO collector_publication VALUES(1,?)", (iso(clock[0]),))
    db.c.close()
    completed = []

    def falling_cut():
        from gym.adapters.store import MarketDB

        completed.append(persistent_paper.read_paper_account(root, "case-1"))
        if len(completed) == 1:
            # Keep within the registered policy window while publishing a new closed bar.
            later = MarketDB(tmp_path / "market" / "market.db")
            for i in range(31, 55):
                bid = Decimal(160 - i)
                later.add_book_top(BookTop("ETHUSD", START + timedelta(seconds=i * 10), bid, bid + 1,
                    Decimal(100), Decimal(100), frozenset()), "synthetic-multi-quote")
            clock[0] = START + timedelta(minutes=9)
            later.c.execute("UPDATE collector_publication SET through=?", (iso(clock[0]),))
            later.c.close()

    inline(monkeypatch, after_cycle=falling_cut)
    result = run(root, controls, seed, tmp_path)
    assert result["state"] == "COMPLETED", result
    assert len(completed) == 2
    assert [row["report"]["orders"][0]["side"] for row in completed] == ["BUY", "SELL"]
    assert all(balance(row, "SOL") == 1_000_000 and balance(row, "USDT") == 900_000_000 for row in completed)
    assert balance(completed[-1], "ETH") == 0
    assert completed[-1]["report"]["principal_quote"] == {"asset": "USD", "atomic_exponent": 2}



def test_multi_quote_distinct_instruments_share_one_quote_without_sharing_holds(tmp_path, monkeypatch):
    from tests.test_paper_instruments import instruments

    initial = multi_quote_opening()
    second = instruments()[0]
    second.update(symbol="XRPUSDT", denomination_epoch="XRP-6")
    second["rules"].update(instrument_id="paper:XRPUSDT", base_asset="XRP")
    initial["instruments"].append(second)
    root, clock, state = setup(tmp_path, monkeypatch, initial)
    for symbol in ("SOLUSDT", "XRPUSDT"):
        source_fixture(tmp_path / "evidence", symbol=symbol)
    state = enroll_multi_quote(root, state, clock, monkeypatch, gross=Fraction(1))

    def request(symbol, revision, *, include_pending_mark=True):
        value = multi_quote_admission(initial, "USDT", revision=revision, at=clock[0], target="0.1")
        native = value["operation"]["decision"]
        native["mandate"]["max_gross_weight"] = "1"
        native["markets"][0]["symbol"] = symbol
        other = "XRPUSDT" if symbol == "SOLUSDT" else "SOLUSDT"
        if include_pending_mark:
            native["markets"].append({**native["markets"][0], "symbol": other})
        native["proposals"][0]["instrument_id"] = "paper:" + symbol
        native["proposals"][0]["evidence"][0]["subject"] = "paper:" + symbol
        return value

    first_request = request("SOLUSDT", state["revision"])
    first = paper_order_actions.apply_paper_order_action(root, first_request, evidence_root=tmp_path / "evidence")
    first_id = first["pending_order_ids"][0]
    first_hold = native_order(first, first_id)["residual_holds"]
    clock[0] += timedelta(seconds=1)
    with pytest.raises(ValueError, match="settlement"):
        paper_order_actions.apply_paper_order_action(root, request("SOLUSDT", first["revision"]),
                                                     evidence_root=tmp_path / "evidence")
    with pytest.raises(ValueError, match="current decision quote"):
        paper_order_actions.apply_paper_order_action(root, request("XRPUSDT", first["revision"], include_pending_mark=False),
                                                     evidence_root=tmp_path / "evidence")
    capped = request("XRPUSDT", first["revision"])
    capped["operation"]["decision"]["mandate"]["max_gross_weight"] = "0.15"
    with pytest.raises(ValueError, match="RISK_LIMIT_BREACH"):
        paper_order_actions.apply_paper_order_action(root, capped, evidence_root=tmp_path / "evidence")
    assert persistent_paper.read_paper_account(root, "case-1") == first
    second_request = request("XRPUSDT", first["revision"])
    pending = paper_order_actions.apply_paper_order_action(root, second_request, evidence_root=tmp_path / "evidence")
    second_id = next(item for item in pending["pending_order_ids"] if item != first_id)
    assert len(pending["pending_order_ids"]) == 2
    assert native_order(pending, first_id)["residual_holds"] == first_hold
    second_hold = native_order(pending, second_id)["residual_holds"]
    assert balance(pending, "USDT", "RESERVATION_HOLD") == 100_000_000 + first_hold["USDT"] + second_hold["USDT"]
    assert balance(pending, "USDT") == 900_000_000 - first_hold["USDT"] - second_hold["USDT"]
    assert balance(pending, "USD") == 100_000

    for order_id, base in ((second_id, "XRP"), (first_id, "SOL")):
        pending, _ = submit(tmp_path, clock, pending, {"type": "FILL", "order_id": order_id, "quantity_quanta": 500_000})
        assert balance(pending, base) == 500_000
        pending, _ = submit(tmp_path, clock, pending, {"type": "OBSERVE", "order_id": order_id,
                                                       "event": "TERMINAL", "quantity_quanta": 500_000})
        pending, _ = submit(tmp_path, clock, pending, {"type": "SETTLE", "order_id": order_id,
            "filled_quanta": 500_000, "residual_holds": native_order(pending, order_id)["residual_holds"]})
        if order_id == second_id:
            assert pending["pending_order_ids"] == [first_id]
            assert native_order(pending, first_id)["residual_holds"] == first_hold
    assert pending["pending_order_ids"] == []
    assert balance(pending, "USDT") == 799_900_000
    assert balance(pending, "USDT", "RESERVATION_HOLD") == 100_000_000
    assert balance(pending, "USD") == 100_000
    assert paper_order_actions.apply_paper_order_action(root, first_request) == first
    assert persistent_paper.read_paper_account(root, "case-1") == pending


def test_shared_journal_requires_portfolio_guard_for_new_execution(tmp_path, monkeypatch):
    root, _, initial = setup(tmp_path, monkeypatch)
    peer = persistent_paper.initialize_paper_account(root, {**opening(), "account_id": "peer",
        "initialization_id": "peer-opening"})
    request = admission()
    with pytest.raises(ValueError, match="portfolio guard"):
        paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence")
    with pytest.raises(ValueError, match="portfolio guard"):
        persistent_paper.persistent_paper_decision(root, request["operation"]["decision"],
                                                  evidence_root=tmp_path / "evidence")
    assert persistent_paper.read_paper_account(root, "case-1") == initial
    assert persistent_paper.read_paper_account(root, "peer") == peer
    with ExperimentRegistry(root, store="demo") as registry:
        assert not registry.conn.execute("SELECT id FROM events WHERE json_extract(body,'$.record_type') "
                                         "IN ('DECISION','ORDER_ACTION')").fetchall()


def test_portfolio_membership_does_not_merge_distinct_mandates(tmp_path, monkeypatch):
    root, _, _ = setup(tmp_path, monkeypatch)
    persistent_paper.initialize_paper_account(root, {**opening(), "account_id": "peer",
        "initialization_id": "peer-opening", "mandate_id": "separate-mandate"})
    result = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    assert result["revision"] == 2 and result["pending_order_ids"]


def test_shared_journal_expansion_preserves_retries_and_order_closure(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    request = admission()
    opened = paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence")
    persistent_paper.initialize_paper_account(root, {**opening(), "account_id": "peer",
        "initialization_id": "peer-opening"})
    assert paper_order_actions.apply_paper_order_action(root, request) == opened
    not_sent = observe(tmp_path, clock, opened, "NOT_SENT")
    clock[0] += timedelta(seconds=1)
    resend = action({"type": "OBSERVE", "order_id": opened["pending_order_ids"][0],
        "event": "BEGIN_SEND", "quantity_quanta": None}, revision=not_sent["revision"], at=clock[0])
    with pytest.raises(ValueError, match="portfolio guard"):
        paper_order_actions.apply_paper_order_action(root, resend)
    closed, _ = submit(tmp_path, clock, not_sent, {"type": "VOID_UNSENT", "order_id": opened["pending_order_ids"][0]})
    assert not closed["pending_order_ids"] and balance(closed, "USDT") == 1000000000


@pytest.mark.parametrize("journal_index", [0, 1])
def test_guarded_order_requires_every_account_in_supplied_journals(tmp_path, monkeypatch, journal_index):
    root, peer, _, initial, other, request = guarded_fixture(tmp_path, monkeypatch)
    third_root = (root, peer)[journal_index]
    third = persistent_paper.initialize_paper_account(third_root, {
        **opening(), "account_id": "third", "initialization_id": "third-opening"})
    with pytest.raises(ValueError, match="portfolio guard must include every"):
        paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence", peer_roots=[peer])
    assert persistent_paper.read_paper_account(root, "case-1") == initial
    assert persistent_paper.read_paper_account(peer, "peer") == other
    assert persistent_paper.read_paper_account(third_root, "third") == third
    request["portfolio_guard"]["members"].append({"journal_index": journal_index, "account_id": "third",
                                                  "expected_state_id": third["state_id"]})
    result = paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence", peer_roots=[peer])
    assert result["report"]["portfolio_guard"]["allowed"]
    assert result["report"]["portfolio_guard"]["members"] == request["portfolio_guard"]["members"]
    assert not result["report"]["portfolio_guard"]["complete_portfolio_membership_verified"]
    assert not result["report"]["funded_authority"]

@pytest.mark.parametrize("side,index", [("source", 0), ("destination", 1)])
def test_cross_journal_settlement_requires_guard_for_new_execution(tmp_path, monkeypatch, side, index):
    from gym.services import paper_account_transfers
    from tests.test_paper_account_transfers import cross_request, separate_accounts

    roots, clock, _, _ = separate_accounts(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_order_actions, "now_utc", lambda: clock[0])
    source_fixture(tmp_path / "evidence")
    transfer = cross_request(clock, amount="2", reverse="0")
    settled = paper_account_transfers.apply_paper_account_transfer(roots[0], transfer, destination_root=roots[1])
    state = settled[side]
    clock[0] += timedelta(seconds=1)
    request = admission(revision=state["revision"], at=clock[0])
    request["account_id"] = state["account_id"]
    native = request["operation"]["decision"]
    native["mandate"]["account_id"] = state["account_id"]
    native["proposals"][0]["account_id"] = state["account_id"]
    with pytest.raises(ValueError, match="recorded portfolio member"):
        persistent_paper.persistent_paper_decision(roots[index], native, evidence_root=tmp_path / "evidence")
    with pytest.raises(ValueError, match="recorded portfolio member"):
        paper_order_actions.apply_paper_order_action(roots[index], request, evidence_root=tmp_path / "evidence")
    for member, root in zip(("source", "destination"), roots, strict=True):
        assert persistent_paper.read_paper_account(root, settled[member]["account_id"]) == settled[member]
    assert paper_account_transfers.apply_paper_account_transfer(roots[0], transfer, destination_root=roots[1]) == settled


def test_cross_journal_transfer_between_distinct_mandates_does_not_enroll(tmp_path, monkeypatch):
    from gym.services import paper_account_transfers
    from tests.test_paper_account_transfers import cross_request

    root, clock, _ = setup(tmp_path, monkeypatch)
    peer = tmp_path / "peer"
    monkeypatch.setattr(paper_account_transfers, "now_utc", lambda: clock[0])
    persistent_paper.initialize_paper_account(peer, {**opening(), "account_id": "destination",
        "initialization_id": "peer-opening", "mandate_id": "independent-mandate"})
    transfer = cross_request(clock, amount="2", reverse="0")
    transfer["destination"]["mandate_id"] = "independent-mandate"
    settled = paper_account_transfers.apply_paper_account_transfer(root, transfer, destination_root=peer)
    clock[0] += timedelta(seconds=1)
    request = admission(revision=settled["source"]["revision"], at=clock[0])
    result = paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence")
    assert result["revision"] == 3 and result["pending_order_ids"]


def test_guarded_history_refuses_omitted_members_and_restored_peer_state(tmp_path, monkeypatch):
    import copy
    import sqlite3
    from contextlib import closing

    root, peer, clock, _, other, request = guarded_fixture(tmp_path, monkeypatch)
    peer_path = peer / "experiments.sqlite3"
    earlier, later = tmp_path / "earlier.sqlite", tmp_path / "later.sqlite"
    with closing(sqlite3.connect(peer_path)) as current, closing(sqlite3.connect(earlier)) as saved:
        current.backup(saved)
    advance = decision()
    advance["request_id"] = "peer-state"
    advance["mandate"]["account_id"] = "peer"
    advanced = persistent_paper.persistent_paper_decision(peer, advance, evidence_root=tmp_path / "evidence")
    assert advanced["revision"] == other["revision"] + 1
    with closing(sqlite3.connect(peer_path)) as current, closing(sqlite3.connect(later)) as saved:
        current.backup(saved)
    request["portfolio_guard"]["members"][1]["expected_state_id"] = advanced["state_id"]
    opened = paper_order_actions.apply_paper_order_action(root, request, evidence_root=tmp_path / "evidence", peer_roots=[peer])
    not_sent = observe(tmp_path, clock, opened, "NOT_SENT")
    closed, _ = submit(tmp_path, clock, not_sent, {"type": "VOID_UNSENT", "order_id": opened["pending_order_ids"][0]})
    clock[0] += timedelta(seconds=1)
    new = admission(revision=closed["revision"], at=clock[0])
    with pytest.raises(ValueError, match="recorded portfolio member"):
        persistent_paper.persistent_paper_decision(root, new["operation"]["decision"], evidence_root=tmp_path / "evidence")
    with pytest.raises(ValueError, match="recorded portfolio member"):
        paper_order_actions.apply_paper_order_action(root, new, evidence_root=tmp_path / "evidence")
    guard = copy.deepcopy(request["portfolio_guard"])
    guard["members"][0]["expected_state_id"] = closed["state_id"]
    new["portfolio_guard"] = guard
    smaller = copy.deepcopy(new)
    smaller["portfolio_guard"]["journal_refs"] = guard["journal_refs"][:1]
    smaller["portfolio_guard"]["members"] = guard["members"][:1]
    with pytest.raises(ValueError, match="recorded portfolio member"):
        paper_order_actions.apply_paper_order_action(root, smaller, evidence_root=tmp_path / "evidence")
    with closing(sqlite3.connect(earlier)) as saved, closing(sqlite3.connect(peer_path)) as current:
        saved.backup(current)
    guard["members"][1]["expected_state_id"] = other["state_id"]
    with pytest.raises(ValueError, match="previously observed state"):
        paper_order_actions.apply_paper_order_action(root, new, evidence_root=tmp_path / "evidence", peer_roots=[peer])
    assert persistent_paper.read_paper_account(root, "case-1") == closed
    with closing(sqlite3.connect(later)) as saved, closing(sqlite3.connect(peer_path)) as current:
        saved.backup(current)
    guard["members"][1]["expected_state_id"] = advanced["state_id"]
    result = paper_order_actions.apply_paper_order_action(root, new, evidence_root=tmp_path / "evidence", peer_roots=[peer])
    assert result["report"]["portfolio_guard"]["allowed"] and not result["report"]["funded_authority"]
    assert paper_order_actions.apply_paper_order_action(root, request, peer_roots=[peer]) == opened



@pytest.mark.parametrize(("terminal", "filled", "needed"), [(None, 0, 3), (10, 0, 2), (10, 10, 1)])
@pytest.mark.parametrize("fx", [0, 1])
def test_order_closure_budget_includes_pending_fx(terminal, filled, needed, fx):
    previous = {"revision": 10, "opening_declaration": opening()}
    planned = {"order_continuity": {"orders": [{"lifecycle": "SUBMITTING" if terminal is None else "TERMINAL",
               "terminal_reported_quanta": terminal, "filled_quanta": filled}]},
               "account": {"balances": [{"class": "CLEARING_UNSETTLED", "sub_key": "cash-fx:pending",
                                        "quanta": fx}]}}
    limit = 11 + needed + fx
    with pytest.raises(ValueError, match="closure"):
        paper_order_actions._closure_headroom(previous, planned, limit=limit - 1)
    paper_order_actions._closure_headroom(previous, planned, limit=limit)


def test_order_activity_cannot_consume_existing_treasury_acknowledgement_budget(tmp_path, monkeypatch):
    from gym.services import paper_history_policy, paper_treasury_actions
    from tests.test_paper_treasury_actions import operation, records
    from tests.test_paper_treasury_actions_contract import acknowledge, initiation

    root, clock, _ = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_treasury_actions, "now_utc", lambda: clock[0])
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    order_id = opened["pending_order_ids"][0]
    partial, _ = submit(tmp_path, clock, opened, {"type": "FILL", "order_id": order_id, "quantity_quanta": 100000000})
    monkeypatch.setattr(paper_history_policy, "account_revision_limit", lambda *_: 8)
    monkeypatch.setattr(paper_order_actions, "account_revision_limit", lambda *_: 8)
    transfer = operation(clock, 2, initiation("TRANSFER_INITIATE"), revision=partial["revision"])
    pending = paper_treasury_actions.apply_paper_treasury_action(root, transfer)
    assert pending["revision"] == 4 and len(pending["pending_treasury_movements"]) == 1
    before = records(root)
    with pytest.raises(ValueError, match="closure"):
        submit(tmp_path, clock, pending, {"type": "FILL", "order_id": order_id, "quantity_quanta": 50000000})
    assert records(root) == before
    assert persistent_paper.read_paper_account(root, "case-1") == pending

    terminal = observe(tmp_path, clock, pending, "TERMINAL", 200000000)
    filled, _ = submit(tmp_path, clock, terminal, {"type": "FILL", "order_id": order_id, "quantity_quanta": 100000000})
    closed = settle(tmp_path, clock, filled)
    assert closed["revision"] == 7 and not closed["pending_order_ids"]
    assert len(closed["pending_treasury_movements"]) == 1
    close = operation(clock, 7, acknowledge("TRANSFER_ACKNOWLEDGE"), revision=closed["revision"])
    final = paper_treasury_actions.apply_paper_treasury_action(root, close)
    assert final["revision"] == 8 and not final["pending_treasury_movements"]
    assert not final["pending_order_ids"]
    assert paper_treasury_actions.apply_paper_treasury_action(root, transfer) == pending
    assert paper_treasury_actions.apply_paper_treasury_action(root, close) == final
    assert persistent_paper.read_paper_account(root, "case-1") == final
