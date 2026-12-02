import json
from contextlib import closing
from datetime import timedelta
from decimal import Decimal

import pytest

from gym.adapters.store import MarketDB, SegmentWriter
from gym.cli import main
from gym.domain.model import InstrumentId, iso, now_utc
from gym.services.l2_replay_inputs import _manifest
from gym.services.trading.reference_target_market_export import (
    load_reference_quote_turnover,
)
from gym.services.trading.reference_target_turnover import export_pinned_quote_turnover

from .support import START


@pytest.mark.parametrize(("fault", "reason"), [
    (None, None), ("bad_volume", "TURNOVER_CANDLE_VOLUME_MISMATCH"),
    ("offset_gap", "TURNOVER_TRADE_SEQUENCE_GAP"), ("no_offset", "TRADE_POSITION_UNAVAILABLE"),
])
def test_positioned_turnover_reconciles_exact_daily_volume_and_receipt_cutoff(tmp_path, capsys, fault, reason):
    period = START.replace(hour=0, minute=0, second=0, microsecond=0)
    end = period + timedelta(days=1)
    first, last = period - timedelta(seconds=2), end + timedelta(seconds=2)
    middle = period + timedelta(hours=12)
    symbol = "BTCUSDT"
    root = tmp_path / "live"
    db = MarketDB(root / "market.db")
    with closing(db.c):
        db.upsert_instrument(InstrumentId.wallex(symbol), {}, {}, "test", first)
        v = "3.25" if fault != "bad_volume" else "3"
        db.upsert_candles(symbol, "1d", [{"t": period, "o": 100, "h": 110, "l": 98, "c": 105, "v": v}], end)
        db.c.commit()

        def trade(offset, at, price, quantity):
            payload = {"push": {"channel": "public:BTCUSDT@trade", "pub": {"offset": offset, "data": {
                "timestamp": iso(at), "price": price, "quantity": quantity, "isBuyOrder": True,
            }}}}
            return ("ws", json.dumps(payload), at, {"connection_epoch": 1})

        first_trade = trade(11, period + timedelta(seconds=1), "100.25", "2")
        frames = [trade(10, first, "99", "4"), first_trade, first_trade,
                  trade(None if fault == "no_offset" else 13 if fault == "offset_gap" else 12, middle, "101", "1.25"),
                  trade(13, end, "99", "9"), ("ws", "{}", last)]
        frames += [("ws", "{}", period + timedelta(hours=i)) for i in range(1, 24) if i != 12]
        with closing(SegmentWriter(root / "raw", db)) as writer:
            writer.write_batch(sorted(frames, key=lambda row: row[2]))
        ids = ("turnover-before-noon", "turnover-after-noon")
        for identity, lo, hi in zip(ids, (first, middle), (middle, last), strict=True):
            pins = {row[1]: row[4] for row in _manifest(db, lo, hi)}
            db.pin_segments(identity, pins, window=(symbol, iso(lo), iso(hi)))
        checked = now_utc() + timedelta(seconds=2)
        if reason is not None:
            with pytest.raises(ValueError, match=reason):
                export_pinned_quote_turnover(db, root, symbol, end, checked, ids)
            return
        result = export_pinned_quote_turnover(db, root, symbol, end, checked, ids)
        assert result.quote_volume == Decimal("326.75")
        assert result.available_at >= last
        with pytest.raises(ValueError, match="TURNOVER_ARCHIVE_NOT_AVAILABLE_AT_CUTOFF"):
            export_pinned_quote_turnover(db, root, symbol, end, last, ids)

        request = tmp_path / "turnover-request.json"
        request.write_text(json.dumps({"through": iso(checked), "periods": [
            {"symbol": symbol, "period_end": iso(end), "dataset_ids": ids},
        ]}), encoding="utf-8")
        archive = tmp_path / "turnover.json"
        assert main(["--data", str(tmp_path), "export-target-turnover", str(request), "--output", str(archive)]) == 0
        report = json.loads(capsys.readouterr().out)
        assert load_reference_quote_turnover(archive, report["sha256"]) == (result,)
