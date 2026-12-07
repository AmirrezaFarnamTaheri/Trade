from datetime import UTC, datetime, timedelta, timezone

import pytest
from gym.services.experiment_registry import ExperimentRegistry
from gym.services.governance.trial_design import monday_utc_boundary

from . import binance_spot
from .binance_spot import DAY_MS, MarketUnavailable, capture, parse_market_rules
from .register import declaration, freeze, readiness


def spot_rules(symbol="BTCUSDT"):
    return {
        "symbol": symbol,
        "quoteAsset": "USDT",
        "status": "TRADING",
        "isSpotTradingAllowed": True,
        "orderTypes": ["MARKET"],
        "filters": [
            {
                "filterType": "LOT_SIZE",
                "stepSize": "0.001",
                "minQty": "0.001",
                "maxQty": "1000",
            },
            {
                "filterType": "MARKET_LOT_SIZE",
                "stepSize": "0",
                "minQty": "0",
                "maxQty": "50",
            },
            {
                "filterType": "NOTIONAL",
                "applyMinToMarket": True,
                "minNotional": "5",
                "applyMaxToMarket": True,
                "maxNotional": "100000",
            },
            {"filterType": "PRICE_FILTER", "tickSize": "0.01"},
        ],
    }


def test_monday_boundary_is_in_utc():
    utc = datetime(2026, 12, 14, tzinfo=UTC)
    iran = utc.astimezone(timezone(timedelta(hours=3, minutes=30)))
    assert monday_utc_boundary(iran)
    assert not monday_utc_boundary(iran.replace(hour=0, minute=0))
    assert not monday_utc_boundary(utc + timedelta(days=1))
    assert not monday_utc_boundary(utc.replace(tzinfo=None))


def test_market_rules_retain_market_size_and_notional_filters():
    assert parse_market_rules(spot_rules())["max_qty"] == "50"
    assert parse_market_rules(spot_rules())["min_notional"] == "5"
    assert parse_market_rules(spot_rules())["qty_decimals"] == 3
    rules = spot_rules()
    rules["filters"][0]["stepSize"] = "0.002"
    with pytest.raises(ValueError, match="Unsupported lot increment"):
        parse_market_rules(rules)


def test_capture_uses_closed_days_and_records_quote_receipt_time(monkeypatch):
    start = datetime(2024, 1, 1, tzinfo=UTC)
    now = start + timedelta(days=190, hours=3)
    monkeypatch.setattr(binance_spot, "HISTORY_START", start)

    def get(path, **params):
        if path.endswith("/time"):
            return {"serverTime": int(now.timestamp()) * 1000}
        if path.endswith("/exchangeInfo"):
            return {"symbols": [spot_rules()]}
        if path.endswith("/klines"):
            return [
                [ts, "", "", "", str(100 + i), "", ts + DAY_MS - 1, "", 42]
                for i, ts in enumerate(
                    range(params["startTime"], params["endTime"] + 1, DAY_MS)
                )
            ]
        if path.endswith("/bookTicker"):
            return [
                {
                    "symbol": "BTCUSDT",
                    "bidPrice": "288",
                    "askPrice": "289",
                    "bidQty": "100",
                    "askQty": "100",
                }
            ]
        raise AssertionError(path)

    result = capture(("BTCUSDT",), get=get, clock=lambda: now, ticks=lambda: 1.0)
    assert result.context["BTCUSDT"]["closed_days"] == 190
    assert (
        result.context["BTCUSDT"]["last_bar_closed_at"]
        == (start + timedelta(days=190)).isoformat()
    )
    assert result.book["exchange_event_time"] is None
    assert result.book["quotes"]["BTCUSDT"]["bid"] == "288"
    assert result.book["received_at"] == now.isoformat()


def test_restricted_feed_leaves_no_capture_and_freeze_is_idempotent(tmp_path):
    def denied(_):
        raise MarketUnavailable("/api/v3/time", "RESTRICTED_LOCATION", 451)

    receipt = readiness(denied)
    assert receipt["status"] == "BLOCKED"
    assert receipt["http_status"] == 451
    assert "capture" not in receipt
    protocol = declaration()
    first, repeat = freeze(tmp_path, protocol), freeze(tmp_path, protocol)
    assert first == repeat
    assert first["protocol"]["arms"] == [
        "cash",
        "buy_hold",
        "weekly_consensus",
        "equal_blend",
    ]
    with ExperimentRegistry(tmp_path, store="demo") as registry:
        assert registry.read(first["id"])["funded_authority"] is False
        assert registry.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 1
