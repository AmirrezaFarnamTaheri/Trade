import numpy as np
from binance_bars import epoch

from .data import split
from .rl_revision import inventory_transitions, learn_allocation, paired_timestamp_gain
from .training_revision import SingleGRU, relative_activity


def test_split_purges_labels_available_at_the_boundary_and_keeps_unfilled_decisions():
    boundary = epoch("2023-01-02")
    data = {
        "decision": np.array([boundary - 9000, boundary - 6000, boundary - 5000]),
        "exit_goal": np.array([boundary - 1000, boundary - 400, boundary - 300]),
        "y": np.array([np.nan, 1, 2]),
    }
    scoring, audit = split(data, "2023-01-01", "2023-01-02", require_label=False)
    fitting, _ = split(data, "2023-01-01", "2023-01-02", require_label=True)
    assert len(scoring["y"]) == 2
    assert np.isnan(scoring["y"][0])
    assert fitting["y"].tolist() == [1]
    assert audit["purged_at_end"] == 1


def test_relative_activity_prefix_is_independent_of_later_bars():
    values = np.arange(36.0).reshape(1, 4, 9)
    shifted = values.copy()
    shifted[:, 2:, 6:8] += 200
    np.testing.assert_array_equal(
        relative_activity(shifted)[:, :2], relative_activity(values)[:, :2]
    )
    np.testing.assert_array_equal(relative_activity(values)[0, :, 6], [0, 9, 18, 27])


def test_single_gru_readout_updates_the_reused_cell():
    model = SingleGRU(2, 4, 7)
    sample = np.ones((3, 5, 2))
    target = np.ones(3)
    _, grads = model.loss_and_gradients(sample, target)
    before = model.predict(sample)
    model.parameters["output_bias"] -= 0.1 * grads["output_bias"]
    assert np.all(model.predict(sample) > before)


def test_allocation_uses_decision_mark_and_skips_clock_gaps():
    tape = {
        "time": np.array([0, 3600, 10800]),
        "arrival": np.array([110.0, 300.0, 80.0]),
        "mark": np.array([100.0, 120.0, 80.0]),
        "states": np.array([0, 0, 0]),
        "ready": np.array([True, True, True]),
        "capacity": np.full(3, 150.0),
    }
    use, before, after = inventory_transitions(tape, 3600)
    assert use.tolist() == [True, False]
    np.testing.assert_allclose(before, [1.1])
    np.testing.assert_allclose(after, [120 / 110])
    policy, coverage = learn_allocation([tape, tape], 3600, 0.9, support=2)
    assert coverage["usable_asset_transitions"] == 2
    assert coverage["covered_states"] == 0
    assert (policy < 0).all()


def test_timing_support_does_not_count_repeated_actions_at_one_timestamp():
    support, gain, completion = paired_timestamp_gain(
        np.array([1, 1, 1, 1]),
        np.array([100, 100, 100, 200]),
        np.array([5.0, 5.0, 5.0, -1.0]),
        np.zeros(4),
    )
    assert support[1] == 2
    assert gain[1] == 2
    assert completion[1] == 0
