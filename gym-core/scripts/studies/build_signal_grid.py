"""Rebuild the prospective spot model search from the frozen December evidence."""

from __future__ import annotations

import csv
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from gym.domain.bars import FEASIBLE_SIGNAL_RESOLUTIONS
from gym.research.studies.signal_grid import signal_grid
from scripts.studies import dominated_markets_study as study

BEFORE = "2026-12-17T14:00:00.000000Z"
OUT = study.REPORT_PATH.parent


def clock_panels():
    """The two archived tables have different oracle columns but five final IC scenarios."""
    panels = {}
    key = None
    for line in (
        (OUT / "clock-feasibility-bound.md").read_text(encoding="utf-8").splitlines()
    ):
        if line.startswith("### "):
            key = None
            if line.startswith(("### Wallex Live ", "### Wallex Multi-Year ")):
                key = (line.split("`")[1], line.split()[2])
                panels[key] = {}
        if key is None or not line.startswith("| `"):
            continue
        row = [x.strip(" %`") for x in line.strip("|").split("|")]
        if len(row) != (11 if key[1] == "Live" else 10):
            raise ValueError(f"Unexpected clock table format for {key}")
        if "n/a" in row:
            continue
        name = "1day" if row[0] == "1d" else row[0]
        panels[key][name] = (-float(row[3]), *map(float, row[-5:]))
    if not panels:
        raise ValueError("Missing Wallex clock panels")
    return panels


def candidates():
    with study.NBX_CSV.open(encoding="utf-8-sig") as src:
        for row in csv.DictReader(src):
            for quote in ("usdt", "tmn"):
                if (
                    row[f"{quote}_stats"] == "open"
                    and row[f"{quote}_book"] == "two_sides"
                    and float(row[f"{quote}_ask"]) > float(row[f"{quote}_bid"]) > 0
                ):
                    yield "nobitex", row["symbol"] + quote.upper()
    with closing(
        sqlite3.connect(study.MARKET_DB.as_uri() + "?mode=ro", uri=True)
    ) as db:
        for (instrument,) in db.execute(
            "SELECT DISTINCT instrument_id FROM venue_candles WHERE resolution='1d' "
            "AND instrument_id LIKE 'wallex:%' AND fetched_at < ?",
            (BEFORE,),
        ):
            yield "wallex", instrument.split(":", 1)[1]


def main() -> None:
    with (OUT / "market-audit.csv").open(encoding="utf-8") as f:
        markets = list(csv.DictReader(f))
    with (OUT / "clock-audit.csv").open(encoding="utf-8") as f:
        trials = list(csv.DictReader(f))
    universe = {(r["venue"], r["symbol"]) for r in markets}
    expected = {(v, s, c) for v, s in universe for c in FEASIBLE_SIGNAL_RESOLUTIONS}
    if (
        not universe
        or len(markets) != len(universe)
        or len(trials) != len(expected)
        or expected != {(r["venue"], r["symbol"], r["clock"]) for r in trials}
    ):
        raise ValueError("Incomplete or duplicated audit rows")
    removed = {
        (r["venue"], r["symbol"]): r["removed_for"] for r in markets if r["removed_for"]
    }
    clocks = {}
    for r in trials:
        if r["replacement"]:
            clocks.setdefault((r["venue"], r["symbol"]), {})[r["clock"]] = r[
                "replacement"
            ]
    grid = signal_grid(universe, removed, clocks)
    report = {
        "scope": "Prospective $250 USDT-equivalent spot research only",
        "as_of_utc": "2026-12-17T16:00:00Z",
        "min_correlation": 0.80,
        "min_correlation_recent90": 0.70,
        "removed_markets": {f"{v}:{s}": a for (v, s), a in sorted(removed.items())},
        "removed_clocks": {
            f"{v}:{s}": cuts for (v, s), cuts in clocks.items() if (v, s) in grid
        },
    }
    (OUT / "signal-exclusions.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    with (OUT / "signal-grid.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["venue", "symbol", "signal_clocks"])
        for (venue, symbol), resolutions in grid.items():
            writer.writerow([venue, symbol, " ".join(resolutions)])
    print(
        f"{len(universe)} venue pairs -> {len(grid)} pairs, {sum(map(len, grid.values()))} trials"
    )
    print("Market replacements", removed)
    print("Clock replacements", clocks)


if __name__ == "__main__":
    main()
