"""Collect public reference prices and persist each receipt in its own research journal."""
import json
from datetime import UTC, datetime
from urllib.error import URLError

from replay_paths import ROOT

from gym.adapters.global_feed import collect_bybit_tickers
from gym.domain.model import iso
from gym.services._journal_lock import append_jsonl, journal_lock


def main():
    root = ROOT / "data/research/global-reference"
    for category in ("spot", "linear"):
        path = root / f"bybit-{category}.jsonl"
        try:
            rows = collect_bybit_tickers(category)
            receipt = {"status": "OBSERVED" if rows else "NO_SUPPORTED_MARKETS", "rows": rows}
        except (URLError, ValueError, KeyError, ArithmeticError, OSError) as error:
            receipt = {"status": "UNAVAILABLE", "error": str(error), "rows": []}
        receipt.update(observed_at=iso(datetime.now(UTC)), venue="bybit", market=category)
        with journal_lock(path):
            append_jsonl(path, json.dumps(receipt, sort_keys=True))
        print(json.dumps({k: v for k, v in receipt.items() if k != "rows"}
                         | {"observations": len(receipt["rows"])}))


if __name__ == "__main__":
    main()
