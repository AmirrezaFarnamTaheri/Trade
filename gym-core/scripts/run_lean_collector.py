"""CLI runner for the low-footprint dual-venue L5 + candle collector."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from gym.data.lean_collector import DEFAULT_SYMBOLS, collect_snapshot


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path(r"D:\GitHub\Trade\data\live\lean_market.sqlite3"))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--symbols", nargs="*", default=list(DEFAULT_SYMBOLS))
    args = parser.parse_args(argv)
    print(json.dumps(collect_snapshot(args.db, tuple(args.symbols), dry_run=args.dry_run)))


if __name__ == "__main__":
    main()
