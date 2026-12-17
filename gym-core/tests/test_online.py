from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("torch")


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "scripts" / "studies")
    )
    import online_fit

    return online_fit


@pytest.mark.parametrize("h,u", [(6, 1), (24, 24), (720, 24), (720, 1)])
def test_no_early_update(study, h, u):
    p = np.linspace(10, 20, 1800)
    t = np.array([50, 800, 1000])
    before = study.posterior(p, h, u, t, 60)
    p[1000:] = np.nan
    np.testing.assert_array_equal(before, study.posterior(p, h, u, t, 60))
    assert np.all((before > 0) & (before < 1))


def test_boundary(study):
    ts = np.array([[0, 99], [1, 100], [2, 101]])
    assert study.past(ts, 100).tolist() == [True, False, False]


def test_maturity(study):
    p = np.array([1.0, 1.0, 1.0, 2.0, 2.0, 2.0])
    result = study.posterior(p, 2, 1, np.arange(6), 60)
    assert result[2] == 0.4
    assert result[3] < result[2] and result[4] > result[3]


def test_strict_gate(study):
    pytest.importorskip("pandas")
    from online_gate import records

    g = records().set_index("metric")
    assert g.loc["accuracy", "target"] > 0.961
    assert g.loc["recall", "target"] > 0.803
    assert g.loc["f1", "target"] > 0.545
    assert g.loc["brier", "target"] < 0.114
