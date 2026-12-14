"""The private reader only permits explicit bounded GETs; no funded writes."""
import asyncio
import json
from contextlib import asynccontextmanager

import pytest

from gym.adapters.wallex_account_read import ReadUncertain, WallexAccountReader


class Stream:
    def __init__(self, raw):
        self.raw = raw

    async def iter_chunked(self, chunk):
        for offset in range(0, len(self.raw), chunk):
            yield self.raw[offset:offset+chunk]


class Response:
    def __init__(self, status, data):
        self.status = status
        self.content = Stream(data)


class Session:
    def __init__(self, status=200, data=None):
        self.status = status
        self.data = json.dumps(data or {}).encode()
        self.paths = []

    @asynccontextmanager
    async def get(self, url, **kwargs):
        self.paths.append((url, kwargs))
        yield Response(self.status, self.data)


def run(coro):
    return asyncio.run(coro)


def test_read_only_fetches_balances_and_fails_on_unknown_shape():
    session = Session(data={"success": True, "result": {"balances": {"USDT": {
        "asset": "USDT", "faName": "تتر", "value": "1.20", "locked": "0.1", "is_dust": False}}}})
    result = run(WallexAccountReader(session).balances())
    assert result == {"USDT": {"value": "1.20", "locked": "0.1"}}
    assert session.paths[0][0].endswith("/v1/account/balances")
    assert session.paths[0][1]["allow_redirects"] is False
    bad = Session(data={"success": True, "result": {"balances": {"USDT": {"value": 1.2, "locked": "0.1"}}}})
    with pytest.raises((TypeError, ValueError)):
        run(WallexAccountReader(bad).balances())


def test_read_only_manual_order_preserves_status_and_unverified_settlement():
    session = Session(data={"success": True, "result": {
        "clientOrderId": "outside-001", "status": "UNRECOGNIZED-WALLEX-STATUS", "executedQty": "0.001",
        "symbol": "BTCUSDT", "api_key": "SECRET-MUST-NOT-ECHO"}})
    result = run(WallexAccountReader(session).manual_order("outside-001"))
    assert result == {"client_id": "outside-001", "status": "UNRECOGNIZED-WALLEX-STATUS",
                      "filled": "0.001", "symbol": "BTCUSDT"}
    assert "SECRET-MUST-NOT-ECHO" not in str(result)
    assert session.paths[0][0].endswith("/v1/account/orders/outside-001")


def test_manual_order_reads_official_executed_qty_not_guessed_keys():
    session = Session(data={"success": True, "result": {"clientOrderId": "m-1", "status": "NEW", "filled": "9"}})
    assert run(WallexAccountReader(session).manual_order("m-1"))["filled"] is None


def test_transport_errors_do_not_assert_order_absence_or_retry():
    for status in (301, 401, 404, 429, 500):
        session = Session(status=status)
        with pytest.raises(ReadUncertain):
            run(WallexAccountReader(session).manual_order("manual-1"))
        assert len(session.paths) == 1


def test_bounded_json_and_validated_order_id():
    session = Session(data={"success": True, "result": {}})
    with pytest.raises(ValueError):
        run(WallexAccountReader(session).manual_order("../../delete"))
    assert session.paths == []
    session.data = b'{"success":true,"result":{' + b"x" * 300000 + b"}}"
    with pytest.raises(ReadUncertain):
        run(WallexAccountReader(session, max_body=16384).balances())
    assert len(session.paths) == 1


def test_no_funded_operation_api_is_exposed():
    client = WallexAccountReader(Session())
    assert not any(hasattr(client, name) for name in ("post", "delete", "cancel_order", "place_order", "transfer"))
    with pytest.raises(ValueError):
        WallexAccountReader(Session(), base_url="http://evil.example")


@pytest.mark.parametrize("kind,path", [("OPEN", "openOrders"), ("HISTORY", "orders")])
def test_order_pages_use_only_bounded_fixed_get_and_do_not_infer_absence(kind, path):
    from gym.adapters.wallex_order_evidence import InvalidOrderEvidence
    session = Session(data={"success": True, "result": {}})
    reader = WallexAccountReader(session)
    for page, count in ((0, 10), (1001, 10), (True, 10), (1, 101)):
        with pytest.raises(InvalidOrderEvidence):
            run(reader.order_page(kind=kind, page=page, per_page=count))
    assert session.paths == []
    result = run(reader.order_page(kind=kind, page=2, per_page=10))
    assert session.paths[0][0] == f"https://api.wallex.ir/v1/account/{path}?page=2&per_page=10"
    assert session.paths[0][1]["allow_redirects"] is False
    assert not result["absence_proven"] and not result["collection_complete"]
    for unsafe in (f"/v1/account/{path}?page=1&per_page=10&next=external",
                   f"/v1/account/{path}?page=1001&per_page=10",
                   f"/v1/account/{path}?page=1&per_page=101"):
        with pytest.raises(ValueError, match="allowlist"):
            run(reader._get(unsafe))
    assert len(session.paths) == 1

def test_fee_rates_parse_documented_per_symbol_shape_exactly():
    session = Session(data={"success": True, "result": {"BTCUSDT": {
        "makerFeeRate": "0.0015", "takerFeeRate": "0.0025", "recent_days_sum": 0},
        "levels": [], "user": {"coin_levels": [], "latestTradesSum": 0}}})
    assert run(WallexAccountReader(session).fee_rates()) == {"BTCUSDT": {"maker": "0.0015", "taker": "0.0025"}}
    for bad in ({"BTCUSDT": {"makerFeeRate": 0.001, "takerFeeRate": "0.002"}},
                {"BTCUSDT": {"makerFeeRate": "NaN", "takerFeeRate": "0.002"}},
                {"BTCUSDT": {"makerFeeRate": "0.001", "takerFeeRate": "1"}}):
        with pytest.raises(ReadUncertain):
            run(WallexAccountReader(Session(data={"success": True, "result": bad})).fee_rates())


@pytest.mark.parametrize("rows", [
    {"BTCUSDT": {"takerFeeRate": "0.002"}},
    {"BTCUSDT": {"makerFeeRate": "1e-999999999", "takerFeeRate": "0.002"}},
    {"BTCUSDT": {"makerFeeRate": "0e999999999", "takerFeeRate": "0.002"}},
    {"BTCUSDT": {"makerFeeRate": "0.001", "takerFeeRate": "0.002"},
     "btcusdt": {"makerFeeRate": "0.001", "takerFeeRate": "0.002"}},
])
def test_fee_rates_reject_incomplete_duplicate_or_unbounded_rows(rows):
    with pytest.raises(ReadUncertain):
        run(WallexAccountReader(Session(data={"success": True, "result": rows})).fee_rates())


def test_read_only_fee_probe_preserves_unknown_contract_and_redacts_private_fields():
    session = Session(data={"success": True, "result": {
        "makerFee": "0.001", "takerFee": "0.002",
        "api_key": "SECRET-MUST-NOT-ESCAPE"}})
    result = run(WallexAccountReader(session).fee_observation())
    assert result == {
        "resource": "FEES", "state": "UNVERIFIED_CONTRACT",
        "method_certified": False, "funded_authority": False,
    }
    assert "SECRET" not in str(result)
    assert session.paths[0][0].endswith("/v1/account/fee")
    for status in (301, 401, 404, 429, 500):
        with pytest.raises(ReadUncertain):
            run(WallexAccountReader(Session(status=status)).fee_observation())


@pytest.mark.parametrize("echo", [None, "other-order", "MANUAL-1"])
def test_manual_order_summary_requires_exact_venue_order_identity(echo):
    row = {"status": "NEW", "symbol": "BTCUSDT", "executedQty": "0"}
    if echo is not None:
        row["clientOrderId"] = echo
    session = Session(data={"success": True, "result": row})
    with pytest.raises(ReadUncertain, match="identity"):
        run(WallexAccountReader(session).manual_order("manual-1"))
    assert len(session.paths) == 1


@pytest.mark.parametrize("amount", ["1e2000", "1e-2000", "0e-2000", "1" * 81])
def test_manual_order_summary_bounds_exact_decimal_before_formatting(amount):
    session = Session(data={"success": True, "result": {
        "clientOrderId": "manual-1", "status": "NEW", "executedQty": amount}})
    with pytest.raises(ReadUncertain, match="quantity|precision|decimal"):
        run(WallexAccountReader(session).manual_order("manual-1"))


def test_manual_order_summary_rejects_reported_quantity_above_order_size():
    session = Session(data={"success": True, "result": {
        "clientOrderId": "manual-1", "status": "NEW", "executedQty": "2", "origQty": "1"}})
    with pytest.raises(ReadUncertain, match="quantity exceeds"):
        run(WallexAccountReader(session).manual_order("manual-1"))


@pytest.mark.parametrize("status", [" ", "<script>", "x" * 129])
def test_manual_order_summary_rejects_invalid_raw_status(status):
    session = Session(data={"success": True, "result": {"clientOrderId": "manual-1", "status": status}})
    with pytest.raises(ReadUncertain, match="status|state"):
        run(WallexAccountReader(session).manual_order("manual-1"))


def test_manual_order_summary_retains_optional_fields_and_exact_display():
    session = Session(data={"success": True, "result": {
        "clientOrderId": "manual-1", "status": "NEW", "executedQty": "0.0000001200"}})
    assert run(WallexAccountReader(session).manual_order("manual-1")) == {
        "client_id": "manual-1", "status": "NEW", "filled": "0.0000001200", "symbol": None}
