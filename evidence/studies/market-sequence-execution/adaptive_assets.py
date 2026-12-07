"""Verify additional spot archives for a predeclared transfer panel."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from binance_bars import obtain

ASSETS = ("ADAUSDT", "LTCUSDT")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    items = [
        (symbol, year, month)
        for year in range(2023, 2027)
        for month in range(1, 11 if year == 2026 else 13)
        for symbol in ASSETS
    ]
    rows = {}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        retry = items
        for _ in range(3):
            tasks = {pool.submit(obtain, args.work, *item): item for item in retry}
            retry = []
            for task in as_completed(tasks):
                try:
                    name, result = task.result()
                except OSError:
                    retry.append(tasks[task])
                    continue
                rows[name] = result
            print("verified monthly archives", len(rows), "/", len(items), flush=True)
            if not retry:
                break
    if retry:
        raise RuntimeError(f"Unable to verify {len(retry)} monthly archives: {retry}")
    (args.work / "bars-adaptive-assets.json").write_text(
        json.dumps(rows, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
