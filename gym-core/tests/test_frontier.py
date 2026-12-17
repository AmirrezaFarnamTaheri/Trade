from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("torch")
pytest.importorskip("duckdb")


@pytest.fixture(autouse=True)
def studies(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "scripts" / "studies")
    )


def test_delay():
    from frontier_sources import START, US, available

    end = (START + 24) * US - 1
    assert available(end) == available(end // 1000) == 25


def test_causal_lags(monkeypatch):
    import frontier_fit as f

    monkeypatch.setattr(f, "international", lambda symbol: np.zeros((96, 5)))
    a = np.ones((96, 57))
    g = ("v", "s", 1, 6, None, None, None, a)
    t = np.array([24, 36, 48])
    prior = f.extra(g, t)
    a[49:] = 1e6
    np.testing.assert_array_equal(prior, f.extra(g, t))
    with pytest.raises(ValueError):
        f.extra(g, np.array([1]))


def test_overlay():
    from frontier_fit import overlay

    p = np.full(3, 0.5)
    x = np.array([[0.1, np.nan, np.nan], [0, 1, 1], [0, -1, -1]])
    y = overlay(p, x)
    assert y[0] == 0.5 and 0.5 < y[1] < 0.63 and y[2] == pytest.approx(1 - y[1])


def test_expert_fallback():
    from frontier_fit import expert_score

    p = np.array([0.1, 0.5, 0.9])
    np.testing.assert_array_equal(
        expert_score(p, np.zeros((3, 4)), np.arange(3), {}), p
    )


def test_diagnostics():
    from frontier_replay import diagnostics

    r = np.array([0.01, 0.012, np.nan])
    vals = diagnostics(
        np.arange(3),
        r,
        np.ones((3, 8)),
        np.ones(3),
        np.array([True, False, True]),
        np.zeros(3, bool),
        np.array([0.02, 0.02, 0.1]),
    )
    assert vals[:9] == [3, 2, 2, 1, 0, 2, 2, 1, 1]


def test_export():
    from frontier_freeze import save, tree_prob
    from sklearn.ensemble import HistGradientBoostingClassifier

    x = np.random.default_rng(42).standard_normal((300, 4))
    model = HistGradientBoostingClassifier(max_iter=3, early_stopping=False).fit(
        x, x[:, 0] > 0
    )
    arrays = save([model], {}, {}, None, None, None, None, None, None)
    np.testing.assert_allclose(tree_prob(arrays, 0, x), model.predict_proba(x)[:, 1])
    with pytest.raises(ValueError):
        tree_prob(arrays, 0, x * np.nan)


def test_benchmark_floor():
    pytest.importorskip("pandas")
    from frontier_gate import freeze

    g = freeze().set_index("metric")
    assert g.loc["recall", "target"] > 0.6838
    assert g.loc["brier", "target"] < 0.11374
    assert g.loc["accuracy", "target"] > 0.948


def test_hindsight_cannot_split_ties():
    from frontier_bounds import oracle

    p = np.array([[0.5, 0.9], [0.5, 0.1]])
    acc, f1 = oracle(p, np.array([True, False]))
    np.testing.assert_allclose(acc, [0.5, 1])
    np.testing.assert_allclose(f1, [2 / 3, 1])
    acc, f1 = oracle(p, np.zeros(2, dtype=bool))
    np.testing.assert_allclose(acc, 1)
    np.testing.assert_allclose(f1, 0)
