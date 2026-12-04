import asyncio
import json
from types import SimpleNamespace

import pytest

from gym.adapters.positioned_publications import PositionedPublications, PublicationGap
from gym.adapters.store import read_segment
from gym.domain.model import now_utc
from tests.test_collector_websocket import Socket
from tests.test_collector_websocket import col as col

_CHANNEL = "public:BTCUSDT@trade"
_CONNECT = '{"id":1,"connect":{"client":"test"}}'


def test_offsets_are_only_enforced_after_positioned_subscription_receipt():
    at = now_utc()
    unknown = PositionedPublications([_CHANNEL])
    unknown.acknowledge({"id": 2, "subscribe": {}}, at)
    assert unknown.accept(_CHANNEL, {"offset": 5}, at)
    assert unknown.accept(_CHANNEL, {"offset": 9}, at)

    proof = PositionedPublications([_CHANNEL])
    proof.acknowledge({"id": 2, "subscribe": {"positioned": True, "epoch": "provider", "offset": 10}}, at)
    assert proof.accept(_CHANNEL, {"offset": 11, "data": {"price": 10}}, at)
    assert not proof.accept(_CHANNEL, {"offset": 11, "data": {"price": 10}}, at)
    with pytest.raises(PublicationGap, match="expected offset 12, received 11"):
        proof.accept(_CHANNEL, {"offset": 11, "data": {"price": 20}}, at)
    with pytest.raises(PublicationGap, match="missing or invalid"):
        proof.accept(_CHANNEL, {"data": {"price": 20}}, at)


def test_provider_gap_archives_received_batch_but_reconnects_before_publishing_suffix(col, monkeypatch):
    at = now_utc().isoformat()

    def receipt(epoch, offset):
        return json.dumps({"id": 4, "subscribe": {"positioned": True, "epoch": epoch, "offset": offset}})

    def trade(offset, price):
        data = {"timestamp": at, "price": str(price), "quantity": "1", "isBuyOrder": False}
        return json.dumps({"push": {"channel": _CHANNEL, "pub": {"data": data, "offset": offset}}})

    async def seed(*_args):
        pass

    async def one_batch(messages):
        yield [(message, now_utc()) async for message in messages]

    monkeypatch.setattr(col, "seed", seed)
    monkeypatch.setattr("gym.services.collector.receive_batches", one_batch)
    first = trade(11, 99)
    gap = trade(13, 110)
    suffix = trade(14, 120)
    resumed = trade(1, 101)
    initial = Socket([_CONNECT, receipt("first", 10), first, first, gap, suffix], close_code=None)
    next_socket = Socket([_CONNECT, receipt("second", 0), resumed])
    for socket in (initial, next_socket):
        session = SimpleNamespace(ws_connect=lambda *args, socket=socket, **kwargs: socket)
        assert asyncio.run(col._ws_once(session, ["BTCUSDT"], 1)) == socket.close_code
    rows = col.db.c.execute("SELECT price,connection_epoch FROM trades ORDER BY rowid").fetchall()
    assert [price for price, _ in rows] == ["99", "101"]
    assert rows[0][1] < rows[1][1]
    detail, begin, end = col.db.c.execute(
        "SELECT detail,window_start,window_end FROM quality_events WHERE flag='GAP' AND detail LIKE '%sequence gap%'",
    ).fetchone()
    assert "expected offset 12, received 13" in detail and begin <= end
    col.seg.close()
    retained = [raw["raw"] for raw in read_segment(col.seg.path)]
    assert retained.count(first) == 2 and retained.count(gap) == retained.count(suffix) == 1
