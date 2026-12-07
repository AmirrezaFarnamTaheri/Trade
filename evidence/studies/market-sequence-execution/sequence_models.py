"""Composed sequence forecasts using the repository's existing NumPy GRU cell."""

import numpy as np
from gym.services.forward.gru_engine import CompactGRU


class SequenceRegressor:
    def __init__(self, kind, channels, seed, width=16):
        if kind not in {"stacked_gru", "cnn_gru"}:
            raise ValueError(f"Unknown sequence architecture: {kind}")
        rng = np.random.default_rng(seed)
        self.conv = kind == "cnn_gru"
        dimensions = (width,) if self.conv else (channels, width)
        self.layers = [
            CompactGRU(size, width, seed=int(rng.integers(2**31)))
            for size in dimensions
        ]
        self.parameters = {
            f"gru{index}_{key}": value
            for index, layer in enumerate(self.layers)
            for key, value in layer.params.items()
            if key not in {"Wo", "bo"}
        }
        self.parameters["output_weight"] = self.layers[-1].params["Wo"]
        self.parameters["output_bias"] = self.layers[-1].params["bo"]
        if self.conv:
            self.parameters["conv_weight"] = rng.normal(
                0, np.sqrt(2 / (3 * channels)), (3, channels, width)
            )
            self.parameters["conv_bias"] = np.zeros(width)

    def forward(self, sample):
        sequence = sample
        convolution = None
        if self.conv:
            length = sample.shape[1]
            padded = np.pad(sample, ((0, 0), (2, 0), (0, 0)))
            weights = self.parameters["conv_weight"]
            pre = sum(
                padded[:, offset : offset + length] @ weights[offset]
                for offset in range(3)
            )
            pre += self.parameters["conv_bias"]
            sequence = np.maximum(0, pre)
            convolution = padded, pre
        caches = []
        for layer in self.layers:
            output, cache = layer._forward_batch(sequence)
            sequence = cache["hs"][1:].transpose(1, 0, 2)
            caches.append(cache)
        return output, (caches, convolution)

    @staticmethod
    def recurrent_backward(layer, cache, upstream):
        params = layer.params
        x, states, updates, resets, candidates = (
            cache[k] for k in ("x", "hs", "zs", "rs", "h_tildes")
        )
        gradients = {
            key: np.zeros_like(value)
            for key, value in params.items()
            if key not in {"Wo", "bo"}
        }
        dx = np.empty_like(x)
        carry = np.zeros_like(states[0])
        for time in range(x.shape[1] - 1, -1, -1):
            previous, update, reset, candidate = (
                states[time],
                updates[time],
                resets[time],
                candidates[time],
            )
            dh = carry + upstream[:, time]
            candidate_derivative = dh * update * (1 - candidate**2)
            update_derivative = dh * (candidate - previous) * update * (1 - update)
            reset_path = candidate_derivative @ params["Uh"].T
            reset_derivative = reset_path * previous * reset * (1 - reset)
            for gate, derivative, hidden in (
                ("h", candidate_derivative, reset * previous),
                ("z", update_derivative, previous),
                ("r", reset_derivative, previous),
            ):
                gradients["W" + gate] += x[:, time].T @ derivative
                gradients["U" + gate] += hidden.T @ derivative
                gradients["b" + gate] += derivative.sum(axis=0)
            dx[:, time] = (
                candidate_derivative @ params["Wh"].T
                + update_derivative @ params["Wz"].T
                + reset_derivative @ params["Wr"].T
            )
            carry = (
                dh * (1 - update)
                + update_derivative @ params["Uz"].T
                + reset_derivative @ params["Ur"].T
                + reset_path * reset
            )
        return dx, gradients

    def loss_and_gradients(self, sample, target):
        output, (caches, convolution) = self.forward(sample)
        residual = output - target
        absolute = abs(residual)
        loss = np.where(absolute <= 1, residual**2 / 2, absolute - 0.5).mean()
        delta = np.clip(residual, -1, 1)[:, None] / len(sample)
        hidden = caches[-1]["hs"]
        gradients = {
            "output_weight": hidden[-1].T @ delta,
            "output_bias": delta.sum(axis=0),
        }
        upstream = np.zeros_like(hidden[1:].transpose(1, 0, 2))
        upstream[:, -1] = delta @ self.parameters["output_weight"].T
        for index in reversed(range(len(self.layers))):
            upstream, layer_gradients = self.recurrent_backward(
                self.layers[index], caches[index], upstream
            )
            gradients.update(
                {f"gru{index}_{key}": value for key, value in layer_gradients.items()}
            )
        if self.conv:
            padded, pre = convolution
            upstream *= pre > 0
            gradients["conv_bias"] = upstream.sum(axis=(0, 1))
            flattened = upstream.reshape(-1, upstream.shape[-1])
            length = sample.shape[1]
            gradients["conv_weight"] = np.stack(
                [
                    padded[:, offset : offset + length].reshape(-1, sample.shape[-1]).T
                    @ flattened
                    for offset in range(3)
                ]
            )
        return loss, gradients

    def predict(self, sample):
        return np.concatenate(
            [self.forward(sample[i : i + 1024])[0] for i in range(0, len(sample), 1024)]
        )


class Adam:
    def __init__(self, parameters, learning_rate, optimizer):
        self.rate = learning_rate
        self.decoupled = optimizer == "AdamW"
        self.m = {name: np.zeros_like(value) for name, value in parameters.items()}
        self.v = {name: np.zeros_like(value) for name, value in parameters.items()}
        self.step = 0

    def update(self, parameters, gradients):
        self.step += 1
        norm = np.sqrt(sum(np.sum(gradient**2) for gradient in gradients.values()))
        clip = min(1.0, 1 / max(norm, 1e-12))
        rate = self.rate
        for name, param in parameters.items():
            gradient = gradients[name] * clip
            if param.ndim > 1:
                if self.decoupled:
                    param *= 1 - rate * 0.001
                else:
                    gradient += 0.001 * param
            self.m[name] = 0.9 * self.m[name] + 0.1 * gradient
            self.v[name] = 0.999 * self.v[name] + 0.001 * gradient**2
            numerator = self.m[name] / (1 - 0.9**self.step)
            denominator = np.sqrt(self.v[name] / (1 - 0.999**self.step)) + 1e-8
            param -= rate * numerator / denominator
