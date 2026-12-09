"""A complete isolated paper workflow, including failed boundaries and recovery."""

import base64
import copy
import hashlib
import json
import sqlite3
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import ROUND_UP, Inexact, localcontext
from fractions import Fraction

import pytest

from gym.domain.decision_workflow import SCHEMA, arbitrate, validate_request
from gym.services import decision_workflow as workflow
from gym.services.decision_workflow_simulation import (
    PaperDecisionSimulation,
    simulate_paper_decision,
)
from gym.services.decision_workflow_sources import capture_sources
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.research_protocol import ResearchProtocol
from gym.services.trading.capital_arbiter import CapitalLeaseService
from gym.services.trading.workflow_oms import WorkflowOMS
from tests.support import START
from tests.test_evidence_semantics import fact


def request():
    return {"schema": SCHEMA, "request_id": "paper-case-1", "environment": "paper",
            "simulation": "FULL_FILL_AT_SUPPLIED_BOOK", "as_of": START.isoformat(),
            "expires_at": (START + timedelta(minutes=5)).isoformat(),
            "mandate": {"owner_id": "declared-owner", "mandate_id": "research-mandate", "account_id": "case-1",
                        "venue_id": "paper", "quote_asset": "USDT", "opening_cash": "1000", "max_gross_weight": "0.5",
                        "max_order_quote": "500", "max_total_notional": "700", "max_evidence_age_seconds": 3600,
                        "max_quote_age_seconds": 60},
            "markets": [{"symbol": "BTCUSDT", "bid": "99", "ask": "100", "bid_size": "100", "ask_size": "100",
                         "observed_at": START.isoformat(), "available_at": START.isoformat(), "fee_rate": "0.001"}],
            "proposals": []}


def test_strict_scope_and_causal_quote_contract():
    base = request()
    assert validate_request(base)[2] == {"BTCUSDT"}
    mutations = [lambda x: x.update(environment="live"),
                 lambda x: x["mandate"].update(venue_id="wallex"),
                 lambda x: x["mandate"].update(opening_cash="0.0000001"),
                 lambda x: x["markets"][0].update(available_at=(START + timedelta(seconds=1)).isoformat()),
                 lambda x: x["markets"][0].update(observed_at=(START - timedelta(minutes=2)).isoformat()),
                 lambda x: x.update(financial_state_seq=999)]
    for mutate in mutations:
        changed = copy.deepcopy(base)
        mutate(changed)
        with pytest.raises(ValueError):
            validate_request(changed)


def proposal():
    return {"proposal_id": "target-1", "owner_id": "declared-owner", "mandate_id": "research-mandate",
            "account_id": "case-1", "venue_id": "paper", "instrument_id": "paper:BTCUSDT", "purpose": "STRATEGIC",
            "available_at": START.isoformat(), "horizon_seconds": 3600, "target_weight": "0.4", "priority": 1,
            "evidence": [{"source_id": "fixture", "series": "declared-target-support", "subject": "paper:BTCUSDT",
                          "kind": "FUNDAMENTAL", "unit": "dimensionless"}]}


def test_proposals_cannot_borrow_scope_or_unrelated_evidence():
    base = request()
    base["proposals"] = [proposal()]
    validate_request(base)
    for change in ({"owner_id": "someone-else"}, {"mandate_id": "unrelated"}, {"account_id": "other"},
                   {"instrument_id": "paper:ETHUSDT"}, {"priority": True}, {"horizon_seconds": 0},
                   {"available_at": (START + timedelta(seconds=1)).isoformat()}):
        changed = copy.deepcopy(base)
        changed["proposals"][0].update(change)
        with pytest.raises(ValueError):
            validate_request(changed)
    changed = copy.deepcopy(base)
    changed["proposals"][0]["evidence"][0]["subject"] = "unrelated-company"
    with pytest.raises(ValueError, match="subject"):
        validate_request(changed)


def test_tied_conflict_abstains_and_order_does_not_change_arbitration():
    a = proposal()
    b = {**copy.deepcopy(a), "proposal_id": "target-2", "target_weight": "0.3"}
    assert arbitrate([a, b]) == arbitrate([b, a])
    targets, decisions = arbitrate([a, b])
    assert targets == {} and {row["status"] for row in decisions} == {"ABSTAIN_CONFLICT"}
    b["priority"] = 2
    targets, decisions = arbitrate([a, b])
    assert str(targets["BTCUSDT"]) == "0.4"
    assert [row["status"] for row in decisions] == ["SELECTED", "LOWER_PRIORITY"]


def source_fixture(root, *, uses=("RESEARCH_READ", "DERIVE", "STORE", "DISPLAY"), symbol="BTCUSDT"):
    row = fact("0.4", source="fixture", series="declared-target-support", subject="paper:" + symbol, unit="dimensionless")
    row["evidence"]["measure"] = {"kind": "RATIO", "currency": None, "scale": 0}
    row["evidence"]["reporting_context"].update(period_start=START.isoformat(), basis="INSTANT")
    row["evidence"]["rights"]["uses"] = list(uses)
    root.mkdir(exist_ok=True)
    with ResearchProtocol(root, store="demo", clock=lambda: START) as protocol:
        identity = protocol.ingest_observations({"observations": [row]})["imported_ids"][0]
    return row, identity


def test_native_source_selection_and_usage_are_required(tmp_path):
    _, identity = source_fixture(tmp_path)
    value = request()
    value["proposals"] = [proposal()]
    pinned = capture_sources(value, tmp_path, "demo", START)
    assert pinned["sources"][0]["observation"]["observation_id"] == identity
    value["proposals"][0]["available_at"] = (START - timedelta(seconds=1)).isoformat()
    assert capture_sources(value, tmp_path, "demo", START)["sources"][0]["reason"] == "PROPOSAL_PRECEDES_EVIDENCE"
    with pytest.raises(ValueError, match="future or expired"):
        capture_sources(value, tmp_path, "demo", START - timedelta(seconds=1))


@pytest.mark.parametrize("uses", [("DERIVE", "DISPLAY"), ("STORE", "DISPLAY"), ("DERIVE", "STORE")])
def test_unpermitted_source_is_not_copied_into_saved_inputs(tmp_path, uses):
    source_fixture(tmp_path, uses=uses)
    value = request()
    value["proposals"] = [proposal()]
    row = capture_sources(value, tmp_path, "demo", START)["sources"][0]
    assert row["status"] == "UNAVAILABLE" and row["reason"] == "USAGE_RIGHTS_UNAVAILABLE"
    assert row["observation"] is None


def test_native_plan_binds_verified_opening_journal_and_evidence(tmp_path):
    _, identity = source_fixture(tmp_path / "evidence")
    value = request()
    value["proposals"] = [proposal()]
    pinned = capture_sources(value, tmp_path / "evidence", "demo", START)
    simulation = PaperDecisionSimulation(tmp_path / "financial.db", value, pinned)
    plan = simulation.plan()
    assert len(plan.intents) == 1 and plan.intents[0].side == "BUY"
    context = simulation.contexts["target-1"]
    assert context.evidence_sha256s == (identity,)
    assert context.financial_state_sha256 == simulation.store.verify().tx_sha256
    assert context.financial_state_seq == simulation.store.scope_sequence(simulation.scope) == 1
    assert context.timing.unresolved == ()
    simulation.admit(plan.intents[0], 0)
    assert simulation.orders[0]["status"] == "ADMITTED"
    assert simulation.orders[0]["risk"]["allowed"] is True
    assert simulation.store.verify().seq > simulation.opening.seq


def test_native_stress_policy_can_reject_a_planner_feasible_target(tmp_path):
    source_fixture(tmp_path / "evidence")
    value = request()
    value["proposals"] = [{**proposal(), "target_weight": "1"}]
    pinned = capture_sources(value, tmp_path / "evidence", "demo", START)
    simulation = PaperDecisionSimulation(tmp_path / "financial.db", value, pinned)
    plan = simulation.plan()
    assert plan.intents
    simulation.admit(plan.intents[0], 0)
    assert simulation.orders[0]["status"] == "REJECTED" and simulation.orders[0]["risk"]["allowed"] is False
    assert simulation.store.verify() == simulation.opening


def test_complete_native_oms_reconciliation_and_attribution_are_reproducible(tmp_path):
    source_fixture(tmp_path / "evidence")
    value = request()
    value["proposals"] = [proposal()]
    pinned = capture_sources(value, tmp_path / "evidence", "demo", START)
    result, artifact = simulate_paper_decision(value, pinned)
    assert result["status"] == "SIMULATED"
    assert result["orders"][0]["status"] == "SETTLED_SIMULATION"
    assert result["account"]["reconciliation_breaks"] == 0
    assert result["financial_head"] == artifact["head"]
    assert result["attribution"]["opening_nav"] == "1000"
    raw = base64.b64decode(artifact["base64"], validate=True)
    assert hashlib.sha256(raw).hexdigest() == artifact["sha256"] and len(raw) == artifact["bytes"]
    path = tmp_path / "retained.sqlite3"
    path.write_bytes(raw)
    with sqlite3.connect(path) as database:
        assert database.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert database.execute("SELECT COUNT(*) FROM ledger_transactions").fetchone()[0] == result["financial_head"]["seq"]
        conservation = defaultdict(int)
        for sequence, asset, quanta in database.execute("SELECT tx_seq,asset,delta_quanta FROM ledger_postings"):
            conservation[(sequence, asset)] += int(quanta)
        assert all(value == 0 for value in conservation.values())
    fill = result["orders"][0]["fill"]
    cash = Fraction(1000) - Fraction(fill["quote_quanta"] + fill["fee_quanta"], 10**6)
    holdings = Fraction(fill["base_quanta"], 10**8)
    expected_pnl = cash + holdings * Fraction(199, 2) - 1000
    assert Fraction(result["attribution"]["net_pnl"]) == expected_pnl
    repeated, retained = simulate_paper_decision(value, pinned)
    assert repeated == result and retained == artifact


def test_registration_pins_sources_and_rejects_identity_conflicts(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "now_utc", lambda: START)
    source_fixture(tmp_path / "evidence")
    value = request()
    value["proposals"] = [proposal()]
    with ExperimentRegistry(tmp_path / "runs", store="demo") as registry:
        original = workflow._registration(registry, value, tmp_path / "evidence")
        monkeypatch.setattr(workflow, "capture_sources", lambda *args: pytest.fail("exact retry reread evidence"))
        assert workflow._registration(registry, value, tmp_path / "evidence") == original
        changed = copy.deepcopy(value)
        changed["mandate"]["opening_cash"] = "2000"
        with pytest.raises(ValueError, match="already bound"):
            workflow._registration(registry, changed, tmp_path / "evidence")
        assert registry.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 1


def run_case(tmp_path, monkeypatch, *, uses=("RESEARCH_READ", "DERIVE", "STORE", "DISPLAY")):
    monkeypatch.setattr(workflow, "now_utc", lambda: START)
    source_fixture(tmp_path / "evidence", uses=uses)
    value = request()
    value["proposals"] = [proposal()]
    return value, lambda: workflow.paper_decision_workflow(tmp_path / "runs", value, evidence_root=tmp_path / "evidence")


def test_public_workflow_atomically_retains_exact_financial_artifact(tmp_path, monkeypatch):
    value, run = run_case(tmp_path, monkeypatch)
    result = run()
    assert result["report"]["status"] == "SIMULATED"
    for key in ("funded_authority", "order_submitted", "promotion_authority", "financial_account_updated"):
        assert result["report"][key] is False
    monkeypatch.setattr(workflow, "capture_sources", lambda *args: pytest.fail("completed retry reread evidence"))
    monkeypatch.setattr(workflow, "_source_identity", lambda: pytest.fail("completed retry recomputed source"))
    assert run() == result
    with ExperimentRegistry(tmp_path / "runs", store="demo") as registry:
        stored = registry.read(result["record_id"])
        assert stored["financial_journal_snapshot"]["sha256"] == result["report"]["financial_journal"]["sha256"]
        assert registry.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 2
    assert not list((tmp_path / "runs").glob("*financial*"))


def test_unusable_evidence_abstains_without_creating_a_financial_journal(tmp_path, monkeypatch):
    _, run = run_case(tmp_path, monkeypatch, uses=("RESEARCH_READ", "STORE", "DISPLAY"))
    result = run()
    assert result["report"]["status"] == "ABSTAIN"
    assert result["report"]["financial_journal"] is None
    assert result["report"]["source_observation_ids"] == []


def test_interrupted_publication_keeps_frozen_registration_and_no_duplicate_effects(tmp_path, monkeypatch):
    _, run = run_case(tmp_path, monkeypatch)
    original = ExperimentRegistry.append
    interrupted = {"done": False}

    def failing(self, kind, parent, body):
        receipt = original(self, kind, parent, body)
        if body.get("record_type") == "RESULT" and not interrupted["done"]:
            interrupted["done"] = True
            raise KeyboardInterrupt("injected after complete result insertion")
        return receipt

    monkeypatch.setattr(ExperimentRegistry, "append", failing)
    with pytest.raises(KeyboardInterrupt):
        run()
    monkeypatch.setattr(workflow, "capture_sources", lambda *args: pytest.fail("restart reread changed evidence"))
    result = run()
    assert result["report"]["status"] == "SIMULATED"
    assert run() == result
    with ExperimentRegistry(tmp_path / "runs", store="demo") as registry:
        kinds = [json.loads(row[0])["record_type"] for row in registry.conn.execute("SELECT body FROM events")]
    assert kinds.count("REGISTRATION") == kinds.count("RESULT") == kinds.count("FAILED_ATTEMPT") == 1


@pytest.mark.parametrize("owner,method", [(CapitalLeaseService, "grant"), (WorkflowOMS, "fill"), (WorkflowOMS, "settle")])
def test_restart_after_native_financial_commits_replays_only_isolated_state(tmp_path, monkeypatch, owner, method):
    _, run = run_case(tmp_path, monkeypatch)
    original, fired = getattr(owner, method), {"once": False}

    def interrupt(*args, **kwargs):
        result = original(*args, **kwargs)
        if not fired["once"]:
            fired["once"] = True
            raise KeyboardInterrupt("injected after native financial commit")
        return result

    monkeypatch.setattr(owner, method, interrupt)
    with pytest.raises(KeyboardInterrupt):
        run()
    monkeypatch.setattr(workflow, "capture_sources", lambda *args: pytest.fail("recovery read new evidence"))
    recovered = run()
    assert recovered["report"]["status"] == "SIMULATED"
    assert len(recovered["report"]["orders"]) == 1
    assert recovered["report"]["financial_head"]["seq"] == 9
    assert run() == recovered


def test_concurrent_first_invocations_publish_one_registration_and_result(tmp_path, monkeypatch):
    _, run = run_case(tmp_path, monkeypatch)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: run(), range(2)))
    assert results[0] == results[1]
    with ExperimentRegistry(tmp_path / "runs", store="demo") as registry:
        assert registry.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 2


def test_hostile_decimal_context_cannot_change_paper_economics(tmp_path, monkeypatch):
    value, run = run_case(tmp_path, monkeypatch)
    original = run()["report"]
    with localcontext() as context:
        context.prec, context.rounding, context.Emax, context.Emin = 3, ROUND_UP, 6, -6
        context.traps[Inexact] = True
        actual = workflow.paper_decision_workflow(tmp_path / "other-runs", value, evidence_root=tmp_path / "evidence")
    assert actual["report"] == original


def test_two_markets_share_risk_cash_and_chronological_native_accounting(tmp_path, monkeypatch):
    value, run = run_case(tmp_path, monkeypatch)
    source_fixture(tmp_path / "evidence", symbol="ETHUSDT")
    value["markets"].append({**value["markets"][0], "symbol": "ETHUSDT", "bid": "49", "ask": "50"})
    second = {**copy.deepcopy(proposal()), "proposal_id": "target-2", "instrument_id": "paper:ETHUSDT", "target_weight": "0.2"}
    second["evidence"][0]["subject"] = "paper:ETHUSDT"
    value["proposals"][0]["target_weight"] = "0.2"
    value["proposals"].append(second)
    result = run()
    assert len(result["report"]["orders"]) == 2
    assert all(row["status"] == "SETTLED_SIMULATION" for row in result["report"]["orders"])
    with ExperimentRegistry(tmp_path / "runs", store="demo") as registry:
        artifact = registry.read(result["record_id"])["financial_journal_snapshot"]
    path = tmp_path / "readback.sqlite3"
    path.write_bytes(base64.b64decode(artifact["base64"], validate=True))
    with sqlite3.connect(path) as database:
        times = [row[0] for row in database.execute("SELECT ts_committed FROM ledger_transactions ORDER BY seq")]
    assert times == sorted(times)
