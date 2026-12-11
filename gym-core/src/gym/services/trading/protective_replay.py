"""Replay the protective scheduler on a verified, disposable copy of a simulated journal."""

import sqlite3
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from ...adapters.persistence.financial_store import FinancialStore
from ...adapters.sqlite_access import open_readonly_sqlite
from ...domain.market_models import decimal, fields, instant
from ...domain.model import BookTop
from ...domain.strategy import digest
from .scheduler import DEADLINE_TICK_NS, PositionBarrierScheduler
from .workflow_oms import WorkflowOMS


def _decode_books(scope, request, start, end):
    books = request["books"]
    if type(books) is not list or len(books) > 2048:
        raise ValueError("protective replay accepts up to 2048 ordered book observations")
    prior = start
    for row in books:
        fields(row, "known_at instrument_id bid ask bid_qty ask_qty")
        at, instrument = instant(row["known_at"]), row["instrument_id"]
        if not prior <= at <= end:
            raise ValueError("book observations must be chronological and inside the replay window")
        if not isinstance(instrument, str) or not instrument.startswith(scope.venue_id + ":") or not instrument.partition(":")[2]:
            raise ValueError("book observation venue must match the simulated journal scope")
        symbol = instrument.partition(":")[2]
        yield at, instrument, BookTop(
            symbol, at, decimal(row["bid"], "bid", positive=True), decimal(row["ask"], "ask", positive=True),
            decimal(row["bid_qty"], "bid quantity"), decimal(row["ask_qty"], "ask quantity"), frozenset(),
        )
        prior = at


def _advance(scheduler, at):
    while (due := scheduler.next_deadline()) is not None and due <= at:
        yield from scheduler.on_timer(due)


def replay_protection(journal, scope, request):
    fields(request, "from to books")
    start, end = instant(request["from"]), instant(request["to"])
    if start >= end:
        raise ValueError("protective replay window must be positive")
    books = tuple(_decode_books(scope, request, start, end))
    if journal.is_symlink() or not journal.is_file():
        raise ValueError("protective replay requires an existing simulated journal")
    with TemporaryDirectory(prefix="tradinggym-protection-") as tmp:
        copy = Path(tmp) / "financial.sqlite3"
        with closing(open_readonly_sqlite(journal)) as source, \
                closing(sqlite3.connect(copy)) as target:
            source.backup(target)
        initial = FinancialStore.scope_snapshot(copy, scope)
        if initial.scope_seq == 0:
            raise ValueError("protective replay requires a populated simulated account scope")
        store = FinancialStore(copy)
        scheduler = PositionBarrierScheduler(WorkflowOMS(store, scope), start_at=start)
        actions = []
        for at, instrument, book in books:
            actions.extend(_advance(scheduler, at))
            actions.extend(scheduler.on_book(instrument, book, at=at))
        actions.extend(_advance(scheduler, end))
        final = store.verify()
    return {
        "schema": "protective-workflow-replay/1", "status": "VERIFIED", "funded_authority": False,
        "input_authority": "SUPPLIED_BOOK_SCENARIO", "deadline_tick_ms": DEADLINE_TICK_NS // 1_000_000,
        "request_sha256": digest(request), "initial_head": asdict(initial.head), "final_head": asdict(final),
        "actions": [{"status": row.status, "trigger": row.trigger.body()} for row in actions],
    }
