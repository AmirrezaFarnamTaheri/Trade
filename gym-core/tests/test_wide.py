from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("torch")


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "scripts" / "studies")
    )
    import wide_replay as w

    monkeypatch.setattr(w, "global_flow", lambda: np.zeros(len(w.T)))
    return w


@pytest.mark.parametrize("u,h", [(1, 6), (1, 720), (24, 720)])
def test_no_future(study, u, h):
    n = len(study.T)
    p = np.linspace(1, 2, n)
    flags = np.zeros(n, bool)
    features = (np.zeros(n), np.zeros(n), flags, flags)
    before = study.forecast(p, u, h, features)
    p[4300:] = np.nan
    after = study.forecast(p, u, h, features)
    np.testing.assert_array_equal(before[:4301], after[:4301])
    assert ((before >= 0) & (before <= 1)).all()
    np.testing.assert_allclose(before[:, 0], before[:, 4])


def test_roll(study):
    values = np.ones(len(study.T))
    np.testing.assert_array_equal(study.rolling(values, 3)[:5], [1, 2, 3, 3, 3])


def test_inventory(study):
    grid, all_pairs = study.inventory()
    assert len(grid) == 859
    assert len(all_pairs) == 921
    assert grid.issubset(all_pairs)
    assert ("nobitex", "SOLUSDT") not in grid
    assert ("nobitex", "SOLUSDT") in all_pairs
