"""Native producer may only derive current signals from closed original-clock bars."""

from datetime import timedelta
from decimal import Decimal

import pytest

from gym.adapters.store import MarketDB
from gym.domain.model import BookTop, InstrumentId, iso
from gym.domain.paper_market_producer import SCHEMA, validate_request
from gym.services.autonomous_paper_sources import freeze_source
from gym.services.paper_market_producer_source import evaluate_source
from tests.support import START, market_db
from tests.test_persistent_paper import decision


def request(state_id="0" * 64):
    return {"schema": SCHEMA, "request_id": "producer-1", "producer_id": "local-provider", "sequence": 1,
            "expected_account_revision": 1, "expected_account_state_id": state_id, "venue": "wallex", "symbols": ["BTCUSDT"],
            "strategy": {"id": "ema-trend", "params": {"fast": 2, "slow": 3}}, "resolution": "1min",
            "lookback_bars": 5, "max_bar_age_seconds": 60, "publication_max_age_seconds": 60,
            "clock_policy": "ALLOW_STORED_AVAILABILITY_PROXY", "rights": {"basis": "synthetic-test-data",
                "allowed_uses": ["RESEARCH_READ", "DERIVE", "STORE", "DISPLAY"], "expires_at": iso(START + timedelta(days=1))},
            "mandate": decision()["mandate"], "purpose": "STRATEGIC", "horizon_seconds": 3600,
            "target_weight": "0.4", "fee_rate": "0.001", "expires_seconds": 300,
            "simulation": "FULL_FILL_AT_SUPPLIED_BOOK"}


def source(tmp_path, *, falling=False):
    through = START + timedelta(minutes=5)
    rows = [BookTop("BTCUSDT", START + timedelta(seconds=i * 10), Decimal(100 - i if falling else 100 + i),
                    Decimal(101 - i if falling else 101 + i), Decimal(100), Decimal(100), frozenset()) for i in range(31)]
    db = market_db(tmp_path / "market", rows)
    db.upsert_instrument(InstrumentId.wallex("BTCUSDT"), {}, {"stepSize": 8, "minQty": "0.00000001", "minNotional": "0.000001"},
                         "SYNTHETIC_PRODUCER_TERMS", START - timedelta(hours=1))
    db.c.execute("INSERT INTO collector_publication VALUES(1,?)", (iso(through),))
    db.c.close()
    frozen = freeze_source(tmp_path / "account", {"kind": "NATIVE_MARKET_DB", "path": str(tmp_path / "market")})
    return frozen, through


def test_native_ema_signal_uses_actual_holding_and_last_closed_bar(tmp_path):
    frozen, through = source(tmp_path)
    value = validate_request(request())
    account = {"report": {"account": {"balances": []}}}
    result = evaluate_source(tmp_path / "account", frozen, value, account, through)
    row = result["signals"][0]
    assert row["native_action"] == "BUY_REQUEST" and row["warmup_bars"] == 5
    assert row["last_bar"]["end"] == through and result["markets"][0]["available_at"] == iso(through)
    assert row["last_bar"]["close"] < Decimal(result["markets"][0]["bid"])
    account["report"]["account"]["balances"] = [{"asset": "BTC", "class": "ASSET_AVAILABLE", "quanta": 1}]
    assert evaluate_source(tmp_path / "account", frozen, value, account, through)["signals"][0]["native_action"] == "HOLD"
    with pytest.raises(ValueError, match="publication"):
        evaluate_source(tmp_path / "account", frozen, value, account, through + timedelta(seconds=61))
    value["clock_policy"] = "REQUIRE_EVENT_CLOCK_PROVEN"
    with pytest.raises(ValueError, match="proven"):
        evaluate_source(tmp_path / "account", frozen, value, account, through)


def test_falling_native_signal_requests_exit_only_for_existing_inventory(tmp_path):
    frozen, through = source(tmp_path, falling=True)
    value = request()
    account = {"report": {"account": {"balances": [{"asset": "BTC", "class": "ASSET_AVAILABLE", "quanta": 1}]}}}
    result = evaluate_source(tmp_path / "account", frozen, value, account, through)
    assert result["signals"][0]["native_action"] == "SELL_REQUEST"
    value["max_bar_age_seconds"] = 1
    with pytest.raises(ValueError, match="closed bar is stale"):
        evaluate_source(tmp_path / "account", frozen, value, account, through + timedelta(seconds=2))


def test_producer_does_not_enable_unmodeled_strategy_wrappers_or_unknown_prices():
    value = request()
    value["strategy"]["params"]["exit_atr_multiple"] = 2
    with pytest.raises(ValueError):
        validate_request(value)
    value = request()
    value["symbols"] = ["UNKNOWNUSDT"]
    with pytest.raises(ValueError):
        validate_request(value)


@pytest.mark.parametrize("corruption", ["FUTURE_PUBLICATION", "NONCANONICAL_PUBLICATION", "LATE_RECEIPT", "FUTURE_PROVEN_EVENT"])
def test_native_original_clock_contract_rejects_noncausal_source_cuts(tmp_path, corruption):
    _, through = source(tmp_path)
    market = MarketDB(tmp_path / "market" / "market.db")
    if corruption == "FUTURE_PUBLICATION":
        market.c.execute("UPDATE collector_publication SET through=?", (iso(through + timedelta(seconds=1)),))
    elif corruption == "NONCANONICAL_PUBLICATION":
        market.c.execute("UPDATE collector_publication SET through=?", (through.isoformat(),))
    elif corruption == "LATE_RECEIPT":
        market.c.execute("UPDATE book_top SET ts_recv=? WHERE ts_avail=?", (iso(through + timedelta(seconds=1)), iso(through)))
    else:
        market.c.execute("UPDATE book_top SET clock_status='EVENT_CLOCK_PROVEN',ts_event=? WHERE ts_avail=?",
                         (iso(through + timedelta(seconds=1)), iso(through)))
    market.c.close()
    frozen = freeze_source(tmp_path / "account", {"kind": "NATIVE_MARKET_DB", "path": str(tmp_path / "market")})
    with pytest.raises(ValueError, match="publication|availability"):
        evaluate_source(tmp_path / "account", frozen, request(), {"report": {"account": {"balances": []}}}, through)


@pytest.mark.parametrize("field,replacement", [("kind", "FUTURE"), ("base", "SOL"), ("quote", "TMN"),
                                               ("venue", "nobitex"), ("symbol", "ETHUSDT"), (None, None)])
def test_native_instrument_definition_cannot_be_inferred_over_conflicting_or_missing_raw_metadata(tmp_path, field, replacement):
    _, through = source(tmp_path)
    market = MarketDB(tmp_path / "market" / "market.db")
    if field is None:
        market.c.execute("DELETE FROM instruments")
    else:
        market.c.execute(f"UPDATE instruments SET {field}=?", (replacement,))
    market.c.close()
    frozen = freeze_source(tmp_path / "account", {"kind": "NATIVE_MARKET_DB", "path": str(tmp_path / "market")})
    with pytest.raises(ValueError, match="matching spot instrument"):
        evaluate_source(tmp_path / "account", frozen, request(), {"report": {"account": {"balances": []}}}, through)
