"""Read-only public hourly backfill for the frozen opportunity study."""

import csv
import gzip
import json
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "data/research/opportunity"
OUT.mkdir(parents=True, exist_ok=True)
with (ROOT / "evidence/h2a-studies/eight-coverage.csv").open() as f:
    names = sorted(
        {r["symbol"] for r in csv.DictReader(f) if r["status"] == "no_hourly"}
    )
for s in names:
    path = OUT / (s + ".gz")
    if path.exists():
        continue
    end = 1797292799
    rows = {}
    for _ in range(19):
        url = (
            "https://apiv2.nobitex.ir/market/udf/history?symbol="
            + s.replace("TMN", "IRT")
            + "&resolution=60&from=1765324800&to="
            + str(end)
        )
        for attempt in range(3):
            try:
                time.sleep(0.28)
                with urllib.request.urlopen(url, timeout=10) as f:
                    j = json.load(f)
                break
            except OSError as exc:
                if getattr(exc, "code", 0) == 429:
                    time.sleep(60)
                if attempt == 2:
                    raise
        if not j.get("t"):
            break
        assert max(j["t"]) <= end
        rows.update({t: [c, v] for t, c, v in zip(j["t"], j["c"], j["v"], strict=True)})
        end = min(j["t"]) - 1
        if end < 1765929600:
            break
    with gzip.open(path, "wt") as f:
        json.dump(rows, f)
    print(s, len(rows), flush=True)
