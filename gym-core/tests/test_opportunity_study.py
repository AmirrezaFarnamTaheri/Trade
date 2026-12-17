import importlib
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")


@pytest.fixture
def study(monkeypatch):
    pytest.importorskip("torch")
    pytest.importorskip("sklearn")
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "scripts/studies")
    )
    return importlib.import_module("opportunity_study")


def test_purge_includes_entry_lag(study):
    for boundary in study.FOLDS:
        for u in (1, 24):
            for h in study.HOURS:
                tr, va, te = study.partition(study.T, h + u, boundary)
                assert study.T[tr].max() + u + h < study.T[va].min()
                assert study.T[va].max() + u + h < study.T[te].min()


def test_entry_lag_and_missing_drawdown(study):
    p = np.ones(len(study.T))
    p[400:408] = [3, 2, 1, 1, 1, 1, 1, 4]
    _, r, w = study.sample(p, np.array([400]), 6, 1)
    assert r.item() == 1 and w.item() == -0.5
    p[403] = np.nan
    _, r, w = study.sample(p, np.array([400]), 6, 1)
    assert r.item() == 1 and np.isnan(w.item())
    p[407] = np.nan
    assert len(study.sample(p, np.array([400]), 6, 1)[0]) == 0


def test_future_price_and_volume_do_not_enter_features(study):
    price = np.exp(np.linspace(0, 1, len(study.T)))
    vol = price.copy()
    data = {
        key: (price, vol)
        for key in [
            ("wallex", "USDTTMN"),
            ("wallex", "BTCUSDT"),
            ("nobitex", "BTCUSDT"),
        ]
    }
    earlier = study.design(data, "wallex", "BTCUSDT", "crypto", 1)
    price[600:] *= 2
    vol[600:] *= 3
    later = study.design(data, "wallex", "BTCUSDT", "crypto", 1)
    for a, b in zip(earlier, later, strict=True):
        np.testing.assert_array_equal(a[:600], b[:600])


def test_complete_grid():
    import csv

    path = (
        Path(__file__).resolve().parents[2]
        / "evidence/h2a-studies/opportunity-coverage.csv"
    )
    with path.open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 133 * 6 * 7 * 3
    assert len(
        {
            tuple(row[k] for k in ("venue", "symbol", "clock", "horizon", "fold"))
            for row in rows
        }
    ) == len(rows)
    assert all(
        int(r["clock"]) >= int(r["source"]) for r in rows if r["status"] == "tested"
    )
