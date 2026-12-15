"""Atomic canonical PAPER treasury instructions with immutable once-only recovery."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ..adapters.persistence.financial_store import (
    FinancialStore,
    ObservedFactCommand,
    ProposalAdmissionCommand,
)
from ..domain.accounting.double_entry_ledger import AccountingTransaction
from ..domain.market_models import instant
from ..domain.model import iso, now_utc
from ..domain.paper_treasury_actions import validate_consumption, validate_request
from ..domain.paper_treasury_transition import plan_treasury_transition
from ..domain.persistent_paper import FAMILY, account_publication_cutoff
from ..domain.persistent_paper_treasury import pending_movements, reserved_quanta
from ..domain.research_arithmetic import research_decimal_context
from ..domain.strategy import digest
from ._journal_lock import journal_lock
from .experiment_registry import ExperimentRegistry
from .paper_account_history import (
    append_account_state,
    pending_account_operations,
    read_account_history,
    require_single_account_portfolio,
)
from .paper_account_verification import verify_account_state
from .paper_history_policy import (
    require_revision_capacity,
    require_snapshot_headroom,
    treasury_order_closure_revisions,
)
from .paper_portfolio_enrollment import require_unenrolled_cash_instruction
from .persistent_paper_decisions import _failure, _saved
from .persistent_paper_snapshots import (
    account_projection,
    account_scope,
    capture_journal,
    require_history_prefix,
    restore_journal,
)
from .trading.reproducibility import compute_reproducibility_manifest


def _engine_identity():
    package = Path(__file__).resolve().parents[1]
    return compute_reproducibility_manifest(package, ("gym.services.paper_treasury_actions",),
                                            lockfile=package.parents[1] / "uv.lock")


def _require_unguarded_scope(registry, history, request):
    kind = request["operation"]["type"]
    if kind.endswith("ACKNOWLEDGE"):
        return
    if kind == "TRANSFER_INITIATE":
        # Preserve preparation of reciprocal movements until coordinated preparation exists.
        require_unenrolled_cash_instruction(registry, request["owner_id"], request["mandate_id"])
    else:
        require_single_account_portfolio(registry, history, cash=True)


def _current(registry, request, consumed_at):
    history = read_account_history(registry, request["account_id"])
    if not history:
        raise ValueError("paper account is not initialized")
    previous = history[-1]
    kind = request["operation"]["type"]
    closing = kind.endswith("ACKNOWLEDGE")
    if not closing:
        require_snapshot_headroom(registry, previous)
    if previous["revision"] != request["expected_account_revision"]:
        raise ValueError("stale expected account revision")
    if any(request[key] != previous["opening_declaration"][key] for key in ("owner_id", "mandate_id", "account_id")):
        raise ValueError("treasury action cannot cross the initialized account mandate")
    if previous["opening_declaration"]["quote_asset"] != request.get("quote_asset", "USDT"):
        raise ValueError("treasury action quote denomination differs from the initialized account")
    verified = verify_account_state(previous, ancestor_heads=[row["financial_journal_snapshot"]["head"] for row in history[:-1]])
    additional = 1
    if not closing:
        additional += int(kind.endswith("_INITIATE")) + treasury_order_closure_revisions(verified)
    require_revision_capacity(registry, previous, additional=additional)
    if previous["report"]["account"]["reconciliation_breaks"]:
        raise ValueError("quarantined native account requires protected reconciliation before treasury instructions")
    cutoff = account_publication_cutoff(previous)
    if instant(request["as_of"]) < cutoff:
        raise ValueError("treasury action cutoff precedes authoritative account history")
    validate_consumption(request, consumed_at)
    if pending_account_operations(registry, request["account_id"]):
        raise ValueError("paper account has an unfinished registered operation; retry that exact request")
    if "portfolio_guard" not in request:
        _require_unguarded_scope(registry, history, request)
    return previous


def _existing(registry, request):
    rows = registry.event_query("SELECT id,body FROM {events} WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')='TREASURY_ACTION' AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.account_id')=? AND json_extract(body,'$.request_id')=? LIMIT 2",
        (FAMILY, registry.store, request["account_id"], request["request_id"])).fetchall()
    if len(rows) > 1:
        raise ValueError("duplicate treasury action registration")
    return registry.read_record(*rows[0]) if rows else None


def _register(registry, request, consumed_at, *, coordinated=False):
    if coordinated != ("portfolio_guard" in request):
        raise ValueError("treasury portfolio guard requires its locked journal context")
    identity = digest({"request": request, "store": registry.store})
    registration = _existing(registry, request)
    if registration is not None:
        if registration["request_sha256"] != identity or registration["request"] != request:
            raise ValueError("treasury action request identity is bound to different inputs")
        return registration
    from .paper_account_transfer_records import require_unpaired_treasury_action
    from .paper_clearing import require_unused_clearing_ids

    if request["operation"]["type"].endswith("_INITIATE"):
        require_unused_clearing_ids(registry, (request["operation"]["movement_id"],))
    require_unpaired_treasury_action(registry, request)
    previous = _current(registry, request, consumed_at)
    planned, _ = plan_treasury_transition(previous, request, initiated_at=iso(consumed_at), capture_access=True)
    return registry.append("EXPERIMENT", previous["id"], {"family": FAMILY, "record_type": "TREASURY_ACTION",
        "account_id": request["account_id"], "request_id": request["request_id"], "request": request,
        "request_sha256": identity, "consumed_at": iso(consumed_at),
        "transition_version": 2,
        "previous_state_id": previous["id"], "previous_revision": previous["revision"],
        "planned_treasury_sha256": digest(planned), "source_identity": _engine_identity(), "funded_authority": False})


def _commit_steps(store, scope, registration, steps):
    receipts = []
    request, at = registration["request"], instant(registration["consumed_at"])
    for ordinal, step in enumerate(steps):
        key = "treasury:" + registration["request_sha256"] + ":" + str(ordinal)
        transaction = AccountingTransaction(scope, key, step.kind, step.postings,
            decision_id=registration["request_id"], origin_frame_id=registration["request_sha256"])
        if step.acknowledged:
            raw = json.dumps(request["operation"], sort_keys=True, separators=(",", ":")).encode()
            command = ObservedFactCommand(transaction, key, raw, at)
        else:
            command = ProposalAdmissionCommand(transaction, store.scope_sequence(scope))
        receipt = store.commit_transaction(command, committed_at=at)
        receipts.append({"kind": step.kind, "seq": receipt.seq, "tx_sha256": receipt.tx_sha256,
                         "evidence_class": "DECLARED_ACKNOWLEDGEMENT" if step.acknowledged else "EXPLICIT_INSTRUCTION"})
    return receipts


def _simulate(registration, previous):
    version = registration.get("transition_version", 1)
    if version not in (1, 2):
        raise ValueError("unsupported registered treasury transition version")
    current, steps = plan_treasury_transition(previous, registration["request"], initiated_at=registration["consumed_at"],
                                             capture_access=version == 2)
    if digest(current) != registration["planned_treasury_sha256"]:
        raise ValueError("frozen treasury transition differs from its registered plan")
    return simulate_treasury_steps(previous, current, steps, registration)


def simulate_treasury_steps(previous, current, steps, registration):
    """Prepare private native cash effects before atomic account publication."""
    artifact = previous["financial_journal_snapshot"]
    if not steps:
        return current, artifact, previous["report"]["account"], []
    with TemporaryDirectory(prefix="tradinggym-treasury-action-") as temporary:
        directory = Path(temporary)
        path = directory / "financial.sqlite3"
        restore_journal(artifact, registration["account_id"], path)
        financial, scope = FinancialStore(path), account_scope(registration["account_id"])
        receipts = _commit_steps(financial, scope, registration, steps)
        require_history_prefix(path, [artifact["head"]])
        snapshot = capture_journal(financial, scope, directory / "snapshot.sqlite3")
        return current, snapshot, account_projection(path, registration["account_id"]), receipts


def _publish(registry, registration, *, assessment=None):
    history = read_account_history(registry, registration["account_id"])
    previous = history[-1]
    if (previous["id"] != registration["previous_state_id"]
            or previous["revision"] != registration["previous_revision"]):
        raise ValueError("registered treasury predecessor is no longer authoritative")
    request = registration["request"]
    if previous["opening_declaration"]["quote_asset"] != request.get("quote_asset", "USDT"):
        raise ValueError("treasury action quote denomination differs from the initialized account")
    verify_account_state(previous, ancestor_heads=[row["financial_journal_snapshot"]["head"] for row in history[:-1]])
    if _engine_identity() != registration["source_identity"]:
        raise ValueError("unfinished treasury replay requires its registered source and runtime")
    if (assessment is not None) != ("portfolio_guard" in request):
        raise ValueError("treasury portfolio guard requires its locked journal context")
    if assessment is None:
        _require_unguarded_scope(registry, history, request)
    current, artifact, account, receipts = _simulate(registration, previous)
    guard_fields = {}
    if assessment is not None:
        from .paper_workspace import assess_treasury_guard

        guard_fields["portfolio_guard"] = assess_treasury_guard(request, assessment, artifact, current)
    report = {"status": "TREASURY_ACTION_APPLIED", "effect_scope": "PERSISTENT_CANONICAL_PAPER_ACCOUNT",
        "operation": request["operation"], "facts": request["facts"], "facts_basis": "CALLER_SUPPLIED_UNVERIFIED_WITH_DECLARED_CLOCKS",
        "account": account, "financial_head": artifact["head"], "financial_journal": {
            key: value for key, value in artifact.items() if key != "base64"},
        "financial_account_updated": artifact["head"] != previous["financial_journal_snapshot"]["head"],
        "current_treasury": current, "pending_treasury_movements": pending_movements(current),
        "treasury_reserve_quanta": reserved_quanta(current), "cash_legs": receipts,
        "as_of": request["as_of"], "consumed_at": registration["consumed_at"],
        "request_sha256": registration["request_sha256"], "source_manifest_sha256": registration["source_identity"]["manifest_sha256"],
        "payment_semantics": "DECLARED_OUTSTANDING_PRINCIPAL_DECREASES_ONLY_ON_SETTLED_ACKNOWLEDGEMENT",
        "fee_semantics": "INITIATION_FEE_EXPENSE_RETAINED_ON_RETURNED_PRINCIPAL",
        "transfer_scope": request.get("quote_asset", "USDT") + "_OUTBOUND_PAPER_LEG_NO_IMPLICIT_DESTINATION_CREDIT_OR_FX",
        "recovery_scope": "ATOMIC_PRIVATE_PAPER_REPLAY_NOT_EXTERNAL_PAYMENT_SAGA",
        "freshness_scope": "AT_REGISTRATION_ONLY_EXACT_RETRIES_ARE_HISTORICAL",
        "access_scope": "EXPLICIT_ACTION_FACTS_CONSTRAIN_FUTURE_TRADING_UNTIL_FRESH_DECLARATION",
        "owner_authenticated": False, "facts_authenticity_verified": False,
        "funded_authority": False, "order_submitted": False, "treasury_payments_executed": False, **guard_fields}
    return append_account_state(registry, registration["id"], previous["opening_declaration"], previous, report,
        artifact, registration["request_id"], decision_as_of=request["as_of"], current_treasury=current)


def _response(record, registration):
    if (record["account_id"] != registration["account_id"] or record["request_id"] != registration["request_id"]
            or record["previous_state_id"] != registration["previous_state_id"]
            or record["revision"] != registration["previous_revision"] + 1
            or record["report"]["request_sha256"] != registration["request_sha256"]
            or record["treasury_state_sha256"] != registration["planned_treasury_sha256"]):
        raise ValueError("saved treasury action result does not match its registration")
    return verify_account_state(record)


def _guarded_treasury(root, request, peer_roots, store):
    from .paper_account_history import verify_treasury_lineage
    from .paper_account_transfers import atomic_paper_journals
    from .paper_snapshot_pages import bind_state
    from .paper_workspace import _assessment_paths, prepare_enrolled_cash_guard

    paths = _assessment_paths(root, peer_roots)
    refs = [digest(str(path)) for path in paths]
    if request["portfolio_guard"]["journal_refs"] != refs:
        raise ValueError("portfolio guard journal path binding differs")
    with atomic_paper_journals(dict(zip(refs, paths, strict=True)), store=store) as registries:
        registry = registries[refs[0]]
        consumed = now_utc()
        existing = _existing(registry, request)
        if existing is None:
            assessment = prepare_enrolled_cash_guard(registries, refs, request, consumed_at=consumed)
            registration = _register(registry, request, consumed, coordinated=True)
            record = _publish(registry, registration, assessment=assessment)
        else:
            registration = _register(registry, request, consumed, coordinated=True)
            record = _saved(registry, registration)
            if record is None:
                raise ValueError("guarded treasury instruction lacks its atomic result")
        prior = registry.event_query("SELECT id,body FROM {events} WHERE id=?", (registration["previous_state_id"],)).fetchone()
        if prior is None:
            raise ValueError("treasury action predecessor is missing")
        verify_treasury_lineage(registry, record, bind_state(registry, registry.read_record(*prior)))
        return _response(record, registration)


def apply_paper_treasury_action(root, request, *, store="demo", peer_roots=()):
    """Apply explicit PAPER treasury changes once; retries return their original historical receipt."""
    request = json.loads(json.dumps(request, allow_nan=False))
    with research_decimal_context(160):
        validate_request(request)
    if "portfolio_guard" in request:
        return _guarded_treasury(root, request, peer_roots, store)
    if peer_roots:
        raise ValueError("peer journals require an explicit treasury portfolio guard")
    journal = Path(root) / "experiments.sqlite3"
    if not journal.is_file() or journal.is_symlink():
        raise ValueError("an existing regular paper account journal is required")
    with (research_decimal_context(160), journal_lock(Path(root) / "persistent-paper"),
          ExperimentRegistry(root, store=store) as registry):
        consumed_at = now_utc()
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            registration = _register(registry, request, consumed_at)
            registry.conn.commit()
        except BaseException:
            registry.conn.rollback()
            raise
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            record = _saved(registry, registration)
            if record is None and consumed_at < instant(registration["consumed_at"]):
                raise ValueError("unfinished treasury replay cannot precede its registered receipt cutoff")
            result = _response(record if record is not None else _publish(registry, registration), registration)
            registry.conn.commit()
            return result
        except BaseException as error:
            registry.conn.rollback()
            _failure(registry, registration, error)
            raise
