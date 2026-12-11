"""Independent temporal and accounting witnesses for the integrated read surfaces."""

from datetime import timedelta
from fractions import Fraction

from gym.domain.model import iso
from gym.domain.portfolio_review_routing import holding_exposure, review_item, route_reviews
from gym.services import experiment_registry
from gym.services import paper_workspace as desk
from gym.services import portfolio_evidence_review as intelligence
from gym.services import persistent_paper
from tests.support import START
from tests.test_paper_treasury_reassessment import setup as treasury_setup
from tests.test_paper_workspace import request as workspace_request
from tests.test_portfolio_evidence_review import setup as evidence_setup


def test_workspace_does_not_label_expired_declared_access_current(tmp_path, monkeypatch):
    root, _, request, run = treasury_setup(tmp_path, monkeypatch)
    request["facts"]["access_expires_at"] = iso(START + timedelta(seconds=70))
    run()
    monkeypatch.setattr(desk, "now_utc", lambda: START + timedelta(seconds=71))
    report = desk.paper_workspace(root, workspace_request())["accounts"][0]["latest_treasury_assessment"]
    assert not report["within_declared_time_window"]


def test_workspace_does_not_label_not_yet_published_assessment_current(tmp_path, monkeypatch):
    root, _, _, run = treasury_setup(tmp_path, monkeypatch)
    monkeypatch.setattr(experiment_registry, "now_utc", lambda: START + timedelta(seconds=65))
    run()
    monkeypatch.setattr(desk, "now_utc", lambda: START + timedelta(seconds=62))
    report = desk.paper_workspace(root, workspace_request())["accounts"][0]["latest_treasury_assessment"]
    assert not report["within_declared_time_window"]


def test_in_transit_and_reserved_capital_are_gross_exposure_but_never_net_cash():
    account = {"balances": [
        {"asset": "USDT", "atomic_exponent": 6, "class": "ASSET_AVAILABLE", "quanta": "10000000"},
        {"asset": "USDT", "atomic_exponent": 6, "class": "RESERVATION_HOLD", "quanta": "5000000"},
        {"asset": "USDT", "atomic_exponent": 6, "class": "ASSET_IN_TRANSIT", "quanta": "3000000"},
        {"asset": "USDT", "atomic_exponent": 6, "class": "EQUITY_OPENING", "quanta": "-18000000"},
        {"asset": "BTC", "atomic_exponent": 8, "class": "ASSET_AVAILABLE", "quanta": "25000000"},
    ]}
    result = holding_exposure(account, [{"asset": "BTC", "bid_quote": "80"}])
    assert result["values"] == {"USDT": Fraction(18), "BTC": Fraction(20)}
    assert result["total"] == 38
    incomplete = holding_exposure(account, [])
    assert incomplete["total"] is None and incomplete["values"]["USDT"] == 18
    assert incomplete["missing_assets"] == ["BTC"]


def test_unknown_exposure_retains_priority_and_zero_route_capacity_waits():
    event = {"event_id": "gap", "category": "MACRO", "severity": "URGENT", "horizon_seconds": 3600,
             "review_due_at": iso(START), "association": {"kind": "DECLARED_EXPOSURE_LINK", "basis": "test"},
             "affected_assets": ["BTC"], "rule": {"operator": "OBSERVED", "threshold": None}}
    source = {"observation": None, "reason": "CONFLICTING_EVIDENCE"}
    exposure = {"quantities": {"BTC": Fraction(1)}, "values": {"BTC": None}, "total": None, "missing_assets": ["BTC"]}
    gap = review_item(event, source, exposure, Fraction(1, 10))
    known = {**gap, "event_id": "known", "gross_exposure_share": "1", "status": "REVIEW_TRIGGERED"}
    queue = route_reviews([known, gap], [{"route_id": "hourly", "min_horizon_seconds": 60,
                            "max_horizon_seconds": 3600, "capacity": 0}])
    assert queue["routes"][0]["selected_event_ids"] == []
    assert queue["routes"][0]["waiting_event_ids"] == ["gap", "known"]
    assert queue["unrouted_event_ids"] == []


def test_later_source_withdrawal_cannot_be_hidden_by_exact_old_receipt(tmp_path, monkeypatch):
    from gym.services.research_protocol import ResearchProtocol
    from tests.test_evidence_semantics import revision

    root, evidence, account, request, clock, source, source_id = evidence_setup(tmp_path, monkeypatch)
    first = intelligence.assess_portfolio_evidence(root, request, evidence_root=evidence)
    clock["at"] += timedelta(seconds=2)
    withdrawn = revision(source, source_id, clock["at"])
    withdrawn["evidence"]["status"] = "WITHDRAWN"
    with ResearchProtocol(evidence, store="demo", clock=lambda: clock["at"]) as registry:
        registry.ingest_observations({"observations": [withdrawn]})
    assert intelligence.assess_portfolio_evidence(root, request, evidence_root=evidence) == first
    request = {**request, "request_id": "new-current-review", "as_of": iso(clock["at"])}
    fresh = intelligence.assess_portfolio_evidence(root, request, evidence_root=evidence)
    assert fresh["report"]["items"][0]["source"]["observation"] is None
    assert fresh["report"]["items"][0]["status"] == "REVIEW_EVIDENCE_GAP"
    assert persistent_paper.read_paper_account(root, "case-1") == account


def test_workspace_does_not_label_overage_assessment_facts_current(tmp_path, monkeypatch):
    root, _, _, run = treasury_setup(tmp_path, monkeypatch)
    run()
    # Facts were observed at +30s and their declared maximum age is 60s;
    # the assessment's broader request expiry at +360s cannot refresh them.
    monkeypatch.setattr(desk, "now_utc", lambda: START + timedelta(seconds=91))
    report = desk.paper_workspace(root, workspace_request())["accounts"][0]["latest_treasury_assessment"]
    assert not report["within_declared_time_window"]


def test_unfinished_treasury_instruction_is_visible_before_any_posted_movement(tmp_path, monkeypatch):
    import pytest

    from gym.services import paper_treasury_actions as actions
    from tests.test_paper_treasury_actions import operation, setup
    from tests.test_paper_treasury_actions_contract import initiation

    root, clock, initial = setup(tmp_path, monkeypatch)
    request = operation(clock, 1, initiation())
    monkeypatch.setattr(actions, "_simulate", lambda *_args: (_ for _ in ()).throw(KeyboardInterrupt("retained registration")))
    with pytest.raises(KeyboardInterrupt):
        actions.apply_paper_treasury_action(root, request)
    monkeypatch.setattr(desk, "now_utc", lambda: clock[0])
    account = desk.paper_workspace(root, workspace_request())["accounts"][0]
    assert account["state_id"] == initial["state_id"] and account["pending_treasury_movements"] == []
    assert account.get("pending_operation_ids"), "an unfinished native instruction must be visible"


def test_workspace_keeps_posted_payment_transit_separate_from_available_cash(tmp_path, monkeypatch):
    from gym.services.paper_treasury_actions import apply_paper_treasury_action
    from tests.test_paper_treasury_actions import operation, setup
    from tests.test_paper_treasury_actions_contract import initiation

    root, clock, _ = setup(tmp_path, monkeypatch)
    applied = apply_paper_treasury_action(root, operation(clock, 1, initiation()))
    monkeypatch.setattr(desk, "now_utc", lambda: clock[0])
    value = desk.paper_workspace(root, workspace_request())
    totals = {row["class"]: int(row["quanta"]) for row in value["totals_by_asset_and_balance_class"] if row["asset"] == "USDT"}
    assert totals == {"ASSET_AVAILABLE": 699999998, "RESERVATION_HOLD": 199999999, "ASSET_IN_TRANSIT": 100000001}
    assert sum(totals.values()) == 999999998
    assert value["accounts"][0]["pending_treasury_movements"] == applied["pending_treasury_movements"]
    assert value["accounts"][0]["pending_operation_ids"] == []
    assert value["valuation"] == "UNAVAILABLE_WITHOUT_EXPLICIT_FRESH_MARKS"
