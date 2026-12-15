"""Canonical reserve/payment/transfer arithmetic and account continuation integration."""

import copy
import json
from datetime import timedelta
from fractions import Fraction

import pytest

from gym.services import experiment_registry, paper_treasury_actions, persistent_paper
from gym.services.experiment_registry import ExperimentRegistry
from tests.support import START
from tests.test_decision_workflow import proposal, source_fixture
from tests.test_paper_treasury_actions_contract import acknowledge, initiation, request
from tests.test_persistent_paper import decision, opening
from tests.test_persistent_paper_treasury import treasury


def setup(tmp_path, monkeypatch):
    clock = [START]
    for module in (persistent_paper, paper_treasury_actions, experiment_registry):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    root = tmp_path / "account"
    initial = persistent_paper.initialize_paper_account(root, {**opening(), "treasury": treasury()})
    return root, clock, initial


def operation(clock, ordinal, kind, *, revision=None):
    clock[0] = START + timedelta(seconds=ordinal)
    value = request(kind)
    value.update(request_id="treasury-" + str(ordinal), expected_account_revision=revision or ordinal,
                 as_of=clock[0].isoformat())
    value["facts"].update(observed_at=clock[0].isoformat(), known_at=clock[0].isoformat())
    if kind["type"].endswith("ACKNOWLEDGE"):
        value["operation"]["acknowledgement"].update(observed_at=clock[0].isoformat(), known_at=clock[0].isoformat())
    return value


def balances(response):
    return {(row["asset"], row["class"], row["sub_key"]): int(row["quanta"])
            for row in response["report"]["account"]["balances"]}


def records(root):
    with ExperimentRegistry(root, store="demo") as registry:
        return [json.loads(row[0]) for row in registry.conn.execute("SELECT body FROM events ORDER BY seq")]


def test_resize_release_and_exact_retry_preserve_opening_history(tmp_path, monkeypatch):
    root, clock, initial = setup(tmp_path, monkeypatch)
    new = treasury()
    new["minimum_buffer"] = "200.000001"
    value = operation(clock, 1, {"type": "SET_RESERVE", "treasury": new, "reason_ref": "increased-buffer"})
    increased = paper_treasury_actions.apply_paper_treasury_action(root, value)
    account = balances(increased)
    assert account["USDT", "ASSET_AVAILABLE", ""] == 599999999
    assert account["USDT", "RESERVATION_HOLD", "paper-treasury-reserve"] == 400000001
    new = treasury()
    new["minimum_buffer"] = "50"
    decrease = operation(clock, 2, {"type": "SET_RESERVE", "treasury": new, "reason_ref": "released-surplus"})
    released = paper_treasury_actions.apply_paper_treasury_action(root, decrease)
    assert balances(released)["USDT", "ASSET_AVAILABLE", ""] == 750000000
    assert released["treasury"]["contract"] == new
    assert paper_treasury_actions.apply_paper_treasury_action(root, value) == increased
    assert persistent_paper.initialize_paper_account(root, {**opening(), "treasury": treasury()}) == initial
    assert persistent_paper.read_paper_account(root, "case-1") == released
    assert all(row["opening_declaration"]["treasury"] == treasury() for row in records(root) if row["record_type"] == "ACCOUNT_STATE")


@pytest.mark.parametrize("outcome", ["SETTLED", "RETURNED"])
def test_payment_principal_requires_acknowledgement_and_return_retains_fee(tmp_path, monkeypatch, outcome):
    root, clock, initial = setup(tmp_path, monkeypatch)
    value = operation(clock, 1, initiation())
    pending = paper_treasury_actions.apply_paper_treasury_action(root, value)
    account = balances(pending)
    assert account["USDT", "ASSET_AVAILABLE", ""] == 699999998
    assert account["USDT", "RESERVATION_HOLD", "paper-treasury-reserve"] == 199999999
    assert account["USDT", "ASSET_IN_TRANSIT", "paper-treasury:cash-leg-1"] == 100000001
    assert pending["treasury"]["contract"] == initial["treasury"]["contract"]
    ack = operation(clock, 2, acknowledge(outcome=outcome))
    # An externally declared settlement remains admissible even when new outflow
    # instructions would be prohibited by the declared frozen account status.
    ack["facts"]["status"] = "FROZEN"
    final = paper_treasury_actions.apply_paper_treasury_action(root, ack)
    assert not final["pending_treasury_movements"]
    account = balances(final)
    assert account.get(("USDT", "ASSET_IN_TRANSIT", "paper-treasury:cash-leg-1"), 0) == 0
    assert account["USDT", "EXPENSE_TRANSFER", ""] == 2
    assert account["USDT", "ASSET_AVAILABLE", ""] == 699999998
    reserve = 199999999 if outcome == "SETTLED" else 300000000
    assert account["USDT", "RESERVATION_HOLD", "paper-treasury-reserve"] == reserve
    principal = 100000001 if outcome == "SETTLED" else 0
    assert account.get(("USDT", "EQUITY_EXTERNAL_FLOW", ""), 0) == principal
    assert Fraction(account["USDT", "ASSET_AVAILABLE", ""] + reserve, 10**6) == Fraction(10**9 - principal - 2, 10**6)
    assert paper_treasury_actions.apply_paper_treasury_action(root, ack) == final
    assert paper_treasury_actions.apply_paper_treasury_action(root, value) == pending
    assert persistent_paper.read_paper_account(root, "case-1") == final


@pytest.mark.parametrize("outcome", ["SETTLED", "RETURNED"])
def test_separate_transfer_leg_has_no_implicit_destination_credit(tmp_path, monkeypatch, outcome):
    root, clock, initial = setup(tmp_path, monkeypatch)
    value = operation(clock, 1, initiation("TRANSFER_INITIATE"))
    paper_treasury_actions.apply_paper_treasury_action(root, value)
    ack = operation(clock, 2, acknowledge("TRANSFER_ACKNOWLEDGE", outcome))
    final = paper_treasury_actions.apply_paper_treasury_action(root, ack)
    assert final["treasury"]["contract"] == initial["treasury"]["contract"]
    available = 599999997 if outcome == "SETTLED" else 699999998
    assert balances(final)["USDT", "ASSET_AVAILABLE", ""] == available
    assert final["report"]["transfer_scope"] == "USDT_OUTBOUND_PAPER_LEG_NO_IMPLICIT_DESTINATION_CREDIT_OR_FX"
    assert final["report"]["funded_authority"] is final["report"]["treasury_payments_executed"] is False


def test_unsettled_payment_rejects_trading_before_registration_and_can_still_settle(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    source_fixture(tmp_path / "evidence")
    pending = paper_treasury_actions.apply_paper_treasury_action(root, operation(clock, 1, initiation()))
    value = decision()
    value.update(expected_account_revision=2, as_of=clock[0].isoformat())
    value["proposals"] = [proposal()]
    with pytest.raises(ValueError, match="unsettled treasury movements"):
        persistent_paper.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")
    assert persistent_paper.read_paper_account(root, "case-1") == pending
    assert len(records(root)) == 3
    final = paper_treasury_actions.apply_paper_treasury_action(root, operation(clock, 2, acknowledge()))
    assert final["revision"] == 3


def test_current_reserve_changes_native_trade_budget_and_is_carried_forward(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    source_fixture(tmp_path / "evidence")
    new = treasury()
    new["minimum_buffer"] = "600"
    reserved = paper_treasury_actions.apply_paper_treasury_action(root, operation(clock, 1,
        {"type": "SET_RESERVE", "treasury": new, "reason_ref": "protect-capital"}))
    clock[0] += timedelta(seconds=1)
    value = decision()
    value.update(expected_account_revision=2, as_of=clock[0].isoformat())
    value["proposals"] = [{**proposal(), "target_weight": "1"}]
    value["mandate"].update(max_gross_weight="1", max_order_quote="2000", max_total_notional="2000")
    actual = persistent_paper.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")
    assert actual["treasury"] == reserved["treasury"]
    assert balances(actual)["USDT", "RESERVATION_HOLD", "paper-treasury-reserve"] == 800000000
    spent = sum(fill["fill"]["quote_quanta"] + fill["fill"]["fee_quanta"]
                for order in actual["report"]["orders"] for fill in order["fills"])
    assert 0 < spent <= 200000000


@pytest.mark.parametrize("kind", ["SET_RESERVE", "PAYMENT_INITIATE", "TRANSFER_INITIATE"])
def test_unfunded_operations_do_not_register_or_block_later_requests(tmp_path, monkeypatch, kind):
    root, clock, initial = setup(tmp_path, monkeypatch)
    op = ({"type": kind, "treasury": {"minimum_buffer": "1000.000001", "liabilities": []}, "reason_ref": "too-much"}
          if kind == "SET_RESERVE" else {**initiation(kind), "fee": "700.000001"})
    with pytest.raises(ValueError, match="cannot fund"):
        paper_treasury_actions.apply_paper_treasury_action(root, operation(clock, 1, op))
    assert persistent_paper.read_paper_account(root, "case-1") == initial
    assert len(records(root)) == 1


def test_noop_reserve_advances_revision_and_prevents_clock_rewind(tmp_path, monkeypatch):
    root, clock, initial = setup(tmp_path, monkeypatch)
    value = operation(clock, 1, {"type": "SET_RESERVE", "treasury": treasury(), "reason_ref": "reaffirmed"})
    saved = paper_treasury_actions.apply_paper_treasury_action(root, value)
    assert saved["revision"] == 2 and not saved["report"]["financial_account_updated"]
    assert saved["report"]["financial_head"] == initial["report"]["financial_head"]
    changed = copy.deepcopy(value)
    changed.update(request_id="rewind", expected_account_revision=2, as_of=START.isoformat())
    changed["facts"].update(observed_at=START.isoformat(), known_at=START.isoformat())
    with pytest.raises(ValueError, match="precedes authoritative"):
        paper_treasury_actions.apply_paper_treasury_action(root, changed)
    assert persistent_paper.read_paper_account(root, "case-1") == saved


def test_full_liability_payment_removes_only_the_disclosed_obligation(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    paper_treasury_actions.apply_paper_treasury_action(root, operation(clock, 1, {**initiation(), "amount": "200"}))
    ack = acknowledge()
    ack["acknowledgement"]["amount"] = "200"
    final = paper_treasury_actions.apply_paper_treasury_action(root, operation(clock, 2, ack))
    assert final["treasury"]["contract"] == {"minimum_buffer": "100", "liabilities": []}
    assert balances(final)["USDT", "RESERVATION_HOLD", "paper-treasury-reserve"] == 100000000
    assert balances(final)["USDT", "EQUITY_EXTERNAL_FLOW", ""] == 200000000
    repeat = operation(clock, 3, acknowledge())
    repeat["operation"]["acknowledgement"]["amount"] = "200"
    with pytest.raises(ValueError, match="matching in-transit"):
        paper_treasury_actions.apply_paper_treasury_action(root, repeat)
    assert len(records(root)) == 5


def test_readonly_assessment_uses_replaced_contract_without_changing_finances(tmp_path, monkeypatch):
    from gym.domain.paper_treasury_reassessment import SCHEMA
    from gym.services import paper_treasury_reassessment

    root, clock, _ = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_treasury_reassessment, "now_utc", lambda: clock[0])
    new = treasury()
    new["minimum_buffer"] = "600"
    saved = paper_treasury_actions.apply_paper_treasury_action(root, operation(clock, 1,
        {"type": "SET_RESERVE", "treasury": new, "reason_ref": "increased-buffer"}))
    value = operation(clock, 2, {"type": "SET_RESERVE", "treasury": new, "reason_ref": "assessment"}, revision=2)
    value["schema"] = SCHEMA
    value["facts"].update(new)
    del value["operation"]
    assessment = paper_treasury_reassessment.reassess_paper_treasury(root, value)
    assert assessment["report"]["protected_treasury_quote_quanta"] == 800000000
    assert assessment["report"]["required_reserve_quanta"] == 800000000
    assert assessment["report"]["additional_reserve_needed_quanta"] == 0
    assert assessment["report"]["incremental_buffer_in_available_cash_quanta"] == 0
    assert persistent_paper.read_paper_account(root, "case-1") == saved


@pytest.mark.parametrize("outcome", ["SETTLED", "RETURNED"])
@pytest.mark.parametrize(("asset", "exponent"), [("USD", 2), ("TMN", 0), ("IRR", 0)])
def test_denomination_bound_reserve_payment_and_reassessment(tmp_path, monkeypatch, asset, exponent, outcome):
    from gym.services import paper_treasury_reassessment as monitor
    from tests.test_paper_instruments import denominated_account
    from tests.test_paper_treasury_reassessment import request as assessment_request

    clock = [START]
    for module in (persistent_paper, paper_treasury_actions, experiment_registry, monitor):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    root = tmp_path / "account"
    initial = persistent_paper.initialize_paper_account(root, {**denominated_account(asset, exponent), "treasury": treasury()})
    units = 10**exponent
    assert balances(initial)[asset, "RESERVATION_HOLD", "paper-treasury-reserve"] == 300*units
    op = {**initiation(), "amount": "100", "fee": "2"}
    value = operation(clock, 1, op)
    with pytest.raises(ValueError, match="quote|denomination"):
        paper_treasury_actions.apply_paper_treasury_action(root, value)
    value.update(schema="tradinggym-paper-treasury-action/2", quote_asset=asset)
    pending = paper_treasury_actions.apply_paper_treasury_action(root, value)
    assert balances(pending)[asset, "ASSET_IN_TRANSIT", "paper-treasury:cash-leg-1"] == 100*units
    assert balances(pending)[asset, "ASSET_AVAILABLE", ""] == 698*units
    ack = operation(clock, 2, acknowledge(outcome=outcome))
    ack["operation"]["acknowledgement"]["amount"] = "100"
    ack.update(schema="tradinggym-paper-treasury-action/2", quote_asset=asset)
    final = paper_treasury_actions.apply_paper_treasury_action(root, ack)
    reserve = (200 if outcome == "SETTLED" else 300)*units
    assert balances(final)[asset, "RESERVATION_HOLD", "paper-treasury-reserve"] == reserve
    assert balances(final)[asset, "EXPENSE_TRANSFER", ""] == 2*units
    assert paper_treasury_actions.apply_paper_treasury_action(root, value) == pending
    assert persistent_paper.read_paper_account(root, "case-1") == final
    clock[0] = START + timedelta(minutes=1)
    assessment = assessment_request()
    assessment.update(schema="tradinggym-paper-treasury-reassessment/2", quote_asset=asset, expected_account_revision=3)
    assessment["facts"].update(final["treasury"]["contract"])
    result = monitor.reassess_paper_treasury(root, assessment)["report"]
    assert result["quote_asset"] == asset and result["quote_exponent"] == exponent
    assert result["required_reserve_quanta"] == result["protected_treasury_quote_quanta"] == reserve
    assert result["physical_cash_backing_quanta"] == 698*units + reserve
    assert persistent_paper.read_paper_account(root, "case-1") == final


@pytest.mark.parametrize("kind", ["PAYMENT", "TRANSFER"])
@pytest.mark.parametrize("outcome", ["SETTLED", "RETURNED"])
def test_treasury_admission_preserves_exact_closure_headroom(tmp_path, monkeypatch, kind, outcome):
    from gym.services import paper_history_policy

    root, clock, initial = setup(tmp_path, monkeypatch)
    before = records(root)
    start = operation(clock, 1, initiation(kind + "_INITIATE"))
    monkeypatch.setattr(paper_history_policy, "account_revision_limit", lambda *_: 2)
    with pytest.raises(ValueError, match="revision budget"):
        paper_treasury_actions.apply_paper_treasury_action(root, start)
    assert persistent_paper.read_paper_account(root, "case-1") == initial
    assert records(root) == before

    monkeypatch.setattr(paper_history_policy, "account_revision_limit", lambda *_: 3)
    pending = paper_treasury_actions.apply_paper_treasury_action(root, start)
    before = records(root)
    reserve = operation(clock, 2, {"type": "SET_RESERVE", "treasury": treasury(), "reason_ref": "review"})
    with pytest.raises(ValueError, match="revision budget"):
        paper_treasury_actions.apply_paper_treasury_action(root, reserve)
    assert records(root) == before
    assert persistent_paper.read_paper_account(root, "case-1") == pending

    close = operation(clock, 3, acknowledge(kind + "_ACKNOWLEDGE", outcome), revision=2)
    final = paper_treasury_actions.apply_paper_treasury_action(root, close)
    assert final["revision"] == 3 and not final["pending_treasury_movements"]
    assert paper_treasury_actions.apply_paper_treasury_action(root, start) == pending
    assert paper_treasury_actions.apply_paper_treasury_action(root, close) == final
    assert persistent_paper.read_paper_account(root, "case-1") == final


def test_new_transfer_cannot_overbook_existing_movement_closure(tmp_path, monkeypatch):
    from gym.services import paper_history_policy

    root, clock, _ = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_history_policy, "account_revision_limit", lambda *_: 4)
    start = operation(clock, 1, initiation("TRANSFER_INITIATE"))
    pending = paper_treasury_actions.apply_paper_treasury_action(root, start)
    before = records(root)
    next_move = {**initiation("TRANSFER_INITIATE"), "movement_id": "cash-leg-2"}
    second = operation(clock, 2, next_move)
    with pytest.raises(ValueError, match="revision budget"):
        paper_treasury_actions.apply_paper_treasury_action(root, second)
    assert records(root) == before
    assert persistent_paper.read_paper_account(root, "case-1") == pending
    final = paper_treasury_actions.apply_paper_treasury_action(
        root, operation(clock, 3, acknowledge("TRANSFER_ACKNOWLEDGE"), revision=2))
    assert final["revision"] == 3 and not final["pending_treasury_movements"]


def test_treasury_reserve_cannot_consume_native_order_closure_headroom(tmp_path, monkeypatch):
    from gym.services import paper_history_policy, paper_order_actions
    from tests.test_paper_order_actions import admission

    root, clock, _ = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_order_actions, "now_utc", lambda: clock[0])
    source_fixture(tmp_path / "evidence")
    opened = paper_order_actions.apply_paper_order_action(root, admission(), evidence_root=tmp_path / "evidence")
    assert opened["pending_order_ids"]
    before = records(root)
    monkeypatch.setattr(paper_history_policy, "account_revision_limit", lambda *_: opened["revision"] + 3)
    reserve = operation(clock, 1, {"type": "SET_RESERVE", "treasury": treasury(), "reason_ref": "review"},
                        revision=opened["revision"])
    with pytest.raises(ValueError, match="revision budget"):
        paper_treasury_actions.apply_paper_treasury_action(root, reserve)
    assert records(root) == before
    assert persistent_paper.read_paper_account(root, "case-1") == opened


@pytest.mark.parametrize(("terminal", "filled", "needed"), [(None, 0, 3), (10, 0, 2), (10, 10, 1)])
def test_shared_closure_budget_counts_pending_orders_and_movements(terminal, filled, needed):
    from gym.services.paper_history_policy import treasury_order_closure_revisions

    order = {"lifecycle": "SUBMITTING" if terminal is None else "TERMINAL",
             "terminal_reported_quanta": terminal, "filled_quanta": filled}
    verified = {"pending_treasury_movements": [{"movement_id": "one"}, {"movement_id": "two"}],
                "order_continuity": {"orders": [{"lifecycle": "CLOSED"}, order]}}
    assert treasury_order_closure_revisions(verified) == 2 + needed


@pytest.mark.parametrize("kind", ["SET_RESERVE", "PAYMENT_INITIATE"])
def test_new_treasury_reserve_or_payment_requires_complete_known_portfolio(tmp_path, monkeypatch, kind):
    root, clock, initial = setup(tmp_path, monkeypatch)
    peer = persistent_paper.initialize_paper_account(root, {
        **opening(), "account_id": "peer", "initialization_id": "peer-opening", "opening_positions": []})
    before = records(root)
    op = ({"type": "SET_RESERVE", "treasury": treasury(), "reason_ref": "review"}
          if kind == "SET_RESERVE" else initiation())
    value = operation(clock, 1, op)
    with pytest.raises(ValueError, match="every initialized account"):
        paper_treasury_actions.apply_paper_treasury_action(root, value)
    assert records(root) == before
    assert persistent_paper.read_paper_account(root, "case-1") == initial
    assert persistent_paper.read_paper_account(root, "peer") == peer


@pytest.mark.parametrize("outcome", ["SETTLED", "RETURNED"])
def test_existing_payment_acknowledgement_and_retry_survive_scope_expansion(tmp_path, monkeypatch, outcome):
    root, clock, _ = setup(tmp_path, monkeypatch)
    start = operation(clock, 1, initiation())
    pending = paper_treasury_actions.apply_paper_treasury_action(root, start)
    peer = persistent_paper.initialize_paper_account(root, {
        **opening(), "account_id": "peer", "initialization_id": "peer-opening", "opening_positions": []})
    assert paper_treasury_actions.apply_paper_treasury_action(root, start) == pending
    close = operation(clock, 2, acknowledge(outcome=outcome))
    final = paper_treasury_actions.apply_paper_treasury_action(root, close)
    assert final["revision"] == 3 and not final["pending_treasury_movements"]
    assert paper_treasury_actions.apply_paper_treasury_action(root, close) == final
    assert paper_treasury_actions.apply_paper_treasury_action(root, start) == pending
    assert persistent_paper.read_paper_account(root, "peer") == peer


def test_new_reserve_cannot_omit_recorded_cross_journal_peer(tmp_path, monkeypatch):
    from gym.services import paper_account_transfers
    from tests.test_paper_account_transfers import cross_request, separate_accounts

    roots, clock, _, _ = separate_accounts(tmp_path, monkeypatch)
    monkeypatch.setattr(paper_treasury_actions, "now_utc", lambda: clock[0])
    first = paper_account_transfers.apply_paper_account_transfer(
        roots[0], cross_request(clock), destination_root=roots[1])
    start = operation(clock, 2, {"type": "SET_RESERVE", "treasury": treasury(), "reason_ref": "review"})
    before = records(roots[0])
    with pytest.raises(ValueError, match="original journal and account"):
        paper_treasury_actions.apply_paper_treasury_action(roots[0], start)
    assert records(roots[0]) == before
    assert persistent_paper.read_paper_account(roots[0], "case-1") == first["source"]
    assert persistent_paper.read_paper_account(roots[1], "destination") == first["destination"]
