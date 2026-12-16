"""Tier 0 local PAPER journal locking, path validation, and private simulation."""

import json
import sqlite3
import stat
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from ..adapters.persistence.financial_store import (
    FinancialStore,
    ObservedFactCommand,
    ProposalAdmissionCommand,
)
from ..domain.accounting.double_entry_ledger import AccountingTransaction
from ..domain.market_models import instant
from ..domain.paper_account_transfers import SIDES
from ..domain.paper_instruments import (
    CASH_SCALES,
    MULTI_QUOTE_ACCOUNT_SCHEMA,
    account_instruments,
    declared_quote,
)
from ..domain.research_arithmetic import research_decimal_context
from ._journal_lock import journal_lock
from .experiment_registry import RegistryEventView
from .experiment_registry_schema import JOURNAL_SCHEMAS, verify_schema
from .persistent_paper_snapshots import (
    account_projection,
    account_scope,
    capture_journal,
    require_history_prefix,
    restore_journal,
)
from .readonly_experiment_registry import ReadOnlyExperimentRegistry

BALANCE_CLASSES = frozenset(("ASSET_AVAILABLE", "RESERVATION_HOLD", "ASSET_IN_TRANSIT",
                             "CLEARING_UNSETTLED", "SUSPENSE_UNRECONCILED"))


def _journal_paths(root, destination_root):
    paths = {side: Path(value) / "experiments.sqlite3" for side, value in zip(SIDES, (root, destination_root))}
    for path in paths.values():
        if not path.is_file() or path.is_symlink():
            raise ValueError("cross-journal settlement requires existing regular journal files")
    paths = {side: path.resolve(strict=True) for side, path in paths.items()}
    source, destination = (paths[side].stat() for side in SIDES)
    if paths["source"] == paths["destination"] or (source.st_dev, source.st_ino) == (destination.st_dev, destination.st_ino):
        raise ValueError("cross-journal settlement requires distinct journals")
    if (source.st_dev != destination.st_dev or any(not stat.S_ISREG(row.st_mode) or row.st_nlink != 1
                                                   for row in (source, destination))):
        raise ValueError("cross-journal settlement requires distinct regular non-linked files on one local filesystem")
    return paths


def _restore_journal_modes(conn, original_modes):
    failures = []
    for schema in reversed(original_modes):
        original = original_modes[schema]
        try:
            current = conn.execute(f"PRAGMA {schema}.journal_mode").fetchone()[0]
            if current != original:
                current = conn.execute(f"PRAGMA {schema}.journal_mode={original}").fetchone()[0]
            if current != original:
                failures.append(f"{schema}: expected {original}, got {current}")
        except sqlite3.Error as error:
            failures.append(f"{schema}: {error}")
    if failures:
        raise RuntimeError("could not restore original SQLite journal modes: " + "; ".join(failures))


@contextmanager
def atomic_paper_journals(paths, *, store):
    """Prevalidated local paths on one filesystem, one durable attached transaction."""
    if store not in ("demo", "live") or not 1 <= len(paths) <= len(JOURNAL_SCHEMAS):
        raise ValueError("atomic PAPER operation requires one to eight local journals")
    if len({path.stat().st_dev for path in paths.values()}) != 1:
        raise ValueError("atomic PAPER operation requires one local filesystem")
    schemas = dict(zip(paths, JOURNAL_SCHEMAS[:len(paths)], strict=True))
    with research_decimal_context(160), ExitStack() as stack:
        for path in sorted(paths.values()):
            stack.enter_context(journal_lock(path.parent / "persistent-paper"))
        primary = next(iter(paths.values()))
        conn = stack.enter_context(closing(sqlite3.connect(primary.as_uri() + "?mode=rw", uri=True,
                                                           timeout=5, isolation_level=None)))
        for key in list(paths)[1:]:
            conn.execute(f"ATTACH DATABASE ? AS {schemas[key]}", (paths[key].as_uri() + "?mode=rw",))
        for schema in schemas.values():
            verify_schema(conn, schema=schema)
        original_modes = {}
        try:
            for schema in schemas.values():
                original_modes[schema] = conn.execute(f"PRAGMA {schema}.journal_mode").fetchone()[0]
            for schema in schemas.values():
                # SQLite's super-journal protocol is not atomic across WAL databases.
                if conn.execute(f"PRAGMA {schema}.journal_mode=DELETE").fetchone()[0] != "delete":
                    raise ValueError("cross-journal operation requires exclusive rollback-journal access")
                conn.execute(f"PRAGMA {schema}.synchronous=EXTRA")
            conn.execute("BEGIN EXCLUSIVE")
            try:
                for schema in schemas.values():
                    if (conn.execute(f"PRAGMA {schema}.journal_mode").fetchone()[0] != "delete"
                            or conn.execute(f"PRAGMA {schema}.synchronous").fetchone()[0] != 3):
                        raise ValueError("cross-journal operation requires durable rollback journals")
                    verify_schema(conn, schema=schema)
                yield {key: RegistryEventView(conn, paths[key].parent, store=store, schema=schema)
                       for key, schema in schemas.items()}
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
        except BaseException as error:
            try:
                _restore_journal_modes(conn, original_modes)
            except BaseException as restore_error:
                error.add_note(f"SQLite journal-mode restoration also failed: {restore_error!r}")
            raise
        _restore_journal_modes(conn, original_modes)


@contextmanager
def read_paper_journals(paths, *, store):
    """Coherent read transactions under the existing cooperative journal locks."""
    with ExitStack() as stack:
        # Same lock order as the attached-journal settlement publisher. This
        # serializes cooperating account writers, not external DB manipulation.
        for path in sorted(paths.values()):
            stack.enter_context(journal_lock(path.parent / "persistent-paper"))
        registries = {ref: stack.enter_context(ReadOnlyExperimentRegistry(path.parent, store=store))
                      for ref, path in paths.items()}
        for registry in registries.values():
            registry.conn.execute("BEGIN")
        yield registries


def _assessment_paths(root, peers):
    if not isinstance(peers, (tuple, list)) or len(peers) > 7:
        raise ValueError("portfolio assessment requires at most eight explicit local journals")
    paths, identities = [], set()
    for value in (root, *peers):
        path = Path(value) / "experiments.sqlite3"
        if path.is_symlink() or not path.is_file():
            raise ValueError("portfolio assessment requires existing regular journal files")
        path = path.resolve(strict=True)
        info = path.stat()
        identity = (info.st_dev, info.st_ino)
        if path in paths or identity in identities or info.st_nlink != 1:
            raise ValueError("portfolio assessment requires distinct journals, not aliases or hard links")
        paths.append(path)
        identities.add(identity)
    return paths


def _assessment_cash_policy(opening, native, policy):
    quote = declared_quote(opening)
    if quote.asset not in policy.cash_assets:
        raise ValueError("portfolio risk requires every member quote as an explicitly priced cash asset")
    contracts = account_instruments(opening)
    if opening["schema"] == MULTI_QUOTE_ACCOUNT_SCHEMA and not {
            contract.quote.asset for contract in contracts.values()} <= set(policy.cash_assets):
        raise ValueError("portfolio risk requires every declared account quote as priced cash")
    bases = {contract.base.asset for contract in contracts.values()} if contracts else {"BTC", "ETH"}
    if bases.intersection(policy.cash_assets):
        raise ValueError("portfolio risk cannot classify a declared traded base as cash")
    for account, amount in native.balances:
        scale = account.scale
        if amount and account.account_class.value in BALANCE_CLASSES and scale.asset in CASH_SCALES.keys() - bases:
            if scale.asset not in policy.cash_assets or scale.atomic_exponent != CASH_SCALES[scale.asset]:
                raise ValueError("portfolio risk requires canonical denomination and explicit marks for held cash")
    return quote, contracts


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
