import numpy as np
import pytest
from sequence_models import SequenceRegressor


@pytest.mark.parametrize("kind", ["stacked_gru", "cnn_gru"])
def test_composed_gradients_match_centered_finite_differences(kind):
    rng = np.random.default_rng(42)
    sample = rng.normal(size=(3, 5, 2))
    target = rng.normal(size=(3,))
    model = SequenceRegressor(kind, 2, seed=2, width=3)
    _, gradient = model.loss_and_gradients(sample, target)
    shift = 1e-5
    for name, value in model.parameters.items():
        for index in (tuple(0 for _ in value.shape), tuple(i - 1 for i in value.shape)):
            original = value[index]
            value[index] = original + shift
            plus, _ = model.loss_and_gradients(sample, target)
            value[index] = original - shift
            minus, _ = model.loss_and_gradients(sample, target)
            value[index] = original
            assert gradient[name][index] == pytest.approx(
                (plus - minus) / (2 * shift), abs=1e-7
            )
