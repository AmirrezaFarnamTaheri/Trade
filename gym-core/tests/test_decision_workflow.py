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
from gym.services.decision_workflow_example import create_paper_workflow_example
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
                        "max_quote_age_seconds": 60, "allowed_purposes": ["STRATEGIC", "TACTICAL"],
                        "min_horizon_seconds": 60, "max_horizon_seconds": 86400},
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


def test_declared_mandate_bounds_purpose_and_horizon():
    base = request()
    base["proposals"] = [proposal()]
    base["mandate"].update(allowed_purposes=["STRATEGIC"], min_horizon_seconds=300, max_horizon_seconds=7200)
    validate_request(base)
    for fields in ({"purpose": "TACTICAL"}, {"horizon_seconds": 299}, {"horizon_seconds": 7201}):
        changed = copy.deepcopy(base)
        changed["proposals"][0].update(fields)
        with pytest.raises(ValueError):
            validate_request(changed)
    for fields in ({"allowed_purposes": []}, {"allowed_purposes": ["STRATEGIC", "STRATEGIC"]},
                   {"min_horizon_seconds": True}, {"max_horizon_seconds": 299}):
        changed = copy.deepcopy(base)
        changed["mandate"].update(fields)
        with pytest.raises(ValueError):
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


def test_migrated_unknown_receipt_cannot_claim_actual_receipt_provenance(tmp_path, monkeypatch):
    _, run = run_case(tmp_path, monkeypatch)
    path = tmp_path / "evidence" / "research_protocol.sqlite3"
    with sqlite3.connect(path) as database:
        database.execute("ALTER TABLE observations DROP COLUMN received_at")
        database.execute("PRAGMA user_version=1")
    with ResearchProtocol(tmp_path / "evidence", store="demo", clock=lambda: START):
        pass
    result = run()["report"]
    assert result["status"] == "ABSTAIN" and result["financial_journal"] is None
    assert result["source_failures"][0]["reason"] == "RECEIPT_UNKNOWN"
    assert result["source_failures"][0]["observation"] is None


def test_native_consumption_rejects_stale_quotes_and_abstains_on_stale_evidence(tmp_path, monkeypatch):
    value, run = run_case(tmp_path, monkeypatch)
    monkeypatch.setattr(workflow, "now_utc", lambda: START + timedelta(seconds=61))
    with pytest.raises(ValueError, match="quotes are stale"):
        run()
    value["mandate"]["max_quote_age_seconds"] = 120
    value["mandate"]["max_evidence_age_seconds"] = 60
    result = run()["report"]
    assert result["status"] == "ABSTAIN" and result["financial_journal"] is None
    assert result["source_failures"][0]["reason"] == "STALE_EVIDENCE"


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


def test_lost_return_after_durable_result_commit_cannot_claim_discarded_effects(tmp_path, monkeypatch):
    _, run = run_case(tmp_path, monkeypatch)
    original, fired = ExperimentRegistry.__init__, {"once": False}

    class LostCommitReturn:
        def __init__(self, connection):
            self.connection = connection

        def __getattr__(self, name):
            return getattr(self.connection, name)

        def commit(self):
            self.connection.commit()
            terminal = self.connection.execute("SELECT 1 FROM events WHERE json_extract(body,'$.record_type')='RESULT'").fetchone()
            if terminal and not fired["once"]:
                fired["once"] = True
                raise KeyboardInterrupt("injected lost acknowledgement after committed result")

    def initialize(self, *args, **kwargs):
        original(self, *args, **kwargs)
        self.conn = LostCommitReturn(self.conn)

    monkeypatch.setattr(ExperimentRegistry, "__init__", initialize)
    with pytest.raises(KeyboardInterrupt):
        run()
    monkeypatch.setattr(workflow, "simulate_paper_decision", lambda *args: pytest.fail("committed result reran effects"))
    result = run()
    assert run() == result
    with ExperimentRegistry(tmp_path / "runs", store="demo") as registry:
        records = [json.loads(row[0]) for row in registry.conn.execute("SELECT body FROM events ORDER BY seq")]
    assert [row["record_type"] for row in records] == ["REGISTRATION", "RESULT"]
    assert records[1]["financial_journal_snapshot"]["head"] == result["report"]["financial_head"]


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


@pytest.mark.parametrize("scenario", ["FULL_FILL_AT_SUPPLIED_BOOK", "UNKNOWN_DELIVERY_LATE_FILL"])
def test_two_markets_share_risk_cash_and_chronological_native_accounting(tmp_path, monkeypatch, scenario):
    value, run = run_case(tmp_path, monkeypatch)
    value["simulation"] = scenario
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


def test_runnable_example_uses_actual_receipts_and_is_explicitly_synthetic(tmp_path):
    value = create_paper_workflow_example(tmp_path / "evidence")
    result = workflow.paper_decision_workflow(tmp_path / "runs", value, evidence_root=tmp_path / "evidence")
    assert result["report"]["status"] == "SIMULATED"
    assert value["mandate"]["owner_id"] == "synthetic-owner"
    assert result["report"]["financial_account_updated"] is False


def test_unknown_delivery_partial_and_late_fills_retain_exact_holds_until_settlement(tmp_path, monkeypatch):
    value, run = run_case(tmp_path, monkeypatch)
    value["simulation"] = "UNKNOWN_DELIVERY_LATE_FILL"
    value["markets"][0]["ask"] = "99.123456"
    result = run()
    report = result["report"]
    trace = report["execution_trace"]
    assert [row["event"] for row in trace] == ["BEGIN_SEND", "DELIVERY_UNKNOWN", "BEGIN_CANCEL", "CANCEL_UNKNOWN",
        "CANCEL_ACK", "FILL", "TERMINAL", "LATE_FILL", "SETTLED", "LEASE_RELEASED"]
    assert trace[1]["lifecycle"] == "UNKNOWN" and trace[3]["cancellation"] == "UNKNOWN"
    assert trace[4]["cancellation"] == "ACKNOWLEDGED"
    opening_hold = trace[0]["order_holds"]["USDT"]
    assert all(row["order_holds"] == {"USDT": opening_hold} for row in trace[:5])
    assert all(row["available_quote_quanta"] == 10**9 - opening_hold for row in trace[:8])
    fills = [row["fill"] for row in report["orders"][0]["fills"]]
    first_spend, late_spend = (fill["quote_quanta"] + fill["fee_quanta"] for fill in fills)
    assert trace[5]["effect"] == "PARTIAL"
    assert trace[5]["order_holds"] == trace[6]["order_holds"] == {"USDT": opening_hold - first_spend}
    assert trace[6]["terminal_reported_quanta"] > trace[6]["filled_quanta"] > 0
    assert trace[7]["effect"] == "FULL" and trace[7]["settlement"] == "PENDING"
    assert trace[7]["order_holds"].get("USDT", 0) == opening_hold - first_spend - late_spend
    assert trace[8]["settlement"] == "SETTLED" and trace[8]["order_holds"] == {}
    assert trace[9]["available_quote_quanta"] == 10**9 - first_spend - late_spend
    assert report["unresolved_order_holds"] == [] and report["account"]["reconciliation_breaks"] == 0
    clocks = {row["name"]: row for row in report["contexts"]["target-1"]["body"]["timing"]["clocks"]}
    assert clocks["execution"]["end"] == clocks["settlement"]["start"] == (START + timedelta(seconds=5)).isoformat()
    assert clocks["holding"]["start"] == (START + timedelta(seconds=2)).isoformat()
    assert report["simulation"] == value["simulation"]
    cash = Fraction(1000) - Fraction(first_spend + late_spend, 10**6)
    holdings = Fraction(sum(fill["base_quanta"] for fill in fills), 10**8)
    mark = (Fraction(value["markets"][0]["bid"]) + Fraction(value["markets"][0]["ask"])) / 2
    assert Fraction(report["attribution"]["net_pnl"]) == cash + holdings * mark - 1000
    with ExperimentRegistry(tmp_path / "runs", store="demo") as registry:
        artifact = registry.read(result["record_id"])["financial_journal_snapshot"]
    path = tmp_path / "partial.sqlite3"
    path.write_bytes(base64.b64decode(artifact["base64"], validate=True))
    with sqlite3.connect(path) as database:
        totals = defaultdict(int)
        for sequence, asset, quanta in database.execute("SELECT tx_seq,asset,delta_quanta FROM ledger_postings"):
            totals[(sequence, asset)] += int(quanta)
        assert all(total == 0 for total in totals.values())
        assert database.execute("SELECT COUNT(*) FROM ledger_transactions WHERE event_kind='FILL'").fetchone()[0] == 2
    assert run() == result


def test_late_fill_interruption_replays_private_scenario_without_duplicate_publication(tmp_path, monkeypatch):
    value, run = run_case(tmp_path, monkeypatch)
    value["simulation"] = "UNKNOWN_DELIVERY_LATE_FILL"
    original, fired = WorkflowOMS.fill, {"once": False}

    def interrupt(self, order_id, fill, **kwargs):
        receipt = original(self, order_id, fill, **kwargs)
        if fill.fill_id.endswith(":fill-1") and not fired["once"]:
            fired["once"] = True
            raise KeyboardInterrupt("injected after native late-fill commit")
        return receipt

    monkeypatch.setattr(WorkflowOMS, "fill", interrupt)
    with pytest.raises(KeyboardInterrupt):
        run()
    monkeypatch.setattr(workflow, "capture_sources", lambda *args: pytest.fail("recovery read changed evidence"))
    recovered = run()
    assert recovered["report"]["status"] == "SIMULATED"
    assert len(recovered["report"]["orders"][0]["fills"]) == 2
    assert recovered["report"]["financial_head"]["seq"] == 14
    assert run() == recovered
    with ExperimentRegistry(tmp_path / "runs", store="demo") as registry:
        records = [json.loads(row[0])["record_type"] for row in registry.conn.execute("SELECT body FROM events")]
    assert records.count("REGISTRATION") == records.count("FAILED_ATTEMPT") == records.count("RESULT") == 1


def test_alternate_simulation_expiry_covers_actual_settlement_clock():
    value = request()
    value["simulation"] = "UNKNOWN_DELIVERY_LATE_FILL"
    value["expires_at"] = (START + timedelta(seconds=5)).isoformat()
    with pytest.raises(ValueError, match="final simulated settlement"):
        validate_request(value)
    value["expires_at"] = (START + timedelta(seconds=6)).isoformat()
    validate_request(value)
