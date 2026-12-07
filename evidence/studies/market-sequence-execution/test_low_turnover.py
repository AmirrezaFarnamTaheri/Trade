import numpy as np
from low_turnover import DAY, ledger
from strategy_features import expert_features, forward_scores


def test_ledger_retries_capacity_limited_entry_without_borrowing():
    tape = {
        "recent": np.full(3, 100.0),
        "price": np.full(3, 100.0),
        "capacity": np.array([40.0, 100.0, 100.0]),
        "mark": np.full(3, 100.0),
    }
    got = ledger(tape, np.array([1.0, np.nan, 0.0]), 0, 0, 0)
    np.testing.assert_array_equal(got["traded"], [40.0, 60.0, 100.0])
    np.testing.assert_array_equal(got["invested"], [40.0, 100.0, 0.0])
    np.testing.assert_array_equal(got["equity"], [100.0, 100.0, 100.0])


def test_consensus_band_prevents_small_rebalance():
    tape = {
        "recent": np.full(2, 100.0),
        "price": np.full(2, 100.0),
        "capacity": np.full(2, 1000.0),
        "mark": np.full(2, 100.0),
    }
    got = ledger(tape, np.array([0.5, 0.6]), 0, 0, 0.15)
    np.testing.assert_array_equal(got["invested"], [50.0, 50.0])
    np.testing.assert_array_equal(got["fills"], [1.0, 1.0])  # final theoretical close


def test_expert_scores_are_causal_and_carry_scheduled_outputs():
    np.testing.assert_array_equal(
        forward_scores(np.array([np.nan, 0.5, np.nan, 0.0])), [0.0, 0.5, 0.5, 0.0]
    )
    time = np.arange(220 * (DAY // 300)) * 300
    raw = np.tile(
        [100.0, 101.0, 99.0, 100.0, 100_000.0, 100.0, 50_000.0], (len(time), 1)
    )
    decision = np.array([200 * DAY, 200 * DAY + 3600])
    original, keep = expert_features(time, raw, decision)
    assert keep.all()
    raw[time >= decision[-1], 0:4] *= 3
    changed, selected = expert_features(time, raw, decision)
    assert selected.all()
    np.testing.assert_array_equal(original, changed)
