import io
import zipfile

import numpy as np
import pytest
from binance_bars import STEP, decode, epoch
from long_window import execute, observations, pnl


@pytest.mark.parametrize(("year", "scale"), [(2024, 1000), (2025, 1_000_000)])
def test_official_archive_clock_units_normalize_exactly(year, scale):
    start = epoch(f"{year}-01-01")
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as out:
        contents = "".join(
            f"{(start + offset) * scale},100,101,99,100,10,0,1000,1,1,500,0\n"
            for offset in (0, STEP)
        )
        out.writestr("sample.csv", contents)
    timestamp, _ = decode(archive.getvalue(), year, 1)
    np.testing.assert_array_equal(timestamp, [start, start + STEP])


def test_future_gap_does_not_prevent_decision_but_changes_realized_exit():
    time = np.arange(1200) * STEP
    raw = np.tile(
        [100.0, 101.0, 99.0, 100.0, 100_000.0, 100.0, 50_000.0], (len(time), 1)
    )
    observed = observations(time, raw, 0, 3600)
    i = 360
    selected = observed["decision"] == time[i]
    raw[i + 13] = np.nan
    raw[i + 14, 0] = 102
    changed = observations(time, raw, 0, 3600)
    same = changed["decision"] == time[i]
    np.testing.assert_array_equal(observed["x"][selected], changed["x"][same])
    assert changed["exit_delayed"][same][0]
    assert np.isnan(changed["y"][same][0])
    assert changed["multiple"][same][0] == 1.02


def test_overlap_and_cash_are_checked_before_entry():
    data = {
        "entry_filled": np.ones(4, bool),
        "symbol": np.zeros(4, int),
        "decision": np.array([0, 10, 20, 60]),
        "unresolved": np.zeros(4, bool),
        "release": np.array([15, 30, 45, 80]),
    }
    signal = np.ones(4, bool)
    np.testing.assert_array_equal(execute(data, signal), [True, False, True, True])
    np.testing.assert_array_equal(
        execute(data, signal, np.array([-25, 100, 100, 100])),
        [True, False, False, False],
    )


def test_constant_price_loses_exact_spread_and_two_received_asset_fees():
    assert pnl(1, 0, 0) == 0
    assert pnl(1, 0.001, 0.0005) == pytest.approx(
        80 * (((1 - 0.001) ** 2 * 0.9995 / 1.0005) - 1)
    )
