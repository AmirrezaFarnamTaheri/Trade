"""Verify the additional, predeclared SOL/LINK archive panel."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from binance_bars import obtain

SYMBOLS = ("SOLUSDT", "LINKUSDT")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    items = [
        (symbol, year, month)
        for year in range(2021, 2027)
        for month in range(1, (11 if year == 2026 else 13))
        for symbol in SYMBOLS
    ]
    sources = {}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs = [pool.submit(obtain, args.work, *item) for item in items]
        for job in as_completed(jobs):
            name, info = job.result()
            sources[name] = info
            if len(sources) % 20 == 0:
                print("transfer archives", len(sources), "/", len(items), flush=True)
    (args.work / "bars-transfer.json").write_text(
        json.dumps(sources, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
