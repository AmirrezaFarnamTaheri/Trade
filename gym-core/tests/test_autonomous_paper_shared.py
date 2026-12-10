"""Autonomous /2 shares actual modeled fills while preserving separate account wealth."""

import copy
import json
import sqlite3
from collections import defaultdict
from datetime import timedelta
from fractions import Fraction

import pytest

from gym.domain.autonomous_paper import SCHEMA_V2, validate_request
from gym.domain.model import InstrumentId
from gym.services import autonomous_paper_shared
from gym.services.autonomous_paper import autonomous_paper_research
from gym.services.experiment_registry import ExperimentRegistry
from tests.support import START, quote, quote_history
from tests.test_autonomous_paper import native_fixture, request
from tests.test_opening_inventory import holdings


def shared_request():
    value = request()
    value.update(schema=SCHEMA_V2,
        capacity={"mode": "SHARED_BEST_LEVEL_V1", "max_participation": "0.001", "allocation": "ACCOUNT_SCOPE_PRIORITY_V1"})
    second = copy.deepcopy(value["accounts"][0])
    value["accounts"][0]["account_id"], second["account_id"] = "a", "b"
    value["accounts"].append(second)
    return value


def test_shared_accounts_cannot_each_reuse_whole_receipt_capacity(tmp_path):
    native_fixture(tmp_path / "source").c.close()
    value = shared_request()
    out = autonomous_paper_research(tmp_path / "runs", value, market_root=tmp_path / "source")
    report = out["report"]
    assert report["cross_account_capacity"] == "SHARED_BEST_LEVEL_RECEIPT_BUDGET_V1"
    assert report["shared_capacity"]["observed_live_replenishment_verified"] is False
    assert report["shared_capacity"]["events"]
    quantities = defaultdict(Fraction)
    for account in report["accounts"]:
        assert account["conservation"]["status"] == "EXACT"
        assert account["native_inputs"]["portfolio_version"] == 29
        for symbol, market in account["portfolio"]["markets"].items():
            for order in market["orders"]:
                if order["status"] == "FILLED":
                    quantities[symbol, order["fill_time"], order["side"]] += Fraction(order["qty"])
    assert quantities and max(quantities.values()) <= Fraction("0.001")
    assert any(event["reason"] == "SHARED_DISPLAYED_CAPACITY_EXHAUSTED" for event in report["shared_capacity"]["events"])
    assert autonomous_paper_research(tmp_path / "runs", value, market_root=tmp_path / "source") == out
    value["accounts"].reverse()
    reversed_report = autonomous_paper_research(tmp_path / "reversed", value, market_root=tmp_path / "source")["report"]
    by_account = lambda rows: {row["scope"]["account_id"]: row["portfolio"] for row in rows}
    assert by_account(report["accounts"]) == by_account(reversed_report["accounts"])


@pytest.mark.parametrize("condition,reason", [("frozen", "ACCOUNT_ACCESS_UNAVAILABLE"),
    ("missing-mark", "NO_FRESH_PRIOR_OPENING_MARK"), ("terms", "MISSING_INSTRUMENT_TERMS")])
def test_no_trade_retains_declared_inventory_and_cash_partition(tmp_path, condition, reason):
    database = native_fixture(tmp_path / "source")
    value = shared_request()
    value["accounts"] = value["accounts"][:1]
    account = value["accounts"][0]
    account["opening_holdings"] = holdings()
    if condition != "missing-mark":
        database.add_book_top(quote(START - timedelta(seconds=1), "69999", "70001"), None)
    if condition == "frozen":
        account["status"] = "FROZEN"
    if condition == "terms":
        database.c.execute("DELETE FROM instrument_specs")
    database.c.close()
    result = autonomous_paper_research(tmp_path / "runs", value, market_root=tmp_path / "source")["report"]["accounts"][0]
    assert result["status"] == "NO_TRADE" and result["reason"] == reason
    assert Fraction(result["conservation"]["combined_balances"]["BTC"]) == 2
    assert result["conservation"]["status"] == "EXACT"
    assert result["generated_intents"] == []


def test_inventory_only_account_can_fund_sales_without_spending_other_accounts_cash(tmp_path):
    database = native_fixture(tmp_path / "source")
    database.add_book_top(quote(START - timedelta(seconds=1), "69999", "70001"), None)
    database.c.close()
    value = shared_request()
    value["accounts"][0].update(opening_cash="0", opening_holdings=holdings(), minimum_buffer="0", liabilities=[])
    report = autonomous_paper_research(tmp_path / "runs", value, market_root=tmp_path / "source")["report"]
    account = report["accounts"][0]
    assert account["status"] == "REPLAYED"
    assert account["conservation"]["trading_opening_cash"] == "0"
    assert any(row["kind"] == "sell" for row in account["portfolio"]["postings"])
    assert Fraction(account["portfolio"]["start_equity"]) == 139998
    assert account["conservation"]["status"] == "EXACT"


def test_shared_scope_requires_explicit_policy_and_unambiguous_receipts(tmp_path):
    value = shared_request()
    validate_request(value, START + timedelta(days=1))
    bad = copy.deepcopy(value)
    bad["capacity"]["allocation"] = "INFER_FAIRNESS"
    with pytest.raises(ValueError, match="deterministic account priority"):
        validate_request(bad, START + timedelta(days=1))
    duplicate = copy.deepcopy(value)
    duplicate["accounts"][1].update(account_id="a", quote_asset="TMN", symbols=["BTCTMN", "ETHTMN"])
    with pytest.raises(ValueError, match="duplicate venue/account"):
        validate_request(duplicate, START + timedelta(days=1))
    database = native_fixture(tmp_path / "source")
    database.add_book_top(quote(START, "69999", "70001"), None)
    database.c.close()
    with pytest.raises(ValueError, match="unambiguous stored book receipt"):
        autonomous_paper_research(tmp_path / "runs", value, market_root=tmp_path / "source")


def test_interrupted_joint_replay_uses_original_frozen_tape_and_publishes_once(tmp_path, monkeypatch):
    native_fixture(tmp_path / "source").c.close()
    value = shared_request()
    run = lambda: autonomous_paper_research(tmp_path / "runs", value, market_root=tmp_path / "source")
    original, fired = autonomous_paper_shared._advance_shared, {"once": False}

    def interrupt(*args):
        original(*args)
        if not fired["once"]:
            fired["once"] = True
            raise KeyboardInterrupt("injected after joint simulated fills")

    monkeypatch.setattr(autonomous_paper_shared, "_advance_shared", interrupt)
    with pytest.raises(KeyboardInterrupt):
        run()
    (tmp_path / "source" / "market.db").unlink()
    result = run()
    assert result["report"]["status"] == "REPLAYED" and run() == result
    with ExperimentRegistry(tmp_path / "runs", store="demo") as registry:
        kinds = [json.loads(row[0])["record_type"] for row in registry.conn.execute("SELECT body FROM events")]
    assert kinds.count("REGISTRATION") == kinds.count("RESULT") == kinds.count("FAILED_ATTEMPT") == 1


def test_initial_overweight_inventory_cannot_add_risk_until_declared_policy_recovers(tmp_path):
    database = native_fixture(tmp_path / "source")
    database.add_book_top(quote(START - timedelta(seconds=1), "69999", "70001"), None)
    database.c.close()
    value = shared_request()
    value["accounts"] = value["accounts"][:1]
    value["accounts"][0]["opening_holdings"] = holdings()
    result = autonomous_paper_research(tmp_path / "runs", value, market_root=tmp_path / "source")["report"]["accounts"][0]
    assert result["native_inputs"]["opening_policy_state"]["breaches"] == ["CASH_BUFFER", "MAX_WEIGHT:BTCUSDT"]
    intents = result["generated_intents"]
    assert intents and all(intent["side"] == "SELL" for intent in intents)


def test_each_native_run_identity_binds_other_accounts_frozen_market_inputs(tmp_path):
    database = native_fixture(tmp_path / "source")
    database.upsert_instrument(InstrumentId.wallex("SOLUSDT"), {},
        {"stepSize": 8, "minQty": "0.00000001", "minNotional": "0.000001"},
        "SYNTHETIC_TEST_TERMS", START - timedelta(hours=1))
    for top in quote_history(n=180, sym="SOLUSDT"):
        database.add_book_top(top, None)
    database.c.close()
    value = shared_request()
    value["accounts"][1]["symbols"] = ["BTCUSDT", "SOLUSDT"]
    first = autonomous_paper_research(tmp_path / "first", value, market_root=tmp_path / "source")["report"]["accounts"][0]
    with sqlite3.connect(tmp_path / "source" / "market.db") as connection:
        connection.execute("UPDATE book_top SET bid='100',ask='101' WHERE instrument_id='wallex:SOLUSDT'")
    second = autonomous_paper_research(tmp_path / "second", value, market_root=tmp_path / "source")["report"]["accounts"][0]
    assert first["native_inputs"]["data"] == second["native_inputs"]["data"]
    assert first["native_inputs"]["shared_execution"]["group_request_sha256"] == second["native_inputs"]["shared_execution"]["group_request_sha256"]
    assert first["native_inputs"]["shared_execution"]["group_source_sha256"] != second["native_inputs"]["shared_execution"]["group_source_sha256"]
    assert first["run_id"] != second["run_id"]
