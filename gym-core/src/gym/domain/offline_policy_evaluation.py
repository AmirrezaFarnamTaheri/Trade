"""Bounded logged-policy diagnostics, separate from the synthetic inventory MDP."""

from decimal import Decimal
from fractions import Fraction
from math import lcm

from .market_models import decimal, fields
from .model import iso, parse_observation_time
from .model_provenance import identifier, sha, text
from .research_arithmetic import research_decimal_context
from .strategy import digest


def _plan_bounds(plan, as_of):
    fields(plan, "source_kind source_ref reward_unit policy_sha256 behavior_policy_sha256 training_end "
                 "policy_frozen_at test_from test_to source_retrieved_at horizon min_effective_episodes episodes_sha256")
    if plan["source_kind"] not in ("OBSERVED_EXECUTION_LOG", "MODELED_EXECUTION_LOG"):
        raise ValueError("explicit logged execution evidence kind required")
    text(plan["source_ref"], "source reference")
    identifier(plan["reward_unit"])
    for key in ("policy_sha256", "behavior_policy_sha256", "episodes_sha256"):
        sha(plan[key])
    for key, low, high in (("horizon", 1, 16), ("min_effective_episodes", 2, 256)):
        if type(plan[key]) is not int or not low <= plan[key] <= high:
            raise ValueError(f"{key} outside the bounded logged study scope")
    training, frozen, start, end, retrieved = (parse_observation_time(plan[key]) for key in (
        "training_end", "policy_frozen_at", "test_from", "test_to", "source_retrieved_at"))
    if not training <= frozen < start < end <= retrieved <= parse_observation_time(as_of):
        raise ValueError("training, policy freeze, test and retrieval clocks are not causal")
    return start, end


def _probabilities(value, allowed):
    if type(value) is not dict or set(value) != allowed or any(type(p) is not str for p in value.values()):
        raise ValueError("full action probabilities must match the declared feasible mask")
    result = {key: decimal(p, "action probability") for key, p in value.items()}
    if any(p > 1 for p in result.values()) or sum(result.values()) != 1:
        raise ValueError("action probabilities must sum exactly to one")
    return result


def _reward(value):
    if type(value) is not str or len(value) > 64:
        raise ValueError("net reward requires a bounded signed decimal string")
    return -decimal(value[1:], "net reward") if value.startswith("-") else decimal(value, "net reward")


def _step(step, start, end, previous, evidence, *, same_policy):
    fields(step, "decision_at state_available_at reward_known_at state_sha256 action_evidence_sha256 "
                 "reward_evidence_sha256 allowed_actions action behavior_probabilities target_probabilities net_reward")
    decision, available, known = (parse_observation_time(step[key]) for key in (
        "decision_at", "state_available_at", "reward_known_at"))
    if not (start <= decision < end and available <= decision <= known <= end):
        raise ValueError("logged state or reward falls outside its causal test window")
    if previous is not None and not (previous[0] < decision and previous[1] <= decision):
        raise ValueError("logged decisions must advance after preceding reward availability")
    sha(step["state_sha256"])
    for key in ("action_evidence_sha256", "reward_evidence_sha256"):
        identity = step[key]
        sha(identity)
        if identity in evidence[key]:
            raise ValueError("logged action/reward evidence must not be reused across steps")
        evidence[key].add(identity)
    actions = step["allowed_actions"]
    if type(actions) is not list or not 1 <= len(actions) <= 16:
        raise ValueError("bounded feasible action mask required")
    for action in actions:
        identifier(action)
    allowed = set(actions)
    if len(allowed) != len(actions) or type(step["action"]) is not str or step["action"] not in allowed:
        raise ValueError("logged action must belong to a distinct feasible mask")
    behavior = _probabilities(step["behavior_probabilities"], allowed)
    target = _probabilities(step["target_probabilities"], allowed)
    if same_policy and behavior != target:
        raise ValueError("identical policy identity cannot declare different probabilities")
    action = step["action"]
    if behavior[action] <= 0:
        raise ValueError("observed action requires positive behavior probability")
    unsupported = sum(target[key] > 0 and behavior[key] == 0 for key in allowed)
    return (decision, known), Fraction(target[action]) / Fraction(behavior[action]), Fraction(_reward(step["net_reward"])), unsupported


def _episodes(plan, episodes, start, end):
    if type(episodes) is not list or not 2 <= len(episodes) <= 256:
        raise ValueError("require 2..256 complete logged episodes, not a price series")
    evidence = {key: set() for key in ("action_evidence_sha256", "reward_evidence_sha256")}
    ids, values, previous_episode = set(), [], None
    unsupported = 0
    for episode in episodes:
        fields(episode, "episode_id steps")
        key, steps = episode["episode_id"], episode["steps"]
        identifier(key)
        if key in ids or type(steps) is not list or len(steps) != plan["horizon"]:
            raise ValueError("episodes must be unique and have the complete declared horizon")
        ids.add(key)
        first = parse_observation_time(steps[0]["decision_at"]) if type(steps[0]) is dict and "decision_at" in steps[0] else None
        if first is None or (previous_episode is not None and not (previous_episode[0] < first and previous_episode[1] <= first)):
            raise ValueError("logged episodes must be ordered and nonoverlapping")
        previous, weight, reward = None, Fraction(1), Fraction(0)
        for step in steps:
            previous, ratio, net, missing = _step(step, start, end, previous, evidence,
                same_policy=plan["policy_sha256"] == plan["behavior_policy_sha256"])
            weight *= ratio
            reward += net
            unsupported += missing
        previous_episode = previous
        values.append((weight, reward))
    if digest(episodes) != plan["episodes_sha256"]:
        raise ValueError("logged episode sample digest mismatch")
    return values, unsupported


def _integer_weights(values):
    """Use exact common integer weights; bound denominator growth before summing."""
    scale = 1
    for weight, _ in values:
        scale = lcm(scale, weight.denominator)
        if scale.bit_length() > 32768:
            raise ValueError("logged weight arithmetic budget exceeded")
    return [weight.numerator * (scale // weight.denominator) for weight, _ in values], scale


def _decimal_text(value):
    value = Fraction(value)
    return str(Decimal(value.numerator) / Decimal(value.denominator))


def _estimates(values, unsupported, minimum):
    weights, scale = _integer_weights(values)
    total = sum(weights)
    squares = sum(weight * weight for weight in weights)
    effective = Fraction(total * total, squares) if squares else Fraction(0)
    sufficient = effective >= minimum
    result = {"status": "DIAGNOSTIC_ONLY", "effective_episodes": _decimal_text(effective),
              "effective_episodes_gate_passed": sufficient, "weight_arithmetic": "EXACT_BOUNDED_RATIONAL",
              "nonzero_weight_episodes": sum(weight > 0 for weight in weights),
              "max_normalized_weight": _decimal_text(Fraction(max(weights), total)) if total else None,
              "behavior_mean_reward": _decimal_text(sum(reward for _, reward in values) / len(values)), "estimates": None}
    if unsupported:
        result.update(status="INSUFFICIENT_ACTION_SUPPORT")
    elif not sufficient:
        result.update(status="INSUFFICIENT_EFFECTIVE_EPISODES")
    else:
        weighted = sum(weight * reward for weight, (_, reward) in zip(weights, values, strict=True))
        result["estimates"] = {"ordinary_is_mean_reward": _decimal_text(weighted / (scale * len(values))),
                               "self_normalized_is_mean_reward": _decimal_text(weighted / total)}
    return result


def logged_policy_diagnostics(plan, episodes, as_of):
    """Trajectory importance sampling on declared complete logs, with no extrapolation.

    A policy's true probabilities, reward accounting, and unseen state support
    need independent evidence; matching hashes and declared clocks are not proof.
    """
    start, end = _plan_bounds(plan, as_of)
    with research_decimal_context(160):
        values, unsupported = _episodes(plan, episodes, start, end)
        result = _estimates(values, unsupported, plan["min_effective_episodes"])
    return {**result, "schema": "logged-policy-diagnostics/1", "plan_sha256": digest(plan),
            "episodes_sha256": plan["episodes_sha256"], "source_kind": plan["source_kind"],
            "source_ref": plan["source_ref"], "reward_unit": plan["reward_unit"], "as_of": iso(parse_observation_time(as_of)),
            "episodes": len(values), "horizon": plan["horizon"], "unsupported_state_actions": unsupported,
            "source_authenticity_verified": False, "logged_propensities_verified": False,
            "candidate_policy_execution_verified": False, "reward_accounting_verified": False,
            "independent_custody": False, "offline_policy_skill_established": False, "funded_authority": False,
            "limitation": "Declared complete finite-horizon logs and undiscounted net rewards only. "
                          "Action support is checked on observed states, not all counterfactual trajectories. "
                          "Effective-episode decisions use exact rational weights; displayed values are rounded. "
                          "Importance estimates require correct behavior propensities, frozen target probabilities, "
                          "comparable rewards and valid trajectory sampling. No independent qualification or trade authority."}
