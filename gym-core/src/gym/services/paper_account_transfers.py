"""Atomically publish both canonical accounts of a declared PAPER transfer."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ..adapters.persistence.financial_store import FinancialStore
from ..domain.accounting.double_entry_ledger import AccountClass as C
from ..domain.accounting.double_entry_ledger import transfer
from ..domain.market_models import instant
from ..domain.model import iso, now_utc
from ..domain.paper_account_transfers import (
    NET_OPERATIONS,
    NET_PENDING,
    NET_SETTLE,
    SIDES,
    is_cross_journal,
    plan_net_settlement,
    require_settled_account,
    source_request,
    transfer_scale,
    validate_consumption,
    validate_request,
)
from ..domain.paper_treasury_actions import quanta
from ..domain.paper_treasury_transition import (
    TreasuryPostingStep,
    plan_treasury_transition,
)
from ..domain.persistent_paper_treasury import (
    reserved_quanta,
    treasury_state,
)
from ..domain.research_arithmetic import research_decimal_context
from ..domain.strategy import digest
from ._journal_lock import journal_lock
from .experiment_registry import ExperimentRegistry
from .paper_account_history import (
    append_account_state,
    pending_account_operations,
    read_account_history,
    require_journal_portfolio_members,
    require_recorded_portfolio_members,
)
from .paper_account_transfer_records import (
    BATCH,
    FAMILY,
    LEG,
    RESULT,
    children,
    find_batches,
    initial_transfer,
    require_unpaired_pending,
    transfer_receipt,
    validate_account_request,
    verify_account_transfer_lineage,
)
from .paper_account_verification import verify_account_state
from .paper_enrollment_records import require_unenrolled_cash_instruction
from .paper_guards import (
    _saved_guard,
    assess_paired_cash_guard,
    prepare_enrolled_cash_guard,
)
from .paper_guards import (
    verify_cross_journal_pair as verify_cross_journal_pair,
)
from .paper_history_policy import require_revision_capacity, require_snapshot_headroom
from .paper_journals import (
    _assessment_paths,
    _commit_steps,
    _journal_paths,
)
from .paper_journals import (
    atomic_paper_journals as atomic_paper_journals,
)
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
    return compute_reproducibility_manifest(package, ("gym.services.paper_account_transfers",),
                                            lockfile=package.parents[1] / "uv.lock")


def _predecessor(registry, request, consumed, initial, side, *, coordinated=False):
    account_id = request[side]["account_id"]
    history = read_account_history(registry, account_id)
    if not history:
        raise ValueError("both paired transfer accounts must already be initialized")
    previous = history[-1]
    validate_account_request(previous, request, side, consumed)
    require_unpaired_pending(registry, request, side)
    verify_account_state(previous, ancestor_heads=[row["financial_journal_snapshot"]["head"] for row in history[:-1]])
    if previous["report"]["account"]["reconciliation_breaks"]:
        raise ValueError("paired transfer cannot mutate a quarantined account")
    pending = set(pending_account_operations(registry, account_id))
    if initial is not None:
        pending.discard(initial["id"])
    if pending:
        raise ValueError("paired account has an unfinished registered operation; retry its exact request")
    additional = 2 if request["operation"]["type"] == "INITIATE" else 1
    require_revision_capacity(registry, previous, additional=additional)
    if request["operation"]["type"] in ("INITIATE", NET_SETTLE):
        if not coordinated:
            require_unenrolled_cash_instruction(registry, request["owner_id"], request[side]["mandate_id"])
        require_snapshot_headroom(registry, previous)
        require_settled_account(previous)
    return history


def _require_pair_membership(registries, histories, request, *, coordinated):
    """New unguarded pairs must cover their known owner/mandate membership."""
    if coordinated or request["operation"]["type"] not in ("INITIATE", NET_SETTLE):
        return
    refs = {side: digest(str((registry.root / "experiments.sqlite3").resolve()))
            for side, registry in registries.items()}
    journals = {refs[side]: registry for side, registry in registries.items()}
    groups = {}
    for side in SIDES:
        history = histories[side]
        opening = history[-1]["opening_declaration"]
        members = groups.setdefault(opening["mandate_id"], {})
        members[refs[side], opening["account_id"]] = set(history.identities)
    for mandate, members in groups.items():
        for ref, registry in journals.items():
            require_journal_portfolio_members(registry, request["owner_id"], mandate,
                (account_id for journal_ref, account_id in members if journal_ref == ref))
    for side in SIDES:
        mandate = histories[side][-1]["opening_declaration"]["mandate_id"]
        require_recorded_portfolio_members(registries[side], histories[side], groups[mandate])


def _register(registry, request, consumed, *, coordinated=False):
    identity = digest({"request": request, "store": registry.store})
    existing = find_batches(registry, "request_id", request["request_id"])
    if existing:
        if len(existing) != 1 or existing[0]["request_sha256"] != identity or existing[0]["request"] != request:
            raise ValueError("paired transfer request identity is bound to different inputs")
        return existing[0]
    validate_consumption(request, consumed)
    initial = initial_transfer(registry, request)
    histories = {side: _predecessor(registry, request, consumed, initial, side, coordinated=coordinated) for side in SIDES}
    _require_pair_membership(dict.fromkeys(SIDES, registry), histories, request, coordinated=coordinated)
    previous = {side: history[-1] for side, history in histories.items()}
    batch = registry.append("EXPERIMENT", None, _batch_values(request, consumed, identity, previous, initial))
    for side in SIDES:
        _register_leg(registry, batch, side, previous[side])
    return batch


def _batch_values(request, consumed, identity, previous, initial):
    scale = transfer_scale(request)
    if request["operation"]["type"] in NET_OPERATIONS:
        planned = {side: digest(plan_net_settlement(previous[side], request, side)[0]) for side in SIDES}
    else:
        current, _ = plan_treasury_transition(previous["source"], source_request(request),
                                             initiated_at=iso(consumed), capture_access=True, scale=scale)
        planned = {"source": digest(current), "destination": digest(treasury_state(previous["destination"]))}
    original = initial["request"]["operation"] if initial else request["operation"]
    return {"family": FAMILY, "record_type": BATCH,
        "request": request, "request_sha256": identity, "consumed_at": iso(consumed),
        "principal_quanta": quanta(original["amount"], "principal", positive=True, scale=scale),
        "fee_quanta": quanta(original["fee"], "fee", scale=scale), "initial_batch_id": initial["id"] if initial else None,
        "source_identity": _engine_identity(), "funded_authority": False,
        "planned_treasury_sha256": planned}


def _register_leg(registry, batch, side, previous):
    request = batch["request"]
    return registry.append("EXPERIMENT", batch["id"], {"family": FAMILY, "record_type": LEG,
        "batch_id": batch["id"], "side": side, "account_id": request[side]["account_id"],
        "request_id": request["request_id"], "previous_state_id": previous["id"],
        "previous_revision": previous["revision"]})


def _steps(batch, side, previous):
    request = batch["request"]
    scale = transfer_scale(request)
    if request["operation"]["type"] in NET_OPERATIONS:
        return plan_net_settlement(previous, request, side)
    if side == "source":
        return plan_treasury_transition(previous, source_request(request),
                                         initiated_at=batch["consumed_at"], capture_access=True, scale=scale)
    steps = []
    operation = request["operation"]
    if operation["type"] == "ACKNOWLEDGE" and operation["outcome"] == "SETTLED":
        postings = transfer(scale, batch["principal_quanta"], C.EQUITY_EXTERNAL_FLOW, C.ASSET_AVAILABLE)
        steps.append(TreasuryPostingStep("PAIRED_PAPER_TRANSFER_RECEIVED", postings, acknowledged=True))
    return treasury_state(previous), steps


def _simulate_side(batch, side, previous):
    current, steps = _steps(batch, side, previous)
    if digest(current) != batch["planned_treasury_sha256"][side]:
        raise ValueError("paired transfer replay differs from its frozen treasury plan")
    artifact = previous["financial_journal_snapshot"]
    if not steps:
        return current, artifact, previous["report"]["account"], []
    account_id = batch["request"][side]["account_id"]
    with TemporaryDirectory(prefix="tradinggym-paired-transfer-") as temporary:
        directory = Path(temporary)
        path = directory / "financial.sqlite3"
        restore_journal(artifact, account_id, path)
        financial, scope = FinancialStore(path), account_scope(account_id)
        request = batch["request"]
        registration = {"request": request if request["operation"]["type"] in NET_OPERATIONS else source_request(request),
                        "consumed_at": batch["consumed_at"],
                        "request_sha256": digest({"batch_id": batch["id"], "side": side}),
                        "request_id": batch["request"]["request_id"]}
        receipts = _commit_steps(financial, scope, registration, steps)
        require_history_prefix(path, [artifact["head"]])
        snapshot = capture_journal(financial, scope, directory / "snapshot.sqlite3")
        return current, snapshot, account_projection(path, account_id), receipts


def _publish_side(registry, batch, leg, previous):
    side, request = leg["side"], batch["request"]
    current, artifact, account, receipts = _simulate_side(batch, side, previous)
    operation = request["operation"]
    netted = operation["type"] in NET_OPERATIONS
    status = "PENDING_NET_SETTLED" if operation["type"] == NET_PENDING else (
        "NET_SETTLED" if netted else ("IN_TRANSIT" if operation["type"] == "INITIATE" else operation["outcome"]))
    report = {"status": "PAIRED_TRANSFER_" + status,
        "effect_scope": "PERSISTENT_CANONICAL_PAPER_ACCOUNT", "paired_transfer": transfer_receipt(batch, side),
        "account": account, "financial_head": artifact["head"],
        "financial_journal": {key: value for key, value in artifact.items() if key != "base64"},
        "financial_account_updated": artifact["head"] != previous["financial_journal_snapshot"]["head"],
        "current_treasury": current, "treasury_reserve_quanta": reserved_quanta(current), "cash_legs": receipts,
        "as_of": request["as_of"], "consumed_at": batch["consumed_at"], "request_sha256": batch["request_sha256"],
        "source_manifest_sha256": batch["source_identity"]["manifest_sha256"],
        "facts_basis": "CALLER_SUPPLIED_UNVERIFIED_WITH_DECLARED_CLOCKS",
        "settlement_scope": (f"ATOMIC_LOCAL_CROSS_JOURNAL_{request['asset']}_PAPER_ACCOUNTS"
                             if is_cross_journal(request)
                             else f"ATOMIC_SAME_JOURNAL_PENDING_NETTED_{request['asset']}_PAPER_ACCOUNTS"
                             if operation["type"] == NET_PENDING
                             else f"ATOMIC_SAME_JOURNAL_NETTED_{request['asset']}_PAPER_ACCOUNTS" if netted
                             else f"ATOMIC_SAME_JOURNAL_PAIRED_{request['asset']}_PAPER_ACCOUNTS"),
        "fee_semantics": ("PREVIOUSLY_CHARGED_TRANSFER_FEES_RETAINED" if operation["type"] == NET_PENDING
                          else "BOTH_GROSS_TRANSFER_FEES_RETAINED" if netted
                          else "INITIATION_FEE_EXPENSE_RETAINED_ON_RETURNED_PRINCIPAL"),
        "owner_authenticated": False, "facts_authenticity_verified": False,
        "funded_authority": False, "order_submitted": False, "treasury_payments_executed": False}
    return append_account_state(registry, leg["id"], previous["opening_declaration"], previous, report, artifact,
                          request["request_id"], decision_as_of=request["as_of"], current_treasury=current)


def _publish(registry, batch, *, assessment=None):
    if _engine_identity() != batch["source_identity"]:
        raise ValueError("unfinished paired transfer requires its registered source and runtime")
    legs = children(registry, batch["id"], LEG)
    if len(legs) != 2 or {leg["side"] for leg in legs} != set(SIDES):
        raise ValueError("paired transfer registration is incomplete")
    request = batch["request"]
    histories = {}
    for leg in legs:
        history = read_account_history(registry, leg["account_id"])
        previous = history[-1]
        if (previous["id"] != leg["previous_state_id"] or previous["revision"] != leg["previous_revision"]):
            raise ValueError("paired transfer predecessor is no longer authoritative")
        verify_account_state(previous)
        if assessment is None and request["operation"]["type"] in ("INITIATE", NET_SETTLE):
            require_unenrolled_cash_instruction(registry, request["owner_id"], request[leg["side"]]["mandate_id"])
        histories[leg["side"]] = history
    _require_pair_membership(dict.fromkeys(SIDES, registry), histories, request, coordinated=assessment is not None)
    states = {leg["side"]: _publish_side(registry, batch, leg, histories[leg["side"]][-1]) for leg in legs}
    registry.append("RESULT", batch["id"], {"family": FAMILY, "record_type": RESULT,
        "request_sha256": batch["request_sha256"], "state_ids": {side: state["id"] for side, state in states.items()},
        "funded_authority": False, **_guard_receipt(batch["request"], assessment, states)})
    return states


def _saved(registry, batch):
    results = children(registry, batch["id"], RESULT)
    if not results:
        return None
    if len(results) != 1:
        raise ValueError("duplicate paired transfer terminal receipt")
    states = {}
    for side in SIDES:
        account = batch["request"][side]
        history = read_account_history(registry, account["account_id"])
        state = history[account["expected_account_revision"]]
        if state["id"] != results[0]["state_ids"][side]:
            raise ValueError("paired transfer terminal receipt does not match canonical history")
        states[side] = state
    return states


def _response(registry, batch, states):
    for leg in children(registry, batch["id"], LEG):
        history = read_account_history(registry, leg["account_id"])
        previous = history[leg["previous_revision"] - 1]
        verify_account_transfer_lineage(registry, states[leg["side"]], previous, leg)
    return {"schema": "tradinggym-paper-account-transfer-result/1", "transfer_id": batch["request"]["transfer_id"],
            "request_id": batch["request"]["request_id"], "batch_id": batch["id"],
            "request_sha256": batch["request_sha256"], "source": verify_account_state(states["source"]),
            "destination": verify_account_state(states["destination"]), "funded_authority": False,
            **_saved_guard(children(registry, batch["id"], RESULT)[0])}


def _guard_receipt(request, assessment, states):
    if assessment is None:
        return {}
    return {"portfolio_guard": assess_paired_cash_guard(request, assessment, states)}


def _prepare_guard(portfolio, request, consumed):
    return prepare_enrolled_cash_guard(*portfolio, {**request, "mandate_id": request["source"]["mandate_id"]},
                                       consumed_at=consumed)


def _guarded_same_journal(registry, portfolio, request, consumed):
    existing = find_batches(registry, "request_id", request["request_id"])
    if existing:
        batch = _register(registry, request, consumed)
        states = _saved(registry, batch)
        if states is None:
            raise ValueError("guarded paired settlement lacks its atomic result")
    else:
        assessment = _prepare_guard(portfolio, request, consumed)
        batch = _register(registry, request, consumed, coordinated=True)
        states = _publish(registry, batch, assessment=assessment)
    return _response(registry, batch, states)


def _guarded_net_transfer(root, destination_root, peer_roots, request, *, store):
    peers = (destination_root, *peer_roots) if destination_root is not None else peer_roots
    paths = _assessment_paths(root, peers)
    refs = [digest(str(path)) for path in paths]
    if request["portfolio_guard"]["journal_refs"] != refs:
        raise ValueError("portfolio guard journal path binding differs")
    with atomic_paper_journals(dict(zip(refs, paths, strict=True)), store=store) as registries:
        portfolio = registries, refs
        consumed = now_utc()
        if destination_root is None:
            return _guarded_same_journal(registries[refs[0]], portfolio, request, consumed)
        side_refs = dict(zip(SIDES, refs[:2], strict=True))
        selected = {side: registries[ref] for side, ref in side_refs.items()}
        return _settle_cross_journals(selected, side_refs, request, consumed, store, portfolio=portfolio)


def apply_paper_account_transfer(root, request, *, store="demo", destination_root=None, peer_roots=()):
    """Transfer or net declared cash with exactly-once paired PAPER effects."""
    request = json.loads(json.dumps(request, allow_nan=False))
    with research_decimal_context(160):
        validate_request(request)
    cross = is_cross_journal(request)
    if cross and destination_root is None:
        raise ValueError("cross-journal settlement requires an explicit destination root")
    if not cross and destination_root is not None:
        raise ValueError("destination root requires the cross-journal settlement schema")
    if "portfolio_guard" in request:
        return _guarded_net_transfer(root, destination_root, peer_roots, request, store=store)
    if peer_roots:
        raise ValueError("additional peers require an explicit transfer portfolio guard")
    if cross:
        return _cross_journal_transfer(root, destination_root, request, store=store)
    journal = Path(root) / "experiments.sqlite3"
    if not journal.is_file() or journal.is_symlink():
        raise ValueError("an existing regular paired paper account journal is required")
    with (research_decimal_context(160), journal_lock(Path(root) / "persistent-paper"),
          ExperimentRegistry(root, store=store) as registry):
        consumed = now_utc()
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            batch = _register(registry, request, consumed)
            registry.conn.commit()
        except BaseException:
            registry.conn.rollback()
            raise
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            states = _saved(registry, batch)
            if states is None:
                if consumed < instant(batch["consumed_at"]):
                    raise ValueError("unfinished paired transfer cannot precede its registered receipt cutoff")
                states = _publish(registry, batch)
            result = _response(registry, batch, states)
            registry.conn.commit()
            return result
        except BaseException:
            registry.conn.rollback()
            raise


def _cross_journal_transfer(root, destination_root, request, *, store):
    paths = _journal_paths(root, destination_root)
    with atomic_paper_journals(paths, store=store) as registries:
        refs = {side: digest(str(paths[side])) for side in SIDES}
        return _settle_cross_journals(registries, refs, request, now_utc(), store)


def _settle_cross_journals(registries, refs, request, consumed, store, *, portfolio=None):
    identity = digest({"request": request, "store": store})
    existing = {side: find_batches(registry, "request_id", request["request_id"])
                for side, registry in registries.items()}
    if any(existing.values()):
        if any(len(rows) != 1 for rows in existing.values()):
            raise ValueError("cross-journal settlement counterpart is missing or duplicated; reconcile both journals")
        batches = {side: rows[0] for side, rows in existing.items()}
        return verify_cross_journal_pair(registries, refs, request, identity, batches)
    validate_consumption(request, consumed)
    for registry in registries.values():
        initial_transfer(registry, request)
    assessment = _prepare_guard(portfolio, request, consumed) if portfolio is not None else None
    histories = {side: _predecessor(registries[side], request, consumed, None, side, coordinated=assessment is not None)
                 for side in SIDES}
    _require_pair_membership(registries, histories, request, coordinated=assessment is not None)
    previous = {side: history[-1] for side, history in histories.items()}
    values = _batch_values(request, consumed, identity, previous, None)
    coordination = {"journal_refs": refs, "predecessor_ids": {side: prior["id"] for side, prior in previous.items()}}
    batches, states = {}, {}
    for side in SIDES:
        registry = registries[side]
        batch = registry.append("EXPERIMENT", None, {**values, "local_side": side, "coordination": coordination})
        batches[side] = batch
        leg = _register_leg(registry, batch, side, previous[side])
        states[side] = _publish_side(registry, batch, leg, previous[side])
    receipt = {"family": FAMILY, "record_type": RESULT, "request_sha256": identity,
               "batch_ids": {side: batches[side]["id"] for side in SIDES},
               "state_ids": {side: states[side]["id"] for side in SIDES},
               "coordination_sha256": digest(coordination), "funded_authority": False,
               **_guard_receipt(request, assessment, states)}
    for side in SIDES:
        registries[side].append("RESULT", batches[side]["id"], receipt)
    return verify_cross_journal_pair(registries, refs, request, identity, batches)
