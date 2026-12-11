"""Supervised paper jobs pause, resume and restart at their committed clock."""
import asyncio
import sqlite3
from datetime import timedelta

import pytest

from gym.commands import research as research_runner
from gym.domain.model import iso
from gym.services.research_ledger import ResearchLedger
from tests.support import START, market_db, quote_history


def prepared_job(root):
    db = market_db(root, quote_history())
    db.c.close()
    with ResearchLedger(root / "research.sqlite3") as ledger:
        hypothesis = ledger.register({"symbol": "BTCUSDT", "strategy": "ema-trend",
                                      "params": {"fast": 2, "slow": 3}})
        return ledger.schedule({"hypothesis_id": hypothesis["hypothesis_id"], "every_seconds": 3600,
                                "lookback_seconds": 3600, "first_at": iso(START + timedelta(hours=1)),
                                "resolution": "1min", "cash": "1000", "fee_rate": "0.001"})["job_id"]


def test_runner_pause_resume_and_restart_preserve_committed_clock(tmp_path, monkeypatch):
    job = prepared_job(tmp_path)
    original = research_runner.calculate
    stop = asyncio.Event()

    async def one_tick(root, action, **kwargs):
        result = await original(root, action, **kwargs)
        stop.set()
        return result

    monkeypatch.setattr(research_runner, "calculate", one_tick)

    def run_at(at):
        stop.clear()
        monkeypatch.setattr(research_runner, "now_utc", lambda: at)
        return asyncio.run(research_runner.watch(tmp_path, stop=stop))

    first = run_at(START + timedelta(hours=1))
    assert first["state"] == "STOPPED" and first["ticks"] == first["completed"] == 1
    with ResearchLedger(tmp_path / "research.sqlite3") as ledger:
        assert ledger.pause(job)["enabled"] is False
    assert run_at(START + timedelta(hours=2))["completed"] == 0
    with ResearchLedger(tmp_path / "research.sqlite3") as ledger:
        assert ledger.resume(job)["enabled"] is True
        assert ledger.overview()["jobs"][0]["next_at"] == iso(START + timedelta(hours=2))
    assert run_at(START + timedelta(hours=2))["completed"] == 1
    assert run_at(START + timedelta(hours=2))["completed"] == 0
    with ResearchLedger(tmp_path / "research.sqlite3") as ledger:
        assert ledger.conn.execute("SELECT count(*) FROM reports").fetchone()[0] == 2
        assert ledger.overview()["jobs"][0]["next_at"] == iso(START + timedelta(hours=3))


def test_stop_wakes_idle_poll_and_can_be_repeated(tmp_path, monkeypatch):
    prepared_job(tmp_path)
    monkeypatch.setattr(research_runner, "now_utc", lambda: START)

    async def scenario():
        stop, tick_finished = asyncio.Event(), asyncio.Event()
        calculate = research_runner.calculate
        async def first_tick(*args,**kwargs):
            try:
                return await calculate(*args,**kwargs)
            finally:
                tick_finished.set()
        monkeypatch.setattr(research_runner,"calculate",first_tick)
        task = asyncio.create_task(research_runner.watch(tmp_path, poll_seconds=60, stop=stop))
        # Measure idle-stop latency after the actual worker tick, not interpreter startup under load.
        await asyncio.wait_for(tick_finished.wait(),130)
        stop.set()
        stop.set()
        result = await asyncio.wait_for(task, 5)
        assert result["ticks"] == 1 and result["completed"] == result["failed"] == 0, result
        assert (await research_runner.watch(tmp_path, stop=stop))["ticks"] == 0

    asyncio.run(scenario())


def test_cancellation_stops_foreground_loop_cleanly(tmp_path, monkeypatch):
    prepared_job(tmp_path)
    monkeypatch.setattr(research_runner, "now_utc", lambda: START)

    async def scenario():
        task = asyncio.create_task(research_runner.watch(tmp_path, poll_seconds=60))
        await asyncio.sleep(0)
        task.cancel()
        result = await task
        assert result["state"] == "STOPPED" and result["reason"] == "Operator interrupted"

    asyncio.run(scenario())


def test_runner_never_creates_missing_market_data(tmp_path):
    with pytest.raises(sqlite3.OperationalError):
        asyncio.run(research_runner.watch(tmp_path))
    assert list(tmp_path.iterdir()) == []


def test_invalid_market_schema_stops_before_claiming_or_advancing_job(tmp_path, monkeypatch):
    prepared_job(tmp_path)
    monkeypatch.setattr(research_runner, "now_utc", lambda: START + timedelta(hours=1))

    with sqlite3.connect(tmp_path / "market.db") as broken:
        broken.execute("DROP TABLE book_top")
    result = asyncio.run(research_runner.watch(tmp_path))
    assert result["state"] == "STOPPED" and result["process_terminated"]
    assert result["operation_may_have_committed"] and not result["automatic_retry_allowed"]
    with ResearchLedger(tmp_path / "research.sqlite3") as ledger:
        overview = ledger.overview()
        assert overview["jobs"][0]["next_at"] == iso(START + timedelta(hours=1))
        assert overview["jobs"][0]["last_report"] is None
        assert overview["alerts"] == []


def test_unexpected_replay_failure_retains_claim_and_recovers_after_expiry(tmp_path, monkeypatch):
    from gym.adapters.store import MarketDB
    from gym.services import research_ledger

    job = prepared_job(tmp_path)
    due = START + timedelta(hours=1)
    db = MarketDB(tmp_path / "market.db", readonly=True)
    try:
        def interrupted(*args, **kwargs):
            raise RuntimeError("replay interrupted after claim")

        with monkeypatch.context() as fault, ResearchLedger(tmp_path / "research.sqlite3") as ledger:
            fault.setattr(research_ledger, "_scheduled_replay", interrupted)
            with pytest.raises(RuntimeError, match="after claim"):
                ledger.run_due(db, iso(due))
        with ResearchLedger(tmp_path / "research.sqlite3") as ledger:
            overview = ledger.overview()
            row = overview["jobs"][0]
            assert row["id"] == job and row["next_at"] == iso(due)
            assert row["last_report"]["status"] == "RUNNING"
            assert [alert["kind"] for alert in overview["alerts"]] == ["RESEARCH_STARTED"]
            expiry = due + research_ledger.ABANDONED_AFTER
            assert not ledger.run_due(db, iso(expiry - timedelta(seconds=1)))["completed"]
            result = ledger.run_due(db, iso(expiry))
            assert len(result["completed"]) == 1
            assert ledger.overview()["jobs"][0]["next_at"] == iso(due + timedelta(hours=1))
            assert not ledger.run_due(db, iso(expiry))["completed"]
    finally:
        db.c.close()


@pytest.mark.parametrize("poll", [0, -1, True, float("nan"), float("inf"), 61, "5"])
def test_poll_interval_is_bounded(tmp_path, poll):
    with pytest.raises(ValueError, match="poll"):
        asyncio.run(research_runner.watch(tmp_path, poll_seconds=poll))


def test_resume_rejects_unknown_job(tmp_path):
    with ResearchLedger(tmp_path / "research.sqlite3") as ledger:
        with pytest.raises(ValueError, match="unknown"):
            ledger.resume("missing")
