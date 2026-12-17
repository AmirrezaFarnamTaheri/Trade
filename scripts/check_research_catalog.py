"""Verify the published research snapshot without local ignored datasets."""
import csv
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/data-catalog"
EVIDENCE = ROOT / "evidence/h2a-studies"


def read(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    files = read(DOC / "research-files.csv")
    totals = [r for r in read(DOC / "datasets.csv") if r["detail"] == "file"]
    assert len(files) == len({r["path"] for r in files}) == sum(int(r["files"]) for r in totals)
    assert sum(int(r["bytes"]) for r in files) == sum(int(r["bytes"]) for r in totals)
    for r in files:
        assert re.fullmatch("[a-f0-9]{64}", r["sha256"])
        path = Path(r["path"])
        assert path.parts[0] == "data" and path.parts[1] in {"research","research-archives","binance-public","yahoo"}
        assert ".." not in path.parts
    markets = read(EVIDENCE / "wide-markets.csv")
    grid = read(EVIDENCE / "signal-grid.csv")
    def key(r):
        return r["venue"], r["symbol"]
    assert len(markets) == len(set(map(key, markets))) == 921
    assert {key(r) for r in markets if r["grid859"] == "True"} == set(map(key, grid))
    cells = read(EVIDENCE / "wide-coverage.csv")
    assert len(cells) == len({(*key(r), r["fold"], r["clock"], r["horizon"]) for r in cells}) == len(markets)*126
    counts = Counter(key(r) for r in cells if r["status"] == "tested")
    assert all(counts[key(r)] == int(r["tested_cells"]) for r in markets)
    print("Validated",len(files),"catalog entries and",len(cells),"coverage decisions")


if __name__ == "__main__":
    main()
