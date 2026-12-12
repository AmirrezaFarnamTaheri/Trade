"""A desk view must preserve scope, exact balances and historical evidence dates."""

import copy
import json

import pytest

from gym.services import paper_workspace as desk
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.persistent_paper import initialize_paper_account
from tests.test_paper_treasury_reassessment import setup
from tests.test_persistent_paper import opening
from tests.test_persistent_paper_treasury import treasury


def request():
    return {"owner_id": "declared-owner", "mandate_id": "research-mandate",
            "account_ids": ["case-1"], "history_limit": 5}


def events(root):
    with ExperimentRegistry(root, store="demo") as registry:
        return registry.conn.execute("SELECT seq,id,kind,parent,body FROM events ORDER BY seq").fetchall()


def test_workspace_aggregates_only_owned_balance_classes_without_inventing_marks(tmp_path):
    first = {**opening(), "treasury": treasury(), "opening_positions": [
        {"symbol": "BTCUSDT", "quantity": "0.5", "cost_basis_quote": "40"}]}
    initial = initialize_paper_account(tmp_path, first)
    initialize_paper_account(tmp_path, {**opening(), "initialization_id": "second-opening",
                            "account_id": "case-2", "opening_cash": "12.000001"})
    before = events(tmp_path)
    value = desk.paper_workspace(tmp_path, {**request(), "account_ids": ["case-1", "case-2"]})
    totals = {(row["asset"], row["class"]): int(row["quanta"])
              for row in value["totals_by_asset_and_balance_class"]}
    assert totals == {("BTC", "ASSET_AVAILABLE"): 50000000,
                      ("USDT", "ASSET_AVAILABLE"): 712000001,
                      ("USDT", "RESERVATION_HOLD"): 300000000}
    assert value["valuation"] == "UNAVAILABLE_WITHOUT_EXPLICIT_FRESH_MARKS"
    assert value["accounts"][0]["state_id"] == initial["state_id"]
    assert value["accounts"][0]["open_lots"][0]["cost_basis_quanta"] == 40000000
    assert value["accounts"][0]["pending_decision_ids"] == []
    assert value["accounts"][0]["history"][0]["revision"] == 1
    assert value["read_only"] and not value["financial_account_updated"]
    assert not value["funded_authority"] and not value["owner_authenticated"]
    assert before == events(tmp_path)
    assert len(json.dumps(value).encode()) < 2 * 1024 * 1024


def test_workspace_preserves_large_lot_basis_in_browser_json_without_altering_account(tmp_path):
    initial = initialize_paper_account(tmp_path, {**opening(), "opening_positions": [
        {"symbol": "BTCUSDT", "quantity": "0.00000001", "cost_basis_quote": "9007199254.740993"}]})
    before = events(tmp_path)
    projection = desk.paper_workspace(tmp_path, request())
    assert projection["accounts"][0]["open_lots"][0]["cost_basis_quanta"] == "9007199254740993"
    assert initial["report"]["account"]["lots"][0]["cost_basis_quanta"] == 9007199254740993
    assert projection["read_only"] is True and projection["funded_authority"] is False
    assert events(tmp_path) == before


@pytest.mark.parametrize("change", [
    {"account_ids": []}, {"account_ids": ["case-1", "case-1"]},
    {"account_ids": [f"account-{i}" for i in range(9)]}, {"account_ids": "case-1"},
    {"account_ids": [None]}, {"owner_id": ""}, {"history_limit": True},
    {"history_limit": 0}, {"history_limit": 26}, {"as_of": "2026-01-01"},
])
def test_workspace_has_strict_bounded_inputs(tmp_path, change):
    with pytest.raises(ValueError):
        desk.paper_workspace(tmp_path, {**request(), **change})
    assert not (tmp_path / "experiments.sqlite3").exists()


def test_workspace_never_initializes_missing_accounts_or_crosses_declared_scope(tmp_path):
    with pytest.raises(ValueError, match="existing"):
        desk.paper_workspace(tmp_path, request())
    assert not (tmp_path / "experiments.sqlite3").exists()
    initialize_paper_account(tmp_path, opening())
    for changed in ({"owner_id": "another-owner"}, {"mandate_id": "another-mandate"},
                    {"account_ids": ["case-1", "unknown"]}):
        with pytest.raises(ValueError, match="owners|initialized"):
            desk.paper_workspace(tmp_path, {**request(), **changed})
    with pytest.raises(ValueError, match="initialized"):
        desk.paper_workspace(tmp_path, request(), store="live")


def test_workspace_preserves_assessment_dates_and_expiry(tmp_path, monkeypatch):
    from gym.domain.market_models import instant

    root, initial, facts, run = setup(tmp_path, monkeypatch)
    receipt = run()
    monkeypatch.setattr(desk, "now_utc", lambda: instant(facts["as_of"]))
    before = events(root)
    value = desk.paper_workspace(root, request())
    assessment = value["accounts"][0]["latest_treasury_assessment"]
    assert assessment["record_id"] == receipt["record_id"]
    assert assessment["matches_current_revision"] and assessment["within_declared_time_window"]
    assert assessment["physical_cash_backing_quanta"] == "1000000000"
    assert assessment["required_reserve_quanta"] == "300000000"
    assert value["accounts"][0]["financial_head"] == initial["report"]["financial_head"]
    monkeypatch.setattr(desk, "now_utc", lambda: instant(facts["expires_at"]))
    expired = desk.paper_workspace(root, request())["accounts"][0]["latest_treasury_assessment"]
    assert not expired["within_declared_time_window"]
    assert expired["as_of"] == assessment["as_of"]
    assert events(root) == before


def test_workspace_refuses_a_mismatched_assessment_report(tmp_path, monkeypatch):
    root, _, _, run = setup(tmp_path, monkeypatch)
    run()
    original = desk._assessments

    def altered(registry, account_id):
        records = copy.deepcopy(original(registry, account_id))
        records[-1]["report"]["required_reserve_quanta"] = 0
        return records

    monkeypatch.setattr(desk, "_assessments", altered)
    with pytest.raises(ValueError, match="canonical source"):
        desk.paper_workspace(root, request())


@pytest.mark.parametrize("boundary", ["access", "recorded", "facts"])
def test_workspace_current_label_respects_access_publication_and_fact_freshness(tmp_path, monkeypatch, boundary):
    from datetime import timedelta

    from gym.domain.market_models import instant
    from gym.services import experiment_registry

    root, _, facts, run = setup(tmp_path, monkeypatch)
    cutoff = instant(facts["as_of"])
    if boundary == "access":
        facts["facts"]["access_expires_at"] = (cutoff + timedelta(seconds=10)).isoformat()
        at = cutoff + timedelta(seconds=10)
    elif boundary == "recorded":
        monkeypatch.setattr(experiment_registry, "now_utc", lambda: cutoff + timedelta(seconds=10))
        at = cutoff + timedelta(seconds=5)
    else:
        at = cutoff + timedelta(seconds=31)  # observation was 30 seconds before cutoff; age cap is 60.
    original = run()
    monkeypatch.setattr(desk, "now_utc", lambda: at)
    value = desk.paper_workspace(root, request())["accounts"][0]["latest_treasury_assessment"]
    assert not value["within_declared_time_window"]
    assert value["effective_access_status"] == original["report"]["effective_access_status"]
    assert value["as_of"] == original["report"]["as_of"]
    assert value["facts_fresh_at_read"] == (boundary != "facts")


def test_workspace_exposes_an_interrupted_treasury_operation_before_any_cash_leg(tmp_path, monkeypatch):
    from gym.services import paper_treasury_actions as actions
    from tests.test_paper_treasury_actions import operation
    from tests.test_paper_treasury_actions import setup as action_setup
    from tests.test_paper_treasury_actions_contract import initiation

    root, clock, initial = action_setup(tmp_path, monkeypatch)
    value = operation(clock, 1, initiation())

    def interrupt(*_args):
        raise KeyboardInterrupt

    monkeypatch.setattr(actions, "_simulate", interrupt)
    with pytest.raises(KeyboardInterrupt):
        actions.apply_paper_treasury_action(root, value)
    account = desk.paper_workspace(root, request())["accounts"][0]
    assert len(account["pending_operation_ids"]) == 1
    assert account["pending_decision_ids"] == account["pending_treasury_movements"] == []
    assert account["state_id"] == initial["state_id"]


def test_workspace_is_the_same_bounded_token_protected_http_and_cli_action(tmp_path, capsys):
    import asyncio

    from aiohttp.test_utils import TestClient, TestServer

    from gym.adapters.store import MarketDB, SegmentWriter
    from gym.api.server import make_app
    from gym.cli import main
    from gym.services.collector import Collector
    from gym.services.research_actions import research_action
    from gym.services.rules import RuleService

    # research's --data argument selects the configured live/demo namespace.
    root = tmp_path / "demo"
    initialize_paper_account(root, opening())
    payload = tmp_path / "workspace.json"
    payload.write_text(json.dumps(request()))
    assert main(["--data", str(tmp_path), "research", "paper-workspace", str(payload), "--demo"]) == 0
    cli = json.loads(capsys.readouterr().out)
    assert cli["accounts"][0]["account_id"] == "case-1"
    with pytest.raises(ValueError, match="actual clock"):
        research_action(root, "paper-workspace", request(), store="demo", at="2026-01-01T00:00:00Z")

    async def check():
        db = MarketDB(root / "market.db")
        collector = Collector(db, SegmentWriter(root / "raw", db), ["BTCUSDT"], demo=True)
        try:
            app = make_app(collector, RuleService(db), "tok", root / "runs")
            async with TestClient(TestServer(app)) as client:
                body = {"action": "paper-workspace", "value": request()}
                assert (await client.post("/api/research/action", json=body)).status == 403
                response = await client.post("/api/research/action", json=body, headers={"X-Gym-Token": "tok"})
                assert response.status == 200, await response.text()
                result = await response.json()
                assert result["accounts"] == cli["accounts"]
                assert response.headers["Cache-Control"] == "no-store"
        finally:
            db.c.close()

    asyncio.run(check())
