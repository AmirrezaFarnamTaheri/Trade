"""Persistent canonical paper accounts with immutable, atomically promoted snapshots.

Financial replay stays private until its verified snapshot and result commit in
one native journal event. This protocol never submits external orders.
"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ..domain.decision_contracts import identifier
from ..domain.market_models import instant
from ..domain.model import iso, now_utc
from ..domain.persistent_paper import (
    ACCOUNT_SCHEMA,
    MAX_REVISIONS,
    TREASURY_HOLD,
    treasury_reserve,
    validate_opening,
)
from ..domain.persistent_paper_treasury import (
    pending_movements,
    reserved_quanta,
    treasury_state,
    validate_projection,
    validate_state,
)
from ..domain.research_arithmetic import research_decimal_context
from ..domain.strategy import digest
from ._journal_lock import journal_lock
from .experiment_registry import ExperimentRegistry
from .persistent_paper_snapshots import (
    account_projection,
    capture_journal,
    opening_journal,
    require_history_prefix,
    restore_journal,
)

FAMILY = "PERSISTENT_CANONICAL_PAPER_V1"


def _history(registry, account_id):
    rows = registry.conn.execute("SELECT id,body FROM events WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='ACCOUNT_STATE' AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.account_id')=? ORDER BY seq LIMIT ?",
        (FAMILY, registry.store, account_id, MAX_REVISIONS + 1)).fetchall()
    if len(rows) > MAX_REVISIONS:
        raise ValueError("persistent account revision budget exceeded")
    history = [registry.read_record(*row) for row in rows]
    previous = None
    for revision, row in enumerate(history, 1):
        if (row["revision"] != revision or row["previous_state_id"] != (previous["id"] if previous else None)
                or row["opening_declaration"]["account_id"] != account_id
                or row["opening_sha256"] != digest(row["opening_declaration"])
                or (previous and (row["opening_sha256"] != previous["opening_sha256"]
                    or instant(row["decision_as_of"]) < instant(previous["decision_as_of"])))):
            raise ValueError("persistent account lineage is inconsistent")
        previous = row
    return history


def _append_state(registry, parent, opening, previous, report, artifact, request_id, *, decision_as_of,
                  current_treasury=None):
    report = json.loads(json.dumps(report, default=str, allow_nan=False))
    current_treasury = current_treasury if current_treasury is not None else treasury_state(
        previous if previous else {"opening_declaration": opening})
    validate_state(current_treasury)
    return registry.append("PORTFOLIO_CHECKPOINT", parent, {"family": FAMILY, "record_type": "ACCOUNT_STATE",
        "account_id": opening["account_id"], "request_id": request_id, "revision": previous["revision"] + 1 if previous else 1,
        "previous_state_id": previous["id"] if previous else None, "opening_declaration": opening,
        "decision_as_of": iso(instant(decision_as_of)),
        "opening_sha256": digest(opening), "financial_journal_snapshot": artifact,
        "treasury_state": current_treasury, "treasury_state_sha256": digest(current_treasury),
        "report": report, "report_sha256": digest(report)})


def _verified_response(record, *, ancestor_heads=()):
    report, artifact = record["report"], record["financial_journal_snapshot"]
    current_treasury = treasury_state(record)
    metadata = {key: value for key, value in artifact.items() if key != "base64"}
    if (digest(report) != record["report_sha256"] or report["financial_head"] != artifact["head"]
            or report["financial_journal"] != metadata):
        raise ValueError("persistent paper report identity mismatch")
    with TemporaryDirectory(prefix="tradinggym-account-read-") as temporary:
        path = Path(temporary) / "financial.sqlite3"
        restore_journal(artifact, record["account_id"], path)
        require_history_prefix(path, ancestor_heads)
        if account_projection(path, record["account_id"]) != report["account"]:
            raise ValueError("persistent report disagrees with canonical account projection")
        actual = sum(int(row["quanta"]) for row in report["account"]["balances"]
                     if (row["asset"], row["class"], row["sub_key"]) == ("USDT", "RESERVATION_HOLD", TREASURY_HOLD))
        if actual != reserved_quanta(current_treasury):
            raise ValueError("persistent account lost or changed its declared treasury reserve")
        validate_projection(current_treasury, report["account"]["balances"])
    return {"schema": ACCOUNT_SCHEMA, "state_id": record["id"], "account_id": record["account_id"],
            "owner_id": record["opening_declaration"]["owner_id"],
            "mandate_id": record["opening_declaration"]["mandate_id"],
            "treasury": current_treasury, "pending_treasury_movements": pending_movements(current_treasury),
            "revision": record["revision"], "previous_state_id": record["previous_state_id"],
            "decision_as_of": record["decision_as_of"],
            "request_id": record["request_id"], "recorded_at": record["recorded_at"],
            "report_sha256": record["report_sha256"], "report": report}


def pending_account_operations(registry, account_id):
    rows = registry.conn.execute("SELECT a.id FROM events a WHERE json_extract(a.body,'$.family')=? "
        "AND json_extract(a.body,'$.record_type') IN ('DECISION','TREASURY_ACTION') "
        "AND json_extract(a.body,'$.store')=? AND json_extract(a.body,'$.account_id')=? "
        "AND NOT EXISTS (SELECT 1 FROM events r WHERE r.parent=a.id AND json_extract(r.body,'$.family')=? "
        "AND json_extract(r.body,'$.record_type')='ACCOUNT_STATE')",
        (FAMILY, registry.store, account_id, FAMILY)).fetchall()
    return [row[0] for row in rows]


def _initialize(registry, request):
    history = _history(registry, request["account_id"])
    if history:
        if history[0]["opening_sha256"] != digest(request):
            raise ValueError("paper account already initialized with different declared inputs")
        return history[0]
    if instant(request["opened_at"]) > now_utc():
        raise ValueError("paper account opening cannot be in the future")
    with TemporaryDirectory(prefix="tradinggym-account-open-") as temporary:
        directory = Path(temporary)
        store, scope = opening_journal(directory / "financial.sqlite3", request)
        artifact = capture_journal(store, scope, directory / "snapshot.sqlite3")
        report = {"status": "INITIALIZED", "effect_scope": "PERSISTENT_CANONICAL_PAPER_ACCOUNT",
                  "financial_account_updated": True, "funded_authority": False, "order_submitted": False,
                  "opening_balance_basis": "EXPLICIT_UNVERIFIED_DECLARATION",
                  "treasury_reserve_quanta": treasury_reserve(request), "treasury_payments_executed": False,
                  "account": account_projection(store.path, scope.account_id), "financial_head": artifact["head"],
                  "financial_journal": {key: value for key, value in artifact.items() if key != "base64"}}
        return _append_state(registry, None, request, None, report, artifact, request["initialization_id"],
                             decision_as_of=request["opened_at"])


def initialize_paper_account(root, request, *, store="demo"):
    """Initialize once; retries return the original state without resetting later balances."""
    request = json.loads(json.dumps(request, allow_nan=False))
    with research_decimal_context(160):
        validate_opening(request)
    with journal_lock(Path(root) / "persistent-paper"), ExperimentRegistry(root, store=store) as registry:
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            result = _verified_response(_initialize(registry, request))
            registry.conn.commit()
            return result
        except BaseException:
            registry.conn.rollback()
            raise


def read_paper_account(root, account_id, *, store="demo"):
    """Return the latest verified authoritative account state in the selected research namespace."""
    identifier(account_id, "account ID")
    journal = Path(root) / "experiments.sqlite3"
    if not journal.is_file() or journal.is_symlink():
        raise ValueError("an existing regular paper account journal is required")
    with journal_lock(Path(root) / "persistent-paper"), ExperimentRegistry(root, store=store) as registry:
        history = _history(registry, account_id)
        if not history:
            raise ValueError("paper account is not initialized")
        return _verified_response(history[-1], ancestor_heads=[row["financial_journal_snapshot"]["head"] for row in history[:-1]])


def persistent_paper_decision(root, request, *, evidence_root, store="demo"):
    """Advance an existing canonical paper account once from frozen evidence and targets."""
    from .persistent_paper_decisions import continue_paper_account

    return continue_paper_account(root, request, evidence_root=evidence_root, store=store, consumed_at=now_utc())
