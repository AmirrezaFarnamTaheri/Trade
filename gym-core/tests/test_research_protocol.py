"""Preregistration cannot be retuned/retried and outcome memory cannot travel backwards."""
import json
from datetime import timedelta

import pytest

from gym.adapters.run_store import save_run
from gym.cli import main
from gym.services.paper import paper
from gym.services.research_actions import review_runs
from gym.services.research_protocol import ResearchProtocol
from gym.services.research_receipts import ReceiptState, read_receipt
from gym.services.trial_ledger import TrialLedger
from tests.support import START, market_db, quote_history


def request():
    return {"symbol": "BTCUSDT", "strategy": "ema-trend", "params": {"fast": 2, "slow": 3},
            "selection_end": (START - timedelta(minutes=10)).isoformat(), "test_from": START.isoformat(),
            "test_to": (START + timedelta(minutes=29)).isoformat(), "resolution": "1min", "cash": "1000", "fee_rate": "0.002"}


@pytest.mark.parametrize("after_attempt", [False, True])
def test_consume_recovers_interrupted_registration(tmp_path, monkeypatch, after_attempt):
    def interrupt(*args, **kwargs):
        raise RuntimeError("interrupted registration")

    before_window = START - timedelta(minutes=5)
    with monkeypatch.context() as patch:
        if after_attempt:
            patch.setattr("gym.services.research_protocol.finalize_registration", interrupt)
        else:
            patch.setattr(TrialLedger, "record", interrupt)
        with ResearchProtocol(tmp_path, clock=lambda: before_window) as protocol:
            with pytest.raises(RuntimeError, match="interrupted registration"):
                protocol.register(request())
            key, = protocol.conn.execute("SELECT id FROM evaluations").fetchone()

    assert read_receipt(tmp_path, key).state is ReceiptState.PENDING
    with TrialLedger(tmp_path) as ledger:
        assert ledger.conn.execute("SELECT COUNT(*) FROM trial_attempts").fetchone() == (int(after_attempt),)

    db = market_db(tmp_path, quote_history(n=180))
    try:
        with ResearchProtocol(tmp_path, clock=lambda: START + timedelta(hours=1)) as protocol:
            assert protocol.consume(key, db)["state"] == "EVALUATED"
    finally:
        db.c.close()
    assert read_receipt(tmp_path, key).state is ReceiptState.FINALIZED
    with TrialLedger(tmp_path) as ledger:
        assert ledger.conn.execute("SELECT attempt_id FROM trial_attempts").fetchall() == [(key,)]


def test_frozen_consume_once_protocol_persists_success_and_rejects_overlap(tmp_path):
    db = market_db(tmp_path, quote_history(n=180))
    clock = {"at": START - timedelta(minutes=5)}
    try:
        with ResearchProtocol(tmp_path, clock=lambda: clock["at"]) as ledger:
            registered = ledger.register(request())
            key = registered["evaluation_id"]
            assert ledger.register(request()) == registered
            with pytest.raises(ValueError, match="overlaps"):
                ledger.register({**request(), "params": {"fast": 3, "slow": 5}})
            with pytest.raises(ValueError, match="not complete"):
                ledger.consume(key, db)
            assert ledger.evaluation(key)["state"] == "REGISTERED"
            clock["at"] = START + timedelta(hours=1)
            result = ledger.consume(key, db)
            assert result["state"] == "EVALUATED" and not result["independent_final_evidence"]
            assert (tmp_path / "runs" / (result["result"]["run_id"] + ".json")).is_file()
            with pytest.raises(ValueError, match="consumed"):
                ledger.consume(key, db)
        with ResearchProtocol(tmp_path) as reopened:
            assert reopened.evaluation(key) == result
    finally:
        db.c.close()


def test_registration_budget_serializes_concurrent_writers_and_retains_supersession(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    def clock():
        return START - timedelta(minutes=5)

    with ResearchProtocol(tmp_path, clock=clock) as ledger:
        original = ledger.register(request())["evaluation_id"]
    ready = Barrier(2, timeout=10)

    def register(symbol):
        with ResearchProtocol(tmp_path, clock=clock) as ledger:
            ready.wait()
            try:
                return ledger.register({**request(), "symbol": symbol})["evaluation_id"]
            except ValueError as error:
                assert "trial budget full" in str(error)
                return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(key is not None for key in pool.map(register, ("ETHUSDT", "SOLUSDT"))) == 1
    with ResearchProtocol(tmp_path, clock=clock) as ledger:
        replacement = ledger.register({**request(), "symbol": "ADAUSDT", "supersedes": original})
        assert ledger.evaluation(original)["result"]["superseded_by"] == replacement["evaluation_id"]
        assert ledger.evaluation(original)["result"]["verdict"] == "ABORTED"
        assert ledger.register({**request(), "symbol": "ADAUSDT", "supersedes": original}) == replacement


def test_protocol_and_comparison_share_forward_budget(tmp_path):
    from gym.services.evidence import trials
    from gym.services.experiment_registry import ExperimentRegistry
    from gym.services.prospective_comparisons import register_comparison
    from gym.services.trial_governance import PACKAGED_OPEN_FORWARD

    assert sorted(PACKAGED_OPEN_FORWARD) == sorted((r["id"], r["registered"]) for r in trials() if r["verdict"] == "OPEN")
    now = START - timedelta(minutes=5)
    comparison = {k: v for k, v in request().items() if k not in ("strategy", "params")}
    comparison["candidates"] = [{"strategy": "ema-trend", "params": {"fast": f, "slow": 5}} for f in (2, 3)]
    with ExperimentRegistry(tmp_path, store="demo") as registry, ResearchProtocol(tmp_path, store="demo", clock=lambda: now) as protocol:
        register_comparison(registry, comparison, now=now)
        protocol.register(request())
        with pytest.raises(ValueError, match="trial budget full"):
            register_comparison(registry, {**comparison, "symbol": "ETHUSDT"}, now=now)
        with pytest.raises(ValueError, match="trial budget full"):
            protocol.register({**request(), "symbol": "ETHUSDT"})

    # Long-horizon background forward monitors are tracked separately so they do not lock out the two active live seats,
    # while a third active live hypothesis still fails closed against the 2-trial active cap.
    later = now + timedelta(days=30)
    future = {name: (later + timedelta(minutes=n)).isoformat() for name, n in
              (("selection_end", -5), ("test_from", 5), ("test_to", 30))}
    with ExperimentRegistry(tmp_path, store="live") as registry, ResearchProtocol(tmp_path, clock=lambda: later) as protocol:
        register_comparison(registry, {**comparison, **future}, now=later)
        protocol.register({**request(), **future})
        with pytest.raises(ValueError, match="trial budget full"):
            protocol.register({**request(), **future, "symbol": "ETHUSDT"})


def test_failed_and_interrupted_evaluations_remain_consumed(tmp_path, monkeypatch):
    import gym.services.research_protocol as protocol
    db = market_db(tmp_path, [])
    clock = {"at": START - timedelta(minutes=5)}
    try:
        with ResearchProtocol(tmp_path, clock=lambda: clock["at"]) as ledger:
            key = ledger.register(request())["evaluation_id"]
            clock["at"] = START + timedelta(hours=1)
            with pytest.raises(ValueError):
                ledger.consume(key, db)
            assert ledger.evaluation(key)["state"] == "FAILED"
            with pytest.raises(ValueError, match="consumed"):
                ledger.consume(key, db)
            assert not db.c.in_transaction
            clock["at"] = START - timedelta(minutes=5)
            other = {**request(), "symbol": "ETHUSDT"}
            key = ledger.register(other)["evaluation_id"]
            monkeypatch.setattr(protocol, "paper", lambda *args, **kwargs: (_ for _ in ()).throw(KeyboardInterrupt()))
            clock["at"] = START + timedelta(hours=1)
            with pytest.raises(KeyboardInterrupt):
                ledger.consume(key, db)
            assert ledger.evaluation(key)["state"] == "CONSUMED"
            with pytest.raises(ValueError, match="consumed"):
                ledger.consume(key, db)
    finally:
        db.c.close()


@pytest.mark.parametrize("change", [{"test_from": (START - timedelta(minutes=6)).isoformat()},
    {"selection_end": START.isoformat()}, {"resolution": "session"}, {"cash": "NaN"}, {"approved": True}])
def test_bad_registration_cannot_read_or_consume_data(tmp_path, change):
    with ResearchProtocol(tmp_path, clock=lambda: START - timedelta(minutes=5)) as ledger:
        with pytest.raises(ValueError):
            ledger.register({**request(), **change})
        assert ledger.conn.execute("SELECT count(*) FROM evaluations").fetchone()[0] == 0


def test_engine_change_blocks_consumption_and_database_retuning_is_refused(tmp_path, monkeypatch):
    import sqlite3

    import gym.services.research_protocol as protocol
    clock = {"at": START - timedelta(minutes=5)}
    db = market_db(tmp_path, [])
    try:
        with ResearchProtocol(tmp_path, clock=lambda: clock["at"]) as ledger:
            key = ledger.register(request())["evaluation_id"]
            clock["at"] = START + timedelta(hours=1)
            monkeypatch.setattr(protocol, "_engine_digest", lambda: "changed")
            with pytest.raises(ValueError, match="engine changed"):
                ledger.consume(key, db)
            assert ledger.evaluation(key)["state"] == "REGISTERED"
            with pytest.raises(sqlite3.IntegrityError):
                ledger.conn.execute("UPDATE evaluations SET body='{}'")
    finally:
        db.c.close()


def test_numeric_analysts_and_resolved_outcomes_are_cutoff_bound_and_private(tmp_path):
    db = market_db(tmp_path, quote_history(n=180))
    try:
        run = paper(db, "BTCUSDT", START, START + timedelta(minutes=29), resolution="1min", fast=2, slow=3)
        run["private_notes"] = "never-publish"
        save_run(run, tmp_path / "runs")
        key = run["run_id"]
        with pytest.raises(ValueError, match="cutoff"):
            review_runs(tmp_path / "runs", [key], as_of=START)
        review = review_runs(tmp_path / "runs", [key], as_of=START + timedelta(hours=1))
        assert len(review["reports"]) == 3 and all(r["status"] == "VERIFIED_NUMERIC" for r in review["reports"])
        assert not review["semantic_grounding_verified"] and "never-publish" not in json.dumps(review)
        clock = {"at": START}
        with ResearchProtocol(tmp_path, clock=lambda: clock["at"]) as ledger:
            assert ledger.record_outcome(key)["status"] == "PENDING"
            assert ledger.outcomes(START)["outcomes"] == []
            clock["at"] = START + timedelta(hours=1)
            resolved = ledger.record_outcome(key)
            assert resolved["status"] == "RESOLVED" and resolved["net_quote"] == run["result"]["end"]["net"]
            assert ledger.outcomes(START + timedelta(minutes=59))["outcomes"] == []
            assert ledger.outcomes(clock["at"])["outcomes"][0]["run_id"] == key
            clock["at"] += timedelta(hours=1)
            assert ledger.record_outcome(key) == resolved
            assert "never-publish" not in json.dumps(ledger.outcomes(clock["at"]))
    finally:
        db.c.close()


def test_cli_protocol_uses_real_clock_and_preserves_cutoff_reads(tmp_path, capsys):
    root = tmp_path / "live"
    root.mkdir()
    db = market_db(root, quote_history(n=180))
    try:
        run = paper(db, "BTCUSDT", START, START + timedelta(minutes=29), resolution="1min", fast=2, slow=3)
        save_run(run, root / "runs")
    finally:
        db.c.close()
    source = tmp_path / "review.json"
    source.write_text(json.dumps({"run_ids": [run["run_id"]]}))
    prefix = ["--data", str(tmp_path), "research"]
    assert main([*prefix, "review", str(source)]) == 0
    assert len(json.loads(capsys.readouterr().out)["reports"]) == 3
    assert main([*prefix, "outcome-add", run["run_id"], "--at", START.isoformat()]) == 2
    capsys.readouterr()
    assert main([*prefix, "outcome-add", run["run_id"]]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "RESOLVED"
    assert main([*prefix, "outcomes", "--at", START.isoformat()]) == 0
    assert json.loads(capsys.readouterr().out)["outcomes"] == []
    assert main([*prefix, "final-status", "bad"]) == 2


def test_cost_declaration_refuses_dead_strategies_and_binds_into_identity(tmp_path):
    """Declared turnover and costs are checked before any window is spent."""
    clock = {"at": START - timedelta(minutes=5)}
    dead = {"trades_per_month": 40, "roundtrip_cost_bps": "45", "expected_gross_edge_bps": "30"}
    alive = {"trades_per_month": 40, "roundtrip_cost_bps": "45", "expected_gross_edge_bps": "60"}
    with ResearchProtocol(tmp_path, clock=lambda: clock["at"]) as ledger:
        with pytest.raises(ValueError, match="arithmetically dead"):
            ledger.register({**request(), "cost_declaration": dead})
        with pytest.raises(ValueError, match="below two venue fees"):  # fee 0.002 -> two fees are 40 bps
            ledger.register({**request(), "cost_declaration": {**alive, "roundtrip_cost_bps": "39"}})
        plain = ledger.register(request())
        assert plain["cost_gate"] == "NOT_DECLARED"
    (tmp_path / "other").mkdir()
    with ResearchProtocol(tmp_path / "other", clock=lambda: clock["at"]) as ledger:
        declared = ledger.register({**request(), "cost_declaration": alive})
        assert declared["cost_gate"] == "DECLARED"
        assert declared["configuration"]["cost_declaration"]["net_edge_bps"] == "15"
        assert declared["configuration"]["cost_declaration"]["monthly_cost_drag_bps"] == "1800"
        assert declared["evaluation_id"] != plain["evaluation_id"]
