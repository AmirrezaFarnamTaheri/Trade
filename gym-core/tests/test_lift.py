from pathlib import Path

import pytest


@pytest.fixture
def studies(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "scripts" / "studies")
    )


def test_gate(studies):
    pd = pytest.importorskip("pandas")
    from lift_gate import METRICS, check

    gate = pd.DataFrame({"metric": METRICS, "record": [0.5] * 6})
    x = pd.DataFrame([[0.75, 0.75, 0.75, 0.75, 0.25, 0.75]], columns=METRICS)
    assert check(x, gate).passed.item()
    for col in METRICS:
        y = x.copy()
        y[col] = 0.5
        assert not check(y, gate).passed.item()


@pytest.fixture
def replay(studies):
    pytest.importorskip("torch")
    import lift_replay

    return lift_replay


def test_quota(replay):
    import numpy as np

    a = np.ones((10, 2, 3))
    a[-1, 0, :] = np.nan
    a[6, :, :] = 3
    q = replay.quota(a)
    assert q[6].all() and not q[-1, 0].any()
    assert np.array_equal(q.sum(axis=0), [[1] * 3, [2] * 3])
    a[:, 1] = np.nan
    assert np.array_equal(q[:, 0], replay.quota(a)[:, 0])


@pytest.mark.parametrize("clock", [1, 2, 4, 6, 12, 24])
def test_rotation(replay, clock):
    import numpy as np

    t = np.arange(180 * 24, 240 * 24, clock)
    mask = replay.rotate(t, clock)
    assert len(set(t[mask] // 24)) == mask.sum() == 60


def test_reused_hidden(replay):
    import torch
    from lift_predict import Encoder, encode

    model = Encoder("gru32", 60).eval()
    a = torch.rand(9, 12, 30)
    z = encode([model], a)[0]
    for _ in range(2):
        b = torch.rand(9, 60)
        torch.testing.assert_close(model(a, b), model.head(torch.cat([z, b], 1)))


def test_abstain_and_missing(replay):
    from unittest.mock import Mock

    import numpy as np

    w = Mock()
    replay.score(
        w,
        (),
        np.array([0.01, 0.02, np.nan]),
        np.ones((3, 1)),
        {"never": (0, np.zeros(3, bool))},
        np.ones(3, bool),
    )
    assert w.writerow.call_args.args[0][:9] == ["never", 2, 1, 0, 0, 0.5, 0, 0, 0]
