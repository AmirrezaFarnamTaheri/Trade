"""Chronology and arithmetic for the optional offline benchmark."""

import importlib
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "scripts/studies")
    )
    return importlib.import_module("sequence_challenge")


def sample():
    dates = np.datetime64("2022-01-01") + np.arange(600)
    prices = 100 * np.exp(
        np.cumsum(np.random.default_rng(42).normal(0, 0.02, len(dates)))
    )
    return [(str(d), c * 1.01, c * 0.99, c, 1) for d, c in zip(dates, prices)]


def test_future_changes_label_only(study):
    rows = sample()
    d, x, y = next(study.examples(rows, 365))
    i = rows.index(next(r for r in rows if r[0] == str(d[0])))
    assert i == 398
    r = np.diff(np.log([r[3] for r in rows]))
    cutoff = np.quantile(
        [
            np.log(max(0.05, np.std(r[t - 14 : t]) * study.YEAR))
            for t in range(i - 364, i + 1)
        ],
        0.8,
    )
    assert x[0, -1, 4] == pytest.approx(
        np.log(np.std(r[i - 14 : i]) * study.YEAR) - cutoff
    )
    assert y[0] == (np.std(r[i : i + 14]) * study.YEAR > np.exp(cutoff))
    c = rows[i][3]
    for j in range(1, 15):
        nxt = c if y[0] else c * (1 + j % 2)
        rows[i + j] = (rows[i + j][0], nxt, nxt, nxt, 1)
    _, new, labels = next(study.examples(rows, 365))
    np.testing.assert_array_equal(x[0], new[0])
    assert labels[0] != y[0]


def test_no_gap_or_invalid_candle_bridge(study):
    rows = sample()
    assert not list(study.examples(rows[:280] + rows[281:], 365))
    rows[280] = (*rows[280][:-1], 0)
    assert not list(study.examples(rows, 365))
    with pytest.raises(ValueError):
        list(study.examples(rows + rows[-1:], 365))


def test_purge_both_boundaries_and_hold_out_local(study):
    d = np.datetime64("2023-01-01") + np.arange(4 * 365)
    venues = np.repeat(["binance", "wallex", "nobitex"], len(d))
    dates = np.tile(d, 3)
    tr, va, te = study.masks(dates, venues, 2026)
    assert dates[tr].max() + 14 < dates[va].min()
    assert dates[va].max() + 14 < dates[te].min()
    assert set(venues[tr | va]) == {"binance"}
    assert set(venues[te]) == set(venues)


def test_alarm_uses_only_prior_scores(study):
    pytest.importorskip("sklearn")
    sc = importlib.import_module("score_sequences")
    a = np.linspace(0, 1, 120)
    assert sc.rolling_alarm(a, np.array([0.801, 0, 100])).tolist() == [
        True,
        False,
        True,
    ]
    with pytest.raises(ValueError):
        sc.rolling_alarm(a[1:], a)
    m = sc.scores(
        np.array([1, 0, 1, 0]), np.array([1, 1, 0, 0], bool), np.arange(4.0), 1
    )
    assert m["f1"] == m["recall"] == m["precision"] == m["accuracy"] == 0.5


def test_paired_comparison_weights_years_equally(study, monkeypatch):
    pytest.importorskip("sklearn")
    sc = importlib.import_module("score_sequences")
    monkeypatch.setattr(sc, "PAIRS", (("a", "b"),))
    y = np.ones((9, 2))
    a = y.copy()
    a[3:] = 0
    result = next(sc.paired({"y": y, "a": a, "b": 1 - a}, [3, 6], 2, reps=10))
    assert result["delta_f1"] == result["lower"] == result["upper"] == 0


def test_common_factor_is_lagged_and_reference_only(study):
    pytest.importorskip("sklearn")
    sf = importlib.import_module("sequence_features")
    days = np.datetime64("2026-01-01") + np.array([0, 1, 0, 1])
    x = np.zeros((4, 21, 8))
    x[:, -1, 7] = [3, 9, 99, 77]
    signed, common = sf.additions(days, x, np.array(["binance"] * 2 + ["wallex"] * 2))
    assert np.isnan(common[[0, 2]]).all()
    assert common[[1, 3], 0].tolist() == [3, 3]
    assert signed.shape == (4, 4)


def test_optional_network_dimensions_and_causality(study):
    torch = pytest.importorskip("torch")
    torch.set_num_threads(2)
    x = torch.randn(5, 21, 8)
    for name in study.ARMS + study.EXTRA:
        m = study.network(name, 8)
        out = m(x)
        assert tuple(out.shape) == (5,)
        if m.conv:
            z = x.clone()
            z[:, 11:] += 1
            torch.testing.assert_close(
                m.conv(x.transpose(1, 2))[:, :, :11],
                m.conv(z.transpose(1, 2))[:, :, :11],
            )
        if name.endswith("offset"):
            assert out.abs().max().item() == 0
        out.sum().backward()
        assert all(
            p.grad is not None and torch.isfinite(p.grad).all() for p in m.parameters()
        )
