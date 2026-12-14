"""Publish local financial instructions atomically into canonical PAPER history."""

import json
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from ..adapters.persistence.financial_store import FinancialStore
from ..domain.accounting.cash_fx import CashFXPhase
from ..domain.accounting.double_entry_ledger import investment_income_transaction
from ..domain.accounting.investment_income import IncomeEvent, IncomePhase
from ..domain.market_models import instant
from ..domain.model import iso, now_utc
from ..domain.paper_financial_actions import (
    REGISTER_RISK,
    pending_cash_fx,
    require_account_risk_policy,
    validate_consumption,
    validate_income_account,
    validate_request,
)
from ..domain.paper_financial_actions import (
    SCHEMA as SCHEMA,
)
from ..domain.paper_instruments import account_instruments
from ..domain.persistent_paper import FAMILY, account_predecessor_cutoff
from ..domain.persistent_paper_treasury import (
    pending_movements,
    require_trading_access,
    treasury_state,
)
from ..domain.strategy import digest
from ._journal_lock import journal_lock
from .experiment_registry import ExperimentRegistry
from .paper_account_history import (
    append_account_state,
    pending_account_operations,
    read_account_history,
)
from .paper_account_verification import verify_account_state
from .paper_financial_records import (
    RECORD_TYPE,
    instruction_identity,
    require_unused_quote,
    verify_financial_lineage,
)
from .paper_history_policy import require_revision_capacity, require_snapshot_headroom
from .paper_portfolio_enrollment import require_unenrolled_cash_instruction
from .paper_snapshot_pages import bind_state
from .persistent_paper_decisions import _saved
from .persistent_paper_snapshots import (
    account_projection,
    account_scope,
    capture_journal,
    restore_journal,
)


def _existing(registry, request):
    rows = registry.event_query("SELECT id,body FROM {events} WHERE json_extract(body,'$.family')=? "
        "AND json_extract(body,'$.record_type')=? AND json_extract(body,'$.store')=? "
        "AND json_extract(body,'$.account_id')=? AND json_extract(body,'$.request_id')=? LIMIT 2",
        (FAMILY, RECORD_TYPE, registry.store, request["account_id"], request["request_id"])).fetchall()
    if len(rows) > 1:
        raise ValueError("duplicate financial action registration")
    return registry.read_record(*rows[0]) if rows else None


def _predecessor(registry, request, terms, consumed):
    history = read_account_history(registry, request["account_id"])
    if not history:
        raise ValueError("paper account is not initialized")
    previous = history[-1]
    opening = previous["opening_declaration"]
    if any(request[key] != opening[key] for key in ("owner_id", "mandate_id", "account_id")):
        raise ValueError("financial action cannot cross its initialized account mandate")
    if request["expected_account_revision"] != previous["revision"]:
        raise ValueError("stale expected account revision")
    validate_consumption(request, terms, consumed)
    if instant(request["as_of"]) < account_predecessor_cutoff(previous):
        raise ValueError("financial action precedes authoritative account history")
    pending = set(pending_account_operations(registry, request["account_id"]))
    income = isinstance(terms, IncomeEvent)
    closing_income = income and terms.phase != IncomePhase.ACCRUE
    if closing_income:
        pending.discard(terms.clearing_key)
    if pending:
        raise ValueError("paper account has an unfinished registered operation")
    if income:
        validate_income_account(previous, terms)
        if not closing_income and "portfolio_guard" not in request:
            require_unenrolled_cash_instruction(registry, opening["owner_id"], opening["mandate_id"])
    verified = verify_account_state(previous, ancestor_heads=[r["financial_journal_snapshot"]["head"]
                                                            for r in history[:-1]])
    account = verified["report"]["account"]
    operation = request["operation"]["type"]
    if operation == REGISTER_RISK:
        require_account_risk_policy(opening, terms.policy)
    settle = operation == CashFXPhase.SETTLE.value
    execute = operation == CashFXPhase.EXECUTE.value
    if execute:
        if "portfolio_guard" not in request:
            require_unenrolled_cash_instruction(registry, opening["owner_id"], opening["mandate_id"])
        if pending_cash_fx(account["balances"]):
            raise ValueError("settle the existing FX conversion before starting another")
        if any(row["state"] != "CLOSED" for row in account["orders"]) or pending_movements(treasury_state(previous)):
            raise ValueError("FX execution requires settled native orders and treasury movements")
        require_trading_access(treasury_state(previous), consumed)
        if "instruments" in opening:
            bases = {bundle.base.asset for bundle in account_instruments(opening).values()}
            if bases.intersection((terms.source_scale.asset, terms.destination_scale.asset)):
                raise ValueError("FX cash cannot overlap the account's declared spot instruments")
        require_unused_quote(registry, request)
    # Financial controls must not consume revisions needed to finish an existing obligation.
    closure_steps = len(verified["pending_treasury_movements"])
    for order in verified["order_continuity"]["orders"]:
        if order["lifecycle"] != "CLOSED":
            terminal = order["terminal_reported_quanta"]
            closure_steps += 3 if terminal is None else 1 + int(order["filled_quanta"] < terminal)
    require_revision_capacity(registry, previous, additional=(2 if execute or income and not closing_income else 1) + closure_steps,
                              closing_fx=settle)
    if not settle and not closing_income:
        require_snapshot_headroom(registry, previous)
        if account["reconciliation_breaks"]:
            raise ValueError("financial admission requires a reconciled account")
    return previous


def _apply_native(previous, request, terms, identity):
    operation = request["operation"]["type"]
    at = instant(request["as_of"])
    with TemporaryDirectory(prefix="tradinggym-financial-action-") as temporary:
        directory = Path(temporary)
        path = directory / "financial.sqlite3"
        prior = restore_journal(previous["financial_journal_snapshot"], request["account_id"], path)
        store, scope = FinancialStore(path), account_scope(request["account_id"])
        if operation == REGISTER_RISK:
            receipt = store.register_portfolio_risk(terms, ((scope, prior.scope_seq),), committed_at=at)
        elif operation == CashFXPhase.EXECUTE.value:
            receipt = store.execute_cash_fx(scope, terms, prior.scope_seq, origin_frame_id=identity, committed_at=at)
        elif isinstance(terms, IncomeEvent):
            receipt = store.commit_transaction(investment_income_transaction(scope, terms), committed_at=at)
        else:
            receipt = store.settle_cash_fx(scope, terms, committed_at=at)
        if receipt.seq != prior.head.seq + 1:
            raise ValueError("financial instruction requires a new native event, not an already applied event")
        artifact = capture_journal(store, scope, directory / "snapshot.sqlite3",
                                   retain_reconciliation=bool(prior.reconciliation_breaks))
        return artifact, account_projection(path, request["account_id"]), asdict(receipt)


def _saved_response(registry, registration):
    result = _saved(registry, registration)
    if result is None:
        raise ValueError("atomic financial registration lacks its committed account state")
    row = registry.event_query("SELECT id,body FROM {events} WHERE id=?", (registration["previous_state_id"],)).fetchone()
    if row is None:
        raise ValueError("financial action predecessor is missing")
    previous = bind_state(registry, registry.read_record(*row))
    verify_financial_lineage(registry, result, previous)
    return verify_account_state(result)


def _apply_registered(registry, request, terms, *, portfolio=None):
    if ("portfolio_guard" in request) != (portfolio is not None):
        raise ValueError("FX portfolio guard requires its locked journal context")
    identity = instruction_identity(request, registry.store)
    registration = _existing(registry, request)
    if registration is not None:
        if registration["request"] != request or registration["request_sha256"] != identity:
            raise ValueError("financial action identity is bound to different immutable inputs")
        return _saved_response(registry, registration)
    consumed = now_utc()
    previous = _predecessor(registry, request, terms, consumed)
    artifact, account, receipt = _apply_native(previous, request, terms, identity)
    guard_fields = {}
    if portfolio is not None:
        from .paper_workspace import assess_cash_fx_guard

        proof = assess_cash_fx_guard(*portfolio, request, artifact, consumed_at=consumed)
        if not proof["allowed"]:
            raise ValueError(proof["reason"])
        guard_fields["portfolio_guard"] = proof
    registration, _ = publish_financial_effect(registry, request, identity, consumed, previous,
                                        (artifact, account, receipt), guard_fields)
    return _saved_response(registry, registration)


def publish_financial_effect(registry, request, identity, consumed, previous, native_effect, guard_fields):
    """Record an already assessed native effect in the caller's locked transaction."""
    artifact, account, receipt = native_effect
    registration = registry.append("EXPERIMENT", previous["id"], {"family": FAMILY,
        "record_type": RECORD_TYPE, "account_id": request["account_id"], "request_id": request["request_id"],
        "request": request, "request_sha256": identity, "consumed_at": iso(consumed),
        "previous_state_id": previous["id"], "previous_revision": previous["revision"],
        "previous_financial_head": previous["financial_journal_snapshot"]["head"], "funded_authority": False,
        **guard_fields})
    report = {"status": "FINANCIAL_ACTION_APPLIED", "effect_scope": "PERSISTENT_CANONICAL_PAPER_ACCOUNT",
        "financial_action_schema": SCHEMA, "operation": request["operation"], "account": account,
        "financial_head": artifact["head"], "native_receipt": receipt, "financial_account_updated": True,
        "financial_journal": {key: value for key, value in artifact.items() if key != "base64"},
        "request_sha256": identity, "as_of": request["as_of"], "consumed_at": iso(consumed),
        "facts_authenticity_verified": False, "funded_authority": False, "order_submitted": False,
        "treasury_payments_executed": False, **guard_fields}
    state = append_account_state(registry, registration["id"], previous["opening_declaration"], previous,
                                 report, artifact, request["request_id"], decision_as_of=request["as_of"])
    return registration, state


def _guarded_cash_action(root, request, terms, peer_roots, store):
    from .paper_account_transfers import atomic_paper_journals
    from .paper_workspace import _assessment_paths

    paths = _assessment_paths(root, peer_roots)
    refs = [digest(str(path)) for path in paths]
    if request["portfolio_guard"]["journal_refs"] != refs:
        raise ValueError("portfolio guard journal path binding differs")
    with atomic_paper_journals(dict(zip(refs, paths, strict=True)), store=store) as registries:
        return _apply_registered(registries[refs[0]], request, terms, portfolio=(registries, refs))


def apply_paper_financial_action(root, request, *, store="demo", peer_roots=()):
    """Execute a declared native action once, without an external payment or order."""
    request = json.loads(json.dumps(request, allow_nan=False))
    terms = validate_request(request)
    if "portfolio_guard" in request:
        return _guarded_cash_action(root, request, terms, peer_roots, store)
    if peer_roots:
        raise ValueError("peer journals require an explicit FX portfolio guard")
    journal = Path(root) / "experiments.sqlite3"
    if not journal.is_file() or journal.is_symlink():
        raise ValueError("an existing regular paper account journal is required")
    with journal_lock(Path(root) / "persistent-paper"), ExperimentRegistry(root, store=store) as registry:
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            response = _apply_registered(registry, request, terms)
            registry.conn.commit()
            return response
        except BaseException:
            registry.conn.rollback()
            raise
