"""Verified canonical financial snapshots for atomic local paper account revisions."""

import base64
import hashlib
from contextlib import closing
from dataclasses import asdict
from decimal import Decimal

from ..adapters.persistence.financial_store import (
    FinancialStore,
    ProposalAdmissionCommand,
)
from ..adapters.sqlite_access import copy_sqlite_snapshot, open_readonly_sqlite
from ..domain.accounting.double_entry_ledger import AccountClass as C
from ..domain.accounting.double_entry_ledger import (
    AccountingTransaction,
    FinancialEnvironment,
    LedgerScope,
    transfer,
)
from ..domain.accounting.lot_projection import LotEvent, LotIdentity, LotMutation
from ..domain.market_models import instant
from ..domain.paper_instruments import account_instruments, base_scale, declared_quote
from ..domain.persistent_paper import (
    TREASURY_HOLD,
    additional_opening_cash,
    treasury_reserve,
)
from ..domain.strategy import digest
from .paper_snapshot_pages import FORMAT as PAGE_FORMAT
from .paper_snapshot_pages import MAX_BYTES, snapshot_bytes
from .trading.account_twin import AccountDigitalTwin

MAX_SNAPSHOT_BYTES = MAX_BYTES
LEGACY_MAX_SNAPSHOT_BYTES = 8 * 1024 * 1024


def account_scope(account_id):
    return LedgerScope(FinancialEnvironment.PAPER, "paper", account_id)


def opening_journal(path, request):
    scope = account_scope(request["account_id"])
    store = FinancialStore(path)
    postings, lots = [], []
    quote = declared_quote(request)
    cash = quote.quanta(Decimal(request["opening_cash"]))
    if cash:
        postings.extend(transfer(quote, cash, C.EQUITY_OPENING, C.ASSET_AVAILABLE))
    for scale, quantity in sorted(additional_opening_cash(request).items(), key=lambda row: row[0].asset):
        if quantity:
            postings.extend(transfer(scale, quantity, C.EQUITY_OPENING, C.ASSET_AVAILABLE))
    contracts = account_instruments(request)
    for row in sorted(request["opening_positions"], key=lambda item: item["symbol"]):
        base = base_scale(request, row["symbol"])
        quantity = base.quanta(Decimal(row["quantity"]))
        postings.extend(transfer(base, quantity, C.EQUITY_OPENING, C.ASSET_AVAILABLE))
        basis = contracts[row["symbol"]].quote if contracts else quote
        identity = LotIdentity("opening:" + row["symbol"], "declared-opening", "persistent-paper",
                               request["initialization_id"], base.asset, "paper:" + row["symbol"], basis.asset)
        lots.append(LotEvent(identity, LotMutation.OPEN, quantity, quantity, basis.quanta(Decimal(row["cost_basis_quote"]))))
    store.commit_transaction(AccountingTransaction(scope, "opening", "OPENING", tuple(postings),
        origin_frame_id=digest(request), lot_events=tuple(lots)), committed_at=instant(request["opened_at"]))
    reserved = treasury_reserve(request)
    if reserved:
        transaction = AccountingTransaction(scope, "treasury-opening", "TREASURY_RESERVE", transfer(
            quote, reserved, C.ASSET_AVAILABLE, C.RESERVATION_HOLD, destination_key=TREASURY_HOLD), origin_frame_id=digest(request))
        store.commit_transaction(ProposalAdmissionCommand(transaction, store.scope_sequence(scope)),
                                 committed_at=instant(request["opened_at"]))
    return store, scope


def capture_journal(store, scope, destination, *, retain_reconciliation=False):
    copy_sqlite_snapshot(store.path, destination)
    state = FinancialStore.scope_snapshot(destination, scope)
    if state.head != store.verify() or (state.reconciliation_breaks and not retain_reconciliation):
        raise ValueError("persistent paper snapshot failed canonical verification")
    raw = destination.read_bytes()
    if len(raw) > MAX_SNAPSHOT_BYTES:
        raise ValueError("persistent financial snapshot exceeds 128 MiB")
    metadata = ({"format": "SQLITE3_WITH_RECONCILIATION_V1", "reconciliation_breaks": state.reconciliation_breaks}
                if retain_reconciliation else {"format": "SQLITE3"})
    return {**metadata, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
            "scope": asdict(scope), "head": asdict(state.head), "base64": base64.b64encode(raw).decode("ascii")}


def restore_journal(artifact, account_id, destination):
    breaks = artifact.get("reconciliation_breaks", 0)
    paged = artifact["format"] == PAGE_FORMAT
    format_name = artifact.get("sqlite_format") if paged else artifact["format"]
    maximum = MAX_SNAPSHOT_BYTES if paged else LEGACY_MAX_SNAPSHOT_BYTES
    if (format_name not in ("SQLITE3", "SQLITE3_WITH_RECONCILIATION_V1")
            or type(breaks) is not int or not 0 <= breaks <= 1024
            or (format_name == "SQLITE3" and breaks)
            or (format_name == "SQLITE3_WITH_RECONCILIATION_V1" and "reconciliation_breaks" not in artifact)
            or artifact["scope"] != asdict(account_scope(account_id))
            or type(artifact["bytes"]) is not int or not 1 <= artifact["bytes"] <= maximum
            or (not paged and len(artifact["base64"]) > (maximum + 2) // 3 * 4)):
        raise ValueError("invalid persistent financial artifact scope or size")
    raw = snapshot_bytes(artifact) if paged else base64.b64decode(artifact["base64"], validate=True)
    if len(raw) != artifact["bytes"] or hashlib.sha256(raw).hexdigest() != artifact["sha256"]:
        raise ValueError("persistent financial snapshot identity mismatch")
    with destination.open("xb") as output:
        output.write(raw)
    state = FinancialStore.scope_snapshot(destination, account_scope(account_id))
    if asdict(state.head) != artifact["head"] or state.reconciliation_breaks != breaks:
        raise ValueError("persistent financial snapshot head or reconciliation mismatch")
    with closing(open_readonly_sqlite(destination)) as database:
        scopes = database.execute("SELECT DISTINCT environment,venue_id,account_id FROM ledger_transactions").fetchall()
    if scopes != [("paper", "paper", account_id)]:
        raise ValueError("persistent snapshot contains another financial account scope")
    return state


def require_history_prefix(path, heads):
    with closing(open_readonly_sqlite(path)) as database:
        for head in heads:
            row = database.execute("SELECT tx_sha256 FROM ledger_transactions WHERE seq=?", (head["seq"],)).fetchone()
            if row != (head["tx_sha256"],):
                raise ValueError("persistent financial snapshot lost or rewrote its canonical history prefix")


def account_projection(path, account_id):
    return AccountDigitalTwin(path, account_scope(account_id)).project()
