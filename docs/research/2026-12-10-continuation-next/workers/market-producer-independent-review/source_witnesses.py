"""Independent native-market producer witnesses; no author fixture imports."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from gym.adapters.store import MarketDB
from gym.domain.model import BookTop, InstrumentId, iso
from gym.domain.paper_market_producer import SCHEMA, validate_request
from gym.services.autonomous_paper_sources import freeze_source
from gym.services.paper_market_producer_source import evaluate_source

START = datetime(2026, 12, 10, 9, tzinfo=UTC)
THROUGH = START + timedelta(minutes=5)


def request(venue="wallex"):
    return {"schema": SCHEMA, "request_id": "independent-source", "producer_id": "review-producer",
        "sequence": 1, "expected_account_revision": 1, "expected_account_state_id": "a" * 64,
        "venue": venue, "symbols": ["BTCUSDT"], "strategy": {"id": "ema-trend", "params": {"fast": 2, "slow": 3}},
        "resolution": "1min", "lookback_bars": 5, "max_bar_age_seconds": 60,
        "publication_max_age_seconds": 60, "clock_policy": "REQUIRE_EVENT_CLOCK_PROVEN",
        "rights": {"basis": "synthetic-independent-source", "allowed_uses": [
            "RESEARCH_READ", "DERIVE", "STORE", "DISPLAY"], "expires_at": iso(START + timedelta(hours=1))},
        "mandate": {"owner_id": "owner", "mandate_id": "mandate", "account_id": "account",
            "venue_id": "paper", "quote_asset": "USDT", "max_gross_weight": "0.5",
            "max_order_quote": "50", "max_total_notional": "100", "max_evidence_age_seconds": 3600,
            "max_quote_age_seconds": 60, "allowed_purposes": ["TACTICAL"],
            "min_horizon_seconds": 60, "max_horizon_seconds": 86400},
        "purpose": "TACTICAL", "horizon_seconds": 1800, "target_weight": "0.25",
        "fee_rate": "0.001", "expires_seconds": 120, "simulation": "FULL_FILL_AT_SUPPLIED_BOOK"}


def archive(tmp_path, *, venue="wallex", kind="SPOT", skip_minute=None, duplicate=False):
    root = tmp_path / "market"
    db = MarketDB(root / "market.db")
    db.upsert_instrument(InstrumentId(venue, "BTCUSDT", "BTC", "USDT", kind), {}, {
        "stepSize": 8, "minQty": "0.00000001", "minNotional": "0.000001"},
        "SYNTHETIC_REVIEW_TERMS", START - timedelta(hours=1))
    for number in range(31):
        at = START + timedelta(seconds=number * 10)
        if (at - START).seconds // 60 == skip_minute:
            continue
        top = BookTop("BTCUSDT", at, Decimal(100 + number), Decimal(101 + number),
            Decimal(2), Decimal(3), frozenset(), ts_event=at - timedelta(seconds=2),
            ts_recv=at, clock_status="EVENT_CLOCK_PROVEN")
        db.add_book_top(top, None, venue=venue)
        if duplicate and number == 12:
            db.add_book_top(top, None, venue=venue)
    db.c.execute("INSERT INTO collector_publication(singleton,through) VALUES(1,?)", (iso(THROUGH),))
    db.c.close()
    account_root = tmp_path / "account"
    frozen = freeze_source(account_root, {"kind": "NATIVE_MARKET_DB", "path": str(root)})
    return account_root, frozen


def account(held=False):
    rows = [{"asset": "USDT", "class": "ASSET_AVAILABLE", "quanta": "200000000"}]
    if held:
        rows.append({"asset": "BTC", "class": "ASSET_AVAILABLE", "quanta": "100000000"})
    return {"report": {"account": {"balances": rows}}}


@pytest.mark.parametrize("venue", ["wallex", "nobitex"])
def test_native_instrument_kind_cannot_be_reinterpreted_as_spot(tmp_path, venue):
    root, frozen = archive(tmp_path, venue=venue, kind="FUTURE")
    with pytest.raises(ValueError, match="spot"):
        evaluate_source(root, frozen, validate_request(request(venue)), account(), THROUGH)


def test_signal_preserves_last_closed_bar_and_original_market_clocks(tmp_path):
    root, frozen = archive(tmp_path)
    result = evaluate_source(root, frozen, validate_request(request()), account(), THROUGH)
    signal, = result["signals"]
    market, = result["markets"]
    assert signal["native_action"] == "BUY_REQUEST" and signal["warmup_bars"] == 5
    assert signal["last_bar"]["close"] == Decimal("129.5")
    assert signal["last_bar"]["end"] == signal["last_bar"]["avail"] == THROUGH
    assert market["bid"] == "130" and market["observed_at"] == iso(THROUGH - timedelta(seconds=2))
    assert market["available_at"] == iso(THROUGH)
    held = evaluate_source(root, frozen, request(), account(held=True), THROUGH)
    assert held["signals"][0]["native_action"] == "HOLD"
    assert held["signals"][0]["signal_id"] == signal["signal_id"]


@pytest.mark.parametrize("mutation,reason", [({"skip_minute": 2}, "interpolate"),
    ({"duplicate": True}, "unambiguous")])
def test_native_bar_gaps_and_duplicate_receipts_are_refused(tmp_path, mutation, reason):
    root, frozen = archive(tmp_path, **mutation)
    with pytest.raises(ValueError, match=reason):
        evaluate_source(root, frozen, request(), account(), THROUGH)


def test_new_computation_cannot_refresh_an_expired_original_closed_bar(tmp_path):
    root, frozen = archive(tmp_path)
    value = request()
    value["max_bar_age_seconds"] = 1
    with pytest.raises(ValueError, match="closed bar is stale"):
        evaluate_source(root, frozen, value, account(), THROUGH + timedelta(seconds=2))
