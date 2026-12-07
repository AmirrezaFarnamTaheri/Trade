import numpy as np
import pytest
from adaptive_allocation import HOLD, learn, rebalance, simulate


def tape(rows=8):
    return {
        "time": np.arange(rows) * 3600,
        "mark": np.full(rows, 100.0),
        "arrival": np.full(rows, 100.0),
        "capacity": np.full(rows, 1000.0),
        "experts": np.tile([0.0, 0.75, 1.0, 0.5], (rows, 1)),
        "states": np.full(rows, 5),
        "ready": np.ones(rows, dtype=bool),
        "tail_close": 100.0,
    }


def test_targeting_a_weight_charges_cost_once_and_cannot_borrow():
    cash, value, traded = rebalance(100.0, 0.0, 0.5, 1000.0, 0.001, 0.0005)
    assert cash >= 0
    assert value / (cash + value) == pytest.approx(0.5)
    assert cash + value < 100
    assert traded == pytest.approx(100 - cash)
    np.testing.assert_allclose(
        rebalance(cash, value, HOLD, 1000.0, 0.001, 0.0005), [cash, value, 0]
    )
    assert rebalance(100.0, 0.0, 1.0, 10.0, 0.001, 0.0005)[0] == 90.0


def test_expert_decision_cannot_see_its_own_or_any_later_arrival_quote():
    base = tape()
    initial = simulate(base, "adaptive_blend", (0.001, 0.0005), rate=4)[-1]
    changed = {**base, "arrival": base["arrival"].copy(), "mark": base["mark"].copy()}
    changed["arrival"][3:] *= 2
    changed["mark"][4:] *= 2
    result = simulate(changed, "adaptive_blend", (0.001, 0.0005), rate=4)[-1]
    np.testing.assert_array_equal(initial[:4], result[:4])


def test_rl_has_no_supported_action_from_missing_training_transitions():
    sample = tape()
    sample["arrival"][1:] = np.nan
    choices, counts = learn([sample], support=20, downside=0)
    assert not counts.any()
    assert not choices.any()
    equity, _, fills, _, unsupported, trace = simulate(
        tape(),
        "offline_rl",
        (0.001, 0.0005),
        table=np.full(len(choices), -1),
    )
    assert fills == 0
    assert unsupported == len(trace)
    np.testing.assert_array_equal(equity, 100)


def test_rl_can_learn_to_buy_when_trained_on_a_supported_positive_tape():
    sample = tape(120)
    sample["arrival"] = 100 * np.power(1.002, np.arange(120))
    actions, counts = learn([sample], support=20, downside=0)
    start_state = sample["states"][0] * 5
    assert counts[start_state] == 119
    assert actions[start_state] == 3
