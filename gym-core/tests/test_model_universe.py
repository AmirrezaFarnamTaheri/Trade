import csv
from pathlib import Path


def test_second_filter_preserves_audit_and_eligibility():
    root = Path(__file__).resolve().parents[2] / "evidence/h2a-studies"

    def read(name):
        with (root / name).open(encoding="utf-8") as file:
            return list(csv.DictReader(file))

    expected = {
        (r["venue"], r["symbol"], clock)
        for r in read("signal-grid.csv")
        for clock in r["signal_clocks"].split()
    }
    rows = read("model-screen.csv")
    assert len(rows) == len(expected)
    assert {(r["venue"], r["symbol"], r["clock"]) for r in rows} == expected
    active = read("model-universe.csv")
    assert active == [r for r in rows if not r["reasons"]]
    for r in active:
        assert float(r["median30_usdt"]) >= 50000
        assert int(r["positive_days"]) >= 350 and int(r["complete_7d_windows"]) >= 300
        assert float(r["move_to_cost"]) >= 2
        for prefix in ("", "old_"):
            assert float(r[prefix + "fit250"]) >= 80
            assert float(r[prefix + "rt250"]) <= 80 and float(r[prefix + "p95"]) <= 160
        assert r["clock"] == "1day" or float(r["coverage"]) >= 0.95
        assert (r["tier"] == "primary") == (r["clock"] in ("1day", "12h"))
