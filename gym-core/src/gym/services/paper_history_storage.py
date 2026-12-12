"""Explicit additive migration and inspection of long-running PAPER histories."""

import json
from pathlib import Path

from ..domain.decision_contracts import identifier
from ..domain.persistent_paper import FAMILY, MAX_REVISIONS
from ..domain.strategy import digest
from ._journal_lock import journal_lock
from .experiment_registry import ExperimentRegistry
from .paper_account_history import pending_account_operations, read_account_history
from .paper_account_verification import verify_account_state
from .paper_history_policy import (
    NEW_OPERATION_HEADROOM_BYTES as NEW_OPERATION_HEADROOM_BYTES,
)
from .paper_history_policy import (
    SCHEMA,
    validate_migration_request,
)
from .paper_history_policy import (
    account_revision_limit as account_revision_limit,
)
from .paper_history_policy import (
    require_revision_capacity as require_revision_capacity,
)
from .paper_history_policy import (
    require_snapshot_headroom as require_snapshot_headroom,
)
from .paper_history_policy import (
    storage_migration as storage_migration,
)
from .paper_snapshot_pages import FAMILY as PAGE_FAMILY
from .paper_snapshot_pages import (
    FORMAT,
    bind_snapshot,
    snapshot_bytes,
    store_snapshot,
)
from .paper_snapshot_pages import (
    MAX_BYTES as MAX_BYTES,
)
from .readonly_experiment_registry import ReadOnlyExperimentRegistry


def _indexes(registry):
    registry.conn.execute("CREATE INDEX IF NOT EXISTS paper_history_lookup ON events("
        "json_extract(body,'$.family'),json_extract(body,'$.store'),json_extract(body,'$.account_id'),"
        "json_extract(body,'$.record_type'),seq)")
    registry.conn.execute("CREATE INDEX IF NOT EXISTS paper_snapshot_lookup ON events("
        "json_extract(body,'$.family'),json_extract(body,'$.record_type'),json_extract(body,'$.store'),"
        "json_extract(body,'$.sha256'))")
    registry.conn.execute("CREATE INDEX IF NOT EXISTS event_parent_lookup ON events(parent,seq)")


def _response(record):
    return {"schema": SCHEMA, "status": "HISTORY_STORAGE_ENABLED", "migration_id": record["id"],
            "account_id": record["account_id"], "source_state_id": record["parent"],
            "source_revision": record["source_revision"], "request_sha256": record["request_sha256"],
            "max_revisions": record["max_revisions"], "snapshot_format": FORMAT,
            "legacy_states_rewritten": False, "financial_account_updated": False, "funded_authority": False}


def migrate_paper_history(root, request, *, store="demo"):
    """Enable deduplicated future snapshots without replacing any legacy event.

    The current snapshot is copied into page events and the migration anchor is
    appended in one transaction. A failed or uncertain return is safely retried
    with the same request. Existing account/retry reports retain exact identities.
    """
    request = json.loads(json.dumps(request, allow_nan=False))
    validate_migration_request(request)
    journal = Path(root) / "experiments.sqlite3"
    if not journal.is_file() or journal.is_symlink():
        raise ValueError("migration requires an existing non-link account journal")
    with journal_lock(Path(root) / "persistent-paper"), ExperimentRegistry(root, store=store) as registry:
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            record = storage_migration(registry, request["account_id"])
            identity = digest({"request": request, "store": store})
            if record is not None:
                if record["request_sha256"] != identity:
                    raise ValueError("paper history migration is bound to another request")
                snapshot_bytes(bind_snapshot(registry, record["snapshot"]))
            else:
                history = read_account_history(registry, request["account_id"])
                if not history:
                    raise ValueError("paper account is not initialized")
                source = history[-1]
                if any(request[key] != source["opening_declaration"][key]
                       for key in ("owner_id", "mandate_id", "account_id")):
                    raise ValueError("history migration cannot cross the initialized account mandate")
                if request["expected_account_revision"] != source["revision"]:
                    raise ValueError("stale expected account revision")
                pending = pending_account_operations(registry, request["account_id"])
                verify_account_state(source, ancestor_heads=[row["financial_journal_snapshot"]["head"] for row in history[:-1]])
                _indexes(registry)
                artifact = store_snapshot(registry, source["financial_journal_snapshot"])
                record = registry.append("RESEARCH_NOTES", source["id"], {"family": FAMILY,
                    "record_type": "HISTORY_STORAGE", "account_id": request["account_id"],
                    "request": request, "request_sha256": identity, "source_revision": source["revision"],
                    "snapshot": dict(artifact), "max_revisions": MAX_REVISIONS,
                    "pending_operation_ids_at_migration": pending})
            registry.conn.commit()
            return _response(record)
        except BaseException:
            registry.conn.rollback()
            raise


def inspect_paper_history_storage(root, account_id, *, store="demo"):
    """Verify full lineage and referenced content, reporting measured stored bytes."""
    identifier(account_id, "account ID")
    with journal_lock(Path(root) / "persistent-paper"), ReadOnlyExperimentRegistry(root, store=store) as registry:
        registry.conn.execute("BEGIN")
        try:
            history = read_account_history(registry, account_id)
            if not history:
                raise ValueError("paper account is not initialized")
            verify_account_state(history[-1], ancestor_heads=[row["financial_journal_snapshot"]["head"] for row in history[:-1]])
            migration = storage_migration(registry, account_id)
            manifests, logical, legacy = {}, 0, 0
            if migration is not None:
                artifact = bind_snapshot(registry, migration["snapshot"])
                manifests[artifact["manifest_id"]] = artifact
            for row in history:
                artifact = row["financial_journal_snapshot"]
                logical += artifact["bytes"]
                legacy += artifact["format"] != FORMAT
                if artifact["format"] == FORMAT:
                    manifests[artifact["manifest_id"]] = artifact
            pages = {}
            for key, artifact in manifests.items():
                snapshot_bytes(artifact)
                body = registry.conn.execute("SELECT body FROM events WHERE id=?", (key,)).fetchone()[0]
                for reference in json.loads(body)["pages"]:
                    pages[reference["id"]] = reference["bytes"]
            stored = registry.conn.execute("SELECT COALESCE(SUM(length(CAST(body AS BLOB))),0) FROM events "
                "WHERE json_extract(body,'$.store')=? AND (json_extract(body,'$.account_id')=? "
                "OR json_extract(body,'$.family')=?)", (store, account_id, PAGE_FAMILY)).fetchone()[0]
            return {"schema": "tradinggym-paper-history-storage/1", "account_id": account_id,
                    "revisions": len(history), "legacy_inline_revisions": legacy,
                    "paged_revisions": len(history) - legacy, "unique_manifests": len(manifests),
                    "unique_page_count": len(pages), "unique_page_bytes": sum(pages.values()),
                    "logical_snapshot_bytes": logical, "stored_event_bytes": stored,
                    "stored_event_bytes_scope": "ACCOUNT_EVENTS_PLUS_ALL_SHARED_SNAPSHOT_EVENTS_IN_STORE",
                    "verification": "COMPLETE_LINEAGE_AND_REFERENCED_PAGE_HASHES",
                    "verification_cost": "FULL_LINEAGE_WITH_HISTORY_DEPENDENT_COST",
                    "history_record_cache_limit": 4, "read_only": True}
        finally:
            registry.conn.rollback()
