"""Independent adverse witnesses for durable native PAPER snapshot references."""

import base64
import copy
from dataclasses import asdict

import pytest

from gym.domain.strategy import digest
from gym.services import paper_account_transfers, persistent_paper
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.paper_history_storage import storage_migration
from gym.services.paper_snapshot_pages import bind_snapshot, snapshot_bytes
from gym.services.persistent_paper_snapshots import account_scope, restore_journal
from gym.services.readonly_experiment_registry import ReadOnlyExperimentRegistry
from tests.test_paper_account_transfers import (
    acknowledgement,
    setup_accounts,
    transfer_request,
)
from tests.test_paper_history_integration import migrate


def value(record):
    reserved = {"id", "kind", "parent", "store", "recorded_at", "seq", "events"}
    return {key: copy.deepcopy(item) for key, item in record.items() if key not in reserved}


def snapshot(registry, account_id="case-1"):
    return storage_migration(registry, account_id)["snapshot"]


def read(registry, key):
    return registry.read_record(*registry.conn.execute("SELECT id,body FROM events WHERE id=?", (key,)).fetchone())


@pytest.mark.parametrize("foreign_kind", ["manifest", "page"])
def test_rehashed_cross_store_references_are_rejected(tmp_path, monkeypatch, foreign_kind):
    root, _, original, _ = setup_accounts(tmp_path, monkeypatch)
    migrate(root, "case-1")
    with ExperimentRegistry(root, store="demo") as registry:
        artifact = snapshot(registry)
        manifest = read(registry, artifact["manifest_id"])
        body = value(manifest)
        if foreign_kind == "page":
            page = read(registry, body["pages"][0]["id"])
            with ExperimentRegistry(root, store="live") as foreign:
                moved = foreign.append("RESEARCH_NOTES", None, value(page))
            body["pages"][0]["id"] = moved["id"]
            body["pages_sha256"] = digest(body["pages"])
            changed = registry.append("RESEARCH_NOTES", None, body)
        else:
            with ExperimentRegistry(root, store="live") as foreign:
                changed = foreign.append("RESEARCH_NOTES", None, body)
        candidate = {**artifact, "manifest_id": changed["id"]}
        with pytest.raises(ValueError, match="store"):
            snapshot_bytes(bind_snapshot(registry, candidate))
    assert persistent_paper.read_paper_account(root, "case-1") == original


@pytest.mark.parametrize("change, error", [
    ("missing", "missing"),
    ("wrong-family", "family"),
    ("reordered", "assembled identity"),
    ("rehashed-payload", "page identity"),
])
def test_rehashed_manifest_cannot_hide_missing_substituted_or_changed_pages(tmp_path, monkeypatch, change, error):
    root, _, original, _ = setup_accounts(tmp_path, monkeypatch)
    migrate(root, "case-1")
    with ExperimentRegistry(root, store="demo") as registry:
        artifact = snapshot(registry)
        manifest = value(read(registry, artifact["manifest_id"]))
        if change == "missing":
            manifest["pages"][0]["id"] = "0" * 64
        elif change == "reordered":
            manifest["pages"][0], manifest["pages"][1] = manifest["pages"][1], manifest["pages"][0]
        else:
            page = value(read(registry, manifest["pages"][0]["id"]))
            if change == "wrong-family":
                page["family"] = "UNRELATED_RESEARCH"
            else:
                raw = bytearray(base64.b64decode(page["base64"]))
                raw[0] ^= 1
                page["base64"] = base64.b64encode(raw).decode("ascii")
            changed = registry.append("RESEARCH_NOTES", None, page)
            manifest["pages"][0]["id"] = changed["id"]
        manifest["pages_sha256"] = digest(manifest["pages"])
        changed = registry.append("RESEARCH_NOTES", None, manifest)
        candidate = {**artifact, "manifest_id": changed["id"]}
        with pytest.raises(ValueError, match=error):
            snapshot_bytes(bind_snapshot(registry, candidate))
    assert persistent_paper.read_paper_account(root, "case-1") == original


def test_shared_pages_do_not_allow_relabeling_another_accounts_financial_snapshot(tmp_path, monkeypatch):
    root, _, source, destination = setup_accounts(tmp_path, monkeypatch)
    migrate(root, "case-1")
    migrate(root, "destination")
    with ReadOnlyExperimentRegistry(root, store="demo") as registry:
        first, second = snapshot(registry), snapshot(registry, "destination")
        first_pages = {row["id"] for row in read(registry, first["manifest_id"])["pages"]}
        second_pages = {row["id"] for row in read(registry, second["manifest_id"])["pages"]}
        assert first_pages & second_pages
        restore_journal(bind_snapshot(registry, first), "case-1", tmp_path / "source.db")
        restore_journal(bind_snapshot(registry, second), "destination", tmp_path / "destination.db")
        candidate = {**second, "scope": asdict(account_scope("case-1"))}
        with pytest.raises(ValueError, match="scope|head|account"):
            restore_journal(bind_snapshot(registry, candidate), "case-1", tmp_path / "relabeled.db")
    assert persistent_paper.read_paper_account(root, "case-1") == source
    assert persistent_paper.read_paper_account(root, "destination") == destination


def test_registered_paired_operation_survives_migration_without_new_identity_or_facts(tmp_path, monkeypatch):
    root, clock, source, destination = setup_accounts(tmp_path, monkeypatch)
    request = transfer_request(clock)
    publish = paper_account_transfers._publish
    monkeypatch.setattr(paper_account_transfers, "_publish", lambda *args: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        paper_account_transfers.apply_paper_account_transfer(root, request)
    monkeypatch.setattr(paper_account_transfers, "_publish", publish)
    with ReadOnlyExperimentRegistry(root, store="demo") as registry:
        before = {account: persistent_paper.pending_account_operations(registry, account)
                  for account in ("case-1", "destination")}
    assert all(len(ids) == 1 for ids in before.values())
    migrate(root, "case-1")
    migrate(root, "destination")
    assert persistent_paper.read_paper_account(root, "case-1") == source
    assert persistent_paper.read_paper_account(root, "destination") == destination
    with ReadOnlyExperimentRegistry(root, store="demo") as registry:
        assert before == {account: persistent_paper.pending_account_operations(registry, account) for account in before}
    started = paper_account_transfers.apply_paper_account_transfer(root, request)
    assert started == paper_account_transfers.apply_paper_account_transfer(root, request)
    completed = paper_account_transfers.apply_paper_account_transfer(root, acknowledgement(clock))
    assert completed["source"]["revision"] == completed["destination"]["revision"] == 3
    with ReadOnlyExperimentRegistry(root, store="demo") as registry:
        assert all(not persistent_paper.pending_account_operations(registry, account) for account in before)
