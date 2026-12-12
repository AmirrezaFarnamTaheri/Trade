"""Atomic enrolled treasury transfers assess both cash effects together."""

import copy
from datetime import timedelta
from fractions import Fraction

import pytest

from gym.domain.portfolio_risk_mandate import PortfolioRiskMandate
from gym.domain.spot_risk import (
    SpotAdmissionRisk,
    SpotGrossRiskPolicy,
    illustrative_spot_stresses,
)
from gym.domain.strategy import digest
from gym.services import (
    paper_account_transfers,
    paper_portfolio_enrollment,
    persistent_paper,
)
from gym.services.persistent_paper_snapshots import account_scope
from tests.test_paper_account_transfers import (
    balances,
    cross_request,
    net_request,
    separate_accounts,
    setup_accounts,
)


@pytest.fixture(params=[False, True], ids=["same-journal", "cross-journal"])
def group(tmp_path, monkeypatch, request):
    cross = request.param
    if cross:
        roots, clock, source, destination = separate_accounts(tmp_path, monkeypatch)
    else:
        root, clock, source, destination = setup_accounts(tmp_path, monkeypatch)
        roots = (root,)
    monkeypatch.setattr(paper_portfolio_enrollment, "now_utc", lambda: clock[0])
    marks = {"BTC": Fraction(100), "ETH": Fraction(10)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1, 2), illustrative_spot_stresses(marks, "USDT"))
    accounts = (source, destination)
    terms = PortfolioRiskMandate("group-transfer", tuple(account_scope(row["account_id"]) for row in accounts),
                                 policy, clock[0], clock[0] + timedelta(minutes=5), "declared-marks", "declared-rights")
    refs = [digest(str((root / "experiments.sqlite3").resolve())) for root in roots]
    members = [{"journal_index": index if cross else 0, "account_id": row["account_id"],
                "expected_state_id": row["state_id"]} for index, row in enumerate(accounts)]
    enrollment = {"schema": paper_portfolio_enrollment.SCHEMA, "owner_id": source["owner_id"],
                  "mandate_id": source["mandate_id"], "journal_refs": refs, "members": members, "terms": terms.body()}
    receipt = paper_portfolio_enrollment.enroll_paper_portfolio(roots[0], enrollment, peer_roots=roots[1:])
    transfer = (cross_request if cross else net_request)(clock, amount="100", reverse="99")
    transfer["portfolio_guard"] = {"schema": "tradinggym-paper-order-portfolio-guard/1", "journal_refs": refs,
                                   "members": members, "risk": SpotAdmissionRisk(policy, 0).body()}
    kwargs = {"destination_root": roots[1]} if cross else {}
    return roots, clock, accounts, receipt, transfer, kwargs


def test_guarded_pair_moves_exact_net_principal_and_retains_both_fees(group):
    roots, clock, accounts, enrollment, transfer, kwargs = group
    result = paper_account_transfers.apply_paper_account_transfer(roots[0], transfer, **kwargs)
    proof = result["portfolio_guard"]
    assert proof["enrollment_sha256"] == enrollment["enrollment_sha256"]
    assert proof["allowed"] and not proof["funded_authority"]
    sb, db = (balances(result[side]) for side in ("source", "destination"))
    assert sb["USDT", "ASSET_AVAILABLE", ""] == 998999998
    assert db["USDT", "ASSET_AVAILABLE", ""] == 10999997
    assert sb["USDT", "EXPENSE_TRANSFER", ""] == 2
    assert db["USDT", "EXPENSE_TRANSFER", ""] == 3
    assert sb["USDT", "ASSET_AVAILABLE", ""] + db["USDT", "ASSET_AVAILABLE", ""] == 1009999995
    clock[0] += timedelta(minutes=10)
    assert paper_account_transfers.apply_paper_account_transfer(roots[0], transfer, **kwargs) == result
    for index, side in enumerate(("source", "destination")):
        assert persistent_paper.read_paper_account(roots[index if kwargs else 0], accounts[index]["account_id"]) == result[side]


def test_guarded_pair_rejects_stale_members_and_policy_change(group):
    roots, _, accounts, _, transfer, kwargs = group
    changed = copy.deepcopy(transfer)
    changed["portfolio_guard"]["risk"]["max_gross_weight"] = "1"
    with pytest.raises(ValueError, match="exact registered risk"):
        paper_account_transfers.apply_paper_account_transfer(roots[0], changed, **kwargs)
    stale = copy.deepcopy(transfer)
    stale["portfolio_guard"]["members"][1]["expected_state_id"] = "0" * 64
    with pytest.raises(ValueError, match="state changed"):
        paper_account_transfers.apply_paper_account_transfer(roots[0], stale, **kwargs)
    for index, account in enumerate(accounts):
        assert persistent_paper.read_paper_account(roots[index if kwargs else 0], account["account_id"]) == account


def test_guarded_pair_rolls_back_both_legs_on_publication_failure(group, monkeypatch):
    roots, _, accounts, _, transfer, kwargs = group
    publish = paper_account_transfers._publish_side

    def fail_second(registry, batch, leg, previous):
        state = publish(registry, batch, leg, previous)
        if leg["side"] == "destination":
            raise RuntimeError("interrupted guarded pair")
        return state

    with monkeypatch.context() as fault:
        fault.setattr(paper_account_transfers, "_publish_side", fail_second)
        with pytest.raises(RuntimeError, match="interrupted guarded pair"):
            paper_account_transfers.apply_paper_account_transfer(roots[0], transfer, **kwargs)
    for index, account in enumerate(accounts):
        assert persistent_paper.read_paper_account(roots[index if kwargs else 0], account["account_id"]) == account
    assert paper_account_transfers.apply_paper_account_transfer(roots[0], transfer, **kwargs)["portfolio_guard"]["allowed"]


def test_guarded_pair_checks_actual_combined_risk_and_rejects_fee_loss(tmp_path, monkeypatch):
    from tests.test_persistent_paper import opening

    roots, clock, _, destination = separate_accounts(tmp_path, monkeypatch)
    # Use another source journal with a material spot holding. Initial stressed
    # equity is sufficient, but a large transfer fee would exhaust risk capacity.
    source_root = tmp_path / "holding-source"
    source = persistent_paper.initialize_paper_account(source_root, {
        **opening(), "opening_cash": "200", "opening_positions": [
            {"symbol": "BTCUSDT", "quantity": "1", "cost_basis_quote": "100"}]})
    roots = (source_root, roots[1])
    monkeypatch.setattr(paper_portfolio_enrollment, "now_utc", lambda: clock[0])
    marks = {"BTC": Fraction(100), "ETH": Fraction(10)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(9, 20), illustrative_spot_stresses(marks, "USDT"))
    accounts = (source, destination)
    terms = PortfolioRiskMandate("group-fee-risk", tuple(account_scope(row["account_id"]) for row in accounts),
                                 policy, clock[0], clock[0] + timedelta(minutes=5), "declared-marks", "declared-rights")
    refs = [digest(str((root / "experiments.sqlite3").resolve())) for root in roots]
    members = [{"journal_index": index, "account_id": row["account_id"], "expected_state_id": row["state_id"]}
               for index, row in enumerate(accounts)]
    request = {"schema": paper_portfolio_enrollment.SCHEMA, "owner_id": source["owner_id"],
               "mandate_id": source["mandate_id"], "journal_refs": refs, "members": members, "terms": terms.body()}
    paper_portfolio_enrollment.enroll_paper_portfolio(roots[0], request, peer_roots=[roots[1]])
    transfer = cross_request(clock, amount="1", reverse="0", fee="150", reverse_fee="0")
    transfer["portfolio_guard"] = {"schema": "tradinggym-paper-order-portfolio-guard/1", "journal_refs": refs,
                                   "members": members, "risk": SpotAdmissionRisk(policy, 0).body()}
    with pytest.raises(ValueError, match="RISK_LIMIT_BREACH"):
        paper_account_transfers.apply_paper_account_transfer(roots[0], transfer, destination_root=roots[1])
    for root, account in zip(roots, accounts, strict=True):
        assert persistent_paper.read_paper_account(root, account["account_id"]) == account
    transfer["operation"]["fee"] = "0"
    assert paper_account_transfers.apply_paper_account_transfer(roots[0], transfer, destination_root=roots[1])["portfolio_guard"]["allowed"]


def test_guarded_pair_requires_all_enrolled_journals(tmp_path, monkeypatch):
    import json
    import sqlite3
    from contextlib import closing

    from gym.cli import main
    from gym.services import paper_financial_actions
    from tests.test_persistent_financial_actions import instruction
    from tests.test_persistent_paper import opening

    roots, clock, source, destination = separate_accounts(tmp_path, monkeypatch)
    third_root = tmp_path / "third"
    third = persistent_paper.initialize_paper_account(third_root, {**opening(), "account_id": "third", "initialization_id": "third-opening"})
    roots, accounts = (*roots, third_root), (source, destination, third)
    monkeypatch.setattr(paper_portfolio_enrollment, "now_utc", lambda: clock[0])
    marks = {"BTC": Fraction(100), "ETH": Fraction(10)}
    policy = SpotGrossRiskPolicy("USDT", marks, Fraction(1, 2), illustrative_spot_stresses(marks, "USDT"))
    terms = PortfolioRiskMandate("group-three", tuple(account_scope(row["account_id"]) for row in accounts),
                                 policy, clock[0], clock[0] + timedelta(minutes=5), "declared-marks", "declared-rights")
    refs = [digest(str((root / "experiments.sqlite3").resolve())) for root in roots]
    members = [{"journal_index": index, "account_id": row["account_id"], "expected_state_id": row["state_id"]}
               for index, row in enumerate(accounts)]
    request = {"schema": paper_portfolio_enrollment.SCHEMA, "owner_id": source["owner_id"],
               "mandate_id": source["mandate_id"], "journal_refs": refs, "members": members, "terms": terms.body()}
    paper_portfolio_enrollment.enroll_paper_portfolio(roots[0], request, peer_roots=roots[1:])
    transfer = cross_request(clock, amount="2", reverse="0")
    transfer["portfolio_guard"] = {"schema": "tradinggym-paper-order-portfolio-guard/1", "journal_refs": refs,
                                   "members": members, "risk": SpotAdmissionRisk(policy, 0).body()}
    omitted = copy.deepcopy(transfer)
    omitted["portfolio_guard"]["journal_refs"] = refs[:2]
    omitted["portfolio_guard"]["members"] = members[:2]
    with pytest.raises(ValueError, match="membership"):
        paper_account_transfers.apply_paper_account_transfer(roots[0], omitted, destination_root=roots[1])
    backup = tmp_path / "before-third-advance.sqlite"
    third_path = third_root / "experiments.sqlite3"
    with closing(sqlite3.connect(third_path)) as current, closing(sqlite3.connect(backup)) as saved:
        current.backup(saved)
    monkeypatch.setattr(paper_financial_actions, "now_utc", lambda: clock[0])
    local = PortfolioRiskMandate("third-policy", (account_scope("third"),), policy, clock[0],
                                clock[0] + timedelta(minutes=5), "declared-marks", "declared-rights")
    update = instruction(clock[0], 1, "REGISTER_PORTFOLIO_RISK", local.body(), "third-advance", "third")
    update.update(owner_id=third["owner_id"], mandate_id=third["mandate_id"])
    advanced = paper_financial_actions.apply_paper_financial_action(third_root, update)
    members[2]["expected_state_id"] = advanced["state_id"]
    packet = tmp_path / "guarded-transfer.json"
    packet.write_text(json.dumps(transfer), encoding="utf-8")
    assert main(["workbench", "paper-account-transfer", str(roots[0]), str(packet),
                 "--destination-root", str(roots[1]), "--peer-root", str(roots[2])]) == 0
    result = paper_account_transfers.apply_paper_account_transfer(roots[0], transfer, destination_root=roots[1], peer_roots=[roots[2]])
    assert result["portfolio_guard"]["members"] == members
    assert persistent_paper.read_paper_account(roots[2], "third") == advanced
    with closing(sqlite3.connect(backup)) as saved, closing(sqlite3.connect(third_path)) as current:
        saved.backup(current)
    subsequent = cross_request(clock, ordinal=2, amount="2", reverse="0")
    subsequent["transfer_id"] = "second-transfer"
    subsequent["portfolio_guard"] = copy.deepcopy(transfer["portfolio_guard"])
    for index, side in enumerate(("source", "destination")):
        subsequent["portfolio_guard"]["members"][index]["expected_state_id"] = result[side]["state_id"]
    subsequent["portfolio_guard"]["members"][2]["expected_state_id"] = third["state_id"]
    with pytest.raises(ValueError, match="previously observed state"):
        paper_account_transfers.apply_paper_account_transfer(roots[0], subsequent, destination_root=roots[1], peer_roots=[roots[2]])


@pytest.mark.parametrize("group", [True], indirect=True)
def test_guarded_cross_journal_retry_refuses_missing_counterpart(group, tmp_path):
    import sqlite3
    from contextlib import closing

    roots, _, _, _, transfer, kwargs = group
    backup = tmp_path / "before-pair.sqlite"
    peer_path = roots[1] / "experiments.sqlite3"
    with closing(sqlite3.connect(peer_path)) as current, closing(sqlite3.connect(backup)) as saved:
        current.backup(saved)
    paper_account_transfers.apply_paper_account_transfer(roots[0], transfer, **kwargs)
    with closing(sqlite3.connect(peer_path)) as current, closing(sqlite3.connect(backup)) as saved:
        saved.backup(current)
    with pytest.raises(ValueError, match="counterpart"):
        paper_account_transfers.apply_paper_account_transfer(roots[0], transfer, **kwargs)
