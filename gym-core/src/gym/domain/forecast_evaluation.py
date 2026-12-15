"""Availability-cut scoring and explicitly retrospective market direction diagnostics."""
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction

from .market_models import decimal, fields
from .model import iso, parse_observation_time
from .model_provenance import sha, text
from .research_arithmetic import research_decimal_context
from .strategy import digest


def forecast_calibration(as_of, observations):
    """Use the same bounded arithmetic policy for direct and dispatched evaluation."""
    with research_decimal_context(160):
        return _forecast_calibration(as_of, observations)


def _forecast_calibration(as_of, observations):
    cutoff = parse_observation_time(as_of)
    if type(observations) is not list or not 1 <= len(observations) <= 1000:
        raise ValueError("need 1..1000 forecast observations")
    errors, coverage, briers, seen, pending = [], [], [], set(), 0
    for row in observations:
        fields(row, "forecast_id issued_at target_at resolved_at prediction reference actual lower upper up_probability")
        key = row["forecast_id"]
        if type(key) is not str or not 1 <= len(key) <= 96 or key in seen:
            raise ValueError("forecasts require distinct bounded IDs")
        seen.add(key)
        issued, target = parse_observation_time(row["issued_at"]), parse_observation_time(row["target_at"])
        if not issued < target:
            raise ValueError("forecast must be issued before its target")
        prediction = decimal(row["prediction"], "prediction", positive=True)
        reference = decimal(row["reference"], "reference", positive=True)
        lower, upper = row["lower"], row["upper"]
        if (lower is None) != (upper is None):
            raise ValueError("forecast intervals require both bounds")
        if lower is not None:
            lower, upper = decimal(lower, "lower"), decimal(upper, "upper")
            if lower > upper:
                raise ValueError("forecast interval bounds are reversed")
        probability = None if row["up_probability"] is None else decimal(row["up_probability"], "up_probability")
        if probability is not None and probability > 1:
            raise ValueError("probability must be between zero and one")
        if (row["actual"] is None) != (row["resolved_at"] is None):
            raise ValueError("actual values require a resolution timestamp")
        resolved = None if row["resolved_at"] is None else parse_observation_time(row["resolved_at"])
        if resolved is not None and resolved < target:
            raise ValueError("outcome cannot resolve before target time")
        if issued > cutoff:
            continue
        if resolved is None or resolved > cutoff:
            pending += 1
            continue
        actual = decimal(row["actual"], "actual", positive=True)
        errors.append((prediction - actual, abs(prediction - actual) / actual))
        if lower is not None:
            coverage.append(lower <= actual <= upper)
        if probability is not None:
            briers.append((probability - int(actual > reference)) ** 2)
    count = len(errors)
    return {"status": "SCORED" if count else "UNAVAILABLE", "as_of": as_of, "resolved_forecasts": count,
            "pending_forecasts": pending, "mean_absolute_error": sum(abs(e) for e, _ in errors) / count if count else None,
            "root_mean_squared_error": (sum(e * e for e, _ in errors) / count).sqrt() if count else None,
            "mean_absolute_percentage_error": sum(p for _, p in errors) / count * 100 if count else None,
            "interval_samples": len(coverage), "interval_coverage_fraction": Decimal(sum(coverage)) / len(coverage) if coverage else None,
            "probability_samples": len(briers), "brier_score": sum(briers) / len(briers) if briers else None,
            "event_definition": "actual > reference", "inputs_verified": False,
            "independent_evaluation_verified": False,
            "limitation": "Supplied timestamped forecasts/outcomes only; future-issued forecasts are excluded entirely. "
                          "Pending counts include only issued forecasts without an available outcome. "
                          "Interval coverage is empirical, without an assumed nominal level; this is not proof of calibration, "
                          "independent selection, feed authenticity, forecast profitability or a trading recommendation."}


MAX_RESEARCH_CLOSES = 600_000


def _close_history(source, bars, *, max_rows=1000):
    fields(source, "provider instrument interval_seconds retrieved_at evidence_ref sample_sha256")
    for key in ("provider", "instrument", "evidence_ref"):
        text(source[key], key)
    sha(source["sample_sha256"])
    retrieved = parse_observation_time(source["retrieved_at"])
    seconds = source["interval_seconds"]
    if type(seconds) is not int or not 1 <= seconds <= 604800:
        raise ValueError("a bounded fixed interval in seconds is required")
    if type(bars) is not list or not 6 <= len(bars) <= max_rows:
        raise ValueError(f"require 6..{max_rows} complete historical closes")
    closes, ends = [], []
    for row in bars:
        fields(row, "start_at end_at close")
        start, end = map(parse_observation_time, (row["start_at"], row["end_at"]))
        if end - start != timedelta(seconds=seconds) or end > retrieved or (ends and start != ends[-1]):
            raise ValueError("historical closes must be contiguous, complete fixed periods before retrieval")
        if type(row["close"]) is not str:
            raise ValueError("historical close must be a decimal string")
        closes.append(decimal(row["close"], "close", positive=True))
        ends.append(end)
    if digest(bars) != source["sample_sha256"]:
        raise ValueError("historical close sample digest mismatch")
    return closes, ends


def _split_boundary(ends, train_end):
    boundary = parse_observation_time(train_end)
    if boundary not in ends:
        raise ValueError("training end must match an exact close boundary")
    return boundary, ends.index(boundary) + 1


def _fit_direction(directions, split):
    pairs = list(zip(directions[:split - 2], directions[1:split - 1], strict=True))
    counts = {feature: [0, 0] for feature in (False, True)}
    for feature, outcome in pairs:
        counts[feature][0] += 1
        counts[feature][1] += int(outcome)
    baseline = Fraction(sum(target for _, target in pairs) + 1, len(pairs) + 2)
    conditional = {feature: Fraction(up + 1, count + 2) for feature, (count, up) in counts.items()}
    return baseline, conditional


def historical_direction_diagnostics(source, bars, train_end):
    """Fixed one-lag empirical classifier versus a training-only base rate.

    Closed historical prices do not establish original receipt availability.
    No execution, model selection, independent holdout or prospective claim.
    """
    closes, ends = _close_history(source, bars)
    boundary, split = _split_boundary(ends, train_end)
    if split < 4 or len(closes) - split < 2:
        raise ValueError("require four training closes and at least two subsequent test closes")
    directions = [right > left for left, right in zip(closes[:-1], closes[1:], strict=True)]
    baseline, conditional = _fit_direction(directions, split)
    scores, records = [], []
    for index in range(split, len(closes)):
        feature, target = directions[index - 2:index]
        probability = conditional[feature]
        scores.append(((baseline - target) ** 2, (probability - target) ** 2))
        records.append({"nominal_decision_at": iso(ends[index - 1]), "target_at": iso(ends[index]),
                        "previous_up": feature, "actual_up": target, "baseline_probability": str(baseline),
                        "candidate_probability": str(probability)})
    base_loss = sum(row[0] for row in scores) / len(scores)
    candidate_loss = sum(row[1] for row in scores) / len(scores)
    return {"status": "RETROSPECTIVE_DIAGNOSTIC_ONLY", "source": dict(source), "train_end": iso(boundary),
            "training_sample_sha256": digest(bars[:split]), "training_samples": split - 2,
            "test_samples": len(scores), "model": {"method": "LAPLACE_SMOOTHED_LAG_ONE_DIRECTION",
                "baseline_up_probability": str(baseline), "conditional_up_probability": {
                    "UP": str(conditional[True]), "NOT_UP": str(conditional[False])}},
            "baseline_brier": str(base_loss), "candidate_brier": str(candidate_loss),
            "brier_skill_score": str(1 - candidate_loss / base_loss), "evaluation_sha256": digest(records),
            "evaluation_rows": records, "source_authenticity_verified": False,
            "point_in_time_availability_verified": False, "prospective_performance_established": False,
            "independent_evaluation_verified": False, "execution_modeled": False, "funded_authority": False,
            "limitation": "Retrieved close history only; nominal close availability is not an observed receipt. "
                          "A retrospective chronological split is not an independently protected future holdout. "
                          "Direction scores are not net returns, fills, liquidity or executable trading evidence."}


_NETWORK_SHAPES = {"linear": (5, 1), "deep": (5, 8, 4, 1)}
_FEATURE_SPEC = "FIVE_PRIOR_RETURNS_CLIPPED_10PCT_V1"


def _network_features(closes, index):
    """Five exact causal returns, scaled by ten and clipped to [-1, 1]."""
    window = closes[index - 6:index]
    return tuple(max(Fraction(-1), min(Fraction(1), 10 * (Fraction(right) / Fraction(left) - 1)))
                 for left, right in zip(window[:-1], window[1:], strict=True))


def _network_history(source, bars, train_end, *, max_rows=1000):
    closes, ends = _close_history(source, bars, max_rows=max_rows)
    boundary, split = _split_boundary(ends, train_end)
    if split - 6 < 64:
        raise ValueError("require at least 64 training pairs")
    metadata = {key: source[key] for key in ("provider", "instrument", "interval_seconds")}
    metadata.update(train_end=iso(boundary), training_sample_sha256=digest(bars[:split]),
                    training_samples=split - 6, feature_spec=_FEATURE_SPEC)
    return closes, ends, split, metadata


def _network_training_rows(closes, split):
    return tuple((_network_features(closes, index), int(closes[index] > closes[index - 1]))
                 for index in range(6, split))


def network_direction_training_data(source, bars, train_end, *, research=False):
    """Shared training-prefix interface for the optional external research fitter."""
    closes, _, split, metadata = _network_history(
        source, bars, train_end, max_rows=MAX_RESEARCH_CLOSES if research else 1000)
    return metadata, _network_training_rows(closes, split)


def _network_coefficient(value):
    if type(value) is not str or len(value) > 64:
        raise ValueError("network coefficients must be bounded signed decimal strings")
    result = -decimal(value[1:], "network coefficient") if value.startswith("-") else decimal(value, "network coefficient")
    if abs(result) > 64:
        raise ValueError("network coefficient magnitude exceeds 64")
    return result


def _network_layers(layers, shape):
    if type(layers) is not list or len(layers) != len(shape) - 1:
        raise ValueError("network layers do not match the fixed architecture")
    result = []
    for layer, left, right in zip(layers, shape[:-1], shape[1:], strict=True):
        fields(layer, "weights bias")
        weights, bias = layer["weights"], layer["bias"]
        if (type(weights) is not list or len(weights) != right or type(bias) is not list or len(bias) != right
                or any(type(row) is not list or len(row) != left for row in weights)):
            raise ValueError("network dimensions do not match the fixed architecture")
        result.append((tuple(tuple(_network_coefficient(value) for value in row) for row in weights),
                       tuple(_network_coefficient(value) for value in bias)))
    return result


def _network_probability(layers, features):
    values = tuple(Decimal(value.numerator) / Decimal(value.denominator) for value in features)
    for index, (weights, bias) in enumerate(layers):
        values = tuple(sum(w * x for w, x in zip(row, values, strict=True)) + b
                       for row, b in zip(weights, bias, strict=True))
        if index + 1 < len(layers):
            values = tuple(max(Decimal(0), value) for value in values)
    logit = max(Decimal(-40), min(Decimal(40), values[0]))
    return Decimal(1) / (Decimal(1) + (-logit).exp())


def _score_networks(closes, ends, split, baseline, networks):
    losses = dict.fromkeys(("baseline", "linear", "deep"), Decimal(0))
    rows = []
    for index in range(split, len(closes)):
        features = _network_features(closes, index)
        target = closes[index] > closes[index - 1]
        probabilities = {"baseline": baseline, **{key: _network_probability(layers, features)
                                                  for key, layers in networks.items()}}
        for key, probability in probabilities.items():
            losses[key] += (probability - int(target)) ** 2
        rows.append({"nominal_decision_at": iso(ends[index - 1]), "target_at": iso(ends[index]),
                     "features_sha256": digest([str(value) for value in features]), "actual_up": target,
                     **{key + "_probability": str(value) for key, value in probabilities.items()}})
    means = {key: value / len(rows) for key, value in losses.items()}
    skill = {key: str(1 - means[key] / means["baseline"]) for key in networks}
    return rows, {key: str(value) for key, value in means.items()}, skill


def historical_network_diagnostics(source, bars, train_end, model):
    """Compare frozen linear and two-hidden-layer networks, not authenticated training.

    Shared exact close validation and causal features; fixed architecture and
    Decimal inference with ReLU and sigmoid logits clipped at +/-40. No
    optional ML dependency, fitting, selection or execution in the application.
    """
    return _historical_network_diagnostics(source, bars, train_end, model, max_rows=1000, embargo=0)


def historical_network_research(source, bars, train_end, model):
    """Offline-only scoring with a full target-period embargo after training."""
    result = _historical_network_diagnostics(source, bars, train_end, model, max_rows=MAX_RESEARCH_CLOSES, embargo=1)
    return {**result, "embargo_target_periods": 1}


def _historical_network_diagnostics(source, bars, train_end, model, *, max_rows, embargo):
    closes, ends, split, metadata = _network_history(source, bars, train_end, max_rows=max_rows)
    if len(closes) - split - embargo < 16:
        raise ValueError("require at least 16 subsequent test closes")
    fields(model, "schema training linear deep")
    if model["schema"] != "historical-direction-networks/1" or digest(model["training"]) != digest(metadata):
        raise ValueError("network artifact must bind the exact market, feature and training prefix identity")
    base_rate = Fraction(sum(closes[i] > closes[i - 1] for i in range(6, split)) + 1, split - 6 + 2)
    with research_decimal_context(160):
        networks = {key: _network_layers(model[key], shape) for key, shape in _NETWORK_SHAPES.items()}
        baseline = Decimal(base_rate.numerator) / Decimal(base_rate.denominator)
        rows, losses, skills = _score_networks(closes, ends, split + embargo, baseline, networks)
    return {"status": "RETROSPECTIVE_DIAGNOSTIC_ONLY", "source": dict(source), **metadata,
            "model_sha256": digest(model), "training_baseline_probability": str(base_rate),
            "test_samples": len(rows), "brier_losses": losses, "brier_skill_scores": skills,
            "evaluation_sha256": digest(rows), "evaluation_rows": rows, "training_verified": False,
            "source_authenticity_verified": False, "point_in_time_availability_verified": False,
            "prospective_performance_established": False, "independent_evaluation_verified": False,
            "execution_modeled": False, "funded_authority": False,
            "limitation": "Frozen declared weights and retrieved closes; the training-prefix hash does not prove how weights were fitted. "
                          "No original receipt evidence, independent holdout, realized costs or trading-performance claim."}



def project_intraday_closes(source, bars, train_end, *, horizon_steps):
    """Project a verified base series into disjoint complete prediction periods."""
    _, ends = _close_history(source, bars, max_rows=MAX_RESEARCH_CLOSES)
    seconds = source["interval_seconds"]
    if seconds not in (60, 180, 300, 900, 1800, 3600):
        raise ValueError("intraday research requires a 1m..1h base clock")
    if type(horizon_steps) is not int or not 1 <= horizon_steps <= 43200 // seconds:
        raise ValueError("prediction horizon must be a positive whole number of base periods, at most 12h")
    _, split = _split_boundary(ends, train_end)
    if split % horizon_steps or len(bars) % horizon_steps:
        raise ValueError("training and series end must align with complete prediction periods")
    projected = [{"start_at": bars[i]["start_at"], "end_at": bars[i + horizon_steps - 1]["end_at"],
                  "close": bars[i + horizon_steps - 1]["close"]} for i in range(0, len(bars), horizon_steps)]
    return {**source, "interval_seconds": seconds * horizon_steps, "sample_sha256": digest(projected)}, projected
