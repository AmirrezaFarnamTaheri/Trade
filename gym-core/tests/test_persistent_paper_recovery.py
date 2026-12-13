"""Faults must not reset or double-book the authoritative canonical paper account."""

import copy
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest

from gym.domain.market_models import instant
from gym.services import persistent_paper as workflow
from gym.services import persistent_paper_decisions as decisions
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.trading.capital_arbiter import CapitalLeaseService
from gym.services.trading.workflow_oms import WorkflowOMS
from tests.support import START
from tests.test_decision_workflow import proposal, source_fixture
from tests.test_persistent_paper import decision, opening


def setup(tmp_path, monkeypatch, *, uses=("RESEARCH_READ", "DERIVE", "STORE", "DISPLAY")):
    monkeypatch.setattr(workflow, "now_utc", lambda: START)
    monkeypatch.setattr("gym.services.experiment_registry.now_utc", lambda: workflow.now_utc())
    source_fixture(tmp_path / "evidence", uses=uses)
    root = tmp_path / "account"
    initial = workflow.initialize_paper_account(root, opening())
    value = decision()
    value["proposals"] = [proposal()]
    return root, initial, value, lambda: workflow.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")


def records(root):
    with ExperimentRegistry(root, store="demo") as registry:
        return [json.loads(row[0]) for row in registry.conn.execute("SELECT body FROM events ORDER BY seq")]


def test_exact_identity_and_predecessor_cannot_be_rebound(tmp_path, monkeypatch):
    root, _, value, run = setup(tmp_path, monkeypatch)
    saved = run()
    changed = copy.deepcopy(value)
    changed["proposals"][0]["target_weight"] = "0.1"
    with pytest.raises(ValueError, match="different inputs"):
        workflow.persistent_paper_decision(root, changed, evidence_root=tmp_path / "evidence")
    changed["request_id"] = "new-operation"
    with pytest.raises(ValueError, match="stale expected"):
        workflow.persistent_paper_decision(root, changed, evidence_root=tmp_path / "evidence")
    assert workflow.read_paper_account(root, "case-1") == saved
    assert len(records(root)) == 3


def test_new_mandate_cannot_cross_the_initialized_owner_or_account(tmp_path, monkeypatch):
    root, _, value, _ = setup(tmp_path, monkeypatch)
    value["mandate"]["owner_id"] = value["proposals"][0]["owner_id"] = "different-owner"
    with pytest.raises(ValueError, match="initialized paper account scope"):
        workflow.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")
    assert len(records(root)) == 1


def test_consumption_staleness_and_missing_evidence_preserve_account(tmp_path, monkeypatch):
    root, initial, _, run = setup(tmp_path, monkeypatch, uses=("RESEARCH_READ", "STORE", "DISPLAY"))
    monkeypatch.setattr(workflow, "now_utc", lambda: START + timedelta(seconds=61))
    with pytest.raises(ValueError, match="stale at native consumption"):
        run()
    assert len(records(root)) == 1
    monkeypatch.setattr(workflow, "now_utc", lambda: START)
    abstain = run()
    assert abstain["revision"] == 2 and abstain["report"]["status"] == "ABSTAIN"
    assert abstain["report"]["account"] == initial["report"]["account"]
    assert abstain["report"]["financial_journal"] == initial["report"]["financial_journal"]
    assert abstain["report"]["financial_account_updated"] is False


@pytest.mark.parametrize("owner,method", [(CapitalLeaseService, "grant"), (WorkflowOMS, "admit"),
                                         (WorkflowOMS, "fill"), (WorkflowOMS, "settle")])
def test_interruption_after_native_commit_preserves_old_account_and_replays_once(tmp_path, monkeypatch, owner, method):
    root, initial, value, run = setup(tmp_path, monkeypatch)
    original, fired = getattr(owner, method), {"once": False}

    def interrupt(*args, **kwargs):
        receipt = original(*args, **kwargs)
        if not fired["once"]:
            fired["once"] = True
            raise KeyboardInterrupt("injected private financial commit interruption")
        return receipt

    monkeypatch.setattr(owner, method, interrupt)
    with pytest.raises(KeyboardInterrupt):
        run()
    assert workflow.read_paper_account(root, "case-1") == initial
    other = {**value, "request_id": "overlapping-request"}
    with pytest.raises(ValueError, match="unfinished registered"):
        workflow.persistent_paper_decision(root, other, evidence_root=tmp_path / "evidence")
    monkeypatch.setattr(decisions, "capture_sources", lambda *args: pytest.fail("recovery read new evidence"))
    recovered = run()
    assert recovered["revision"] == 2 and recovered["report"]["financial_head"]["seq"] == 9
    assert recovered["report"]["unresolved_order_holds"] == []
    assert run() == recovered
    types = [row["record_type"] for row in records(root)]
    assert types == ["ACCOUNT_STATE", "DECISION", "FAILED_ATTEMPT", "ACCOUNT_STATE"]


def test_interruption_after_state_insert_rolls_back_snapshot_and_result_together(tmp_path, monkeypatch):
    root, initial, _, run = setup(tmp_path, monkeypatch)
    original, fired = ExperimentRegistry.append, {"once": False}

    def interrupt(self, kind, parent, body):
        result = original(self, kind, parent, body)
        if body.get("record_type") == "ACCOUNT_STATE" and body["revision"] == 2 and not fired["once"]:
            fired["once"] = True
            raise KeyboardInterrupt("injected before snapshot/result promotion commit")
        return result

    monkeypatch.setattr(ExperimentRegistry, "append", interrupt)
    with pytest.raises(KeyboardInterrupt):
        run()
    assert workflow.read_paper_account(root, "case-1") == initial
    result = run()
    assert result["revision"] == 2 and run() == result
    assert [row["record_type"] for row in records(root)] == ["ACCOUNT_STATE", "DECISION", "FAILED_ATTEMPT", "ACCOUNT_STATE"]


def test_unknown_commit_success_is_recovered_without_repeat_or_false_failure(tmp_path, monkeypatch):
    root, _, _, run = setup(tmp_path, monkeypatch)
    original, fired = ExperimentRegistry.__init__, {"once": False}

    class LostCommitReturn:
        def __init__(self, connection):
            self.connection = connection

        def __getattr__(self, name):
            return getattr(self.connection, name)

        def commit(self):
            self.connection.commit()
            terminal = self.connection.execute("SELECT 1 FROM events WHERE json_extract(body,'$.record_type')='ACCOUNT_STATE' "
                                               "AND json_extract(body,'$.revision')=2").fetchone()
            if terminal and not fired["once"]:
                fired["once"] = True
                raise KeyboardInterrupt("lost acknowledgement after committed account promotion")

    def initialize(self, *args, **kwargs):
        original(self, *args, **kwargs)
        self.conn = LostCommitReturn(self.conn)

    monkeypatch.setattr(ExperimentRegistry, "__init__", initialize)
    with pytest.raises(KeyboardInterrupt):
        run()
    monkeypatch.setattr(decisions, "_simulate", lambda *args: pytest.fail("committed paper effects were rerun"))
    result = run()
    assert workflow.read_paper_account(root, "case-1") == result
    assert [row["record_type"] for row in records(root)] == ["ACCOUNT_STATE", "DECISION", "ACCOUNT_STATE"]


def test_concurrent_exact_requests_promote_only_one_new_account_revision(tmp_path, monkeypatch):
    root, _, _, run = setup(tmp_path, monkeypatch)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: run(), range(2)))
    assert results[0] == results[1]
    assert results[0]["revision"] == 2
    assert len(records(root)) == 3


def test_registered_replay_refuses_changed_engine_and_completed_retry_needs_no_engine(tmp_path, monkeypatch):
    root, initial, _, run = setup(tmp_path, monkeypatch)
    original = decisions._simulate
    monkeypatch.setattr(decisions, "_simulate", lambda *args: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        run()
    monkeypatch.setattr(decisions, "_simulate", original)
    identity = decisions._engine_identity
    monkeypatch.setattr(decisions, "_engine_identity", lambda: {"manifest_sha256": "0" * 64})
    with pytest.raises(ValueError, match="registered source and runtime"):
        run()
    assert workflow.read_paper_account(root, "case-1") == initial
    monkeypatch.setattr(decisions, "_engine_identity", identity)
    result = run()
    monkeypatch.setattr(decisions, "_engine_identity", lambda: pytest.fail("completed retry inspected runtime"))
    assert run() == result


def test_continuation_rejects_rewinding_its_financial_clock(tmp_path, monkeypatch):
    root, _, value, run = setup(tmp_path, monkeypatch)
    saved = run()
    value.update(request_id="clock-rewind", expected_account_revision=2)
    with pytest.raises(ValueError, match="precedes authoritative"):
        workflow.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")
    assert workflow.read_paper_account(root, "case-1") == saved
    assert len(records(root)) == 3


def test_full_prior_canonical_history_survives_each_snapshot_promotion(tmp_path, monkeypatch):
    import base64
    import sqlite3

    root, _, _, run = setup(tmp_path, monkeypatch)
    run()
    states = [row for row in records(root) if row["record_type"] == "ACCOUNT_STATE"]
    transactions = []
    for ordinal, state in enumerate(states):
        path = tmp_path / f"state-{ordinal}.sqlite3"
        path.write_bytes(base64.b64decode(state["financial_journal_snapshot"]["base64"], validate=True))
        with sqlite3.connect(path) as database:
            transactions.append(database.execute("SELECT * FROM ledger_transactions ORDER BY seq").fetchall())
    assert transactions[1][:len(transactions[0])] == transactions[0]
    assert len(transactions[0]) == 1 and len(transactions[1]) == 9


@pytest.mark.parametrize("unavailable", [False, True])
def test_no_action_and_abstention_advance_decision_chronology_without_postings(tmp_path, monkeypatch, unavailable):
    uses = ("RESEARCH_READ", "STORE", "DISPLAY") if unavailable else ("RESEARCH_READ", "DERIVE", "STORE", "DISPLAY")
    root, initial, value, run = setup(tmp_path, monkeypatch, uses=uses)
    at = START + timedelta(seconds=30)
    value["as_of"] = at.isoformat()
    if not unavailable:
        value["proposals"] = []
    monkeypatch.setattr(workflow, "now_utc", lambda: at)
    saved = run()
    assert saved["report"]["financial_head"] == initial["report"]["financial_head"]
    assert instant(saved["decision_as_of"]) == at
    backdated = copy.deepcopy(value)
    backdated.update(request_id="backdated-followup", expected_account_revision=2,
                     as_of=(START + timedelta(seconds=5)).isoformat())
    backdated["proposals"] = [proposal()]
    monkeypatch.setattr(workflow, "now_utc", lambda: START + timedelta(seconds=35))
    with pytest.raises(ValueError, match="precedes authoritative account history"):
        workflow.persistent_paper_decision(root, backdated, evidence_root=tmp_path / "evidence")
    assert run() == saved
    assert workflow.read_paper_account(root, "case-1") == saved


def test_unfinished_replay_refuses_clock_rollback_but_completed_receipt_remains_retrievable(tmp_path, monkeypatch):
    root, initial, _, run = setup(tmp_path, monkeypatch)
    original = decisions._simulate
    monkeypatch.setattr(decisions, "_simulate", lambda *args: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        run()
    monkeypatch.setattr(decisions, "_simulate", original)
    monkeypatch.setattr(workflow, "now_utc", lambda: START - timedelta(seconds=1))
    with pytest.raises(ValueError, match="registered receipt cutoff"):
        run()
    assert workflow.read_paper_account(root, "case-1") == initial
    monkeypatch.setattr(workflow, "now_utc", lambda: START)
    result = run()
    monkeypatch.setattr(workflow, "now_utc", lambda: START - timedelta(seconds=1))
    assert run() == result
