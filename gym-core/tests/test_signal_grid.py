"""Forward spot search cuts must not leak across instruments or research roles."""

import csv
import json
import math
from pathlib import Path

import pytest

from gym.domain.bars import (
    FEASIBLE_SIGNAL_RESOLUTIONS,
    RESOLUTIONS,
    RETIRED_SIGNAL_RESOLUTIONS,
)
from gym.research.studies.signal_grid import (
    clock_replacements,
    signal_grid,
)


def test_no_chains_or_cross_currency_substitutes():
    pairs = [("v", "AUSDT"), ("v", "BUSDT"), ("v", "CUSDT"), ("v", "ATMN")]
    for invalid in [
        {pairs[0]: "ATMN"},
        {pairs[0]: "BUSDT", pairs[1]: "CUSDT"},
        {pairs[0]: "MISSING"},
    ]:
        with pytest.raises(ValueError):
            signal_grid(pairs, invalid, {})
    with pytest.raises(ValueError):
        signal_grid(pairs, {}, {pairs[1]: {"6h": "12h", "12h": "6h"}})


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "scripts/studies")
    )
    import audit_market_space

    return audit_market_space


def test_book_fit_denominator_and_tail(audit):
    good = ([[100, 6]], [[101, 6]], 1)
    small = ([[100, 3]], [[105, 3]], 1)
    result = audit.book_metrics(
        [good, small, ([], [], 1), ([[102, 4]], [[100, 5]], 1)], 26
    )
    assert result["fit250"] == 50 and result["fit500"] == 25
    assert result["rt250"] == pytest.approx(326)
    assert result["p95"] > result["rt250"]


def test_recent_or_fx_adjusted_correlation_can_veto(audit):
    import numpy as np

    x = np.arange(360, dtype=float)
    raw = np.sin(x) * 0.02
    adjusted = np.cos(x) * 0.01
    a = (raw, adjusted, 10000)
    b = (raw, -adjusted, 5000)
    full, recent, *_ = audit.pairwise(a, b)
    assert full < 0 and recent < 0
    assert audit.pairwise(a, (raw * math.nan, adjusted, 5000)) is None
    good = dict(n=110, rt250=25, fit250=98, p95=40, fit500=90)
    bad = dict(n=110, rt250=35, fit250=95, p95=45, fit500=80)
    for metric, value in [("p95", 46), ("fit500", 79), ("n", 99), ("fit250", 94)]:
        assert not audit.book_win({**good, metric: value}, bad)
    assert audit.book_win(good, bad)
    books = {"AUSDT": good, "BUSDT": bad}
    assert not audit.market_screen(list(books), {"AUSDT": a, "BUSDT": b}, books, books)


def test_offset_and_seed_agree_with_original_clock_reference(audit):
    import audit_signal_clocks as checks
    import numpy as np

    mid = np.exp(np.cumsum(np.random.default_rng(42).normal(0, 0.04, 600)))
    for detrend in [True, False]:
        for ic in [0.03, 0.05, 0.10]:
            ref = checks.cf._simulate_hysteresis_mc(
                mid * 0.999, mid * 1.001, 0.0013, (ic,), detrend=detrend
            )[ic][0]
            assert checks.fast_mc(
                mid * 0.999, mid * 1.001, 0.0013, ic, detrend
            ) == pytest.approx(ref, abs=1e-9)
    panel = {"6h": (-1.0, 0, 0, 0, 0, 0), "12h": (-0.7, 0, 0, 0, 0, 0)}
    assert not audit.robust_clock({"quote": panel, "hourly": panel})
    improved = {**panel, "12h": (-0.7, 0, 0.1, 0, 0, 0)}
    assert audit.robust_clock({"quote": improved, "hourly": improved}) == {"6h": "12h"}


def test_clock_needs_consistent_witness_in_both_samples():
    base = (0.0,) * 6
    live = {"6h": base, "12h": (1.0,) * 6, "4h": base}
    assert not clock_replacements(live, {})
    assert not clock_replacements(live, {"6h": base, "12h": (math.nan,) * 6})
    assert not clock_replacements(live, {"6h": base, "12h": (1.0, -1.0, 0, 0, 0, 0)})
    assert not clock_replacements(live, {"6h": base, "4h": (1.0,) * 6})
    assert clock_replacements(live, {"6h": base, "12h": (1.0,) * 6}) == {"6h": "12h"}


def test_venue_scoping_and_observation_clocks():
    pairs = [("wallex", "ETHUSDT"), ("nobitex", "ETHUSDT"), ("nobitex", "ETHTMN")]
    pairs.append(("nobitex", "BTCUSDT"))
    grid = signal_grid(pairs, {pairs[1]: "BTCUSDT"}, {pairs[0]: {"6h": "12h"}})
    assert grid == {
        pairs[0]: ("4h", "12h", "1day"),
        pairs[2]: FEASIBLE_SIGNAL_RESOLUTIONS,
        pairs[3]: FEASIBLE_SIGNAL_RESOLUTIONS,
    }
    assert all(
        c in RESOLUTIONS and c not in grid[pairs[2]] for c in RETIRED_SIGNAL_RESOLUTIONS
    )


def test_published_search_and_exclusions_agree():
    root = Path(__file__).resolve().parents[2] / "evidence" / "h2a-studies"
    cuts = json.loads((root / "signal-exclusions.json").read_text(encoding="utf-8"))
    with (root / "signal-grid.csv").open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    grid = {r["venue"] + ":" + r["symbol"]: r["signal_clocks"].split() for r in rows}
    assert len(grid) == len(rows) == 863 - len(cuts["removed_markets"])
    with (root / "market-witnesses.csv").open(encoding="utf-8") as file:
        evidence = {
            (r["venue"] + ":" + r["removed"], r["alternative"]): r
            for r in csv.DictReader(file)
        }
    for symbol, other in cuts["removed_markets"].items():
        assert symbol not in grid and symbol.split(":")[0] + ":" + other in grid
        witness = evidence[symbol, other]
        assert (
            float(witness["correlation"]) >= 0.8 and float(witness["recent90"]) >= 0.7
        )
        assert witness["archive_win"] == "True"
    with (root / "clock-audit.csv").open(encoding="utf-8") as file:
        clocks = list(csv.DictReader(file))
    assert len(clocks) == 863 * 4
    for r in clocks:
        if r["replacement"]:
            assert float(r["hourly_worst_repeat_delta"]) >= 0
            assert float(r["quote_worst_repeat_delta"]) >= 0
    for key, active in grid.items():
        clock_cuts = cuts["removed_clocks"].get(key, {})
        assert active == [c for c in FEASIBLE_SIGNAL_RESOLUTIONS if c not in clock_cuts]
        assert set(clock_cuts.values()).issubset(active)
