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
