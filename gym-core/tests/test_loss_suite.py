import importlib
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")
np = pytest.importorskip("numpy")


@pytest.fixture
def suite(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "scripts/studies")
    )
    return importlib.import_module("loss_suite")


def test_objectives(suite):
    y = torch.tensor(
        [
            [0, -0.8, float("nan"), 1, 1, 0.25],
            [1, 0.7, -0.3, 1, 1, 0.25],
            [0, -1.0, -0.1, 2, 2, 2.0],
        ]
    )
    for arm in suite.ARMS[:-1] + ["risk_only", "rank_only"]:
        for missing in (False, True):
            target = y.clone()
            if missing:
                target[:, 2] = float("nan")
            out = torch.zeros((3, 6), requires_grad=True)
            loss = suite.loss(arm, out, target, 2.0)
            loss.backward()
            assert torch.isfinite(loss) and torch.isfinite(out.grad).all()


def test_rank_pairs_do_not_cross_keys(suite):
    y = torch.tensor(
        [[0, -1.0, 0, 0, 1, 1], [1, 1.0, 0, 0, 1, 1], [0, -1.0, 0, 0, 2, 1]]
    )
    out = torch.zeros((3, 6), requires_grad=True)
    suite.loss("rank_only", out, y, 1).backward()
    assert out.grad[2, 1] == 0 and out.grad[0, 1] > 0 and out.grad[1, 1] < 0


def test_replay_exclusions(suite):
    replay = importlib.import_module("loss_replay").replay
    r = np.array([0.1, np.nan, 0.2])
    assert replay(np.array([1, 2, 9]), np.ones(3, bool), r, 6, 1) == [0, 2]
    assert replay(np.array([1, 8, 9]), np.ones(3, bool), r, 6, 1) is None


def test_independent_classifier_matches_bce(suite, monkeypatch, tmp_path):
    replay = importlib.import_module("loss_replay")
    monkeypatch.setattr(replay, "DEST", tmp_path)
    monkeypatch.setattr(
        replay, "restore", lambda fold: lambda x, z: [torch.tensor(x).float()] * 3
    )
    arms = suite.ARMS[:-1] + ["rank_only", "risk_only"]
    torch.save(
        [{name: suite.head(5).state_dict() for name in arms}] * 3, tmp_path / "180.pt"
    )
    x = np.ones((8, 5))
    pred = replay.predictor(180)(x, np.zeros((8, 14)))
    np.testing.assert_array_equal(pred[-1, :, 0], pred[1, :, 0])
