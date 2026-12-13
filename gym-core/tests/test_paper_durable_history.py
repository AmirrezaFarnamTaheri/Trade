"""Public migration, continuation and corruption behavior for durable PAPER history."""

import copy
import sqlite3
from datetime import timedelta

import pytest

from gym.services import persistent_paper as accounts
from gym.services.paper_history_storage import (
    inspect_paper_history_storage,
    migrate_paper_history,
)
from tests.support import START
from tests.test_decision_workflow import proposal, source_fixture
from tests.test_persistent_paper import decision, opening


def fixture(tmp_path, monkeypatch):
    clock = {"at": START}
    monkeypatch.setattr(accounts, "now_utc", lambda: clock["at"])
    monkeypatch.setattr("gym.services.experiment_registry.now_utc", lambda: clock["at"])
    root = tmp_path / "account"
    source_fixture(tmp_path / "evidence")
    initial = accounts.initialize_paper_account(root, opening())
    request = {"schema": "tradinggym-paper-history-migration/1", "request_id": "enable-durable-history",
               "owner_id": "declared-owner", "mandate_id": "research-mandate", "account_id": "case-1",
               "expected_account_revision": 1}
    return root, initial, request, clock


def test_migration_preserves_legacy_results_and_continues_past_128_cycles(tmp_path, monkeypatch):
    root, initial, request, clock = fixture(tmp_path, monkeypatch)
    migrated = migrate_paper_history(root, request)
    assert migrated == migrate_paper_history(root, request)
    assert accounts.initialize_paper_account(root, opening()) == initial
    assert accounts.read_paper_account(root, "case-1") == initial
    original = inspect_paper_history_storage(root, "case-1")
    first = last = None
    for index in range(1, 131):
        clock["at"] = START + timedelta(seconds=index)
        value = decision()
        value.update(request_id=f"durable-decision-{index}", expected_account_revision=index,
                     as_of=clock["at"].isoformat(), expires_at=(clock["at"] + timedelta(minutes=1)).isoformat(),
                     proposals=[])
        for market in value["markets"]:
            market["observed_at"] = clock["at"].isoformat()
            market["available_at"] = clock["at"].isoformat()
        last = accounts.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")
        if index == 1:
            first = copy.deepcopy(value), last
    assert last["revision"] == 131
    assert last["report"]["financial_head"] == initial["report"]["financial_head"]
    assert last["report"]["account"] == initial["report"]["account"]
    assert accounts.read_paper_account(root, "case-1") == last
    assert accounts.persistent_paper_decision(root, first[0], evidence_root=tmp_path / "evidence") == first[1]
    assert accounts.initialize_paper_account(root, opening()) == initial
    storage = inspect_paper_history_storage(root, "case-1")
    assert storage["revisions"] == 131 and storage["legacy_inline_revisions"] == 1
    assert storage["paged_revisions"] == 130
    assert storage["unique_page_bytes"] < storage["logical_snapshot_bytes"] // 20
    assert storage["unique_page_count"] <= original["unique_page_count"] + 2
    assert storage["verification"] == "COMPLETE_LINEAGE_AND_REFERENCED_PAGE_HASHES"


def test_migration_rejects_rebinding_and_foreign_scope_without_state_mutation(tmp_path, monkeypatch):
    root, initial, request, _ = fixture(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="mandate"):
        migrate_paper_history(root, {**request, "owner_id": "other"})
    assert accounts.read_paper_account(root, "case-1") == initial
    result = migrate_paper_history(root, request)
    with pytest.raises(ValueError, match="bound"):
        migrate_paper_history(root, {**request, "expected_account_revision": 2})
    assert migrate_paper_history(root, request) == result


def test_migration_and_page_publication_roll_back_together(tmp_path, monkeypatch):
    from gym.services.experiment_registry import ExperimentRegistry

    root, initial, request, _ = fixture(tmp_path, monkeypatch)
    original = ExperimentRegistry.append

    def interrupted(self, kind, parent, body):
        result = original(self, kind, parent, body)
        if body.get("record_type") == "SNAPSHOT_PAGE":
            raise KeyboardInterrupt("snapshot page commit interrupted")
        return result

    monkeypatch.setattr(ExperimentRegistry, "append", interrupted)
    with pytest.raises(KeyboardInterrupt):
        migrate_paper_history(root, request)
    assert accounts.read_paper_account(root, "case-1") == initial
    with sqlite3.connect(root / "experiments.sqlite3") as conn:
        assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 1
    monkeypatch.setattr(ExperimentRegistry, "append", original)
    assert migrate_paper_history(root, request)["status"] == "HISTORY_STORAGE_ENABLED"


def test_active_trade_history_survives_additive_migration_and_new_settlement(tmp_path, monkeypatch):
    root, initial, request, clock = fixture(tmp_path, monkeypatch)
    buy = decision()
    buy["proposals"] = [proposal()]
    bought = accounts.persistent_paper_decision(root, buy, evidence_root=tmp_path / "evidence")
    assert bought["report"]["orders"][0]["side"] == "BUY"
    request["expected_account_revision"] = 2
    migrate_paper_history(root, request)
    clock["at"] = START + timedelta(seconds=20)
    sell = decision()
    sell.update(request_id="sell-after-migration", expected_account_revision=2, as_of=clock["at"].isoformat())
    sell["proposals"] = [{**proposal(), "target_weight": "0"}]
    sold = accounts.persistent_paper_decision(root, sell, evidence_root=tmp_path / "evidence")
    assert sold["revision"] == 3 and sold["report"]["orders"][0]["side"] == "SELL"
    assert sold["report"]["financial_head"]["seq"] == 17
    assert all(int(row["open_quanta"]) == 0 for row in sold["report"]["account"]["lots"])
    assert accounts.persistent_paper_decision(root, buy, evidence_root=tmp_path / "evidence") == bought
    assert accounts.initialize_paper_account(root, opening()) == initial
    assert accounts.read_paper_account(root, "case-1") == sold
    storage = inspect_paper_history_storage(root, "case-1")
    assert storage["legacy_inline_revisions"] == 2 and storage["paged_revisions"] == 1
    assert storage["unique_manifests"] == 2


def test_storage_inspection_preserves_existing_database_bytes(tmp_path, monkeypatch):
    import hashlib

    root, _, request, _ = fixture(tmp_path, monkeypatch)
    migrate_paper_history(root, request)
    path = root / "experiments.sqlite3"
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    inspected = inspect_paper_history_storage(root, "case-1")
    assert inspected["read_only"] is True
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


def test_corrupt_snapshot_page_is_refused_without_account_publication(tmp_path, monkeypatch):
    import json

    root, initial, request, _ = fixture(tmp_path, monkeypatch)
    migrate_paper_history(root, request)
    with sqlite3.connect(root / "experiments.sqlite3") as conn:
        before = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        key, encoded = conn.execute("SELECT id,body FROM events WHERE json_extract(body,'$.record_type')='SNAPSHOT_PAGE' LIMIT 1").fetchone()
        body = json.loads(encoded)
        body["base64"] = "A" + body["base64"][1:]
        conn.execute("DROP TRIGGER frozen_event")
        conn.execute("UPDATE events SET body=? WHERE id=?", (json.dumps(body), key))
        conn.execute("CREATE TRIGGER frozen_event BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'immutable event'); END")
    with pytest.raises(ValueError, match="digest|identity"):
        inspect_paper_history_storage(root, "case-1")
    # Original inline legacy records retain their original authoritative result.
    assert accounts.read_paper_account(root, "case-1") == initial
    with sqlite3.connect(root / "experiments.sqlite3") as conn:
        assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == before


def test_legacy_snapshot_budget_failure_can_migrate_and_retry_exact_operation(tmp_path, monkeypatch):
    from gym.services import persistent_paper_decisions

    root, initial, request, _ = fixture(tmp_path, monkeypatch)
    value = decision()
    value["proposals"] = [proposal()]
    monkeypatch.setattr("gym.services.paper_account_history.LEGACY_MAX_SNAPSHOT_BYTES", 1)
    with pytest.raises(ValueError, match="durable history migration"):
        accounts.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")
    assert accounts.read_paper_account(root, "case-1") == initial
    migrated = migrate_paper_history(root, request)
    assert migrated["source_revision"] == 1
    monkeypatch.setattr(persistent_paper_decisions, "capture_sources", lambda *args: pytest.fail("recovery reacquired evidence"))
    recovered = accounts.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence")
    assert recovered["revision"] == 2 and recovered["report"]["financial_head"]["seq"] == 9
    assert accounts.persistent_paper_decision(root, value, evidence_root=tmp_path / "evidence") == recovered


def test_paged_snapshot_requires_exact_manifest_and_account_scope(tmp_path, monkeypatch):
    from gym.services.experiment_registry import ExperimentRegistry
    from gym.services.paper_history_storage import storage_migration
    from gym.services.paper_snapshot_pages import bind_snapshot
    from gym.services.persistent_paper_snapshots import restore_journal

    root, _, request, _ = fixture(tmp_path, monkeypatch)
    migrate_paper_history(root, request)
    with ExperimentRegistry(root, store="demo") as registry:
        snapshot = storage_migration(registry, "case-1")["snapshot"]
        with pytest.raises(ValueError, match="scope"):
            restore_journal(bind_snapshot(registry, snapshot), "wrong-account", tmp_path / "wrong-scope.db")
        changed = {**snapshot, "manifest_id": "0" * 64}
        with pytest.raises(ValueError, match="missing"):
            restore_journal(bind_snapshot(registry, changed), "case-1", tmp_path / "wrong-manifest.db")
        changed = {**snapshot, "bytes": 128 * 1024 * 1024 + 1}
        with pytest.raises(ValueError, match="size"):
            restore_journal(bind_snapshot(registry, changed), "case-1", tmp_path / "too-large.db")


def test_predictable_snapshot_exhaustion_is_rejected_before_registration(tmp_path, monkeypatch):
    from gym.services import paper_history_policy

    root, initial, request, _ = fixture(tmp_path, monkeypatch)
    migrate_paper_history(root, request)
    with sqlite3.connect(root / "experiments.sqlite3") as conn:
        before = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    monkeypatch.setattr(paper_history_policy, "NEW_OPERATION_HEADROOM_BYTES", paper_history_policy.MAX_BYTES)
    with pytest.raises(ValueError, match="snapshot capacity"):
        accounts.persistent_paper_decision(root, decision(), evidence_root=tmp_path / "evidence")
    assert accounts.read_paper_account(root, "case-1") == initial
    with sqlite3.connect(root / "experiments.sqlite3") as conn:
        assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == before


def test_inline_legacy_decode_retains_original_eight_mib_bound(tmp_path, monkeypatch):
    from gym.services.experiment_registry import ExperimentRegistry
    from gym.services.persistent_paper_snapshots import restore_journal

    root, _, _, _ = fixture(tmp_path, monkeypatch)
    with ExperimentRegistry(root, store="demo") as registry:
        state = accounts._history(registry, "case-1")[-1]
        invalid = {**state["financial_journal_snapshot"], "bytes": 8 * 1024 * 1024 + 1}
        with pytest.raises(ValueError, match="size"):
            restore_journal(invalid, "case-1", tmp_path / "oversized-inline.db")
