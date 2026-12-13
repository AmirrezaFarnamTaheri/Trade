"""Enrolled cash operations obey the same group policy as order admission."""

import copy
from dataclasses import replace
from datetime import timedelta
from fractions import Fraction

import pytest

from gym.domain.accounting.cash_fx import CashFXPhase, CashFXTerms
from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
from gym.domain.spot_risk import (
    SpotAdmissionRisk,
    SpotGrossRiskPolicy,
    illustrative_spot_stresses,
)
from gym.domain.strategy import digest
from gym.services import (
    paper_account_transfers,
    paper_financial_actions,
    paper_portfolio_enrollment,
    paper_treasury_actions,
    persistent_paper,
)
from gym.services.persistent_paper_snapshots import account_scope
from tests.test_cash_fx_settlement import terms
from tests.test_paper_account_transfers import cross_request, separate_accounts
from tests.test_paper_treasury_actions import operation
from tests.test_persistent_financial_actions import balances, instruction


@pytest.fixture
def enrolled(tmp_path, monkeypatch):
    roots, clock, source, destination = separate_accounts(tmp_path, monkeypatch)
    for module in (paper_portfolio_enrollment, paper_financial_actions, paper_treasury_actions):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    marks, cash_marks = {"BTC": Fraction(100), "ETH": Fraction(10)}, {"TMN": Fraction(1, 120001)}
    risk = SpotGrossRiskPolicy("USDT", marks, Fraction(1, 2),
                              illustrative_spot_stresses(marks, "USDT", cash_marks), cash_marks)
    accounts = (source, destination)
    policy = PortfolioRiskMandate("group-fx", tuple(account_scope(row["account_id"]) for row in accounts),
                                 risk, clock[0], clock[0] + timedelta(minutes=5), "declared-marks", "declared-rights")
    refs = [digest(str((root / "experiments.sqlite3").resolve())) for root in roots]
    members = [{"journal_index": index, "account_id": row["account_id"], "expected_state_id": row["state_id"]}
               for index, row in enumerate(accounts)]
    request = {"schema": paper_portfolio_enrollment.SCHEMA, "owner_id": source["owner_id"],
               "mandate_id": source["mandate_id"], "journal_refs": refs, "members": members, "terms": policy.body()}
    receipt = paper_portfolio_enrollment.enroll_paper_portfolio(roots[0], request, peer_roots=[roots[1]])
    guard = {"schema": "tradinggym-paper-order-portfolio-guard/1", "journal_refs": refs,
             "members": members, "risk": SpotAdmissionRisk(risk, 0).body()}
    clock[0] += timedelta(seconds=1)
    quote = terms(send_at=clock[0], arrive_at=clock[0] + timedelta(minutes=10),
                  quote_observed_at=clock[0] - timedelta(seconds=1), quote_known_at=clock[0],
                  quote_expires_at=clock[0] + timedelta(minutes=1), rights_expires_at=clock[0] + timedelta(minutes=1))
    fx = instruction(clock[0], 1, CashFXPhase.EXECUTE.value, quote.body(), "group-conversion", source["account_id"])
    fx.update(owner_id=source["owner_id"], mandate_id=source["mandate_id"])
    return roots, clock, accounts, receipt, guard, fx


def test_enrolled_fx_requires_group_guard(enrolled):
    roots, _, accounts, _, _, fx = enrolled
    with pytest.raises(ValueError, match="enrolled portfolio"):
        paper_financial_actions.apply_paper_financial_action(roots[0], fx)
    for root, account in zip(roots, accounts, strict=True):
        assert persistent_paper.read_paper_account(root, account["account_id"]) == account


def test_guarded_fx_exact_retry_and_settlement_after_expiry(enrolled):
    roots, clock, accounts, receipt, guard, fx = enrolled
    fx["portfolio_guard"] = guard
    result = paper_financial_actions.apply_paper_financial_action(roots[0], fx, peer_roots=[roots[1]])
    assert result["report"]["portfolio_guard"]["enrollment_sha256"] == receipt["enrollment_sha256"]
    assert result["report"]["portfolio_guard"]["allowed"] and not result["report"]["funded_authority"]
    assert balances(result)["TMN", "CLEARING_UNSETTLED", "cash-fx:exchange-1"] == 119901
    assert persistent_paper.read_paper_account(roots[1], accounts[1]["account_id"]) == accounts[1]
    clock[0] += timedelta(minutes=10)
    settle = instruction(clock[0], 2, CashFXPhase.SETTLE.value, fx["operation"]["terms"], "settle-group", accounts[0]["account_id"])
    settle.update(owner_id=accounts[0]["owner_id"], mandate_id=accounts[0]["mandate_id"])
    closed = paper_financial_actions.apply_paper_financial_action(roots[0], settle)
    assert balances(closed)["TMN", "ASSET_AVAILABLE", ""] == 119901
    assert paper_financial_actions.apply_paper_financial_action(roots[0], fx, peer_roots=[roots[1]]) == result
    assert persistent_paper.read_paper_account(roots[0], accounts[0]["account_id"]) == closed


def test_guarded_fx_rejects_weakened_policy_stale_members_and_missing_peer(enrolled):
    roots, _, accounts, _, guard, fx = enrolled
    fx["portfolio_guard"] = guard
    weakened = copy.deepcopy(fx)
    weakened["portfolio_guard"]["risk"]["max_gross_weight"] = "1"
    with pytest.raises(ValueError, match="exact registered risk"):
        paper_financial_actions.apply_paper_financial_action(roots[0], weakened, peer_roots=[roots[1]])
    stale = copy.deepcopy(fx)
    stale["portfolio_guard"]["members"][1]["expected_state_id"] = "0" * 64
    with pytest.raises(ValueError, match="state changed"):
        paper_financial_actions.apply_paper_financial_action(roots[0], stale, peer_roots=[roots[1]])
    with pytest.raises(ValueError, match="journal path binding"):
        paper_financial_actions.apply_paper_financial_action(roots[0], fx)
    for root, account in zip(roots, accounts, strict=True):
        assert persistent_paper.read_paper_account(root, account["account_id"]) == account


def test_enrolled_unguarded_treasury_and_transfer_fail_closed(enrolled):
    roots, clock, accounts, _, _, _ = enrolled
    reserve = operation(clock, 1, {"type": "SET_RESERVE", "treasury": {"minimum_buffer": "1", "liabilities": []},
                                  "reason_ref": "reserve-change"})
    with pytest.raises(ValueError, match="enrolled portfolio"):
        paper_treasury_actions.apply_paper_treasury_action(roots[0], reserve)
    transfer = cross_request(clock, amount="2", reverse="0")
    with pytest.raises(ValueError, match="enrolled portfolio"):
        paper_account_transfers.apply_paper_account_transfer(roots[0], transfer, destination_root=roots[1])
    for root, account in zip(roots, accounts, strict=True):
        assert persistent_paper.read_paper_account(root, account["account_id"]) == account


def test_guarded_fx_quote_cannot_be_reused_in_peer_journal(enrolled):
    roots, clock, accounts, _, guard, fx = enrolled
    quote = replace(CashFXTerms.from_body(fx["operation"]["terms"]), arrive_at=clock[0] + timedelta(seconds=1))
    fx["operation"]["terms"] = quote.body()
    fx["portfolio_guard"] = guard
    paper_financial_actions.apply_paper_financial_action(roots[0], fx, peer_roots=[roots[1]])
    clock[0] = quote.arrive_at
    settle = instruction(clock[0], 2, CashFXPhase.SETTLE.value, quote.body(), "settle-peer-quote", accounts[0]["account_id"])
    settle.update(owner_id=accounts[0]["owner_id"], mandate_id=accounts[0]["mandate_id"])
    closed = paper_financial_actions.apply_paper_financial_action(roots[0], settle)
    clock[0] += timedelta(seconds=1)
    new_quote = replace(quote, conversion_id="another-exchange", send_at=clock[0], arrive_at=clock[0] + timedelta(seconds=1))
    peer_fx = instruction(clock[0], 1, CashFXPhase.EXECUTE.value, new_quote.body(), "peer-fx", accounts[1]["account_id"])
    peer_fx.update(owner_id=accounts[1]["owner_id"], mandate_id=accounts[1]["mandate_id"])
    peer_guard = copy.deepcopy(guard)
    peer_guard["journal_refs"].reverse()
    peer_guard["members"][0].update(journal_index=1, expected_state_id=closed["state_id"])
    peer_guard["members"][1]["journal_index"] = 0
    peer_fx["portfolio_guard"] = peer_guard
    with pytest.raises(ValueError, match="quote already consumed"):
        paper_financial_actions.apply_paper_financial_action(roots[1], peer_fx, peer_roots=[roots[0]])
    assert persistent_paper.read_paper_account(roots[1], accounts[1]["account_id"]) == accounts[1]


def test_guarded_treasury_reserve_and_historical_retry(enrolled):
    roots, clock, accounts, receipt, guard, _ = enrolled
    reserve = operation(clock, 1, {"type": "SET_RESERVE", "treasury": {"minimum_buffer": "12.000001", "liabilities": []},
                                  "reason_ref": "group-reserve"})
    reserve["portfolio_guard"] = guard
    result = paper_treasury_actions.apply_paper_treasury_action(roots[0], reserve, peer_roots=[roots[1]])
    assert result["report"]["portfolio_guard"]["enrollment_sha256"] == receipt["enrollment_sha256"]
    assert result["report"]["portfolio_guard"]["allowed"]
    assert balances(result)["USDT", "RESERVATION_HOLD", "paper-treasury-reserve"] == 12000001
    assert balances(result)["USDT", "ASSET_AVAILABLE", ""] == 987999999
    assert persistent_paper.read_paper_account(roots[1], accounts[1]["account_id"]) == accounts[1]
    clock[0] += timedelta(minutes=10)
    assert paper_treasury_actions.apply_paper_treasury_action(roots[0], reserve, peer_roots=[roots[1]]) == result
    assert persistent_paper.read_paper_account(roots[0], accounts[0]["account_id"]) == result


def test_guarded_treasury_rejects_stale_policy_and_missing_peer(enrolled):
    roots, clock, accounts, _, guard, _ = enrolled
    reserve = operation(clock, 1, {"type": "SET_RESERVE", "treasury": {"minimum_buffer": "12", "liabilities": []},
                                  "reason_ref": "group-reserve"})
    reserve["portfolio_guard"] = guard
    changed = copy.deepcopy(reserve)
    changed["portfolio_guard"]["risk"]["max_gross_weight"] = "1"
    with pytest.raises(ValueError, match="exact registered risk"):
        paper_treasury_actions.apply_paper_treasury_action(roots[0], changed, peer_roots=[roots[1]])
    stale = copy.deepcopy(reserve)
    stale["portfolio_guard"]["members"][1]["expected_state_id"] = "0" * 64
    with pytest.raises(ValueError, match="state changed"):
        paper_treasury_actions.apply_paper_treasury_action(roots[0], stale, peer_roots=[roots[1]])
    with pytest.raises(ValueError, match="journal path binding"):
        paper_treasury_actions.apply_paper_treasury_action(roots[0], reserve)
    for root, account in zip(roots, accounts, strict=True):
        assert persistent_paper.read_paper_account(root, account["account_id"]) == account


@pytest.mark.parametrize("outcome", ["SETTLED", "RETURNED"])
def test_guarded_treasury_outflow_can_close_after_policy_expiry(enrolled, outcome):
    from tests.test_paper_treasury_actions_contract import acknowledge, initiation

    roots, clock, accounts, receipt, guard, _ = enrolled
    send = operation(clock, 1, initiation("TRANSFER_INITIATE"))
    send["portfolio_guard"] = guard
    pending = paper_treasury_actions.apply_paper_treasury_action(roots[0], send, peer_roots=[roots[1]])
    proof = pending["report"]["portfolio_guard"]
    assert proof["enrollment_sha256"] == receipt["enrollment_sha256"]
    assert set(proof["outcome_bounds"]) == {"SETTLED", "RETURNED"}
    assert balances(pending)["USDT", "ASSET_IN_TRANSIT", "paper-treasury:cash-leg-1"] == 100000001
    ack = operation(clock, 601, acknowledge("TRANSFER_ACKNOWLEDGE", outcome), revision=2)
    ack["expires_at"] = (clock[0] + timedelta(minutes=1)).isoformat()
    ack["facts"]["status"] = "FROZEN"
    final = paper_treasury_actions.apply_paper_treasury_action(roots[0], ack)
    assert not final["pending_treasury_movements"]
    assert balances(final)["USDT", "ASSET_AVAILABLE", ""] == (899999997 if outcome == "SETTLED" else 999999998)
    assert balances(final)["USDT", "EXPENSE_TRANSFER", ""] == 2
    assert paper_treasury_actions.apply_paper_treasury_action(roots[0], send, peer_roots=[roots[1]]) == pending
    assert persistent_paper.read_paper_account(roots[0], accounts[0]["account_id"]) == final


def test_guarded_treasury_risk_rejects_loss_at_terminal_settlement(tmp_path, monkeypatch):
    from tests.test_paper_treasury_actions_contract import initiation
    from tests.test_persistent_paper import opening

    roots, clock, _, destination = separate_accounts(tmp_path, monkeypatch)
    source_root = tmp_path / "holding-source"
    source = persistent_paper.initialize_paper_account(source_root, {
        **opening(), "opening_cash": "200", "opening_positions": [
            {"symbol": "BTCUSDT", "quantity": "1", "cost_basis_quote": "100"}]})
    roots, accounts = (source_root, roots[1]), (source, destination)
    for module in (paper_portfolio_enrollment, paper_treasury_actions):
        monkeypatch.setattr(module, "now_utc", lambda: clock[0])
    marks = {"BTC": Fraction(100), "ETH": Fraction(10)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(9, 20), illustrative_spot_stresses(marks, "USDT"))
    mandate = PortfolioRiskMandate("terminal-risk", tuple(account_scope(row["account_id"]) for row in accounts),
                                  policy, clock[0], clock[0] + timedelta(minutes=5), "declared-marks", "declared-rights")
    refs = [digest(str((root / "experiments.sqlite3").resolve())) for root in roots]
    members = [{"journal_index": index, "account_id": row["account_id"], "expected_state_id": row["state_id"]}
               for index, row in enumerate(accounts)]
    packet = {"schema": paper_portfolio_enrollment.SCHEMA, "owner_id": source["owner_id"],
              "mandate_id": source["mandate_id"], "journal_refs": refs, "members": members, "terms": mandate.body()}
    paper_portfolio_enrollment.enroll_paper_portfolio(roots[0], packet, peer_roots=[roots[1]])
    send = operation(clock, 1, {**initiation("TRANSFER_INITIATE"), "amount": "150", "fee": "0"})
    send["portfolio_guard"] = {"schema": "tradinggym-paper-order-portfolio-guard/1", "journal_refs": refs,
                               "members": members, "risk": SpotAdmissionRisk(policy, 0).body()}
    with pytest.raises(ValueError, match="SETTLED.*RISK_LIMIT_BREACH"):
        paper_treasury_actions.apply_paper_treasury_action(roots[0], send, peer_roots=[roots[1]])
    for root, account in zip(roots, accounts, strict=True):
        assert persistent_paper.read_paper_account(root, account["account_id"]) == account
    send["operation"]["amount"] = "1"
    assert paper_treasury_actions.apply_paper_treasury_action(roots[0], send, peer_roots=[roots[1]])["report"]["portfolio_guard"]["allowed"]


def test_guarded_payment_return_reinstates_reserve_and_preserves_fee(enrolled):
    from tests.test_paper_treasury_actions_contract import acknowledge, initiation
    from tests.test_persistent_paper_treasury import treasury

    roots, clock, _, _, guard, _ = enrolled
    reserve = operation(clock, 1, {"type": "SET_RESERVE", "treasury": treasury(), "reason_ref": "payment-budget"})
    reserve["portfolio_guard"] = guard
    increased = paper_treasury_actions.apply_paper_treasury_action(roots[0], reserve, peer_roots=[roots[1]])
    guard["members"][0]["expected_state_id"] = increased["state_id"]
    send = operation(clock, 2, initiation())
    send["portfolio_guard"] = guard
    pending = paper_treasury_actions.apply_paper_treasury_action(roots[0], send, peer_roots=[roots[1]])
    assert balances(pending)["USDT", "RESERVATION_HOLD", "paper-treasury-reserve"] == 199999999
    ack = operation(clock, 3, acknowledge(outcome="RETURNED"))
    final = paper_treasury_actions.apply_paper_treasury_action(roots[0], ack)
    assert balances(final)["USDT", "RESERVATION_HOLD", "paper-treasury-reserve"] == 300000000
    assert balances(final)["USDT", "ASSET_AVAILABLE", ""] == 699999998
    assert balances(final)["USDT", "EXPENSE_TRANSFER", ""] == 2
    assert final["treasury"]["contract"] == increased["treasury"]["contract"]


def test_guarded_treasury_pending_outflow_blocks_peer_execution(enrolled):
    from gym.services.paper_account_transfers import atomic_paper_journals
    from gym.services.paper_workspace import _guard_inputs
    from tests.test_paper_treasury_actions_contract import acknowledge, initiation

    roots, clock, accounts, _, guard, _ = enrolled
    send = operation(clock, 1, initiation("TRANSFER_INITIATE"))
    send["portfolio_guard"] = guard
    pending = paper_treasury_actions.apply_paper_treasury_action(roots[0], send, peer_roots=[roots[1]])
    peer_guard = copy.deepcopy(guard)
    peer_guard["journal_refs"].reverse()
    peer_guard["members"][0].update(journal_index=1, expected_state_id=pending["state_id"])
    peer_guard["members"][1]["journal_index"] = 0
    change = operation(clock, 2, {"type": "SET_RESERVE", "treasury": {"minimum_buffer": "1", "liabilities": []},
                                  "reason_ref": "peer-reserve"}, revision=1)
    change["account_id"] = accounts[1]["account_id"]
    change["portfolio_guard"] = peer_guard
    with pytest.raises(ValueError, match="pending treasury movements"):
        paper_treasury_actions.apply_paper_treasury_action(roots[1], change, peer_roots=[roots[0]])
    refs = peer_guard["journal_refs"]
    paths = {ref: root / "experiments.sqlite3" for ref, root in zip(refs, reversed(roots), strict=True)}
    with atomic_paper_journals(paths, store="demo") as registries:
        with pytest.raises(ValueError, match="pending treasury movements"):
            _guard_inputs(registries, refs, change, consumed_at=clock[0])
    final = paper_treasury_actions.apply_paper_treasury_action(roots[0], operation(clock, 3,
        acknowledge("TRANSFER_ACKNOWLEDGE", "RETURNED"), revision=2))
    change["as_of"] = clock[0].isoformat()
    change["facts"].update(observed_at=change["as_of"], known_at=change["as_of"])
    peer_guard["members"][0]["expected_state_id"] = final["state_id"]
    assert paper_treasury_actions.apply_paper_treasury_action(roots[1], change, peer_roots=[roots[0]])["revision"] == 2


def test_guarded_treasury_cli_and_atomic_publication_rollback(enrolled, monkeypatch, tmp_path, capsys):
    import json

    from gym.cli import main
    from gym.services.experiment_registry import ExperimentRegistry

    roots, clock, accounts, _, guard, _ = enrolled
    reserve = operation(clock, 1, {"type": "SET_RESERVE", "treasury": {"minimum_buffer": "12", "liabilities": []},
                                  "reason_ref": "group-reserve"})
    reserve["portfolio_guard"] = guard
    append = paper_treasury_actions.append_account_state

    def interrupted(*args, **kwargs):
        append(*args, **kwargs)
        raise RuntimeError("interrupted guarded treasury publication")

    with monkeypatch.context() as fault:
        fault.setattr(paper_treasury_actions, "append_account_state", interrupted)
        with pytest.raises(RuntimeError, match="interrupted guarded treasury"):
            paper_treasury_actions.apply_paper_treasury_action(roots[0], reserve, peer_roots=[roots[1]])
    with ExperimentRegistry(roots[0], store="demo") as registry:
        assert paper_treasury_actions._existing(registry, reserve) is None
    for root, account in zip(roots, accounts, strict=True):
        assert persistent_paper.read_paper_account(root, account["account_id"]) == account
    packet = tmp_path / "guarded-reserve.json"
    packet.write_text(json.dumps(reserve), encoding="utf-8")
    assert main(["workbench", "paper-treasury-action", str(roots[0]), str(packet), "--peer-root", str(roots[1])]) == 0
    assert json.loads(capsys.readouterr().out)["report"]["portfolio_guard"]["allowed"]
