"""Verified canonical financial snapshots for atomic local paper account revisions."""

import base64
import hashlib
import sqlite3
from contextlib import closing
from dataclasses import asdict
from decimal import Decimal

from ..adapters.persistence.financial_store import (
    FinancialStore,
    ProposalAdmissionCommand,
)
from ..domain.accounting.double_entry_ledger import AccountClass as C
from ..domain.accounting.double_entry_ledger import (
    AccountingTransaction,
    FinancialEnvironment,
    LedgerScope,
    transfer,
)
from ..domain.accounting.lot_projection import LotEvent, LotIdentity, LotMutation
from ..domain.decision_workflow import BASE_EXPONENT, QUOTE
from ..domain.instruments.quanta import AssetScaleSpec
from ..domain.market_models import instant
from ..domain.persistent_paper import TREASURY_HOLD, treasury_reserve
from ..domain.strategy import digest
from .trading.account_twin import AccountDigitalTwin

MAX_SNAPSHOT_BYTES = 8 * 1024 * 1024


def account_scope(account_id):
    return LedgerScope(FinancialEnvironment.PAPER, "paper", account_id)


def opening_journal(path, request):
    scope = account_scope(request["account_id"])
    store = FinancialStore(path)
    postings, lots = [], []
    cash = QUOTE.quanta(Decimal(request["opening_cash"]))
    if cash:
        postings.extend(transfer(QUOTE, cash, C.EQUITY_OPENING, C.ASSET_AVAILABLE))
    for row in sorted(request["opening_positions"], key=lambda item: item["symbol"]):
        base = AssetScaleSpec(row["symbol"][:-4], BASE_EXPONENT)
        quantity = base.quanta(Decimal(row["quantity"]))
        postings.extend(transfer(base, quantity, C.EQUITY_OPENING, C.ASSET_AVAILABLE))
        identity = LotIdentity("opening:" + row["symbol"], "declared-opening", "persistent-paper",
                               request["initialization_id"], base.asset, "paper:" + row["symbol"], "USDT")
        lots.append(LotEvent(identity, LotMutation.OPEN, quantity, quantity, QUOTE.quanta(Decimal(row["cost_basis_quote"]))))
    store.commit_transaction(AccountingTransaction(scope, "opening", "OPENING", tuple(postings),
        origin_frame_id=digest(request), lot_events=tuple(lots)), committed_at=instant(request["opened_at"]))
    reserved = treasury_reserve(request)
    if reserved:
        transaction = AccountingTransaction(scope, "treasury-opening", "TREASURY_RESERVE", transfer(
            QUOTE, reserved, C.ASSET_AVAILABLE, C.RESERVATION_HOLD, destination_key=TREASURY_HOLD), origin_frame_id=digest(request))
        store.commit_transaction(ProposalAdmissionCommand(transaction, store.scope_sequence(scope)),
                                 committed_at=instant(request["opened_at"]))
    return store, scope


def capture_journal(store, scope, destination):
    with closing(sqlite3.connect(store.path)) as source, closing(sqlite3.connect(destination)) as copied:
        source.backup(copied)
    state = FinancialStore.scope_snapshot(destination, scope)
    if state.head != store.verify() or state.reconciliation_breaks:
        raise ValueError("persistent paper snapshot failed canonical verification")
    raw = destination.read_bytes()
    if len(raw) > MAX_SNAPSHOT_BYTES:
        raise ValueError("persistent financial snapshot exceeds eight MiB")
    return {"format": "SQLITE3", "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
            "scope": asdict(scope), "head": asdict(state.head), "base64": base64.b64encode(raw).decode("ascii")}


def restore_journal(artifact, account_id, destination):
    if (artifact["format"] != "SQLITE3" or artifact["scope"] != asdict(account_scope(account_id))
            or type(artifact["bytes"]) is not int or not 1 <= artifact["bytes"] <= MAX_SNAPSHOT_BYTES
            or len(artifact["base64"]) > (MAX_SNAPSHOT_BYTES + 2) // 3 * 4):
        raise ValueError("invalid persistent financial artifact scope or size")
    raw = base64.b64decode(artifact["base64"], validate=True)
    if len(raw) != artifact["bytes"] or hashlib.sha256(raw).hexdigest() != artifact["sha256"]:
        raise ValueError("persistent financial snapshot identity mismatch")
    with destination.open("xb") as output:
        output.write(raw)
    state = FinancialStore.scope_snapshot(destination, account_scope(account_id))
    if asdict(state.head) != artifact["head"] or state.reconciliation_breaks:
        raise ValueError("persistent financial snapshot head or reconciliation mismatch")
    with closing(sqlite3.connect(destination)) as database:
        scopes = database.execute("SELECT DISTINCT environment,venue_id,account_id FROM ledger_transactions").fetchall()
    if scopes != [("paper", "paper", account_id)]:
        raise ValueError("persistent snapshot contains another financial account scope")
    return state


def require_history_prefix(path, heads):
    with closing(sqlite3.connect(path)) as database:
        for head in heads:
            row = database.execute("SELECT tx_sha256 FROM ledger_transactions WHERE seq=?", (head["seq"],)).fetchone()
            if row != (head["tx_sha256"],):
                raise ValueError("persistent financial snapshot lost or rewrote its canonical history prefix")


def account_projection(path, account_id):
    return AccountDigitalTwin(path, account_scope(account_id)).project()
