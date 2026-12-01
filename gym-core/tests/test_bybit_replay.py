import json
from contextlib import closing
from datetime import UTC, datetime, timedelta

import pytest

from gym.adapters.store import MarketDB, SegmentWriter
from gym.cli import main
from gym.domain.model import iso
from gym.services import bybit_capture
from gym.services.collector import Collector

START = datetime(2026, 11, 30, 12, tzinfo=UTC)


@pytest.mark.parametrize(("venue", "category"), [("bybit", "spot"), ("bybit-linear", "linear")])
def test_uses_pinned_opening_snapshot_and_availability(tmp_path, monkeypatch, capsys, venue, category):
    root = tmp_path / "live"
    db = MarketDB(root / "market.db")
    start, end = START + timedelta(milliseconds=500), START + timedelta(seconds=2)
    with closing(db.c), closing(SegmentWriter(root / "raw", db)) as archive:
        capture = bybit_capture.BybitDepthCapture(Collector(db, archive, None), category)
        states = {}
        for n, (kind, received, availability, asks) in enumerate((
            ("snapshot", START, START + timedelta(milliseconds=200), [["11", "2"]]),
            ("delta", START + timedelta(milliseconds=650), START + timedelta(milliseconds=850), [["11", "0"], ["12", "3"]]),
        )):
            stamp = int(received.timestamp() * 1000)
            raw = json.dumps({"topic": "orderbook.50.BTCUSDT", "type": kind, "ts": stamp - 1, "cts": stamp - 2,
                              "data": {"s": "BTCUSDT", "u": 20 + n, "seq": 400 + 100 * n, "b": [["9", "2"]], "a": asks}})
            ref = archive.write(capture.source, raw, received)
            records = []
            capture._frame(raw, received, ref, 1, states, records)
            monkeypatch.setattr(bybit_capture, "now_utc", lambda at=availability: at)
            bybit_capture.write_bybit_depth(db, ("bybit_depth", tuple(records)))
        archive.write(capture.source, "{}", end)
        archive.close()
        args = ["--data", str(tmp_path)]
        pin = [*args, "pin-l2-dataset", "bybit-test", "BTCUSDT", iso(start), iso(end), "--venue", venue]
        assert main(pin) == 0
        pinned = json.loads(capsys.readouterr().out)
        assert pinned["dataset_window"]["capture_receipts"]["rows"] == 2 and pinned["clock"] == "AVAILABILITY"
        request = {"symbol": "BTCUSDT", "venue": venue, "from": iso(start), "to": iso(end), "dataset_id": "bybit-test",
                   "max_book_age_us": 2_000_000,
                   "latencies": dict.fromkeys(("feed_us", "compute_us", "submit_us", "match_us", "cancel_us", "report_us"), 0),
                   "orders": [{"id": symbol, "side": "BUY", "limit_price": "12", "quantity": "1",
                               "decision_at": iso(START + timedelta(milliseconds=ms)), "cancel_at": None}
                              for symbol, ms in (("opening", 600), ("next", 900))]}
        path = tmp_path / "replay.json"
        path.write_text(json.dumps(request), encoding="utf-8")
        replay = [*args, "research", "l2-depth-replay", str(path)]
        assert main(replay) == 0
        output = json.loads(capsys.readouterr().out)
        assert [row["fills"][0]["price"] for row in output["orders"]] == ["11", "12"]
        assert main([*args, "research", "l2-queue-replay", str(path)]) == 3
        assert json.loads(capsys.readouterr().out)["inputs"]["reason"] == "BYBIT_QUEUE_TRADE_INPUTS_UNAVAILABLE"
        db.c.execute("UPDATE book_top SET ts_avail=? WHERE instrument_id=? AND provider_seq=20",
                     (iso(START + timedelta(milliseconds=250)), venue + ":BTCUSDT"))
        assert main(replay) == 3
        assert json.loads(capsys.readouterr().out)["inputs"]["reason"] == "DATASET_WINDOW_OR_VINTAGES_MISMATCH"
        db.c.execute("UPDATE book_top SET ask='10' WHERE instrument_id=? AND provider_seq=20", (venue + ":BTCUSDT",))
        assert main(replay) == 3
        assert json.loads(capsys.readouterr().out)["inputs"]["reason"] == "BYBIT_DEPTH_RECEIPT_MISMATCH"


@pytest.mark.parametrize(("venue", "category"), [("bybit", "spot"), ("bybit-linear", "linear")])
def test_queue_replay_counts_distinct_trade_ids_once_and_excludes_non_displayed_prints(tmp_path, monkeypatch, capsys, venue, category):
    root = tmp_path / "live"
    db = MarketDB(root / "market.db")

    def at(ms):
        return START + timedelta(milliseconds=ms)

    def trade(ident, stamp, **flags):
        return {"T": stamp - 2, "s": "BTCUSDT", "S": "Sell", "v": "2", "p": "9", "i": ident, "seq": 25, **flags}

    with closing(db.c), closing(SegmentWriter(root / "raw", db)) as archive:
        capture = bybit_capture.BybitDepthCapture(Collector(db, archive, None), category)
        stamp = int(START.timestamp() * 1000)
        states = {}
        for ms, availability, message in (
            (0, 20, {"topic": "orderbook.50.BTCUSDT", "type": "snapshot", "ts": stamp - 1, "cts": stamp - 2,
                     "data": {"s": "BTCUSDT", "u": 20, "seq": 400, "b": [["9", "2"]], "a": [["11", "2"]]}}),
            (100, 120, {"topic": "publicTrade.BTCUSDT", "type": "snapshot", "ts": stamp + 99,
                        "data": [trade("opening-coverage", stamp + 99)]}),
            (750, 900, {"topic": "publicTrade.BTCUSDT", "type": "snapshot", "ts": stamp + 749,
                        "data": [trade(name, stamp + 749) for name in ("first", "first", "second")] +
                        [trade("block", stamp + 749, BT=True), trade("rpi", stamp + 749, RPI=True)]}),
            (1100, 2200, {"topic": "publicTrade.BTCUSDT", "type": "snapshot", "ts": stamp + 1099,
                          "data": [trade("after-cutoff", stamp + 1099)]}),
        ):
            raw = json.dumps(message)
            ref = archive.write(capture.source, raw, at(ms))
            records = []
            capture._frame(raw, at(ms), ref, 1, states, records)
            available_at = at(availability)
            monkeypatch.setattr(bybit_capture, "now_utc", lambda value=available_at: value)
            bybit_capture.write_bybit_depth(db, ("bybit_depth", tuple(records)))
        archive.write(capture.source, "{}", at(2000))
        archive.close()
        assert db.c.execute("SELECT COUNT(*) FROM trades").fetchone() == (4,)
        args = ["--data", str(tmp_path)]
        assert main([*args, "pin-l2-dataset", "queue-bybit", "BTCUSDT", iso(at(500)), iso(at(2000)),
                     "--venue", venue, "--fidelity", "QUEUE_REACTIVE_L2"]) == 0
        pinned = json.loads(capsys.readouterr().out)
        assert pinned["trade_prints"] == 2 and pinned["dataset_window"]["trade_receipts"]["rows"] == 4
        request = {"symbol": "BTCUSDT", "venue": venue, "from": iso(at(500)), "to": iso(at(2000)),
                   "dataset_id": "queue-bybit", "max_book_age_us": 2_000_000,
                   "latencies": dict.fromkeys(("feed_us", "compute_us", "submit_us", "match_us", "cancel_us", "report_us"), 0),
                   "orders": [{"id": "passive", "side": "BUY", "limit_price": "9", "quantity": "1",
                               "decision_at": iso(at(600)), "cancel_at": None}]}
        path = tmp_path / "queue.json"
        path.write_text(json.dumps(request), encoding="utf-8")
        command = [*args, "research", "l2-queue-replay", str(path)]
        assert main(command) == 0
        output = json.loads(capsys.readouterr().out)
        fills = next(iter(output["assumptions"].values()))[0]["fills"]
        assert len(fills) == 1 and fills[0]["quantity"] == "1"
        db.c.execute("UPDATE trades SET qty='9' WHERE trade_id='second'")
        assert main(command) == 3
        assert json.loads(capsys.readouterr().out)["inputs"]["reason"] == "BYBIT_TRADE_RECEIPT_MISMATCH"
