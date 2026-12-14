"""Bounded, data-only research model weights and deterministic Decimal inference."""

import json
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Context, Decimal, localcontext
from hashlib import sha256

from ..market_models import fields
from ..model import iso, parse_observation_time
from .decision_frame import _check_sha256

_MAX_BYTES = 60 * 1024
_MAX_FEATURES = 32
_MAX_WEIGHT = Decimal("1000000")
_NAME = re.compile(r"[a-z][a-z0-9_.-]{0,63}\Z")
_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]{1,2})?\Z")
_ZERO = Decimal(0)
_ONE = Decimal(1)


def _object(pairs):
    body = {}
    for key, value in pairs:
        if key in body:
            raise ValueError("duplicate model or inference field")
        body[key] = value
    return body


def _non_finite(_):
    raise ValueError("model or inference numbers must be finite")


def _number(value):
    if type(value) in (str, int):
        value = str(value)
        if len(value) > 64 or not _NUMBER.fullmatch(value):
            raise ValueError("expected a bounded exact decimal")
        value = Decimal(value)
    if (type(value) is not Decimal or not value.is_finite()
            or abs(value.as_tuple().exponent) > 24 or value.copy_abs() > _MAX_WEIGHT):
        raise ValueError("expected a bounded exact decimal")
    return value


def _vector(values, size):
    if type(values) is not list or len(values) != size:
        raise ValueError("numeric vector shape disagrees with the model")
    return tuple(_number(value) for value in values)


def _matrix(values, rows, columns):
    if type(values) is not list or len(values) != rows:
        raise ValueError("numeric matrix shape disagrees with the model")
    return tuple(_vector(row, columns) for row in values)


@dataclass(frozen=True, slots=True)
class FittedPreprocessorArtifact:
    fit_cutoff_ts: datetime
    fit_input_sha256: str
    means: tuple[Decimal, ...]
    scales: tuple[Decimal, ...]

    @classmethod
    def parse(cls, body, size):
        fields(body, "fit_cutoff_ts fit_input_sha256 means scales")
        _check_sha256(body["fit_input_sha256"])
        scales = _vector(body["scales"], size)
        if any(value < Decimal("0.00000001") for value in scales):
            raise ValueError("model normalization scales must be positive and at least 1e-8")
        return cls(parse_observation_time(body["fit_cutoff_ts"]), body["fit_input_sha256"], _vector(body["means"], size), scales)

    def transform(self, values):
        return tuple((value - center) / scale
                     for value, center, scale in zip(values, self.means, self.scales, strict=True))


def _tree(body, size):
    if type(body) is not list or not 1 <= len(body) <= 63:
        raise ValueError("one to 63 nodes required per shallow tree")
    nodes = []
    for index, row in enumerate(body):
        if type(row) is dict and set(row) == {"value"}:
            nodes.append(_number(row["value"]))
            continue
        fields(row, "feature threshold left right")
        feature, left, right = row["feature"], row["left"], row["right"]
        if (any(type(item) is not int for item in (feature, left, right)) or not 0 <= feature < size
                or not index < left < len(body) or not index < right < len(body) or left == right):
            raise ValueError("tree requires a valid feature and distinct forward child indices")
        nodes.append((feature, _number(row["threshold"]), left, right))
    _verify_tree(nodes)
    return tuple(nodes)


def _verify_tree(nodes):
    frontier, visited = [(0, 0)], set()
    while frontier:
        index, depth = frontier.pop()
        if index in visited or depth > 6:
            raise ValueError("tree reuses a node or exceeds maximum depth")
        visited.add(index)
        node = nodes[index]
        if isinstance(node, tuple):
            frontier.extend((child, depth + 1) for child in node[2:])
    if len(visited) != len(nodes):
        raise ValueError("tree has unreachable nodes")


def _gbdt(body, size):
    fields(body, "bias learning_rate trees")
    rate = _number(body["learning_rate"])
    trees = body["trees"]
    if not _ZERO < rate <= _ONE or type(trees) is not list or not 1 <= len(trees) <= 32:
        raise ValueError("invalid GBDT learning rate or tree count")
    return _number(body["bias"]), rate, tuple(_tree(tree, size) for tree in trees)


def _gru(body, size):
    fields(body, "hidden_size lookback update reset candidate output_weights output_bias")
    hidden, lookback = body["hidden_size"], body["lookback"]
    if (type(hidden) is not int or not 1 <= hidden <= 16 or type(lookback) is not int or not 1 <= lookback <= 64):
        raise ValueError("GRU dimensions exceed the runtime bound")
    gates = []
    for name in ("update", "reset", "candidate"):
        gate = body[name]
        fields(gate, "input_matrix hidden_matrix bias")
        gates.append((_matrix(gate["input_matrix"], hidden, size),
                      _matrix(gate["hidden_matrix"], hidden, hidden), _vector(gate["bias"], hidden)))
    return hidden, lookback, tuple(gates), _vector(body["output_weights"], hidden), _number(body["output_bias"])


def _validate_weights(family, body, size):
    if family == "RIDGE":
        fields(body, "coefficients intercept")
        return _vector(body["coefficients"], size), _number(body["intercept"])
    if family == "GBDT":
        return _gbdt(body, size)
    if family == "GRU":
        return _gru(body, size)
    raise ValueError("unsupported data-only model family")


@dataclass(frozen=True, slots=True)
class SafeModel:
    family: str
    features: tuple[str, ...]
    preprocessor: FittedPreprocessorArtifact
    fit_cutoff_ts: datetime
    fit_input_sha256: str
    manifest_sha256: str
    weights: tuple

    @classmethod
    def load(cls, source):
        if type(source) is not str or len(source.encode("utf-8")) > _MAX_BYTES:
            raise ValueError("model manifest must contain at most 60 KiB of UTF-8 JSON")
        try:
            body = json.loads(source, parse_float=Decimal, parse_constant=_non_finite, object_pairs_hook=_object)
        except (json.JSONDecodeError, RecursionError) as error:
            raise ValueError("invalid model JSON") from error
        fields(body, "schema family features preprocessor fit_cutoff_ts fit_input_sha256 weights")
        if body["schema"] != "safe-model-weights/1":
            raise ValueError("unsupported model manifest schema")
        features = body["features"]
        if (type(features) is not list or not 1 <= len(features) <= _MAX_FEATURES
                or any(type(name) is not str or not _NAME.fullmatch(name) for name in features)
                or len(features) != len(set(features))):
            raise ValueError("model features must be ordered, unique names")
        size = len(features)
        prep = FittedPreprocessorArtifact.parse(body["preprocessor"], size)
        cutoff = parse_observation_time(body["fit_cutoff_ts"])
        if prep.fit_cutoff_ts > cutoff:
            raise ValueError("preprocessor fit cutoff follows the model fit cutoff")
        _check_sha256(body["fit_input_sha256"])
        weights = _validate_weights(body["family"], body["weights"], size)
        return cls(body["family"], tuple(features), prep, cutoff, body["fit_input_sha256"],
                   sha256(source.encode("utf-8")).hexdigest(), weights)

    def evaluate(self, as_of, observations):
        cutoff = parse_observation_time(as_of)
        if self.fit_cutoff_ts >= cutoff:
            raise ValueError("model was not fitted before the decision")
        steps = self.weights[1] if self.family == "GRU" else 1
        if type(observations) is not list or len(observations) != steps:
            raise ValueError("inference history does not match the model lookback")
        with localcontext(Context(prec=50)):
            values = _inputs(self, observations, cutoff)
            value = _evaluate(self.family, self.weights, values)
        return {"schema": "safe-model-score/1", "family": self.family, "as_of": iso(cutoff),
                "fit_cutoff_ts": iso(self.fit_cutoff_ts), "manifest_sha256": self.manifest_sha256,
                "fit_input_sha256": self.fit_input_sha256,
                "preprocessor_fit_input_sha256": self.preprocessor.fit_input_sha256,
                "score": str(value), "funded_authority": False}


def _inputs(model, observations, cutoff):
    values, previous = [], None
    for row in observations:
        fields(row, "event_at available_at values")
        at, known = parse_observation_time(row["event_at"]), parse_observation_time(row["available_at"])
        if at > known or known > cutoff or (previous is not None and at <= previous):
            raise ValueError("model observations must be chronological and available by the decision")
        if type(row["values"]) is not dict or row["values"].keys() != set(model.features):
            raise ValueError("model observation requires its exact registered feature set")
        values.append(model.preprocessor.transform(tuple(_number(row["values"][name]) for name in model.features)))
        previous = at
    return values


def _dot(weights, values):
    return sum((weight * value for weight, value in zip(weights, values, strict=True)), _ZERO)


def _tree_score(nodes, values):
    node = nodes[0]
    while isinstance(node, tuple):
        feature, threshold, left, right = node
        node = nodes[left if values[feature] <= threshold else right]
    return node


def _sigmoid(number):
    bounded = max(Decimal(-120), min(Decimal(120), number))
    return _ONE / (_ONE + (-bounded).exp())


def _gate(parameters, values, hidden):
    inputs, recurrent, bias = parameters
    return (_dot(row, values) + _dot(rec, hidden) + base for row, rec, base in zip(inputs, recurrent, bias, strict=True))


def _gru_score(weights, window):
    size, _, (update, reset, candidate), output, bias = weights
    hidden = (_ZERO,) * size
    for values in window:
        z = tuple(_sigmoid(value) for value in _gate(update, values, hidden))
        reset_hidden = tuple(_sigmoid(value) * last for value, last in zip(_gate(reset, values, hidden), hidden, strict=True))
        proposal = (2 * _sigmoid(2 * value) - 1 for value in _gate(candidate, values, reset_hidden))
        hidden = tuple(weight * last + (_ONE - weight) * new
                       for weight, last, new in zip(z, hidden, proposal, strict=True))
    return bias + _dot(output, hidden)


def _evaluate(family, weights, window):
    if family == "RIDGE":
        coefficients, intercept = weights
        return intercept + _dot(coefficients, window[0])
    if family == "GBDT":
        bias, rate, trees = weights
        return bias + rate * sum((_tree_score(tree, window[0]) for tree in trees), _ZERO)
    return _gru_score(weights, window)
