"""Compact causal residual convolution for the 16-bar forecast comparison."""

import numpy as np


class CausalTCN:
    lags = (1, 2, 4, 8)

    def __init__(self, channels, width, seed):
        rng = np.random.default_rng(seed)
        p = self.parameters = {
            "projection": rng.normal(0, 1 / np.sqrt(channels), (channels, width)),
            "projection_bias": np.zeros(width),
            "readout": rng.normal(0, 1 / np.sqrt(width), (width, 1)),
            "readout_bias": np.zeros(1),
        }
        scale = 0.5 / np.sqrt(width)
        for lag in self.lags:
            p[f"current_{lag}"] = rng.normal(0, scale, (width, width))
            p[f"lagged_{lag}"] = rng.normal(0, scale, (width, width))
            p[f"bias_{lag}"] = np.zeros(width)

    def encode(self, sample):
        p = self.parameters
        state = sample @ p["projection"] + p["projection_bias"]
        cache = []
        for lag in self.lags:
            activation = state @ p[f"current_{lag}"] + p[f"bias_{lag}"]
            activation[:, lag:] += state[:, :-lag] @ p[f"lagged_{lag}"]
            cache.append((state, activation))
            state = state + np.maximum(0, activation)
        return state, cache

    def predict(self, sample):
        p = self.parameters
        return np.concatenate(
            [
                (
                    self.encode(sample[i : i + 1024])[0][:, -1] @ p["readout"]
                    + p["readout_bias"]
                ).ravel()
                for i in range(0, len(sample), 1024)
            ]
        )

    def loss_and_gradients(self, sample, target):
        p = self.parameters
        state, cache = self.encode(sample)
        estimate = (state[:, -1] @ p["readout"] + p["readout_bias"]).ravel()
        residual = estimate - target
        error = np.abs(residual)
        objective = np.where(error <= 1, residual**2 / 2, error - 0.5).mean()
        delta = np.clip(residual, -1, 1)[:, None] / len(sample)
        gradients = {
            "readout": state[:, -1].T @ delta,
            "readout_bias": delta.sum(axis=0),
        }
        upstream = np.zeros_like(state)
        upstream[:, -1] = delta @ p["readout"].T
        width = state.shape[-1]
        for lag, (previous, activation) in zip(
            reversed(self.lags), reversed(cache), strict=True
        ):
            masked = upstream * (activation > 0)
            gradients[f"bias_{lag}"] = masked.sum(axis=(0, 1))
            gradients[f"current_{lag}"] = previous.reshape(
                -1, width
            ).T @ masked.reshape(-1, width)
            gradients[f"lagged_{lag}"] = previous[:, :-lag].reshape(
                -1, width
            ).T @ masked[:, lag:].reshape(-1, width)
            residual_gradient = upstream + masked @ p[f"current_{lag}"].T
            residual_gradient[:, :-lag] += masked[:, lag:] @ p[f"lagged_{lag}"].T
            upstream = residual_gradient
        gradients["projection"] = sample.reshape(
            -1, sample.shape[-1]
        ).T @ upstream.reshape(-1, width)
        gradients["projection_bias"] = upstream.sum(axis=(0, 1))
        return objective, gradients
