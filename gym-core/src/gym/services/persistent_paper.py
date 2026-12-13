"""Persistent canonical paper accounts with immutable, atomically promoted snapshots.

Financial replay stays private until its verified snapshot and result commit in
one native journal event. This protocol never submits external orders.
"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ..domain.decision_contracts import identifier
from ..domain.market_models import instant
from ..domain.model import now_utc
from ..domain.persistent_paper import (
    FAMILY as FAMILY,
)
from ..domain.persistent_paper import (
    LEGACY_MAX_REVISIONS as LEGACY_MAX_REVISIONS,
)
from ..domain.persistent_paper import (
    MAX_REVISIONS as MAX_REVISIONS,
)
from ..domain.persistent_paper import (
    TREASURY_HOLD as TREASURY_HOLD,
)
from ..domain.persistent_paper import treasury_reserve, validate_opening
from ..domain.research_arithmetic import research_decimal_context
from ..domain.strategy import digest
from ._journal_lock import journal_lock
from .experiment_registry import ExperimentRegistry
from .paper_account_history import (
    AccountHistory as AccountHistory,
)
from .paper_account_history import (
    append_account_state,
    read_account_history,
    validate_treasury_registration,
    verify_treasury_lineage,
)
from .paper_account_history import (
    pending_account_operations as pending_account_operations,
)
from .paper_account_verification import verify_account_state
from .persistent_paper_snapshots import (
    account_projection,
    capture_journal,
    opening_journal,
)
from .readonly_experiment_registry import ReadOnlyExperimentRegistry

# Legacy import paths remain aliases until their consumers are qualified.
_history = read_account_history
_append_state = append_account_state
_verified_response = verify_account_state
_validate_treasury_registration = validate_treasury_registration
_verify_treasury_lineage = verify_treasury_lineage


def _initialize_account_state(registry, request):
    history = read_account_history(registry, request["account_id"])
    if history:
        if history[0]["opening_sha256"] != digest(request):
            raise ValueError("paper account already initialized with different declared inputs")
        return history[0]
    from .paper_portfolio_enrollment import current_enrollment

    if current_enrollment(registry, request["owner_id"], request["mandate_id"]) is not None:
        raise ValueError("new account cannot silently expand a fixed portfolio enrollment")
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
        return append_account_state(registry, None, request, None, report, artifact, request["initialization_id"],
                             decision_as_of=request["opened_at"])


def initialize_paper_account(root, request, *, store="demo"):
    """Initialize once; retries return the original state without resetting later balances."""
    request = json.loads(json.dumps(request, allow_nan=False))
    with research_decimal_context(160):
        validate_opening(request)
    with journal_lock(Path(root) / "persistent-paper"), ExperimentRegistry(root, store=store) as registry:
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            result = verify_account_state(_initialize_account_state(registry, request))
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
    with journal_lock(Path(root) / "persistent-paper"), ReadOnlyExperimentRegistry(root, store=store) as registry:
        history = read_account_history(registry, account_id)
        if not history:
            raise ValueError("paper account is not initialized")
        return verify_account_state(history[-1], ancestor_heads=[row["financial_journal_snapshot"]["head"] for row in history[:-1]])


def persistent_paper_decision(root, request, *, evidence_root, store="demo"):
    """Advance an existing canonical paper account once from frozen evidence and targets."""
    from .persistent_paper_decisions import continue_paper_account

    return continue_paper_account(root, request, evidence_root=evidence_root, store=store, consumed_at=now_utc())
