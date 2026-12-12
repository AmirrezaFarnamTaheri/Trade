"""Regression witnesses for shared persistence and repository ownership boundaries."""

import importlib.util
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from gym.adapters.candle_reader import open_readonly_market_db
from gym.adapters.persistence.financial_store import FinancialStore
from gym.domain.accounting.double_entry_ledger import FinancialEnvironment, LedgerScope
from gym.services.operator_timeline import timeline


def _seed(path, value):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE witness(value TEXT)")
        db.execute("INSERT INTO witness VALUES(?)", (value,))


@pytest.mark.parametrize("name", ["market#archive.db", "market%20archive.db"]
                         + (["market?mode=rw.db"] if os.name != "nt" else []))
def test_candle_reader_uses_literal_path_and_is_readonly(tmp_path, name):
    path = tmp_path / name
    _seed(path, "intended")
    with closing(open_readonly_market_db(path)) as db:
        assert db.execute("SELECT value FROM witness").fetchone() == ("intended",)
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            db.execute("DELETE FROM witness")
    assert list(tmp_path.iterdir()) == [path]


def test_timeline_uses_literal_root(tmp_path):
    root = tmp_path / "archive#research%20"
    root.mkdir()
    with closing(sqlite3.connect(root / "experiments.sqlite3")) as db, db:
        db.execute("CREATE TABLE events(seq INTEGER PRIMARY KEY, id, kind, body)")
        db.execute("INSERT INTO events VALUES(1,'id','RESULT',?)", (json.dumps({
            "recorded_at": "2026-12-10T00:00:00Z", "run_id": "literal-path"}),))
    before = {p.name: p.read_bytes() for p in root.iterdir()}
    report = timeline(root, sources={"experiments"})
    assert report["sources"] == {"experiments": 1}
    assert report["events"][0]["summary"] == "literal-path"
    assert {p.name: p.read_bytes() for p in root.iterdir()} == before


def test_work_estimator_uses_literal_root(tmp_path):
    from gym.services.research_process import work_estimate

    root = tmp_path / "archive#research%20"
    root.mkdir()
    with closing(sqlite3.connect(root / "market.db")) as db, db:
        db.execute("CREATE TABLE book_top(instrument_id, ts_avail)")
        db.execute("INSERT INTO book_top VALUES('wallex:BTCUSDT','2026-12-10T00:00:01Z')")
    assert work_estimate(root, {"symbol": "BTCUSDT", "from": "2026-12-10T00:00:00Z",
                                "to": "2026-12-11T00:00:00Z"}) == 1


def test_financial_read_does_not_recreate_missing_database(tmp_path):
    path = tmp_path / "ledger.sqlite3"
    store = FinancialStore(path)
    path.unlink()
    with pytest.raises(sqlite3.OperationalError):
        store.lots(LedgerScope(FinancialEnvironment.PAPER, "paper", "account"))
    assert not path.exists()


@pytest.mark.parametrize("version", [0, 1, 2, 3, 4, 999])
def test_financial_migration_refuses_foreign_file_without_touching_it(tmp_path, version):
    path = tmp_path / "foreign.sqlite3"
    _seed(path, "foreign")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(f"PRAGMA user_version={version}")
    before = path.read_bytes()
    with pytest.raises(ValueError, match="unsupported financial journal schema"):
        FinancialStore(path)
    assert path.read_bytes() == before
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA journal_mode").fetchone() == ("delete",)
        assert db.execute("SELECT value FROM witness").fetchone() == ("foreign",)


def _audit_module():
    path = Path(__file__).resolve().parents[2] / "scripts" / "audit_repository_structure.py"
    spec = importlib.util.spec_from_file_location("audit_repository_structure", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_structure_audit_finds_imports_in_executed_module_blocks():
    import ast

    module = _audit_module()
    tree = ast.parse("""
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from . import annotations_only
if enabled:
    from . import conditional
try:
    from . import optional
except ImportError:
    from . import fallback
class Owner:
    from . import class_level
    def method(self):
        from . import deferred
""")
    eager = module._dependencies(tree, "gym.services", eager=True)
    assert {"gym.services." + name for name in ("conditional", "optional", "fallback", "class_level")} <= eager
    assert "gym.services.deferred" not in eager
    assert "gym.services.annotations_only" not in eager


def test_structure_audit_counts_active_scripts_and_root_entrypoint():
    report = _audit_module().inventory()
    paths = {row["path"] for row in report["active_sources"]}
    assert {"gym-core/scripts/check.py", "tasks.ps1", "scripts/audit_repository_structure.py"} <= paths


@pytest.mark.parametrize("kind", ["external", "venue", "probe", "offline", "trial", "holdout"])
@pytest.mark.parametrize("version", [0, 1, 999])
def test_other_journal_initializers_refuse_foreign_files(tmp_path, kind, version):
    from gym.services.external_journal import ExternalJournal
    from gym.services.holdout_ledger import HoldoutLedger
    from gym.services.offline_review_journal import OfflineReviewJournal
    from gym.services.probe_budget import ProbeBudgetBook
    from gym.services.trial_ledger import TrialLedger
    from gym.services.venue_facts import VenueFactsJournal

    path = tmp_path / ("trial_ledger.sqlite3" if kind == "trial" else "foreign.sqlite3")
    _seed(path, "foreign")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(f"PRAGMA user_version={version}")
    before = path.read_bytes()
    factories = {"external": lambda: ExternalJournal(path), "venue": lambda: VenueFactsJournal(path),
                 "probe": lambda: ProbeBudgetBook(path, total_loss_limit="10", quote_asset="USDT"),
                 "offline": lambda: OfflineReviewJournal(path), "trial": lambda: TrialLedger(tmp_path),
                 "holdout": lambda: HoldoutLedger(path)}
    with pytest.raises(ValueError):
        factories[kind]()
    assert path.read_bytes() == before
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA journal_mode").fetchone() == ("delete",)
        assert db.execute("SELECT value FROM witness").fetchone() == ("foreign",)


def test_financial_write_does_not_recreate_missing_database(tmp_path):
    from datetime import UTC, datetime

    from gym.domain.accounting.double_entry_ledger import (
        AccountClass,
        AccountingTransaction,
        transfer,
    )
    from gym.domain.instruments.quanta import AssetScaleSpec

    path = tmp_path / "ledger.sqlite3"
    store = FinancialStore(path)
    path.unlink()
    scope = LedgerScope(FinancialEnvironment.PAPER, "paper", "account")
    tx = AccountingTransaction(scope, "opening", "OPENING", transfer(
        AssetScaleSpec("USDT", 0), 10, AccountClass.EQUITY_OPENING, AccountClass.ASSET_AVAILABLE))
    with pytest.raises(sqlite3.OperationalError):
        store.commit_transaction(tx, committed_at=datetime(2026, 12, 10, tzinfo=UTC))
    assert not path.exists()


def test_legacy_journal_reader_keeps_original_parse_contract(tmp_path):
    from gym.adapters.snapshot_io import read_legacy_jsonl

    path = tmp_path / 'legacy.jsonl'
    assert read_legacy_jsonl(path) == []
    path.write_text('{"slot":1}\n\n[2]\n{"slot":3}', encoding='utf-8')
    assert read_legacy_jsonl(path) == [{"slot": 1}, [2], {"slot": 3}]
    path.write_text('{"slot":1}\n{torn\n{"slot":3}', encoding='utf-8')
    with pytest.raises(json.JSONDecodeError):
        read_legacy_jsonl(path)


def test_shared_snapshot_copies_committed_wal_frames(tmp_path):
    from gym.adapters.sqlite_access import copy_sqlite_snapshot, open_readonly_sqlite

    source = tmp_path / 'source#%20.sqlite3'
    destination = tmp_path / 'copied#%20.sqlite3'
    with closing(sqlite3.connect(source)) as writer:
        writer.execute('PRAGMA journal_mode=WAL')
        writer.execute('PRAGMA wal_autocheckpoint=0')
        writer.execute('CREATE TABLE witness(value INTEGER)')
        writer.execute('INSERT INTO witness VALUES(1)')
        writer.commit()
        copy_sqlite_snapshot(source, destination)
        with closing(open_readonly_sqlite(destination)) as copied:
            assert copied.execute('SELECT value FROM witness').fetchall() == [(1,)]
        writer.execute('INSERT INTO witness VALUES(2)')
        writer.commit()
        with closing(open_readonly_sqlite(source)) as reader:
            assert reader.execute('SELECT value FROM witness').fetchall() == [(1,), (2,)]
        with closing(open_readonly_sqlite(destination)) as copied:
            assert copied.execute('SELECT value FROM witness').fetchall() == [(1,)]


def test_shared_intent_capture_enforces_exact_limit():
    from gym.services.autonomous_paper_results import capture_intent

    intents = list(range(4095))
    capture_intent(intents, 'last')
    assert len(intents) == 4096
    with pytest.raises(ValueError, match='exceeds 4096'):
        capture_intent(intents, 'excess')
    assert intents[-1] == 'last'


@pytest.mark.parametrize('version', [1, 2, 3])
def test_financial_legacy_schema_upgrades_and_preserves_opening(tmp_path, version):
    from datetime import UTC, datetime

    from gym.adapters.persistence.store_schema import (
        _IMMUTABLE,
        _LOT_SCHEMA,
        _SCHEMA,
        _lock_evidence_rows,
    )
    from gym.adapters.sqlite_migrations import execute_schema
    from gym.domain.accounting.double_entry_ledger import (
        AccountClass,
        AccountingTransaction,
        LedgerAccount,
        transfer,
    )
    from gym.domain.instruments.quanta import AssetScaleSpec

    path = tmp_path / 'legacy.sqlite3'
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        execute_schema(db, _SCHEMA)
        for table in _IMMUTABLE:
            _lock_evidence_rows(db, table)
        if version >= 2:
            execute_schema(db, _LOT_SCHEMA)
        db.execute(f'PRAGMA user_version={version}')
    scope = LedgerScope(FinancialEnvironment.PAPER, 'paper', 'account')
    scale = AssetScaleSpec('USDT', 0)
    store = FinancialStore(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute('PRAGMA user_version').fetchone() == (4,)
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []
    tx = AccountingTransaction(scope, 'opening', 'OPENING', transfer(
        scale, 10, AccountClass.EQUITY_OPENING, AccountClass.ASSET_AVAILABLE))
    receipt = store.commit_transaction(tx, committed_at=datetime(2026, 12, 10, tzinfo=UTC))
    # Exercise a supported legacy transaction-table migration with real committed postings.
    # Versions 1 and 2 above deliberately start from empty legacy layouts.
    if version == 3:
        with closing(sqlite3.connect(path)) as db, db:
            db.execute('DROP INDEX idx_ledger_order_history')
            db.execute('PRAGMA user_version=3')
        store = FinancialStore(path)
        assert store.verify() == receipt
    assert store.balance(scope, LedgerAccount(scale, AccountClass.ASSET_AVAILABLE)) == 10


def test_structure_audit_keeps_short_substantive_duplicate_candidates():
    import ast
    from collections import defaultdict

    module = _audit_module()
    body = ast.parse('''
def read(path):
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as lines:
        return [json.loads(line) for line in lines if line.strip()]
''')
    long, short = defaultdict(list), defaultdict(list)
    module._function_candidates(body, 'one.py', long, short)
    module._function_candidates(body, 'two.py', long, short)
    assert not long
    assert len(short) == 1
    assert {row['path'] for row in next(iter(short.values()))} == {'one.py', 'two.py'}


@pytest.mark.parametrize('terminal', ['CLOSE', 'CLOSED', 'ERROR'])
def test_shared_socket_reader_yields_only_text_and_stops_on_terminal(terminal):
    import asyncio
    from types import SimpleNamespace

    from aiohttp import WSMsgType

    from gym.services.ws_batches import receive_text_messages

    class Socket:
        def __init__(self):
            self.messages = iter([SimpleNamespace(type=WSMsgType.BINARY, data=b'ignored'),
                                  SimpleNamespace(type=WSMsgType.TEXT, data='first'),
                                  SimpleNamespace(type=WSMsgType[terminal], data=None),
                                  SimpleNamespace(type=WSMsgType.TEXT, data='must not read')])

        async def receive(self):
            return next(self.messages)

    async def consume():
        socket = Socket()
        assert [msg.data async for msg in receive_text_messages(socket, timeout=1)] == ['first']
        assert next(socket.messages).data == 'must not read'

    asyncio.run(consume())


def test_shared_socket_reader_propagates_timeout():
    import asyncio

    from gym.services.ws_batches import receive_text_messages

    class Socket:
        async def receive(self):
            await asyncio.Event().wait()

    async def consume():
        with pytest.raises(TimeoutError):
            await anext(receive_text_messages(Socket(), timeout=0))

    asyncio.run(consume())
