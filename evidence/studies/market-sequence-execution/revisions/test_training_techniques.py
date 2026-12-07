from types import SimpleNamespace

import numpy as np
from long_window import AMOUNT, COSTS, pnl

from . import timing_stability
from .split_diagnostic import DAY, LABEL_LAG, LOOKBACK, draw_splits, overlaps
from .temporal_conv import CausalTCN
from .training_revision import batch_order
from .training_techniques import joined_features, net_value, probability_metrics


def test_week_shuffle_keeps_timestamps_ordered_within_each_week():
    time = np.array([3, 1, 2, 4, 9, 8, 2, 17, 15]) * DAY
    order = batch_order(time, np.random.default_rng(42), "week_shuffle")
    np.testing.assert_array_equal(np.sort(order), np.arange(len(time)))
    week = time[order] // (7 * DAY)
    for key in np.unique(week):
        members = np.flatnonzero(week == key)
        assert len(members) == members[-1] - members[0] + 1
        assert (np.diff(time[order[members]]) >= 0).all()


def test_information_interval_purges_overlap_at_the_exact_boundary():
    held = np.array([10 * DAY])
    start = held[0] - LOOKBACK - LABEL_LAG
    end = held[0] + LOOKBACK + LABEL_LAG
    fit = np.array([start - 1, start, end, end + 1])
    assert overlaps(fit, held).tolist() == [False, True, True, False]


def test_random_window_purges_shared_bars_but_can_use_future_rows():
    time = np.repeat(np.arange(90 * 48) * 1800, 3)
    score, groups = draw_splits(time, 45 * DAY, np.random.default_rng(42))
    for fit in groups.values():
        assert len(np.intersect1d(fit, score)) == 0
    assert (time[groups["purged_window"]] > time[score].max()).any()
    assert not overlaps(time[groups["purged_window"]], time[score]).any()
    assert (time[groups["strictly_prior"]] < time[score].min()).all()


def test_economic_probabilities_share_the_same_round_trip_cost_formula():
    gross = np.array([-20, 10, 30, 50])
    net = net_value(gross)
    np.testing.assert_allclose(
        net, 1e4 * pnl(1 + gross / 1e4, *COSTS["primary"]) / AMOUNT
    )
    outcome = (net > 0).astype(float)
    metrics = probability_metrics({"y": gross}, outcome, 0.4)
    assert metrics["brier_skill_pct"] == 100
    assert metrics["auc"] == 1


def test_volatility_scaling_uses_only_the_current_bar_volatility():
    raw = np.full((1, 3, 9), 20.0)
    signals = np.full((1, 3, 9), 40.0)
    changed = raw.copy()
    changed[0, 2, 3] = 100
    base = joined_features({"raw": raw, "signals": signals}, "volatility")
    candidate = joined_features({"raw": changed, "signals": signals}, "volatility")
    np.testing.assert_array_equal(base[:, :2], candidate[:, :2])
    assert base[0, 0, 0] == 1
    assert base[0, 0, 13] == 2


def test_timing_stability_reverts_an_action_that_depends_on_one_day(monkeypatch):
    parents = SimpleNamespace(t=np.arange(4) * DAY)

    def learner(subset):
        # This action vanishes whenever any single development day is removed.
        return np.array([1 if len(subset.t) == 4 else 3, 2, 3]), {}

    monkeypatch.setattr(timing_stability, "learn_timing", learner)
    base, stable, profile = timing_stability.stable_timing(parents)
    assert base.tolist() == [1, 2, 3]
    assert stable.tolist() == [3, 2, 3]
    assert profile["stable_overrides"] == 1


def test_dilated_convolution_prefix_cannot_see_later_bars():
    model = CausalTCN(3, 5, seed=7)
    sample = np.random.default_rng(42).normal(size=(2, 16, 3))
    changed = sample.copy()
    changed[:, 9:] *= 100
    before = model.encode(sample)[0]
    after = model.encode(changed)[0]
    np.testing.assert_array_equal(before[:, :9], after[:, :9])


def test_dilated_convolution_gradient_matches_finite_differences():
    model = CausalTCN(3, 5, seed=7)
    rng = np.random.default_rng(42)
    sample, target = rng.normal(size=(4, 16, 3)), rng.normal(size=4)
    _, gradients = model.loss_and_gradients(sample, target)
    for name in ("projection", "current_2", "lagged_8", "readout"):
        weight = model.parameters[name]
        original = weight[0, 0]
        weight[0, 0] = original + 1e-5
        plus, _ = model.loss_and_gradients(sample, target)
        weight[0, 0] = original - 1e-5
        minus, _ = model.loss_and_gradients(sample, target)
        weight[0, 0] = original
        np.testing.assert_allclose(
            gradients[name][0, 0], (plus - minus) / 2e-5, atol=1e-7
        )
