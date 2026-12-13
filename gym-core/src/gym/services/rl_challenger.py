"""Frozen synthetic RL0/RL1 inventory challenger; never an execution adapter."""

import json
import math
import random
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from statistics import fmean, stdev
from time import perf_counter

from ..domain.rl_inventory import (
    CAPACITY,
    CASES,
    PRICES,
    TRANSITIONS,
    InventoryDP,
    InventorySpec,
    InventoryState,
    case_market,
    case_spec,
    feasible_actions,
    initial_state,
    marked_value,
    shield_action,
    transition,
    true_outcomes,
)

SCHEMA = "tradinggym-rl-study/1"
PROTOCOL_ID = "W09-RL0-RL1-LIQUIDATION-02"
UPDATE_BUDGET = 250000
DEFAULT_REQUEST = {"schema": SCHEMA, "training_seeds": [11, 29, 47], "training_episodes": 256,
                   "validation_seed": 60001, "validation_paths": 64,
                   "evaluation_seed": 70001, "evaluation_paths": 128, "q_epochs": 8}


def _digest(value):
    raw = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(raw.encode("ascii")).hexdigest()


def _rng(label, seed, index=0):
    return random.Random(int(_digest([label, seed, index]), 16))


def _bounded(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label} requires an integer in [{low}, {high}]")
    return value


def _request(body):
    if type(body) is not dict or body.get("schema") != SCHEMA or body.keys() - DEFAULT_REQUEST.keys() - {"spec"}:
        raise ValueError("unsupported RL study schema or fields")
    config = {**DEFAULT_REQUEST, **body}
    seeds = config["training_seeds"]
    if type(seeds) is not list or not 1 <= len(seeds) <= 5 or any(type(seed) is not int for seed in seeds):
        raise ValueError("one to five integer training seeds required")
    if len(set(seeds)) != len(seeds):
        raise ValueError("duplicate training seed would duplicate a fit")
    cohort_seeds = (*seeds, config["validation_seed"], config["evaluation_seed"])
    for seed in cohort_seeds:
        _bounded(seed, 0, 10**8, "seed")
    if len(set(cohort_seeds)) != len(cohort_seeds):
        raise ValueError("training, validation and final-test seeds must be disjoint")
    _bounded(config["training_episodes"], 8, 512, "training episodes")
    _bounded(config["validation_paths"], 2, 512, "validation paths")
    _bounded(config["evaluation_paths"], 2, 512, "evaluation paths")
    _bounded(config["q_epochs"], 1, 32, "Q epochs")
    if type(config.get("spec", {})) is not dict:
        raise ValueError("specification must be a JSON object")
    try:
        spec = InventorySpec(**config.get("spec", {}))
    except TypeError as error:
        raise ValueError("unsupported inventory specification field") from error
    if config["training_episodes"] * spec.horizon * config["q_epochs"] > UPDATE_BUDGET:
        raise ValueError("requested Q fitting exceeds frozen compute budget")
    case_spec(spec, "fee_shock")  # Refuse an unsupported stress before any fitting.
    return config, spec


def _draw(weights, digit):
    cumulative = 0
    for outcome, weight in enumerate(weights):
        cumulative += weight
        if digit < cumulative:
            return outcome
    raise ValueError("synthetic random digit outside distribution")


def _path(spec, name, rng):
    markets, fills = [case_market(name, 0, 0, spec.horizon)], []
    for time in range(spec.horizon):
        fills.append(rng.randrange(10))
        next_market = _draw(TRANSITIONS[markets[-1]], rng.randrange(10))
        markets.append(case_market(name, time + 1, next_market, spec.horizon))
    return {"markets": markets, "fill_digits": fills}


def _training_data(spec, seed, episodes):
    data = []
    behavior = _rng("training-behavior", seed)
    for episode in range(episodes):
        path = _path(spec, "nominal", _rng("training-path", seed, episode))
        state = initial_state(spec)
        for time in range(spec.horizon):
            action = behavior.choice(feasible_actions(spec, state))
            capacity = _draw(CAPACITY[state.market], path["fill_digits"][time])
            successor, _, _ = transition(spec, state, action, min(action, capacity), path["markets"][time + 1])
            reward = marked_value(spec, successor) if successor.time == spec.horizon else 0
            data.append({"episode": episode, "state": state.key(), "action": action,
                         "filled": min(action, capacity), "next": successor.key(), "reward": reward})
            state = successor
    return data


def _empirical_model(data):
    counts = defaultdict(Counter)
    for row in data:
        counts[row["state"][4], row["action"]][row["filled"], row["next"][4]] += 1
    outcomes = {
        key: tuple((filled, market, Fraction(count, sum(values.values())))
                   for (filled, market), count in sorted(values.items()))
        for key, values in counts.items()
    }
    return lambda state, action: outcomes.get((state.market, action), ())


def _q_policy(support, values):
    return {InventoryState(*state): max(actions, key=lambda action: (values[state, action], -action))
            for state, actions in support.items()}


def _validation_score(spec, paths, seed, policy):
    return fmean(_rollout(spec, "nominal", path["path_id"], path, "Q", seed, policy,
                          retain_trace=False)["utility"] for path in paths)


def _fit_q(spec, data, seed, epochs, validation_paths):
    support = defaultdict(set)
    for row in data:
        support[tuple(row["state"])].add(row["action"])
    values = dict.fromkeys(((state, action) for state, actions in support.items() for action in actions), 0.0)
    replay = _rng("Q-replay", seed)
    order = list(range(len(data)))
    history, best_policy, best_score, best_epoch = [], None, None, 0
    for epoch in range(1, epochs + 1):
        replay.shuffle(order)
        for index in order:
            row = data[index]
            state, successor, action = tuple(row["state"]), tuple(row["next"]), row["action"]
            target = float(row["reward"])
            if successor[0] != spec.horizon:
                next_actions = support.get(successor, ())
                target += max((values[successor, candidate] for candidate in next_actions), default=float(
                    marked_value(spec, replace(InventoryState(*successor), time=spec.horizon)),
                ))
            values[state, action] += 0.1 * (target - values[state, action])
        policy = _q_policy(support, values)
        score = _validation_score(spec, validation_paths, seed, policy)
        history.append({"epoch": epoch, "mean_validation_utility": score})
        if best_score is None or score > best_score:
            best_policy, best_score, best_epoch = policy, score, epoch
    return best_policy, {"selected_epoch": best_epoch, "mean_validation_utility": best_score,
                         "selection_rule": "BEST_MEAN_VALIDATION_UTILITY_EARLIEST_EPOCH_TIE_BREAK",
                         "history": history}


def _policy_rows(policy):
    return [[state.key(), action] for state, action in sorted(policy.items())]


def _fit(spec, config, seed, validation_paths):
    data = _training_data(spec, seed, config["training_episodes"])
    start = perf_counter()
    q_policy, selection = _fit_q(spec, data, seed, config["q_epochs"], validation_paths)
    q_seconds = perf_counter() - start
    model = _empirical_model(data)
    start = perf_counter()
    dp = InventoryDP(spec, model)
    dp.solve(initial_state(spec))
    dp_seconds = perf_counter() - start
    start = perf_counter()
    mpc = InventoryDP(spec, model, horizon=2)
    for state in sorted(dp.policy):
        mpc.solve(state)
    mpc_seconds = perf_counter() - start
    policies = {"Q": q_policy, "EMPIRICAL_DP": dp.policy, "EMPIRICAL_MPC": mpc.policy}
    raw_policies = {name: _policy_rows(policy) for name, policy in policies.items()}
    validation_records = [
        _rollout(spec, "nominal", path["path_id"], path, name, seed, policy, retain_trace=index < 2)
        for name, policy in policies.items() for index, path in enumerate(validation_paths)
    ]
    validation_scores = {name: fmean(row["utility"] for row in validation_records if row["policy"] == name)
                         for name in policies}
    path_identity = _digest([row["path_sha256"] for row in validation_paths])
    trials = [{
        "trial_id": f"{name}:{seed}", "algorithm": name, "training_seed": seed,
        "status": "COMPLETED_FROZEN", "selected": False,
        "selection": (selection["selection_rule"] if name == "Q" else "FIXED_SOLVER_NO_VALIDATION_SELECTION"),
        "selected_epoch": selection["selected_epoch"] if name == "Q" else None,
        "validation_mean_utility": validation_scores[name], "validation_paths_sha256": path_identity,
        "training_observation_sha256": _digest(data), "training_observations": len(data),
        "policy_sha256": _digest(raw_policies[name]), "states": len(policies[name]),
        "value_updates": updates, "update_budget": UPDATE_BUDGET, "runtime_seconds": seconds,
    } for name, updates, seconds in (("Q", len(data) * config["q_epochs"], q_seconds),
                                     ("EMPIRICAL_DP", dp.updates, dp_seconds),
                                     ("EMPIRICAL_MPC", mpc.updates, mpc_seconds))]
    return policies, {"training_seed": seed, "observations": data, "policies": raw_policies,
                      "validation_selection": {**selection, "validation_paths_sha256": path_identity},
                      "validation_records": validation_records, "trials": trials}


def _fixed_action(name, spec, state):
    maximum = max(feasible_actions(spec, state))
    if name == "IMMEDIATE":
        return maximum
    if name == "TWAP":
        total = spec.initial_inventory - spec.minimum_inventory
        target = (total * (state.time + 1) + spec.horizon - 1) // spec.horizon
        return min(maximum, max(0, target - (spec.initial_inventory - state.inventory)))
    if name == "THRESHOLD":
        return maximum if PRICES[state.market] >= 105 else 0
    return 0


def _rollout(spec, case, path_id, path, name, seed, policy, *, retain_trace):
    state = initial_state(spec, case)
    trace, unsupported, rejected = [], 0, 0
    for time in range(spec.horizon):
        if policy is None:
            proposal = _fixed_action(name, spec, state)
        else:
            unsupported += state not in policy
            proposal = policy.get(state, 0)
        action, denied = shield_action(spec, state, proposal)
        rejected += denied
        capacity = _draw(CAPACITY[state.market], path["fill_digits"][time])
        filled = min(action, capacity)
        successor, gross, fee = transition(spec, state, action, filled, path["markets"][time + 1])
        trace.append({"state": state.key(), "proposal": proposal, "action": action, "filled": filled,
                      "gross": gross, "fee": fee, "next": successor.key(), "shield_rejected": denied})
        state = successor
    _verify_trajectory(spec, trace, state)
    debt = spec.initial_debt_quanta + spec.horizon * spec.interest_quanta_per_step
    initial_wealth = spec.initial_cash_quanta + spec.initial_inventory * PRICES[path["markets"][0]] - spec.initial_debt_quanta
    row = {"case": case, "path_id": path_id, "policy": name, "training_seed": seed,
           "utility": marked_value(spec, state) - initial_wealth,
           "debt_settlement_performed": False,
           "terminal_debt_diagnostic_basis": "HYPOTHETICAL_FULL_CASH_REPAYMENT_WITHOUT_SETTLEMENT",
           "cash_before_debt": state.cash_quanta, "cash_after_debt": max(0, state.cash_quanta - debt),
           "gross_debt": debt, "remaining_debt": max(0, debt - state.cash_quanta),
           "remaining_inventory": state.inventory, "terminal_marked_inventory": state.inventory * PRICES[state.market],
           "fees": spec.fee_budget_quanta - state.fee_budget_quanta,
           "fee_budget_remaining": state.fee_budget_quanta, "turnover_units": spec.initial_inventory - state.inventory,
           "unsupported_steps": unsupported, "shield_rejections": rejected, "constraint_violations": 0}
    if retain_trace:
        row["trace"] = trace
    return row


def _verify_trajectory(spec, trace, last):
    cash, units, budget = spec.initial_cash_quanta, spec.initial_inventory, spec.fee_budget_quanta
    for row in trace:
        filled, market = row["filled"], row["state"][4]
        gross = sum(PRICES[market] - unit * spec.impact_per_extra_unit_quanta for unit in range(filled))
        fee = filled * spec.fee_per_unit_quanta
        cash += gross - fee
        units -= filled
        budget -= fee
        if (row["gross"], row["fee"]) != (gross, fee) or (row["next"][1:4]) != (units, cash, budget):
            raise ValueError("independent integer financial reconstruction failed")
        if units < spec.minimum_inventory or budget < 0 or cash < 0:
            raise ValueError("hard inventory/fee/cash invariant failed")
    if (last.inventory, last.cash_quanta, last.fee_budget_quanta) != (units, cash, budget):
        raise ValueError("terminal financial reconstruction failed")


def _summaries(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["case"], row["policy"], row["training_seed"]].append(row)
    result = []
    metrics = ("utility", "cash_before_debt", "remaining_debt", "remaining_inventory", "terminal_marked_inventory",
               "fees", "turnover_units", "unsupported_steps", "shield_rejections", "constraint_violations")
    for (case, name, seed), observations in groups.items():
        tail = sorted(row["utility"] for row in observations)[:max(1, math.ceil(len(observations) * .05))]
        result.append({"case": case, "policy": name, "training_seed": seed, "unique_paths": len(observations),
                       "means": {key: fmean(row[key] for row in observations) for key in metrics},
                       "worst_five_percent_mean_utility": fmean(tail),
                       "fraction_with_residual_inventory": fmean(row["remaining_inventory"] > 0 for row in observations)})
    return result


def _paired(rows, seeds):
    lookup = {(row["case"], row["path_id"], row["policy"], row["training_seed"]): row["utility"] for row in rows}
    result = []
    for case in CASES:
        paths = sorted({row["path_id"] for row in rows if row["case"] == case})
        seed_differences = []
        for seed in seeds:
            values = [lookup[case, path, "Q", seed] - lookup[case, path, "EMPIRICAL_DP", seed] for path in paths]
            seed_differences.append(values)
            result.append(_difference(case, seed, values))
        means_by_path = [fmean(values[index] for values in seed_differences) for index in range(len(paths))]
        summary = _difference(case, "MEAN_OF_FROZEN_FITS", means_by_path)
        summary["training_seed_mean_differences"] = [fmean(values) for values in seed_differences]
        result.append(summary)
    return result


def _difference(case, seed, values):
    mean = fmean(values)
    half_width = 1.96 * stdev(values) / math.sqrt(len(values))
    lower, upper = mean - half_width, mean + half_width
    verdict = "SCOPED_POSITIVE" if lower > 0 else "SCOPED_NEGATIVE" if upper < 0 else "INCONCLUSIVE"
    return {"case": case, "training_seed": seed, "comparison": "Q_MINUS_SAME_DATA_DP",
            "independent_path_units": len(values), "mean_difference": mean,
            "descriptive_95pct_interval": [lower, upper], "verdict": verdict,
            "uncertainty_scope": "Conditional on frozen fits; normal approximation; no multiplicity correction."}


def evaluate_rl_study(request):
    """Fit on training episodes, select Q epochs on validation paths, and freeze before final tests."""
    config, spec = _request(request)
    validation_paths = []
    for index in range(config["validation_paths"]):
        path = _path(spec, "nominal", _rng("validation", config["validation_seed"], index))
        validation_paths.append({"path_id": f"validation:nominal:{index:05}", "path_sha256": _digest(path), **path})
    fits, artifacts = {}, []
    for seed in config["training_seeds"]:
        fits[seed], artifact = _fit(spec, config, seed, validation_paths)
        artifacts.append(artifact)
    freeze = [{key: value for key, value in trial.items() if key != "runtime_seconds"}
              for artifact in artifacts for trial in artifact["trials"]]
    policy_freeze = _digest(freeze)  # Bound before generating any final trajectory.
    validation_rows = [row for artifact in artifacts for row in artifact["validation_records"]]
    rows, paths, oracle_receipts = [], [], []
    for case in CASES:
        actual = case_spec(spec, case)
        oracle = InventoryDP(actual, lambda state, action, actual=actual, case=case: true_outcomes(actual, case, state, action))
        value = oracle.solve(initial_state(actual, case))
        oracle_receipts.append({"case": case, "label": "PRIVILEGED_TRUE_MODEL_AND_STRESS_SCHEDULE",
                                "initial_exact_value": str(value), "value_updates": oracle.updates,
                                "policy_sha256": _digest(_policy_rows(oracle.policy))})
        for index in range(config["evaluation_paths"]):
            path = _path(actual, case, _rng("final:" + case, config["evaluation_seed"], index))
            path_id = f"{case}:{index:05}"
            paths.append({"path_id": path_id, "path_sha256": _digest(path), **path})
            for name in ("WAIT", "IMMEDIATE", "TWAP", "THRESHOLD", "TRUE_MODEL_DP"):
                rows.append(_rollout(actual, case, path_id, path, name, None,
                                     oracle.policy if name == "TRUE_MODEL_DP" else None, retain_trace=index < 2))
            for seed, policies in fits.items():
                for name, policy in policies.items():
                    rows.append(_rollout(actual, case, path_id, path, name, seed, policy, retain_trace=index < 2))
    package = Path(__file__).resolve().parents[1]
    source_hashes = {name: sha256((package / name).read_bytes()).hexdigest()
                     for name in ("domain/rl_inventory.py", "services/rl_challenger.py")}
    return {"schema": SCHEMA, "protocol_id": PROTOCOL_ID, "request": config, "spec": asdict(spec),
            "implementation_sha256": source_hashes,
            "request_sha256": _digest(config), "evidence_kind": "SYNTHETIC_MECHANISM_ONLY",
            "status": "RESEARCH_ONLY_NO_PROMOTION", "funded_authority": False,
            "debt_settlement_performed": False,
            "terminal_debt_diagnostic_basis": "HYPOTHETICAL_FULL_CASH_REPAYMENT_WITHOUT_SETTLEMENT",
            "registered_default_profile": config == DEFAULT_REQUEST and spec == InventorySpec(),
            "cohort_roles": {"training": "FIT_ONLY", "validation": "Q_CHECKPOINT_SELECTION_AND_DIAGNOSTICS",
                             "final_test": "FROZEN_POLICY_EVALUATION_ONLY"},
            "validation_seed": config["validation_seed"], "validation_paths": validation_paths,
            "validation_policy_records": validation_rows, "validation_summaries": _summaries(validation_rows),
            "policy_freeze_before_final_paths_sha256": policy_freeze, "training_runs": artifacts,
            "trial_census": freeze, "evaluation_paths": paths, "episode_policy_records": rows,
            "unique_evaluation_path_units": len(paths), "episode_policy_record_count": len(rows),
            "summaries": _summaries(rows), "paired_comparisons": _paired(rows, config["training_seeds"]),
            "privileged_oracles": oracle_receipts,
            "limitations": ["Actions do not affect the synthetic market transition process; depth and fills are modeled.",
                            "DP/MPC uses structural pooling of observed market-action outcomes unavailable to a naive tabular Q state representation.",
                            "Fees/impact are exact modeled cash costs; inventory and shortfall penalties are noncash objective choices.",
                            "Terminal marks are not liquidation proceeds; inventory, interest and unpaid debt survive horizon end.",
                            "cash_after_debt and remaining_debt describe hypothetical full-cash repayment; cash_before_debt and gross_debt remain the actual modeled balances, with no settlement transition.",
                            "Unknown model support uses abstention and a constant-mark fallback approximation, not an identified return.",
                            "Validation and final-test paths are disjoint synthetic cohorts, not real-market out-of-sample evidence.",
                            "Real offline support, calibrated queue/impact/financing data, protected shadow and independent promotion remain BLOCKED."]}
