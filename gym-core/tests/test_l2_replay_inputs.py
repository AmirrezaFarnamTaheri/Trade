import json
from contextlib import closing
from datetime import timedelta
from decimal import Decimal

import pytest

from gym.adapters.store import MarketDB, SegmentWriter, compact_quotes
from gym.cli import main
from gym.domain.model import QualityLimits, iso
from gym.services import nobitex_capture
from gym.services.research_actions import research_action

from .support import START


@pytest.fixture
def l2_capture(tmp_path):
    root = tmp_path / "live"
    depth = json.dumps({"result": {
        "bid": [{"price": "99", "quantity": "2"}, {"price": "98", "quantity": "3"}],
        "ask": [{"price": "101", "quantity": "4"}],
    }})
    trade_at = START + timedelta(seconds=1)
    end = START + timedelta(seconds=2)
    trade = json.dumps({"push": {"channel": "public:BTCUSDT@trade", "pub": {"data": {
        "timestamp": iso(trade_at), "price": "99", "quantity": "1", "isBuyOrder": False,
    }}}})
    db = MarketDB(root / "market.db")
    with closing(db.c):
        with closing(SegmentWriter(root / "raw", db)) as writer:
            writer.write_batch((
                ("rest:/v1/depth?symbol=BTCUSDT", depth, START),
                ("rest:/v1/depth?symbol=BTCUSDT", depth, START + timedelta(milliseconds=500)),
                ("ws", trade, trade_at),
                ("ws", "{}", end),
            ))
            path = writer.path
        yield db, path, {"symbol": "BTCUSDT", "from": iso(START), "to": iso(end), "fidelity": "L2_DEPTH"}


@pytest.mark.parametrize("fidelity", ["L2_DEPTH", "QUEUE_REACTIVE_L2"])
def test_research_cli_verifies_sealed_raw_depth_and_trade_inputs(tmp_path, l2_capture, fidelity, capsys):
    _, _, request = l2_capture
    payload = tmp_path / "l2.json"
    payload.write_text(json.dumps({**request, "fidelity": fidelity}), encoding="utf-8")
    assert main(["--data", str(tmp_path), "research", "l2-replay-inputs", str(payload)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "RAW_INPUTS_VERIFIED"
    assert report["clock"] == "RECEIPT" and report["fidelity"] == fidelity
    assert report["depth_frames"] == 2 and report["trade_prints"] == 1
    assert len(report["manifest"]) == 1


@pytest.mark.parametrize(("failure", "reason"), [
    ("missing", "MISSING_SEGMENT:"),
    ("damaged", "SEGMENT_DIGEST_MISMATCH:"),
    ("compacted", "COMPACTED"),
    ("gap", "REPORTED_DATA_GAP"),
    ("unbracketed", "UNBRACKETED_RECEIPT_WINDOW"),
    ("other-market", "TWO_SIDED_RAW_DEPTH_MISSING"),
])
def test_l2_replay_declines_unsupported_evidence(tmp_path, l2_capture, failure, reason):
    db, path, request = l2_capture
    if failure == "missing":
        path.rename(path.with_suffix(".unavailable"))
    elif failure == "damaged":
        with path.open("ab") as stream:
            stream.write(b"damaged")
    elif failure == "compacted":
        compact_quotes(db, START + timedelta(seconds=1), "1s", START + timedelta(seconds=2))
    elif failure == "gap":
        db.add_quality(START + timedelta(seconds=1), "BTCUSDT", "GAP", "source reconnect")
    elif failure == "unbracketed":
        request["to"] = iso(START + timedelta(seconds=3))
    elif failure == "other-market":
        request["symbol"] = "ETHUSDT"
    result = research_action(tmp_path / "live", "l2-replay-inputs", request)
    assert result["status"] == "FIDELITY_NOT_AVAILABLE"
    assert not result["verified"] and result["reason"].startswith(reason)


def test_l2_dataset_registration_pins_the_verified_manifest_once(tmp_path, l2_capture, capsys):
    db, _, request = l2_capture
    action = {**request, "dataset_id": "paper-depth-study"}
    assert research_action(tmp_path / "live", "l2-replay-inputs", action)["reason"] == "DATASET_MANIFEST_MISMATCH"
    args = ["--data", str(tmp_path), "pin-l2-dataset", action["dataset_id"], request["symbol"],
            request["from"], request["to"]]
    for _ in range(2):
        assert main(args) == 0
        assert json.loads(capsys.readouterr().out)["pinned"]
    assert db.c.execute("SELECT pinned_count FROM segments").fetchall() == [(1,)]
    result = research_action(tmp_path / "live", "l2-replay-inputs", action)
    assert result["verified"] and result["dataset_id"] == action["dataset_id"]
    shortened = {**action, "to": iso(START + timedelta(milliseconds=1500))}
    assert research_action(tmp_path / "live", "l2-replay-inputs", shortened)["reason"] == (
        "DATASET_WINDOW_OR_VINTAGES_MISMATCH"
    )


def test_nobitex_pin_and_replay_verify_capture_receipts_at_their_availability(tmp_path, monkeypatch, capsys):
    def at(ms):
        return START + timedelta(milliseconds=ms)

    root = tmp_path / "live"
    book_channel, trade_channel = "public:orderbook-BTCIRT", "public:trades-BTCIRT"
    instrument = nobitex_capture._instrument("BTCIRT")
    wire = nobitex_capture._NobitexConnection({book_channel: instrument, trade_channel: instrument}, 1, QualityLimits(), 20)
    wire.connected = True
    for number, offset in ((2, 30), (3, 40)):
        wire.acknowledge({"id": number, "subscribe": {"epoch": "nobitex-epoch", "positioned": True, "offset": offset}}, at(-1))
    stamp = int(at(-100).timestamp() * 1000)
    depth = {"asks": [["35010", "2"]], "bids": [["35000", "3"]], "lastUpdate": stamp}
    print_body = {"price": "35000", "volume": "1", "time": stamp, "type": "sell"}
    db = MarketDB(root / "market.db")
    with closing(db.c):
        with closing(SegmentWriter(root / "raw", db)) as archive:
            for channel, seq, body, received, available in (
                (book_channel, 31, depth, 0, 500),
                (book_channel, 32, depth, 1000, 1250),
                (trade_channel, 41, print_body, 1400, 2500),
            ):
                message = {"push": {"channel": channel, "pub": {"offset": seq, "data": json.dumps(body)}}}
                raw = json.dumps(message)
                ref = archive.write("ws:nobitex", raw + "\n" + raw if seq == 31 else raw, at(received))
                received_instrument, record, levels = wire.publication(message, at(received))
                available_at = at(available)
                monkeypatch.setattr(nobitex_capture, "now_utc", lambda value=available_at: value)
                nobitex_capture.write_nobitex_observation(db, ("nobitex_update", received_instrument, record, ref, levels))
            archive.write("ws:nobitex", "{}", at(2000))

        request = {"symbol": "BTCTMN", "venue": "nobitex", "from": iso(at(0)), "to": iso(at(2000))}
        base = ["--data", str(tmp_path)]
        assert main([*base, "pin-l2-dataset", "nobitex-window", "BTCTMN", request["from"], request["to"],
                     "--venue", "nobitex"]) == 0
        pinned = json.loads(capsys.readouterr().out)
        assert pinned["clock"] == "AVAILABILITY" and pinned["depth_frames"] == 2 and pinned["trade_prints"] == 0
        assert pinned["dataset_window"]["venue"] == "nobitex"
        assert pinned["dataset_window"]["capture_receipts"]["rows"] == 3
        request.update(dataset_id="nobitex-window", max_book_age_us=2_000_000)
        request["latencies"] = dict.fromkeys(("feed_us", "compute_us", "submit_us", "match_us", "cancel_us", "report_us"), 0)
        request["orders"] = [
            {"id": name, "side": "BUY", "limit_price": "3501", "quantity": "1", "decision_at": iso(at(ms)), "cancel_at": None}
            for name, ms in (("before-availability", 250), ("after-availability", 750))
        ]
        payload = tmp_path / "nobitex-replay.json"
        payload.write_text(json.dumps(request), encoding="utf-8")
        replay = [*base, "research", "l2-depth-replay", str(payload)]
        assert main(replay) == 0
        result = json.loads(capsys.readouterr().out)
        outcome = {row["id"]: row for row in result["orders"]}
        assert outcome["before-availability"]["state"] == "STALE_OR_MISSING_DECISION_BOOK"
        assert outcome["after-availability"]["fills"] == [{"price": "3501", "quantity": "1"}]

        queue_payload = {**request, "orders": [{**request["orders"][1], "limit_price": "3500"}]}
        payload.write_text(json.dumps(queue_payload), encoding="utf-8")
        assert main([*base, "research", "l2-queue-replay", str(payload)]) == 0
        queue = json.loads(capsys.readouterr().out)
        assert queue["status"] == "COUNTERFACTUAL_QUEUE_SENSITIVITY" and queue["inputs"]["trade_prints"] == 0
        payload.write_text(json.dumps(request), encoding="utf-8")

        db.c.execute("UPDATE book_top SET ts_avail=? WHERE instrument_id=? AND provider_seq=31",
                     (iso(at(400)), "nobitex:BTCTMN"))
        assert main(replay) == 3
        assert json.loads(capsys.readouterr().out)["inputs"]["reason"] == "DATASET_WINDOW_OR_VINTAGES_MISMATCH"
        db.c.execute("UPDATE book_top SET bid='3499' WHERE instrument_id=? AND provider_seq=31", ("nobitex:BTCTMN",))
        assert main(replay) == 3
        assert json.loads(capsys.readouterr().out)["inputs"]["reason"] == "NOBITEX_BOOK_RECEIPT_MISMATCH"
        db.c.execute("DELETE FROM book_top WHERE instrument_id=? AND provider_seq=31", ("nobitex:BTCTMN",))
        assert main(replay) == 3
        assert json.loads(capsys.readouterr().out)["inputs"]["reason"] == "UNATTESTED_NOBITEX_PUBLICATION"


def test_l2_registration_binds_vintages_at_the_dataset_cutoff(tmp_path, l2_capture, capsys):
    db, _, request = l2_capture
    candle = {"t": START, "o": 99, "h": 101, "l": 98, "c": 100, "v": 1}
    db.upsert_candles("BTCUSDT", "1min", [candle], START + timedelta(milliseconds=100))
    args = ["--data", str(tmp_path), "pin-l2-dataset", "with-vintages", request["symbol"],
            request["from"], request["to"]]
    assert main(args) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["dataset_window"]["candle_vintages"]["rows"] == 1
    action = {**request, "dataset_id": "with-vintages"}
    db.upsert_candles("BTCUSDT", "1min", [{**candle, "c": 101}], START + timedelta(seconds=3))
    assert research_action(tmp_path / "live", "l2-replay-inputs", action)["verified"]
    db.upsert_candles("BTCUSDT", "1min", [{**candle, "c": 98}], START + timedelta(seconds=1))
    rejected = research_action(tmp_path / "live", "l2-replay-inputs", action)
    assert rejected["reason"] == "DATASET_WINDOW_OR_VINTAGES_MISMATCH"
    assert db.l2_window("with-vintages") == first["dataset_window"]


def test_depth_replay_consumes_shared_levels_and_respects_match_time(tmp_path, l2_capture, capsys):
    _, _, window = l2_capture
    request = {key: value for key, value in window.items() if key != "fidelity"}
    request["dataset_id"] = "ioc-depth"
    request["max_book_age_us"] = 1_500_000
    request["latencies"] = {
        "feed_us": 30_000, "compute_us": 50_000, "submit_us": 50_000,
        "match_us": 50_000, "cancel_us": 10_000, "report_us": 70_000,
    }

    def order(order_id, at_ms, cancel_ms=None):
        return {"id": order_id, "side": "SELL", "limit_price": "98", "quantity": "3",
                "decision_at": iso(START + timedelta(milliseconds=at_ms)),
                "cancel_at": None if cancel_ms is None else iso(START + timedelta(milliseconds=cancel_ms))}

    request["orders"] = [order("second", 600), order("first", 200), order("cancelled", 900, 1010),
                         order("feed-delayed", 30), order("after-window", 1900)]
    payload = tmp_path / "ioc.json"
    payload.write_text(json.dumps(request), encoding="utf-8")
    cli = ["--data", str(tmp_path)]
    replay = [*cli, "research", "l2-depth-replay", str(payload)]
    assert main(replay) == 3
    assert json.loads(capsys.readouterr().out)["inputs"]["reason"] == "DATASET_MANIFEST_MISMATCH"
    assert main([*cli, "pin-l2-dataset", "ioc-depth", window["symbol"], window["from"], window["to"]]) == 0
    capsys.readouterr()
    assert main(replay) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "COUNTERFACTUAL_IOC_REPLAY" and not result["funded_authority"]
    outcomes = {row["id"]: row for row in result["orders"]}
    assert outcomes["first"]["fills"] == [{"price": "99", "quantity": "2"}, {"price": "98", "quantity": "1"}]
    assert outcomes["second"]["fills"] == [{"price": "98", "quantity": "2"}]
    assert outcomes["second"]["decision_side_refs"] == outcomes["second"]["match_side_refs"]
    assert outcomes["second"]["reported_at"] == iso(START + timedelta(milliseconds=820))
    assert outcomes["cancelled"]["state"] == "CANCELLED_BEFORE_MATCH" and outcomes["cancelled"]["fills"] == []
    assert outcomes["feed-delayed"]["state"] == "STALE_OR_MISSING_DECISION_BOOK"
    assert outcomes["after-window"]["state"] == "OUTSIDE_VERIFIED_WINDOW"


def test_queue_replay_uses_price_time_sensitivity_and_honors_cancel(tmp_path, capsys):
    root = tmp_path / "live"
    db = MarketDB(root / "market.db")

    def depth(quantity):
        return json.dumps({"result": {"bid": [{"price": "99", "quantity": quantity}],
                                      "ask": [{"price": "101", "quantity": "3"}]}})

    def at(ms):
        return START + timedelta(milliseconds=ms)

    def print_at(ms):
        return json.dumps({"push": {"channel": "public:BTCUSDT@trade", "pub": {"data": {
            "timestamp": iso(at(ms)), "price": "99", "quantity": "2", "isBuyOrder": True,
        }}}})

    origin = "rest:/v1/depth?symbol=BTCUSDT"
    with closing(db.c), closing(SegmentWriter(root / "raw", db)) as writer:
        writer.write_batch((
            (origin, depth("2"), START),
            (origin, depth("4"), at(400)),
            (origin, depth("2"), at(450)),
            ("ws", print_at(490), at(500)),
            ("ws", print_at(490), at(520)),
            ("ws", print_at(590), at(600)),
            ("ws", "{}", at(1000)),
        ))
    args = ["--data", str(tmp_path)]
    assert main([*args, "pin-l2-dataset", "maker", "BTCUSDT", iso(START), iso(at(1000))]) == 0
    capsys.readouterr()
    request = {"symbol": "BTCUSDT", "from": iso(START), "to": iso(at(1000)), "dataset_id": "maker",
               "max_book_age_us": 900_000, "latencies": {
                   "feed_us": 5_000, "compute_us": 50_000, "submit_us": 50_000, "match_us": 50_000,
                   "cancel_us": 20_000, "report_us": 30_000,
               }, "orders": [{"id": "maker-1", "side": "BUY", "limit_price": "99", "quantity": "2",
                              "decision_at": iso(at(100)), "cancel_at": iso(at(490))}]}
    payload = tmp_path / "queue.json"
    payload.write_text(json.dumps(request), encoding="utf-8")
    assert main([*args, "research", "l2-queue-replay", str(payload)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "COUNTERFACTUAL_QUEUE_SENSITIVITY"
    conservative, = report["assumptions"]["CONSERVATIVE"]
    central, = report["assumptions"]["CENTRAL"]
    optimistic, = report["assumptions"]["OPTIMISTIC"]
    assert conservative["state"] == central["state"] == "CANCELLED"
    assert conservative["fills"] == []
    assert optimistic["state"] == "FILLED"
    assert [Decimal(row["quantity"]) for row in central["fills"]] == [Decimal(1)]
    assert [Decimal(row["quantity"]) for row in optimistic["fills"]] == [Decimal(2)]
    assert central["reported_at"] == iso(at(540))
    assert optimistic["fills"][0]["at"] == iso(at(500))

    capacity = {"known_at": iso(START), "reference_nav_quote": "1000", "nav_grid_quote": ["10", "1000", "10000"],
                "volume_quote": "792", "base_increment": "1", "volatility_bps": "100", "impact_coefficient": "2",
                "fee_bps": "10", "replenishment_bps": "20", "gross_edge_bps": "300", "min_fill_ratio": "0.6"}
    scenario = {**request, "capacity": capacity}
    payload.write_text(json.dumps(scenario), encoding="utf-8")
    assert main([*args, "research", "l2-queue-replay", str(payload)]) == 0
    capacity_report = json.loads(capsys.readouterr().out)
    assert capacity_report["assumptions"] == report["assumptions"]
    curve = capacity_report["capacity_curve"]
    assert capacity_report["funded_authority"] is False
    assert curve["input_authority"] == "CALLER_SUPPLIED_COST_AND_EDGE_ASSUMPTIONS"
    modes = curve["assumptions"]
    conservative, central, optimistic = (modes[name]["points"][1] for name in
                                         ("CONSERVATIVE", "CENTRAL", "OPTIMISTIC"))
    assert conservative["status"] == "NO_MODELED_FILL"
    assert central["status"] == "BELOW_MINIMUM_FILL"
    assert optimistic["status"] == "POSITIVE_MODELED_EDGE"
    assert Decimal(optimistic["filled_quote"]) == Decimal("198")
    assert Decimal(optimistic["impact_cost_quote"]) == Decimal("1.98")
    assert Decimal(optimistic["replenishment_cost_quote"]) == Decimal("0.396")
    assert Decimal(optimistic["net_edge_quote"]) == Decimal("3.366")
    assert modes["OPTIMISTIC"]["points"][0]["status"] == "NO_ORDER_AT_LOT_INCREMENT"
    assert modes["OPTIMISTIC"]["points"][2]["status"] == "BELOW_MINIMUM_FILL"
    assert modes["OPTIMISTIC"]["largest_tested_positive_nav_quote"] == "1000"
    assert modes["CENTRAL"]["largest_tested_positive_nav_quote"] is None
    assert research_action(root, "l2-queue-replay", scenario) == capacity_report
    outside = {**scenario, "capacity": {**capacity, "volume_quote": "100"}}
    point = research_action(root, "l2-queue-replay", outside)["capacity_curve"]["assumptions"]["OPTIMISTIC"]["points"][1]
    assert point["status"] == "OUTSIDE_REPLAY_VOLUME"
    assert point["impact_cost_quote"] is point["net_edge_on_nav"] is None
    invalid = {**scenario, "capacity": {**capacity, "known_at": iso(at(1))}}
    with pytest.raises(ValueError, match="known by the replay start"):
        research_action(root, "l2-queue-replay", invalid)

    parent, = request["orders"]
    child = {**parent, "id": "replacement", "replaces": "maker-1", "quantity": "4", "cancel_at": None}
    request["orders"].append({**child, "decision_at": iso(at(530))})
    blocked = research_action(root, "l2-queue-replay", request)["assumptions"]["CONSERVATIVE"]
    assert blocked[-1]["state"] == "REPLACEMENT_WAITING_FOR_CANCEL_REPORT"
    request["orders"][-1]["decision_at"] = iso(at(550))
    results = research_action(root, "l2-queue-replay", request)["assumptions"]
    assert results["CONSERVATIVE"][-1]["state"] == "OPEN_AT_WINDOW_END"
    assert results["OPTIMISTIC"][-1]["state"] == "REPLACEMENT_WAITING_FOR_CANCEL_REPORT"

    request["private_report_us"] = {"order_ack": 80_000, "fill_report": 400_000, "cancel_ack": 10_000}
    request["orders"][-1]["decision_at"] = iso(at(520))
    report = research_action(root, "l2-queue-replay", request)
    parent_result, replacement = report["assumptions"]["CENTRAL"]
    assert parent_result["order_ack_at"] == iso(at(330))
    assert parent_result["reported_at"] == iso(at(520))
    assert parent_result["fills"][0]["at"] == iso(at(500))
    assert parent_result["fills"][0]["reported_at"] == iso(at(900))
    assert replacement["state"] == "REPLACEMENT_WAITING_FOR_CANCEL_REPORT"
    request["orders"][-1]["decision_at"] = iso(at(521))
    results = research_action(root, "l2-queue-replay", request)["assumptions"]
    assert results["CENTRAL"][-1]["state"] == "OPEN_AT_WINDOW_END"
    assert results["OPTIMISTIC"][0]["reported_at"] == iso(at(900))
    assert results["OPTIMISTIC"][-1]["state"] == "REPLACEMENT_WAITING_FOR_CANCEL_REPORT"
    request["private_report_us"]["cancel_ack"] = True
    with pytest.raises(ValueError, match="integer microseconds"):
        research_action(root, "l2-queue-replay", request)


def test_queue_size_reductions_preserve_priority_and_respect_fills_and_cancel(tmp_path, capsys):
    def at(ms):
        return START + timedelta(milliseconds=ms)

    def trade(ms, quantity):
        return ("ws", json.dumps({"push": {"channel": "public:BTCUSDT@trade", "pub": {"data": {
            "timestamp": iso(at(ms - 10)), "price": "99", "quantity": quantity, "isBuyOrder": True,
        }}}}), at(ms))

    root = tmp_path / "live"
    db = MarketDB(root / "market.db")
    origin = "rest:/v1/depth?symbol=BTCUSDT"
    depth = json.dumps({"result": {"bid": [{"price": "99", "quantity": "1"}],
                                  "ask": [{"price": "101", "quantity": "3"}]}})
    with closing(db.c), closing(SegmentWriter(root / "raw", db)) as writer:
        writer.write_batch(((origin, depth, START), trade(420, "4"), trade(630, "1.5"), ("ws", "{}", at(1000))))
    args = ["--data", str(tmp_path)]
    assert main([*args, "pin-l2-dataset", "maker", "BTCUSDT", iso(START), iso(at(1000))]) == 0
    capsys.readouterr()
    first = {"id": "first", "side": "BUY", "limit_price": "99", "quantity": "4",
             "decision_at": iso(at(100)), "cancel_at": None}
    second = {**first, "id": "second", "quantity": "2", "decision_at": iso(at(150)), "cancel_at": iso(at(680))}
    request = {"symbol": "BTCUSDT", "from": iso(START), "to": iso(at(1000)), "dataset_id": "maker",
               "max_book_age_us": 900_000, "latencies": {
                   "feed_us": 5_000, "compute_us": 50_000, "submit_us": 50_000, "match_us": 50_000,
                   "cancel_us": 20_000, "report_us": 30_000,
               }, "orders": [first, second]}
    baseline = research_action(root, "l2-queue-replay", request)["assumptions"]["CONSERVATIVE"]
    assert [Decimal(fill["quantity"]) for fill in baseline[0]["fills"]] == [Decimal(3), Decimal(1)]
    assert [Decimal(fill["quantity"]) for fill in baseline[1]["fills"]] == [Decimal("0.5")]
    assert "reductions" not in baseline[0]
    first["reductions"] = [{"decision_at": iso(at(ms)), "remaining_quantity": cap}
                           for ms, cap in [(300, "2"), (400, "0.5"), (680, "0.4"), (900, "0.3")]]
    second["reductions"] = [{"decision_at": iso(at(550)), "remaining_quantity": "0.25"}]
    payload = tmp_path / "reductions.json"
    payload.write_text(json.dumps(request), encoding="utf-8")
    assert main([*args, "research", "l2-queue-replay", str(payload)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["funded_authority"] is False
    for older, younger in report["assumptions"].values():
        assert older["state"] == "FILLED"
        assert younger["state"] == "CANCELLED"
        assert [Decimal(fill["quantity"]) for fill in older["fills"]] == [Decimal(3), Decimal("0.5")]
        assert [Decimal(fill["quantity"]) for fill in younger["fills"]] == [Decimal(1)]
        first_amend, second_amend, filled, outside = older["reductions"]
        assert first_amend["state"] == "ALREADY_AT_OR_BELOW_CAP"
        assert first_amend["remaining"] == "1"
        assert second_amend == {"state": "REDUCED", "remaining": "0.5", "requested_remaining": "0.5",
                                "decision_at": iso(at(400)), "match_at": iso(at(550)), "reported_at": iso(at(580))}
        assert filled["state"] == "ORDER_NOT_RESTING"
        assert outside["state"] == "OUTSIDE_VERIFIED_WINDOW"
        assert outside["reported_at"] is None
        cancelled, = younger["reductions"]
        assert cancelled["state"] == "ORDER_NOT_RESTING"
        assert cancelled["match_at"] == iso(at(700))
        assert cancelled["reported_at"] == younger["reported_at"] == iso(at(730))

    first["reductions"][1]["remaining_quantity"] = "3"
    with pytest.raises(ValueError, match="strictly decreasing size caps"):
        research_action(root, "l2-queue-replay", request)
    with pytest.raises(ValueError, match="expected exactly these fields"):
        research_action(root, "l2-depth-replay", request)


def test_queue_self_trade_prevention_cancels_only_crossing_older_orders(tmp_path, capsys):
    def at(ms):
        return START + timedelta(milliseconds=ms)

    def trade(ms, price, is_buy_order):
        return ("ws", json.dumps({"push": {"channel": "public:BTCUSDT@trade", "pub": {"data": {
            "timestamp": iso(at(ms - 1)), "price": price, "quantity": "1", "isBuyOrder": is_buy_order,
        }}}}), at(ms))

    root = tmp_path / "live"
    db = MarketDB(root / "market.db")
    origin = "rest:/v1/depth?symbol=BTCUSDT"
    depth = json.dumps({"result": {"bid": [{"price": "99", "quantity": "1"}],
                                  "ask": [{"price": "104", "quantity": "1"}]}})
    with closing(db.c), closing(SegmentWriter(root / "raw", db)) as writer:
        writer.write_batch(((origin, depth, START), trade(250, "102", True), trade(350, "101", True),
                            trade(450, "101", False), ("ws", "{}", at(800))))
    assert main(["--data", str(tmp_path), "pin-l2-dataset", "maker", "BTCUSDT", iso(START), iso(at(800))]) == 0
    capsys.readouterr()
    request = {"symbol": "BTCUSDT", "from": iso(START), "to": iso(at(800)), "dataset_id": "maker",
               "max_book_age_us": 600_000, "latencies": {
                   "feed_us": 0, "compute_us": 0, "submit_us": 5_000, "match_us": 5_000,
                   "cancel_us": 10_000, "report_us": 30_000,
               }, "orders": [
                   {"id": name, "side": side, "limit_price": price, "quantity": "1",
                    "decision_at": iso(at(decision)), "cancel_at": None}
                   for name, side, price, decision in [
                       ("outer", "BUY", "100", 100), ("crossed", "BUY", "101", 110),
                       ("filled", "BUY", "102", 120), ("crossed_second", "BUY", "101.5", 130),
                       ("would_cross_market", "SELL", "99", 200),
                       ("new", "SELL", "101", 300),
                   ]
               ]}
    report = research_action(root, "l2-queue-replay", request)
    for rows in report["assumptions"].values():
        by_id = {row["id"]: row for row in rows}
        assert by_id["outer"]["state"] == "OPEN_AT_WINDOW_END"
        assert by_id["would_cross_market"]["state"] == "POST_ONLY_REJECTED"
        assert by_id["filled"]["state"] == "FILLED"
        assert by_id["filled"]["fills"][0]["at"] == iso(at(250))
        for name in ("crossed", "crossed_second"):
            assert by_id[name]["state"] == "STP_CANCELLED"
            assert by_id[name]["cancelled_by_order_id"] == "new"
            assert by_id[name]["reported_at"] == iso(at(340))
            assert by_id[name]["fills"] == []
        assert by_id["new"]["state"] == "FILLED"
        assert by_id["new"]["fills"][0]["at"] == iso(at(450))
