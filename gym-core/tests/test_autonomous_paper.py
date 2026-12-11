"""Autonomous native portfolio decisions keep treasury and account scope exact."""

import copy
import json
import sqlite3
from datetime import timedelta
from decimal import Inexact, Rounded, localcontext
from fractions import Fraction

import pytest

from gym.domain.autonomous_paper import SCHEMA, validate_request
from gym.domain.model import InstrumentId, iso
from gym.domain.strategy import digest
from gym.services import autonomous_paper as coordinator
from gym.services import autonomous_paper_replay as replay
from gym.services import autonomous_paper_sources as sources
from gym.services.autonomous_paper_sources import (
    freeze_source,
    frozen_market,
    market_preflight,
    source_location,
)
from gym.services.autonomous_paper_treasury import reserve_treasury
from gym.services.data_portal import DataPortal
from gym.services.experiment_registry import ExperimentRegistry
from tests.support import START, market_db, quote_history


def request():
    return {"schema": SCHEMA, "request_id": "autonomous-1", "environment": "paper",
        "from": START.isoformat(), "to": (START + timedelta(minutes=30)).isoformat(), "resolution": "1min",
        "strategy": {"id": "ema-trend", "params": {"fast": 2, "slow": 3}},
        "mandate": {"owner_id": "declared-owner", "mandate_id": "autonomous-research"},
        "accounts": [{"account_id": "paper-1", "venue": "wallex", "quote_asset": "USDT", "quote_exponent": 6,
            "opening_cash": "1000", "opening_holdings": {}, "minimum_buffer": "100", "status": "ACTIVE",
            "access_expires_at": None, "symbols": ["BTCUSDT", "ETHUSDT"],
            "liabilities": [{"liability_id": "due-1", "amount": "200",
                "due_at": (START + timedelta(minutes=15)).isoformat(), "priority": 0, "evidence_ref": "declared:due-1"}],
            "policy": {"method": "equal", "max_weight": "0.4", "cash_buffer": "0.2", "rebalance": True},
            "cost": {"fee_rate": "0.001", "latency_ms": 500, "max_wait_s": 60,
                "max_participation": "0.1", "fee_assumption": "fee-in-received-asset"}}]}


def test_frozen_native_strategy_and_strict_cash_scope_contract():
    value = request()
    strategy = validate_request(value, START + timedelta(days=1))
    assert strategy.name == "ema-trend" and strategy.params["fast"] == 2
    mutations = [lambda x: x.update(environment="live"),
        lambda x: x["accounts"][0].update(opening_holdings={"BTC": "1"}),
        lambda x: x["accounts"][0].update(opening_cash="0.0000001"),
        lambda x: x["accounts"][0].update(receivables=[{"amount": "1000"}]),
        lambda x: x["strategy"].update(id="invented-learner"),
        lambda x: x["strategy"]["params"].update(fast=True),
        lambda x: x["accounts"][0]["policy"].update(usdt_fx_risk=True),
        lambda x: x["accounts"].append(copy.deepcopy(x["accounts"][0]))]
    for mutate in mutations:
        changed = copy.deepcopy(value)
        mutate(changed)
        with pytest.raises(ValueError):
            validate_request(changed, START + timedelta(days=1))


def test_treasury_reserve_precedes_risk_allocation_and_never_uses_conditional_cash():
    value = request()
    account = value["accounts"][0]
    report = reserve_treasury(value, account, digest(value))
    assert report["opening_cash_quanta"] == 1_000_000_000
    assert report["ring_fenced_quanta"] == 300_000_000
    assert report["investable_quanta"] == 700_000_000
    assert report["ladder"]["baseline"]["feasible_on_declared_deadlines"] is True
    assert report["financial_reservation_created"] is False
    account["opening_cash"] = "250"
    blocked = reserve_treasury(value, account, digest(value))
    assert blocked["investable_quanta"] == 0
    assert blocked["reason"] == "TREASURY_OBLIGATIONS_UNFUNDED_OR_PAST_DUE"


@pytest.mark.parametrize("change,reason", [
    ({"status": "FROZEN"}, "ACCOUNT_ACCESS_UNAVAILABLE"),
    ({"status": "UNCONFIRMED_DEPOSIT"}, "ACCOUNT_ACCESS_UNAVAILABLE"),
    ({"access_expires_at": (START + timedelta(minutes=10)).isoformat()}, "ACCESS_DOES_NOT_COVER_REPLAY_HORIZON"),
])
def test_unavailable_scope_cannot_fund_trades(change, reason):
    value = request()
    value["accounts"][0].update(change)
    report = reserve_treasury(value, value["accounts"][0], digest(value))
    assert report["investable_quanta"] == 0 and report["reason"] == reason


def native_fixture(root):
    db = market_db(root, quote_history(n=180) + quote_history(n=180, sym="ETHUSDT"))
    for symbol in ("BTCUSDT", "ETHUSDT"):
        db.upsert_instrument(InstrumentId.wallex(symbol), {}, {"stepSize": 8, "minQty": "0.00000001",
            "minNotional": "0.000001"}, "SYNTHETIC_TEST_TERMS", START - timedelta(hours=1))
    return db


def test_native_snapshot_includes_wal_and_preserves_input_after_source_changes(tmp_path):
    db = native_fixture(tmp_path / "source")
    location = source_location(market_root=tmp_path / "source", adapted_manifest=None, adapted_manifest_sha256=None)
    frozen = freeze_source(tmp_path / "runs", location)
    db.c.execute("DELETE FROM book_top")
    db.c.close()
    with frozen_market(tmp_path / "runs", frozen) as captured:
        ready = market_preflight(captured, request())
        assert ready[0]["reason"] is None
        assert [row["observations"] for row in ready[0]["markets"]] == [180, 180]
    artifact = tmp_path / "runs" / frozen["artifact"]
    artifact.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="missing or changed"):
        with frozen_market(tmp_path / "runs", frozen):
            pytest.fail("changed snapshot opened")


def test_unknown_terms_and_cross_currency_cannot_enter_native_replay(tmp_path):
    db = native_fixture(tmp_path)
    value = request()
    db.c.execute("DELETE FROM instrument_specs")
    assert market_preflight(db, value)[0]["reason"] == "MISSING_INSTRUMENT_TERMS"
    value["accounts"][0]["quote_asset"] = "TMN"
    with pytest.raises(ValueError, match="currency scope"):
        market_preflight(db, value)
    db.c.close()


def test_native_strategy_generates_targets_orders_and_exact_treasury_conservation(tmp_path):
    native_fixture(tmp_path / "source").c.close()
    value = request()
    result = coordinator.autonomous_paper_research(tmp_path / "runs", value, market_root=tmp_path / "source")
    report = result["report"]
    assert report["status"] == "REPLAYED"
    account, = report["accounts"]
    assert account["targets"] and account["generated_intents"]
    assert account["native_inputs"]["cash"] == "700.000000"
    assert account["native_inputs"]["cost"]["fee_assumption"] == "fee-in-received-asset"
    assert account["conservation"]["status"] == "EXACT"
    assert account["conservation"]["modeled_liability_payments"] == "200"
    assert account["conservation"]["treasury_closing_cash"] == "100"
    assert Fraction(account["conservation"]["combined_balances"]["USDT"]) == (
        800 + Fraction(account["conservation"]["trading_quote_postings"]))
    fills = [order for market in account["portfolio"]["markets"].values() for order in market["orders"] if order["status"] == "FILLED"]
    assert {row["side"] for row in fills} == {"BUY", "SELL"}
    for symbol, market in account["portfolio"]["markets"].items():
        for order in market["orders"]:
            if order["status"] == "FILLED":
                assert order["fee_ccy"] == (symbol[:-4] if order["side"] == "BUY" else "USDT")
    assert report["financial_account_updated"] is report["funded_authority"] is report["order_submitted"] is False


def test_separate_venue_currency_cash_cannot_cover_an_underfunded_account(tmp_path):
    db = native_fixture(tmp_path / "source")
    for symbol in ("BTCTMN", "ETHTMN"):
        db.upsert_instrument(InstrumentId("nobitex", symbol, symbol[:-3], "TMN"), {},
            {"stepSize": 8, "minQty": "0.00000001", "minNotional": "0.000001"},
            "SYNTHETIC_TEST_TERMS", START - timedelta(hours=1))
        for top in quote_history(n=180, sym=symbol):
            db.add_book_top(top, None, venue="nobitex")
    db.c.close()
    value = request()
    other = copy.deepcopy(value["accounts"][0])
    other.update(account_id="other", venue="nobitex", quote_asset="TMN", symbols=["BTCTMN", "ETHTMN"])
    value["accounts"].append(other)
    value["accounts"][0]["opening_cash"] = "250"
    report = coordinator.autonomous_paper_research(tmp_path / "runs", value, market_root=tmp_path / "source")["report"]
    poor, rich = report["accounts"]
    assert poor["status"] == "NO_TRADE" and poor["reason"] == "TREASURY_OBLIGATIONS_UNFUNDED_OR_PAST_DUE"
    assert rich["status"] == "REPLAYED"
    assert poor["conservation"]["trading_opening_cash"] == "0"
    assert rich["conservation"]["trading_opening_cash"] == "700"
    assert "TMN" not in poor["conservation"]["combined_balances"]
    assert "USDT" not in rich["conservation"]["combined_balances"]
    assert {(row["venue"], row["account_id"], row["hypothesis"]["symbol"]) for row in report["hypotheses"]} == {
        ("wallex", "paper-1", "BTCUSDT"), ("wallex", "paper-1", "ETHUSDT"),
        ("nobitex", "other", "BTCTMN"), ("nobitex", "other", "ETHTMN")}


def test_lost_commit_acknowledgement_cannot_duplicate_result_or_claim_failed_attempt(tmp_path, monkeypatch):
    native_fixture(tmp_path / "source").c.close()
    value = request()
    run = lambda: coordinator.autonomous_paper_research(tmp_path / "runs", value, market_root=tmp_path / "source")
    original, fired = ExperimentRegistry.__init__, {"once": False}

    class LostCommitReturn:
        def __init__(self, connection):
            self.connection = connection

        def __getattr__(self, name):
            return getattr(self.connection, name)

        def commit(self):
            self.connection.commit()
            terminal = self.connection.execute("SELECT 1 FROM events WHERE json_extract(body,'$.record_type')='RESULT'").fetchone()
            if terminal and not fired["once"]:
                fired["once"] = True
                raise KeyboardInterrupt("injected lost acknowledgement after committed result")

    def initialize(self, *args, **kwargs):
        original(self, *args, **kwargs)
        self.conn = LostCommitReturn(self.conn)

    monkeypatch.setattr(ExperimentRegistry, "__init__", initialize)
    with pytest.raises(KeyboardInterrupt):
        run()
    monkeypatch.setattr(coordinator, "run_autonomous_replay", lambda *args: pytest.fail("committed result reran strategy"))
    result = run()
    assert run() == result
    with ExperimentRegistry(tmp_path / "runs", store="demo") as registry:
        records = [json.loads(row[0]) for row in registry.conn.execute("SELECT body FROM events ORDER BY seq")]
    assert [row["record_type"] for row in records] == ["REGISTRATION", "RESULT"]
    assert records[1]["report_sha256"] == result["report_sha256"]


def test_exact_retry_uses_frozen_source_and_refuses_changed_identity(tmp_path, monkeypatch):
    native_fixture(tmp_path / "source").c.close()
    value = request()
    run = lambda: coordinator.autonomous_paper_research(tmp_path / "runs", value, market_root=tmp_path / "source")
    first = run()
    (tmp_path / "source" / "market.db").unlink()
    monkeypatch.setattr(coordinator, "freeze_source", lambda *args: pytest.fail("retry touched source data"))
    monkeypatch.setattr(coordinator, "run_autonomous_replay", lambda *args: pytest.fail("completed retry reran strategy"))
    assert run() == first
    value["accounts"][0]["opening_cash"] = "2000"
    with pytest.raises(ValueError, match="different inputs"):
        run()


def test_interrupted_native_replay_restarts_same_frozen_inputs_and_publishes_once(tmp_path, monkeypatch):
    native_fixture(tmp_path / "source").c.close()
    value = request()
    run = lambda: coordinator.autonomous_paper_research(tmp_path / "runs", value, market_root=tmp_path / "source")
    original, fired = replay._replay_account, {"once": False}

    def interrupt(*args, **kwargs):
        result = original(*args, **kwargs)
        if not fired["once"]:
            fired["once"] = True
            raise KeyboardInterrupt("injected after native immutable run save")
        return result

    monkeypatch.setattr(replay, "_replay_account", interrupt)
    with pytest.raises(KeyboardInterrupt):
        run()
    (tmp_path / "source" / "market.db").unlink()
    monkeypatch.setattr(coordinator, "freeze_source", lambda *args: pytest.fail("resume touched changed source"))
    result = run()
    assert result["report"]["status"] == "REPLAYED" and run() == result
    with ExperimentRegistry(tmp_path / "runs", store="demo") as registry:
        kinds = [json.loads(row[0])["record_type"] for row in registry.conn.execute("SELECT body FROM events")]
    assert kinds.count("REGISTRATION") == kinds.count("RESULT") == kinds.count("FAILED_ATTEMPT") == 1
    assert len(list((tmp_path / "runs" / "runs" / "portfolios").glob("*.json"))) == 1


@pytest.mark.parametrize("mode,expected", [("frozen", "ACCOUNT_ACCESS_UNAVAILABLE"),
    ("history", "INSUFFICIENT_HISTORY"), ("terms", "MISSING_INSTRUMENT_TERMS")])
def test_no_trade_scope_retains_reason_and_cash(tmp_path, mode, expected):
    db = native_fixture(tmp_path / "source")
    value = request()
    if mode == "frozen":
        value["accounts"][0]["status"] = "FROZEN"
    elif mode == "history":
        value["strategy"]["params"] = {"fast": 100, "slow": 200}
    else:
        db.c.execute("DELETE FROM instrument_specs")
    db.c.close()
    result = coordinator.autonomous_paper_research(tmp_path / "runs", value, market_root=tmp_path / "source")
    account, = result["report"]["accounts"]
    assert result["report"]["status"] == "NO_TRADE" and account["reason"] == expected
    assert account["conservation"]["status"] == "EXACT"


def test_caller_decimal_context_cannot_change_autonomous_cash_or_native_outputs(tmp_path):
    native_fixture(tmp_path / "source").c.close()
    value = request()
    first = coordinator.autonomous_paper_research(tmp_path / "normal", value, market_root=tmp_path / "source")
    with localcontext() as context:
        context.prec = 7
        context.traps[Inexact] = context.traps[Rounded] = True
        hostile = coordinator.autonomous_paper_research(tmp_path / "hostile", value, market_root=tmp_path / "source")
    assert hostile["report"]["accounts"] == first["report"]["accounts"]


def test_frozen_market_consumes_exact_verified_bytes_during_path_replacement(tmp_path, monkeypatch):
    database = native_fixture(tmp_path / "source")
    location = source_location(market_root=tmp_path / "source", adapted_manifest=None, adapted_manifest_sha256=None)
    first = freeze_source(tmp_path / "runs", location)
    first_path = tmp_path / "runs" / first["artifact"]
    original_bytes = first_path.read_bytes()
    database.c.execute("DELETE FROM book_top")
    database.c.close()
    replacement = freeze_source(tmp_path / "other", location)
    replacement_bytes = (tmp_path / "other" / replacement["artifact"]).read_bytes()
    original_read = sources.read_pinned
    fired = {"once": False}

    def replace_after_capture(*args, **kwargs):
        result = original_read(*args, **kwargs)
        first_path.write_bytes(replacement_bytes)
        fired["once"] = True
        return result

    monkeypatch.setattr(sources, "read_pinned", replace_after_capture)
    try:
        with frozen_market(tmp_path / "runs", first) as frozen:
            assert fired["once"]
            assert first_path.read_bytes() == replacement_bytes
            assert frozen.c.execute("SELECT COUNT(*) FROM book_top").fetchone()[0] == 360
            with pytest.raises(sqlite3.OperationalError, match="readonly"):
                frozen.c.execute("DELETE FROM book_top")
    finally:
        first_path.write_bytes(original_bytes)
    assert sources.file_digest(first_path) == first["snapshot_sha256"]


@pytest.mark.parametrize("field", ["specification", "book_availability", "rule_known_at"])
def test_noncanonical_native_clock_cannot_select_future_inputs_before_registration(tmp_path, field):
    database = native_fixture(tmp_path / "source")
    misleading = "2026-10-29T09:10:00-00:10"  # 09:20 UTC, lexically before 09:15 UTC.
    if field == "specification":
        database.c.execute("UPDATE instrument_specs SET valid_to=? WHERE instrument_id='wallex:BTCUSDT'", (misleading,))
        database.c.execute("INSERT INTO instrument_specs(instrument_id,valid_from,valid_to,spec,source) VALUES(?,?,?,?,?)",
            ("wallex:BTCUSDT", misleading, None,
             json.dumps({"stepSize": 8, "minQty": "0.00000001", "minNotional": "123"}), "MISLEADING_CLOCK_TEST"))
        metadata = DataPortal(database).metadata_at("BTCUSDT", START + timedelta(minutes=15))
        assert metadata["valid_from"] == START + timedelta(minutes=20)
    elif field == "book_availability":
        database.c.execute("UPDATE book_top SET ts_avail=? WHERE rowid=1", (misleading,))
    else:
        database.c.execute("UPDATE regime_events SET ts=?", (misleading,))
    database.c.close()
    with pytest.raises(ValueError, match="canonical fixed-width UTC"):
        coordinator.autonomous_paper_research(tmp_path / "runs", request(), market_root=tmp_path / "source")
    with ExperimentRegistry(tmp_path / "runs", store="demo") as registry:
        assert registry.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0


@pytest.mark.parametrize("field", ["ts_recv", "ts_event"])
def test_native_availability_cannot_precede_received_or_proven_event_time(tmp_path, field):
    database = native_fixture(tmp_path / "source")
    database.c.execute(f"UPDATE book_top SET {field}=?,clock_status=? WHERE rowid=1",
                       (iso(START + timedelta(seconds=1)), "EVENT_CLOCK_PROVEN" if field == "ts_event" else "EVENT_CLOCK_UNPROVEN"))
    database.c.close()
    with pytest.raises(ValueError, match="availability cannot precede"):
        coordinator.autonomous_paper_research(tmp_path / "runs", request(), market_root=tmp_path / "source")
