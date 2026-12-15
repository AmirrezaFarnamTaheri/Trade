"""Historical price diagnostics and observed-log support are not execution proof."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import ROUND_UP, Decimal, Inexact, Rounded, localcontext
from fractions import Fraction

import pytest

from gym.domain import forecast_evaluation, offline_policy_evaluation
from gym.domain.strategy import digest

START = datetime(2025, 1, 1, tzinfo=UTC)


def stamp(day):
    return (START + timedelta(days=day)).isoformat()


def direction_case():
    bars = [{"start_at": stamp(i), "end_at": stamp(i + 1), "close": price}
            for i, price in enumerate(("100", "110", "100", "110", "100", "110", "100", "110"))]
    source = {"provider": "fixture", "instrument": "BTCUSDT", "interval_seconds": 86400,
              "retrieved_at": stamp(10), "evidence_ref": "fixture:close-history", "sample_sha256": digest(bars)}
    return source, bars, stamp(4)


def direction(source, bars, train_end):
    return forecast_evaluation.historical_direction_diagnostics(source, bars, train_end)


def test_chronological_direction_candidate_against_frozen_base_rate():
    source, bars, split = direction_case()
    result = direction(source, bars, split)
    assert result["training_samples"] == 2 and result["test_samples"] == 4
    assert result["model"]["conditional_up_probability"] == {"UP": "1/3", "NOT_UP": "2/3"}
    assert result["baseline_brier"] == "1/4" and result["candidate_brier"] == "1/9"
    assert result["brier_skill_score"] == "5/9"
    assert not result["point_in_time_availability_verified"] and not result["prospective_performance_established"]
    assert not result["funded_authority"] and not result["execution_modeled"]


def test_test_outcomes_cannot_change_training_fit():
    source, bars, split = direction_case()
    first = direction(source, bars, split)
    bars[-1]["close"] = "1"
    source["sample_sha256"] = digest(bars)
    changed = direction(source, bars, split)
    assert first["model"] == changed["model"]
    assert first["candidate_brier"] != changed["candidate_brier"]
    assert first["evaluation_sha256"] != changed["evaluation_sha256"]


@pytest.mark.parametrize("kind", ["gap", "duplicate", "unfinished", "ambiguous", "zero", "digest", "split"])
def test_bad_or_unbound_market_history_is_rejected(kind):
    source, bars, split = direction_case()
    if kind == "gap":
        bars.pop(4)
    elif kind == "duplicate":
        bars[4] = bars[3].copy()
    elif kind == "unfinished":
        source["retrieved_at"] = stamp(7)
    elif kind == "ambiguous":
        bars[0]["start_at"] = "2025-01-01T00:00:00.0000001Z"
    elif kind == "zero":
        bars[0]["close"] = "0"
    elif kind == "digest":
        bars[0]["close"] = "999"
    else:
        split = "2025-01-05T12:00:00Z"
    if kind != "digest":
        source["sample_sha256"] = digest(bars)
    with pytest.raises(ValueError):
        direction(source, bars, split)


def test_forecast_scoring_uses_shared_arithmetic_even_when_called_directly():
    rows = [{"forecast_id": "one", "issued_at": stamp(0), "target_at": stamp(1), "resolved_at": stamp(2),
             "prediction": "10000.123456", "reference": "9999", "actual": "12000.789123", "lower": None,
             "upper": None, "up_probability": "0.812345"}]
    with localcontext() as context:
        context.prec = 160
        expected = forecast_evaluation.forecast_calibration(stamp(3), rows)
    with localcontext() as context:
        context.prec, context.Emin, context.Emax = 4, -2, 2
        context.rounding = ROUND_UP
        context.traps[Inexact] = context.traps[Rounded] = True
        assert forecast_evaluation.forecast_calibration(stamp(3), rows) == expected
        assert context.prec == 4 and context.traps[Inexact]


def logged_case():
    episodes = []
    for i, reward in enumerate(("10", "-4", "10", "-4")):
        episodes.append({"episode_id": f"ep-{i}", "steps": [{"decision_at": stamp(3 + 2 * i),
            "state_available_at": stamp(3 + 2 * i), "reward_known_at": stamp(4 + 2 * i),
            "state_sha256": f"{i + 1:064x}", "action_evidence_sha256": f"{i + 10:064x}",
            "reward_evidence_sha256": f"{i + 20:064x}", "allowed_actions": ["A", "B"],
            "action": "A" if i % 2 == 0 else "B", "behavior_probabilities": {"A": "0.5", "B": "0.5"},
            "target_probabilities": {"A": "0.75", "B": "0.25"}, "net_reward": reward}]})
    plan = {"source_kind": "OBSERVED_EXECUTION_LOG", "source_ref": "fixture:behavior-log", "reward_unit": "USDT",
            "policy_sha256": "a" * 64, "behavior_policy_sha256": "b" * 64, "training_end": stamp(0),
            "policy_frozen_at": stamp(1), "test_from": stamp(2), "test_to": stamp(11),
            "source_retrieved_at": stamp(12), "horizon": 1, "min_effective_episodes": 2,
            "episodes_sha256": digest(episodes)}
    return plan, episodes, stamp(13)


def logged(plan, episodes, as_of):
    return offline_policy_evaluation.logged_policy_diagnostics(plan, episodes, as_of)


def test_matched_log_ordinary_and_self_normalized_importance_sampling():
    plan, episodes, cutoff = logged_case()
    result = logged(plan, episodes, cutoff)
    assert result["status"] == "DIAGNOSTIC_ONLY" and result["episodes"] == 4
    assert Decimal(result["effective_episodes"]) == Decimal("3.2")
    assert Decimal(result["behavior_mean_reward"]) == 3
    assert Decimal(result["estimates"]["ordinary_is_mean_reward"]) == Decimal("6.5")
    assert Decimal(result["estimates"]["self_normalized_is_mean_reward"]) == Decimal("6.5")
    assert not result["logged_propensities_verified"] and not result["offline_policy_skill_established"]
    assert not result["funded_authority"]


def test_full_action_support_not_just_the_logged_action():
    plan, episodes, cutoff = logged_case()
    episodes[0]["steps"][0]["behavior_probabilities"] = {"A": "1", "B": "0"}
    plan["episodes_sha256"] = digest(episodes)
    result = logged(plan, episodes, cutoff)
    assert result["status"] == "INSUFFICIENT_ACTION_SUPPORT"
    assert result["unsupported_state_actions"] == 1 and result["estimates"] is None


def test_low_effective_support_withholds_estimates():
    plan, episodes, cutoff = logged_case()
    plan["min_effective_episodes"] = 4
    result = logged(plan, episodes, cutoff)
    assert result["status"] == "INSUFFICIENT_EFFECTIVE_EPISODES" and result["estimates"] is None


def test_all_zero_target_weights_do_not_invent_policy_returns():
    plan, episodes, cutoff = logged_case()
    for episode in episodes:
        step = episode["steps"][0]
        step["target_probabilities"] = {key: "0" if key == step["action"] else "1" for key in ("A", "B")}
    plan["episodes_sha256"] = digest(episodes)
    result = logged(plan, episodes, cutoff)
    assert result["status"] == "INSUFFICIENT_EFFECTIVE_EPISODES" and result["estimates"] is None


def test_behavior_policy_as_target_has_exact_unit_weights():
    plan, episodes, cutoff = logged_case()
    for episode in episodes:
        episode["steps"][0]["target_probabilities"] = episode["steps"][0]["behavior_probabilities"].copy()
    plan["episodes_sha256"] = digest(episodes)
    result = logged(plan, episodes, cutoff)
    assert Decimal(result["effective_episodes"]) == 4
    assert Decimal(result["estimates"]["ordinary_is_mean_reward"]) == 3
    assert Decimal(result["estimates"]["self_normalized_is_mean_reward"]) == 3


@pytest.mark.parametrize("kind", ["digest", "future_state", "early_reward", "future_reward", "overlap", "duplicate_action",
    "duplicate_reward", "unknown_propensity", "nonunit", "outside_mask", "impossible_logged_action", "freeze", "missing_step",
    "ambiguous_clock", "late_retrieval", "invalid_reward"])
def test_invalid_policy_log_is_never_scored(kind):
    plan, episodes, cutoff = logged_case()
    step = episodes[0]["steps"][0]
    if kind == "digest":
        step["net_reward"] = "11"
    elif kind == "future_state":
        step["state_available_at"] = stamp(4)
    elif kind == "early_reward":
        step["reward_known_at"] = stamp(2)
    elif kind == "future_reward":
        step["reward_known_at"] = stamp(12)
    elif kind == "overlap":
        step["reward_known_at"] = stamp(6)
    elif kind == "duplicate_action":
        episodes[1]["steps"][0]["action_evidence_sha256"] = step["action_evidence_sha256"]
    elif kind == "duplicate_reward":
        episodes[1]["steps"][0]["reward_evidence_sha256"] = step["reward_evidence_sha256"]
    elif kind == "unknown_propensity":
        step["behavior_probabilities"] = {"A": "0.5"}
    elif kind == "nonunit":
        step["target_probabilities"]["A"] = "0.6"
    elif kind == "outside_mask":
        step["action"] = "C"
    elif kind == "impossible_logged_action":
        step["behavior_probabilities"] = {"A": "0", "B": "1"}
    elif kind == "freeze":
        plan["policy_frozen_at"] = stamp(3)
    elif kind == "missing_step":
        plan["horizon"] = 2
    elif kind == "ambiguous_clock":
        step["decision_at"] = "2025-01-04T00:00:00.0000001Z"
    elif kind == "late_retrieval":
        plan["source_retrieved_at"] = stamp(14)
    else:
        step["net_reward"] = "NaN"
    if kind != "digest":
        plan["episodes_sha256"] = digest(episodes)
    with pytest.raises(ValueError):
        logged(plan, episodes, cutoff)


def test_episode_weights_multiply_and_rewards_sum_across_steps():
    plan, episodes, cutoff = logged_case()
    plan["horizon"] = 2
    for i, episode in enumerate(episodes):
        first = episode["steps"][0]
        second = deepcopy(first)
        second.update(decision_at=first["reward_known_at"], state_available_at=first["reward_known_at"],
                      action_evidence_sha256=f"{i + 30:064x}", reward_evidence_sha256=f"{i + 40:064x}",
                      net_reward="2")
        episode["steps"].append(second)
    plan["episodes_sha256"] = digest(episodes)
    result = logged(plan, episodes, cutoff)
    assert result["status"] == "DIAGNOSTIC_ONLY"
    assert Fraction(result["estimates"]["ordinary_is_mean_reward"]) == Fraction(53, 4)
    assert Decimal(result["estimates"]["self_normalized_is_mean_reward"]) == Decimal("10.6")


def test_modeled_logs_remain_explicit_and_context_isolated():
    plan, episodes, cutoff = logged_case()
    plan["source_kind"] = "MODELED_EXECUTION_LOG"
    expected = logged(plan, episodes, cutoff)
    with localcontext() as context:
        context.prec = 3
        context.traps[Inexact] = context.traps[Rounded] = True
        assert logged(plan, episodes, cutoff) == expected
    assert expected["source_kind"] == "MODELED_EXECUTION_LOG"
    assert not expected["source_authenticity_verified"]


def test_zero_duration_episodes_cannot_repeat_the_same_decision_clock():
    plan, episodes, cutoff = logged_case()
    first, second = episodes[0]["steps"][0], episodes[1]["steps"][0]
    first["reward_known_at"] = first["decision_at"]
    second["decision_at"] = second["state_available_at"] = first["decision_at"]
    plan["episodes_sha256"] = digest(episodes)
    with pytest.raises(ValueError, match="nonoverlapping"):
        logged(plan, episodes, cutoff)


@pytest.mark.parametrize("model", ["historical-direction-calibration", "logged-policy-diagnostics"])
def test_artifact_dispatch_preserves_research_only_authority(model):
    from gym.domain.artifact_evaluation import evaluate_artifact

    if model == "historical-direction-calibration":
        source, bars, split = direction_case()
        params = {"source": source, "bars": bars, "train_end": split}
        expected = direction(source=source, bars=bars, train_end=split)
    else:
        plan, episodes, cutoff = logged_case()
        params = {"plan": plan, "episodes": episodes, "as_of": cutoff}
        expected = logged(plan, episodes, cutoff)
    result = evaluate_artifact({"model": model, "parameters": params})
    assert result["result"] == expected
    assert result["mode"] == "PAPER_ONLY" and not result["funded_authority"] and not result["order_submitted"]
    with pytest.raises(ValueError):
        evaluate_artifact({"model": model, "parameters": {**params, "funded_authority": True}})


def test_equal_nonterminating_importance_weights_meet_exact_sample_threshold():
    plan, episodes, cutoff = logged_case()
    plan["min_effective_episodes"] = 4
    for episode in episodes:
        step = episode["steps"][0]
        step.update(action="A", behavior_probabilities={"A": "0.3", "B": "0.7"},
                    target_probabilities={"A": "0.1", "B": "0.9"})
    plan["episodes_sha256"] = digest(episodes)
    result = logged(plan, episodes, cutoff)
    assert result["status"] == "DIAGNOSTIC_ONLY"
    assert Decimal(result["effective_episodes"]) == 4
    assert Decimal(result["estimates"]["ordinary_is_mean_reward"]) == 1
    assert Decimal(result["estimates"]["self_normalized_is_mean_reward"]) == 3


def test_near_equal_trajectory_weights_cannot_round_up_to_sample_threshold():
    plan, episodes, cutoff = logged_case()
    plan.update(horizon=2, min_effective_episodes=4)
    with localcontext() as context:
        context.prec = 100
        hi, lo = (format(Decimal("0.5") + sign * Decimal("1e-60"), "f") for sign in (1, -1))
    for i, episode in enumerate(episodes):
        first = episode["steps"][0]
        first.update(action="A", target_probabilities={"A": "0.5", "B": "0.5"})
        second = deepcopy(first)
        second.update(decision_at=first["reward_known_at"], state_available_at=first["reward_known_at"],
                      action_evidence_sha256=f"{i + 30:064x}", reward_evidence_sha256=f"{i + 40:064x}")
        if i == 0:
            first["target_probabilities"] = {"A": hi, "B": lo}
            second["target_probabilities"] = {"A": lo, "B": hi}
        episode["steps"].append(second)
    plan["episodes_sha256"] = digest(episodes)
    result = logged(plan, episodes, cutoff)
    assert result["status"] == "INSUFFICIENT_EFFECTIVE_EPISODES" and result["estimates"] is None


def test_exact_weight_arithmetic_has_a_bounded_common_denominator():
    with pytest.raises(ValueError, match="arithmetic budget"):
        offline_policy_evaluation._integer_weights([(Fraction(1, (1 << 32768) + 1), Fraction(0))])


@pytest.mark.parametrize("fault", ["none", "key", "digest", "modeled", "reward", "reused", "action", "unit",
                                   "missing", "edited", "signature", "episodes", "clock", "fee"])
def test_attested_policy_receipts(fault):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from gym.services.trial_governance import evaluate_attested_policy

    plan, episodes, as_of = logged_case()
    receipts = []
    for i, episode in enumerate(episodes):
        step = episode["steps"][0]
        receipt = dict(action_evidence_sha256=step["action_evidence_sha256"], reward_known_at=step["reward_known_at"],
                       reward_unit="USDT", settlement_sha256=f"{100+i:064x}", proceeds="111" if i % 2 == 0 else "97",
                       basis="100", fees="1")
        receipts.append(receipt)
    if fault == "modeled":
        plan["source_kind"] = "MODELED_EXECUTION_LOG"
    if fault == "reused":
        receipts[1]["settlement_sha256"] = receipts[0]["settlement_sha256"]
    if fault == "action":
        receipts[0]["action_evidence_sha256"] = "a" * 64
    if fault == "clock":
        receipts[0]["reward_known_at"] = stamp(8)
    if fault == "unit":
        receipts[0]["reward_unit"] = "USD"
    if fault == "reward":
        receipts[0]["fees"] = "1.00000000000000000000000000000001"
    if fault == "fee":
        receipts[0]["fees"] = 1
    for episode, receipt in zip(episodes, receipts, strict=True):
        episode["steps"][0]["reward_evidence_sha256"] = digest(receipt)
    plan["episodes_sha256"] = digest(episodes)
    pin = digest(plan)
    key = Ed25519PrivateKey.generate()
    sig = key.sign(b"TradingGYM observed-policy/1\x00" + bytes.fromhex(pin))
    if fault == "key":
        key = Ed25519PrivateKey.generate()
    if fault == "digest":
        pin = "f" * 64
    if fault == "signature":
        sig = sig[:-1]
    if fault == "missing":
        receipts.pop()
    if fault == "edited":
        receipts[0].update(fees="2", proceeds="112")
    if fault == "episodes":
        episodes[0]["steps"][0]["net_reward"] = "0"

    def score():
        return evaluate_attested_policy(plan, episodes, receipts, as_of, signature=sig,
            trusted_public_key=key.public_key().public_bytes_raw(), expected_plan_sha256=pin)

    if fault != "none":
        with pytest.raises(ValueError):
            score()
        return
    result = score()
    assert result["plan_signature_verified"] and result["receipt_arithmetic_verified"]
    assert result["estimates"] == logged(plan, episodes, as_of)["estimates"]
    assert not any(result[k] for k in ("settlement_authenticity_verified", "funded_authority", "offline_policy_skill_established"))
