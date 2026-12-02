"""Measure the primary collector's durable socket burst on a scratch database."""

import argparse
import asyncio
import json
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace

from aiohttp import WSMsgType

from gym.adapters.store import MarketDB, SegmentWriter
from gym.domain.model import now_utc
from gym.services.collector import Collector
from gym.services.replay_input_audit import audit_replay_inputs


async def run(root, messages):
    db = MarketDB(root / "market.db")
    with closing(db.c):
        with closing(SegmentWriter(root / "raw", db)) as segments:
            collector = Collector(db, segments, ["BTCUSDT"])
            began = now_utc()
            raw = json.dumps({"push": {"channel": "public:BTCUSDT@trade", "pub": {"data": {
                "timestamp": began.isoformat(), "price": "99", "quantity": "1", "isBuyOrder": False,
            }}}})

            async def arriving():
                for _ in range(messages):
                    yield SimpleNamespace(type=WSMsgType.TEXT, data=raw)

            batches = []
            original = segments.write_batch

            def count_batch(frames):
                batch = tuple(frames)
                batches.append(len(batch))
                return original(batch)

            segments.write_batch = count_batch
            started = perf_counter()
            await collector._stream_ws(None, arriving(), {})
            elapsed = perf_counter() - started
            segments.close()
        report = audit_replay_inputs(db, [segments.root], "BTCUSDT", began, now_utc(), max_rows=messages)
        if not report["verified"] or report["trade_rows_matched"] != messages:
            raise RuntimeError("collector failed to persist and verify every synthetic trade")
        return {"indexed_frames_per_second": round(messages / elapsed), "durable_trade_rows": messages,
                "synced_batches": len(batches), "largest_batch": max(batches), "scope": "LOCAL_SYNTHETIC_BURST"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--messages", type=int, default=2000)
    parser.add_argument("--minimum-rate", type=int, default=2000)
    args = parser.parse_args()
    if not 1 <= args.messages <= 100_000 or args.minimum_rate < 1:
        parser.error("messages must be in 1..100000 and rate must be positive")
    with TemporaryDirectory(prefix="gym-v51-ingestion-") as tmp:
        result = asyncio.run(run(Path(tmp), args.messages))
    print(json.dumps(result, sort_keys=True))
    return 0 if result["indexed_frames_per_second"] >= args.minimum_rate else 2


if __name__ == "__main__":
    raise SystemExit(main())
