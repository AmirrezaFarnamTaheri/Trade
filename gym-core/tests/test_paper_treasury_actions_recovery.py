"""Treasury failures, lost acknowledgements and retries cannot double-book PAPER cash."""

import copy
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest

from gym.adapters.persistence.financial_store import FinancialStore
from gym.services import paper_treasury_actions as actions
from gym.services import persistent_paper, persistent_paper_decisions
from gym.services.experiment_registry import ExperimentRegistry
from tests.support import START
from tests.test_decision_workflow import source_fixture
from tests.test_paper_treasury_actions import balances, operation, records, setup
from tests.test_paper_treasury_actions_contract import acknowledge, initiation
from tests.test_persistent_paper import decision


def test_interrupted_private_payment_commit_is_replayed_without_duplication(tmp_path, monkeypatch):
    root, clock, initial = setup(tmp_path, monkeypatch)
    request = operation(clock, 1, initiation())
    original, fired = FinancialStore.commit_transaction, [False]

    def interrupt(self, *args, **kwargs):
        receipt = original(self, *args, **kwargs)
        if not fired[0]:
            fired[0] = True
            raise KeyboardInterrupt("injected private treasury commit failure")
        return receipt

    monkeypatch.setattr(FinancialStore, "commit_transaction", interrupt)
    with pytest.raises(KeyboardInterrupt):
        actions.apply_paper_treasury_action(root, request)
    assert persistent_paper.read_paper_account(root, "case-1") == initial
    with pytest.raises(ValueError, match="unfinished registered"):
        actions.apply_paper_treasury_action(root, {**request, "request_id": "different"})
    recovered = actions.apply_paper_treasury_action(root, request)
    assert recovered["revision"] == 2
    assert recovered["report"]["financial_head"]["seq"] == 3
    assert balances(recovered)["USDT", "EXPENSE_TRANSFER", ""] == 2
    assert [row["record_type"] for row in records(root)] == ["ACCOUNT_STATE", "TREASURY_ACTION", "FAILED_ATTEMPT", "ACCOUNT_STATE"]


def test_returned_payment_does_not_publish_cash_without_reprotecting_reserve(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    pending = actions.apply_paper_treasury_action(root, operation(clock, 1, initiation()))
    request = operation(clock, 2, acknowledge(outcome="RETURNED"))
    original, fired = FinancialStore.commit_transaction, [False]

    def interrupt(self, command, **kwargs):
        receipt = original(self, command, **kwargs)
        if command.transaction.event_kind == "PAPER_PAYMENT_RETURNED" and not fired[0]:
            fired[0] = True
            raise KeyboardInterrupt("interrupted before returned cash is protected again")
        return receipt

    monkeypatch.setattr(FinancialStore, "commit_transaction", interrupt)
    with pytest.raises(KeyboardInterrupt):
        actions.apply_paper_treasury_action(root, request)
    assert persistent_paper.read_paper_account(root, "case-1") == pending
    recovered = actions.apply_paper_treasury_action(root, request)
    assert balances(recovered)["USDT", "ASSET_AVAILABLE", ""] == 699999998
    assert balances(recovered)["USDT", "RESERVATION_HOLD", "paper-treasury-reserve"] == 300000000
    assert recovered["report"]["financial_head"]["seq"] == 5


def test_failure_after_state_insert_keeps_snapshot_and_contract_atomic(tmp_path, monkeypatch):
    root, clock, initial = setup(tmp_path, monkeypatch)
    request = operation(clock, 1, initiation())
    original, fired = ExperimentRegistry.append, [False]

    def interrupt(self, kind, parent, body):
        record = original(self, kind, parent, body)
        if body.get("record_type") == "ACCOUNT_STATE" and body["revision"] == 2 and not fired[0]:
            fired[0] = True
            raise KeyboardInterrupt("injected before canonical treasury promotion")
        return record

    monkeypatch.setattr(ExperimentRegistry, "append", interrupt)
    with pytest.raises(KeyboardInterrupt):
        actions.apply_paper_treasury_action(root, request)
    assert persistent_paper.read_paper_account(root, "case-1") == initial
    result = actions.apply_paper_treasury_action(root, request)
    assert result["revision"] == 2 and actions.apply_paper_treasury_action(root, request) == result


def test_lost_commit_return_recovers_saved_receipt_without_resimulation(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    request = operation(clock, 1, initiation())
    original, fired = ExperimentRegistry.__init__, [False]

    class LostCommit:
        def __init__(self, conn):
            self.conn = conn

        def __getattr__(self, name):
            return getattr(self.conn, name)

        def commit(self):
            self.conn.commit()
            if self.conn.execute("SELECT 1 FROM events WHERE json_extract(body,'$.revision')=2").fetchone() and not fired[0]:
                fired[0] = True
                raise KeyboardInterrupt("lost acknowledgement after successful promotion")

    def initialize(self, *args, **kwargs):
        original(self, *args, **kwargs)
        self.conn = LostCommit(self.conn)

    monkeypatch.setattr(ExperimentRegistry, "__init__", initialize)
    with pytest.raises(KeyboardInterrupt):
        actions.apply_paper_treasury_action(root, request)
    monkeypatch.setattr(actions, "_simulate", lambda *args: pytest.fail("re-simulated committed treasury action"))
    result = actions.apply_paper_treasury_action(root, request)
    assert result["revision"] == 2
    assert [row["record_type"] for row in records(root)] == ["ACCOUNT_STATE", "TREASURY_ACTION", "ACCOUNT_STATE"]


def test_concurrent_exact_requests_promote_only_one_payment(tmp_path, monkeypatch):
    root, clock, _ = setup(tmp_path, monkeypatch)
    request = operation(clock, 1, initiation())
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: actions.apply_paper_treasury_action(root, request), range(2)))
    assert results[0] == results[1]
    assert len(records(root)) == 3
    assert results[0]["report"]["financial_head"]["seq"] == 3


def test_unfinished_replay_requires_original_runtime_and_monotonic_receipt(tmp_path, monkeypatch):
    root, clock, initial = setup(tmp_path, monkeypatch)
    request = operation(clock, 1, initiation())
    original = actions._simulate
    monkeypatch.setattr(actions, "_simulate", lambda *args: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        actions.apply_paper_treasury_action(root, request)
    monkeypatch.setattr(actions, "_simulate", original)
    identity = actions._engine_identity
    monkeypatch.setattr(actions, "_engine_identity", lambda: {"manifest_sha256": "0" * 64})
    with pytest.raises(ValueError, match="registered source and runtime"):
        actions.apply_paper_treasury_action(root, request)
    monkeypatch.setattr(actions, "_engine_identity", identity)
    clock[0] -= timedelta(seconds=1)
    with pytest.raises(ValueError, match="receipt cutoff"):
        actions.apply_paper_treasury_action(root, request)
    assert persistent_paper.read_paper_account(root, "case-1") == initial
    clock[0] += timedelta(seconds=1)
    final = actions.apply_paper_treasury_action(root, request)
    clock[0] -= timedelta(seconds=1)
    monkeypatch.setattr(actions, "_engine_identity", lambda: pytest.fail("completed receipt required current source"))
    assert actions.apply_paper_treasury_action(root, request) == final


def test_existing_pending_decision_blocks_treasury_mutation(tmp_path, monkeypatch):
    root, clock, initial = setup(tmp_path, monkeypatch)
    source_fixture(tmp_path / "evidence")
    monkeypatch.setattr(persistent_paper_decisions, "_simulate", lambda *args: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        persistent_paper.persistent_paper_decision(root, decision(), evidence_root=tmp_path / "evidence")
    with pytest.raises(ValueError, match="unfinished registered"):
        actions.apply_paper_treasury_action(root, operation(clock, 1, initiation()))
    assert persistent_paper.read_paper_account(root, "case-1") == initial


def test_identity_scope_expiry_and_staleness_do_not_rebind_or_invent_facts(tmp_path, monkeypatch):
    root, clock, initial = setup(tmp_path, monkeypatch)
    value = operation(clock, 1, initiation())
    for changed in ({**value, "owner_id": "other-owner"}, {**value, "expected_account_revision": 2},
                    {**value, "expires_at": (START + timedelta(microseconds=500000)).isoformat()}):
        with pytest.raises(ValueError):
            actions.apply_paper_treasury_action(root, changed)
    clock[0] += timedelta(seconds=61)
    with pytest.raises(ValueError, match="stale at native consumption"):
        actions.apply_paper_treasury_action(root, value)
    assert persistent_paper.read_paper_account(root, "case-1") == initial
    clock[0] -= timedelta(seconds=61)
    result = actions.apply_paper_treasury_action(root, value)
    changed = copy.deepcopy(value)
    changed["operation"]["fee"] = "0.000003"
    with pytest.raises(ValueError, match="bound to different inputs"):
        actions.apply_paper_treasury_action(root, changed)
    assert persistent_paper.read_paper_account(root, "case-1") == result
