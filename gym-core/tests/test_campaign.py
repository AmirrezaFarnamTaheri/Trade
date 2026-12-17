from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
torch = pytest.importorskip("torch")
pytest.importorskip("sklearn")


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "scripts" / "studies")
    )
    import campaign

    return campaign


def test_future_shock(study):
    p = np.linspace(1, 2, 2400)
    x = np.zeros((len(p), 57))
    before = study.sequence(p, x, 1)
    p[2200:] *= 10
    x[2200:] += 1
    after = study.sequence(p, x, 1)
    np.testing.assert_array_equal(before[:2200], after[:2200])
    assert not np.array_equal(before, after)
    assert not study.sequence(p, x, 24)[:, :, :25].any()


def test_purge(study):
    t = np.array([89, 90, 134, 135, 179, 180, 240]) * 24
    masks = study.splits(t, t + 24, 180)
    assert [np.flatnonzero(m).tolist() for m in masks] == [[], [1], [3], [5]]


@pytest.mark.parametrize(
    "path,expected",
    [([102, 97], 1), ([98, 103], 0), ([100, 100], 0), ([np.nan, 102], np.nan)],
)
def test_first_touch(study, path, expected):
    g = (
        "v",
        "s",
        1,
        2,
        None,
        None,
        None,
        np.zeros((4, 57)),
        None,
        np.array([50, 100, *path]),
    )
    y = study.targets(g, np.array([0]))[0]
    np.testing.assert_equal(y[2], expected)
    assert y[3] == pytest.approx(path[-1] / 100 - 1)


@pytest.mark.parametrize(
    "name", "gru32 gru64 gru128 stacked cnn tcn mixer attention lstm mlp".split()
)
def test_gradients(study, name):
    model = study.Encoder(name, 60)
    y = torch.rand(4, 7)
    y[0, 2:] = float("nan")
    out = model(torch.rand(4, 12, 30), torch.rand(4, 60))
    assert out.shape == (4, 6)
    loss = sum(
        study.objective(out, y, k)
        for k in "bce weighted focal soft tversky hybrid joint".split()
    )
    loss.backward()
    assert all(
        torch.isfinite(p.grad).all() for p in model.parameters() if p.grad is not None
    )


def test_ties(study):
    from campaign_replay import tied_ap
    from sklearn.metrics import average_precision_score

    p = np.array([0.1, 0.2, 0.2, 0.2, 0.6])
    y = np.array([1, 0, 1, 1, 0])
    for step in (1, -1):
        assert tied_ap(p[::step], y[::step]) == pytest.approx(
            average_precision_score(y, p)
        )
