"""Extract a small, point-in-time Wallex replay tape without pinning a live WAL."""

import argparse
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

SYMBOLS = ("BTCUSDT", "ETHUSDT", "XRPUSDT")
WINDOWS = {
    "train": ("2026-11-19", "2026-11-30"),
    "validation": ("2026-11-30", "2026-12-03"),
    "test": ("2026-12-03", "2026-12-07T07:30:00"),
}
STEP = 15
OFFSETS = (0, 1, 2)
LEVELS = 5


def epoch(value):
    return int(datetime.fromisoformat(value).replace(tzinfo=UTC).timestamp())


def iso(timestamp):
    return (
        datetime.fromtimestamp(timestamp, UTC)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )


QUERY = """
WITH RECURSIVE ticks(t) AS (
    SELECT :start UNION ALL SELECT t + :step FROM ticks WHERE t + :step < :end
),
offsets(o) AS (VALUES (0), (1), (2))
SELECT t, o, b.rowid, b.ts_avail, b.flags, b.depth
FROM ticks CROSS JOIN offsets
LEFT JOIN book_top b ON b.rowid = (
    SELECT rowid FROM book_top
    WHERE instrument_id = :instrument
      AND ts_avail <= strftime('%Y-%m-%dT%H:%M:%S', t + o, 'unixepoch') || '.000000Z'
      AND ts_avail >= strftime('%Y-%m-%dT%H:%M:%S', t + o - 12, 'unixepoch') || '.000000Z'
    ORDER BY ts_avail DESC, rowid DESC
    LIMIT 1
)
"""


def extract(database, split, output):
    lower, upper = map(epoch, WINDOWS[split])
    ticks = np.arange(lower, upper, STEP, dtype=np.int64)
    shape = (len(SYMBOLS), len(ticks), len(OFFSETS))
    levels = np.zeros((*shape, 2, LEVELS, 2), dtype=np.float64)
    ids = np.zeros(shape, dtype=np.int64)
    age = np.full(shape, np.inf, dtype=np.float32)
    rules = np.zeros((len(SYMBOLS), len(ticks), 3), dtype=np.float64)
    output.parent.mkdir(parents=True, exist_ok=True)
    with closing(
        sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
    ) as conn:
        for market, symbol in enumerate(SYMBOLS):
            instrument = "wallex:" + symbol
            specs = conn.execute(
                "SELECT valid_from, spec FROM instrument_specs WHERE instrument_id=? AND valid_from<? "
                "ORDER BY valid_from",
                (instrument, iso(upper)),
            ).fetchall()
            spec_times = []
            spec_values = []
            for at, payload in specs:
                spec = json.loads(payload)
                if not {"amount_precision", "minQty", "minNotional"} <= spec.keys():
                    continue
                spec_times.append(datetime.fromisoformat(at).timestamp())
                step = 10.0 ** (-int(spec["amount_precision"]))
                spec_values.append(
                    (step, float(spec["minQty"]), float(spec["minNotional"]))
                )
            if not spec_values:
                raise ValueError(f"No historical quantity rules for {symbol}")
            keep = np.searchsorted(spec_times, ticks, side="right") - 1
            rules[market, keep >= 0] = np.asarray(spec_values)[keep[keep >= 0]]
            for start in range(lower, upper, 3600):
                rows = conn.execute(
                    QUERY,
                    {
                        "start": start,
                        "step": STEP,
                        "end": min(start + 3600, upper),
                        "instrument": instrument,
                    },
                ).fetchall()
                for timestamp, offset, row_id, available, flags, depth in rows:
                    flags = flags or ""
                    if not depth or any(
                        flag in flags for flag in ("STALE", "CROSSED", "GAP", "INVALID")
                    ):
                        continue
                    try:
                        book = [
                            np.asarray(side[:LEVELS], dtype=np.float64)
                            for side in json.loads(depth)
                        ]
                    except (ValueError, TypeError):
                        continue
                    if len(book) != 2 or any(
                        side.ndim != 2
                        or side.shape[1] != 2
                        or not len(side)
                        or not np.isfinite(side).all()
                        or (side <= 0).any()
                        for side in book
                    ):
                        continue
                    if book[0][0, 0] >= book[1][0, 0]:
                        continue
                    if np.any(np.diff(book[0][:, 0]) >= 0) or np.any(
                        np.diff(book[1][:, 0]) <= 0
                    ):
                        continue
                    index = (market, (timestamp - lower) // STEP, offset)
                    for side_id, side in enumerate(book):
                        levels[index][side_id, : len(side)] = side
                    ids[index] = row_id
                    age[index] = (
                        timestamp
                        + offset
                        - datetime.fromisoformat(available).timestamp()
                    )
                if (start - lower) % 86400 == 0:
                    print(f"{split} {symbol} {iso(start)}", flush=True)
    if np.any((age < -1e-5) | ((ids != 0) & (age > 12.00001))):
        raise ValueError("Invalid as-of quote age")
    np.savez_compressed(
        output, ticks=ticks, ids=ids, levels=levels, age=age, rules=rules
    )
    print(
        split,
        "valid decision books",
        (ids[:, :, 0] > 0).sum(axis=1).tolist(),
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--split", choices=WINDOWS, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    extract(args.db, args.split, args.out)


if __name__ == "__main__":
    main()
