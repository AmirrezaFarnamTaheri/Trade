"""Import-order and explicit-dependency regressions for ARCH-03 / R12."""

import ast
import json
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

import pytest

SOURCE = Path(__file__).resolve().parents[1] / "src"
REVERSE_OWNERS = (
    "services/collector_catalog.py",
    "services/collector_streams.py",
    "adapters/segments.py",
    "adapters/persistence/store_replay.py",
    "services/portfolio_replay/replay_helpers.py",
    "services/forward/champion_forward_scorer.py",
    "commands/account_maintenance.py",
)


def _fresh(code, *args):
    # -I avoids inheriting an editable install or the parent process's imports.
    prefix = f"import sys; sys.path.insert(0, {str(SOURCE)!r})\n"
    result = subprocess.run([sys.executable, "-I", "-c", prefix + dedent(code), *map(str, args)],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    return result


def test_catalog_helpers_work_without_importing_the_collector_facade():
    _fresh('''
        import asyncio
        from gym.services.collector_catalog import RestRate, parse_asset_count, select_universe
        assert "gym.services.collector" not in sys.modules
        assert parse_asset_count("2") == 2 and parse_asset_count("all") is None
        rows = [{"symbol": "BTCUSDT", "base_asset": "BTC", "quote_asset": "USDT",
                 "is_spot": True, "quote_volume_24h": "123"}]
        symbols, evidence = select_universe(rows, 1)
        assert symbols == ["BTCUSDT"] and evidence["websocket_shards"] == 1
        async def check():
            rate = RestRate(monotonic=lambda: 17.)
            await rate.wait()
            assert rate.next == 17.25
        asyncio.run(check())
        assert "gym.services.collector" not in sys.modules
    ''')


def test_reference_normalization_has_a_direct_adapter_owner():
    _fresh('''
        import json
        from datetime import UTC, datetime
        from gym.services.collector_streams import _normalize_bybit_reference
        at = datetime(2026, 12, 8, tzinfo=UTC)
        payload = {"retCode": 0, "time": int(at.timestamp()) * 1000,
                   "result": {"category": "spot", "list": [
                       {"symbol": "BTCUSDT", "bid1Price": "99", "ask1Price": "101"}]}}
        rows = _normalize_bybit_reference(json.dumps(payload), "spot", at)
        assert rows[0]["mid"] == "100" and datetime.fromisoformat(rows[0]["ts_avail"]) == at
        assert "gym.services.collector" not in sys.modules
    ''')


def test_segments_can_forecast_with_a_narrow_manifest_store_without_the_facade(tmp_path):
    _fresh('''
        import sqlite3
        from datetime import UTC, datetime
        from pathlib import Path
        from types import SimpleNamespace
        from gym.adapters.segments import SegmentWriter, storage_forecast
        db = SimpleNamespace(c=sqlite3.connect(":memory:"))
        db.c.execute("CREATE TABLE segments(bytes INTEGER,closed_at TEXT)")
        at = datetime(2026, 12, 8, tzinfo=UTC)
        result = storage_forecast(db, Path(sys.argv[1]), at, floor_bytes=123)
        assert result["floor_bytes"] == 123 and result["hours_to_floor"] is None
        assert SegmentWriter(Path(sys.argv[1]), db)._minimum_free_bytes() == 5 * 1024**3
        assert "gym.adapters.store" not in sys.modules
        db.c.close()
    ''', tmp_path)


def test_financial_replay_persistence_hook_imports_its_leaf_owner():
    _fresh('''
        from types import SimpleNamespace
        from gym.adapters.persistence.store_replay import _FinancialReplayMixin
        calls = []
        db = SimpleNamespace(executemany=lambda sql, rows: calls.append((sql, rows)))
        _FinancialReplayMixin._persist_lots(db, ("paper", "venue", "account"), 1, (), {})
        assert len(calls) == 2 and all(rows == [] for _, rows in calls)
        assert "ledger_lot_events" in calls[0][0] and "thesis_lots_projection" in calls[1][0]
        assert "gym.adapters.persistence.financial_store" not in sys.modules
    ''')


def test_portfolio_budget_is_explicit_without_a_reverse_facade_lookup():
    _fresh('''
        from datetime import UTC, datetime, timedelta
        from types import SimpleNamespace
        from gym.services.portfolio_replay.replay_helpers import _check_fx_budget
        limits = []
        def execute(sql, params):
            limits.append(params[-1])
            return SimpleNamespace(fetchone=lambda: (11,))
        portal = SimpleNamespace(db=SimpleNamespace(c=SimpleNamespace(execute=execute)),
                                 instrument_key=lambda symbol: "wallex:" + symbol)
        at = datetime(2026, 12, 8, tzinfo=UTC)
        try:
            _check_fx_budget(portal, "USDTTMN", at, at + timedelta(hours=1), "test", observation_limit=10)
        except ValueError as error:
            assert "budget exceeded" in str(error)
        else:
            raise AssertionError("over-budget request accepted")
        _check_fx_budget(portal, "USDTTMN", at, at + timedelta(hours=1), "test", observation_limit=11)
        assert limits == [11, 12]
        assert "gym.services.portfolio" not in sys.modules
    ''')


def test_direct_account_command_uses_an_injected_clock_without_maintenance_import(tmp_path):
    result = _fresh('''
        from datetime import UTC, datetime
        from pathlib import Path
        from types import SimpleNamespace
        from gym.adapters.store import MarketDB
        from gym.commands.account_maintenance import market_paper_terms_cmd
        path = Path(sys.argv[1]) / "market.db"
        db = MarketDB(path)
        db.c.close()
        at = datetime(2026, 12, 8, tzinfo=UTC)
        args = SimpleNamespace(market_db=path, symbol="BTCUSDT", base="BTC:3", quote="USDT:2",
                               account_tier="paper-tier", denomination_epoch="epoch-1",
                               market_status="ACTIVE", fee_level="level-1", fee_mode="quote")
        assert market_paper_terms_cmd(args, clock=lambda: at) == 0
        assert "gym.commands.maintenance" not in sys.modules
    ''', tmp_path)
    receipt = json.loads(result.stdout)
    assert receipt["known_from"] == "2026-12-08T00:00:00.000000Z"
    assert receipt["funded_authority"] is False


@pytest.mark.parametrize("relative", REVERSE_OWNERS)
def test_audited_helpers_do_not_reintroduce_dynamic_facade_lookups(relative):
    tree = ast.parse((SOURCE / "gym" / relative).read_text())
    assert not any(isinstance(node, ast.Attribute) and node.attr == "modules"
                   and isinstance(node.value, ast.Name) and node.value.id == "sys"
                   for node in ast.walk(tree)), relative


def test_collector_explicit_clock_overrides_the_compatibility_clock(tmp_path, monkeypatch):
    import asyncio
    from datetime import UTC, datetime, timedelta
    from decimal import Decimal

    from gym.adapters.store import MarketDB, SegmentWriter
    from gym.services import collector as facade

    at = datetime(2026, 12, 8, tzinfo=UTC)
    db = MarketDB(tmp_path / "market.db")
    writer = SegmentWriter(tmp_path / "raw", db)
    collector = facade.Collector(db, writer, ["BTCUSDT"], clock=lambda: at, monotonic=lambda: 17.)
    monkeypatch.setattr(facade, "now_utc", lambda: at + timedelta(days=1))
    try:
        collector.on_depth("BTCUSDT", "bid", [(Decimal(99), Decimal(1))], at, "test:bid")
        collector.on_depth("BTCUSDT", "ask", [(Decimal(101), Decimal(1))], at, "test:ask")
        asyncio.run(collector.publish_tick())
        published = db.c.execute("SELECT through FROM collector_publication").fetchone()[0]
        assert datetime.fromisoformat(published) == at
        asyncio.run(collector.rest_rate.wait())
        assert collector.rest_rate.next == 17.25
    finally:
        writer.close()
        db.c.close()
