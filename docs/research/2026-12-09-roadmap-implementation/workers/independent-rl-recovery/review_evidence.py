"""Independent retained-evidence replay. Standard library only; no application import or fitting."""
import argparse
import gzip
import hashlib
import json
import math
import sqlite3
from collections import Counter
from fractions import Fraction
from functools import lru_cache
from pathlib import Path


def encoded(value, *, ascii=True):
    return json.dumps(value, ensure_ascii=ascii, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


class IndependentEnvironment:
    def __init__(self, base, case):
        self.e = dict(base)
        self.case = case
        if case == "fee_shock":
            self.e["fee_per_unit_quanta"] *= 2
        if case == "protected_inventory":
            self.e["minimum_inventory"] = max(1, self.e["minimum_inventory"])
        self.prices = self.e["prices_quanta"]
        self.oracle_actions = {}
        self.value = lru_cache(maxsize=None)(self._value)

    def market(self, time, market):
        if self.case == "terminal_halt" and time >= self.e["horizon"] - 2:
            return 2
        if self.case == "unseen_liquidity_state" and time >= 2:
            return 3
        return market

    def initial(self):
        return (0, self.e["initial_inventory"], self.e["initial_cash_quanta"],
                self.e["fee_budget_quanta"], self.market(0, 0))

    def maximum(self, state):
        _, units, _, budget, market = state
        bounds = [self.e["max_order_units"], self.e["visible_depth_units"][market], units - self.e["minimum_inventory"]]
        if self.e["fee_per_unit_quanta"]:
            bounds.append(budget // self.e["fee_per_unit_quanta"])
        return min(bounds)

    def next_state(self, state, filled, market):
        time, units, cash, budget, current = state
        proceeds = sum(self.prices[current] - i * self.e["impact_per_extra_unit_quanta"] for i in range(filled))
        fee = filled * self.e["fee_per_unit_quanta"]
        return (time + 1, units - filled, cash + proceeds - fee, budget - fee, market), proceeds, fee

    def objective(self, state):
        time, units, cash, _, market = state
        debt = self.e["initial_debt_quanta"] + time * self.e["interest_quanta_per_step"]
        return (cash + units * self.prices[market] - debt - self.e["residual_penalty_quanta"] * units * units
                - self.e["shortfall_penalty_multiple"] * max(0, debt - cash))

    def _value(self, state):
        if state[0] == self.e["horizon"]:
            return Fraction(self.objective(state))
        choices = []
        for action in range(self.maximum(state) + 1):
            total = Fraction(0)
            for capacity, fill_weight in enumerate(self.e["execution_capacity_probabilities_tenths"][state[4]]):
                for next_market, market_weight in enumerate(self.e["nominal_market_transition_tenths"][state[4]]):
                    if fill_weight * market_weight:
                        successor, _, _ = self.next_state(state, min(action, capacity), self.market(state[0] + 1, next_market))
                        total += Fraction(fill_weight * market_weight, 100) * self.value(successor)
            choices.append((total, -action))
        answer, negative_action = max(choices)
        self.oracle_actions[state] = -negative_action
        return answer

    def fixed(self, name, state):
        if name == "IMMEDIATE":
            return self.maximum(state)
        if name == "THRESHOLD":
            return self.maximum(state) if self.prices[state[4]] >= 105 else 0
        if name == "TWAP":
            sold = self.e["initial_inventory"] - state[1]
            total = self.e["initial_inventory"] - self.e["minimum_inventory"]
            target = math.ceil(Fraction(total * (state[0] + 1), self.e["horizon"]))
            return min(self.maximum(state), max(0, target - sold))
        assert name == "WAIT"
        return 0

    def replay(self, path, name, policy):
        state = self.initial()
        unsupported = rejected = 0
        trace = []
        for index, digit in enumerate(path["fill_digits"]):
            assert state[0] == index and state[4] == path["markets"][index]
            if policy is None:
                proposal = self.fixed(name, state)
            else:
                unsupported += state not in policy
                proposal = policy.get(state, 0)
            denied = type(proposal) is not int or not 0 <= proposal <= self.maximum(state)
            rejected += denied
            action = 0 if denied else proposal
            assert type(digit) is int and 0 <= digit < 10
            buckets = self.e["execution_capacity_probabilities_tenths"][state[4]]
            capacity = next(i for i in range(len(buckets)) if sum(buckets[:i + 1]) > digit)
            filled = min(action, capacity)
            successor, gross, fee = self.next_state(state, filled, path["markets"][index + 1])
            assert successor[1] >= self.e["minimum_inventory"] and successor[2] >= 0 and successor[3] >= 0
            trace.append({"state": list(state), "proposal": proposal, "action": action, "filled": filled,
                          "gross": gross, "fee": fee, "next": list(successor), "shield_rejected": denied})
            state = successor
        debt = self.e["initial_debt_quanta"] + self.e["horizon"] * self.e["interest_quanta_per_step"]
        starting = self.e["initial_cash_quanta"] + self.e["initial_inventory"] * self.prices[path["markets"][0]] - self.e["initial_debt_quanta"]
        return {"utility": self.objective(state) - starting, "cash_before_debt": state[2],
                "cash_after_debt": max(0, state[2] - debt), "gross_debt": debt,
                "remaining_debt": max(0, debt - state[2]), "remaining_inventory": state[1],
                "terminal_marked_inventory": state[1] * self.prices[state[4]],
                "fees": self.e["fee_budget_quanta"] - state[3], "fee_budget_remaining": state[3],
                "turnover_units": self.e["initial_inventory"] - state[1], "unsupported_steps": unsupported,
                "shield_rejections": rejected, "constraint_violations": 0, "trace": trace}


def verify_training(result, base):
    env = IndependentEnvironment(base, "nominal")
    policy_map, count = {}, 0
    all_trials = []
    for training in result["training_runs"]:
        data, seed = training["observations"], training["training_seed"]
        observed_pairs, pooled_pairs = set(), set()
        prior = {}
        for row in data:
            assert set(row) == {"episode", "state", "action", "filled", "next", "reward"}
            state, successor = tuple(row["state"]), tuple(row["next"])
            assert state == prior.get(row["episode"], env.initial())
            assert state[4] != 3 and successor[4] != 3
            assert 0 <= row["filled"] <= row["action"] <= env.maximum(state)
            expected, _, _ = env.next_state(state, row["filled"], successor[4])
            assert successor == expected
            assert row["reward"] == (env.objective(successor) if successor[0] == base["horizon"] else 0)
            prior[row["episode"]] = successor
            observed_pairs.add((state, row["action"]))
            pooled_pairs.add((state[4], row["action"]))
        assert len(data) == result["request"]["training_episodes"] * base["horizon"]
        assert len(prior) == result["request"]["training_episodes"]
        assert all(state[0] == base["horizon"] for state in prior.values())
        for name, rows in training["policies"].items():
            policy = {tuple(state): action for state, action in rows}
            assert len(policy) == len(rows)
            assert all((state, action) in observed_pairs for state, action in policy.items()) if name == "Q" else all(
                (state[4], action) in pooled_pairs for state, action in policy.items())
            policy_map[name, seed] = policy
        for trial in training["trials"]:
            assert trial["training_observation_sha256"] == digest(data)
            assert trial["policy_sha256"] == digest(training["policies"][trial["algorithm"]])
            assert trial["training_observations"] == len(data)
            assert trial["value_updates"] <= trial["update_budget"] == 250000
            assert trial["selected"] is False and trial["status"] == "COMPLETED_FROZEN"
            if trial["algorithm"] == "Q":
                assert trial["value_updates"] == len(data) * result["request"]["q_epochs"]
            all_trials.append({key: value for key, value in trial.items() if key != "runtime_seconds"})
        count += len(data)
    assert all_trials == result["trial_census"]
    assert digest(all_trials) == result["policy_freeze_before_final_paths_sha256"]
    return policy_map, count


def verify_comparisons(result):
    rows = result["episode_policy_records"]
    lookup = {(row["case"], row["path_id"], row["policy"], row["training_seed"]): row for row in rows}
    assert len(lookup) == len(rows)
    for compared in result["paired_comparisons"]:
        case, seed = compared["case"], compared["training_seed"]
        seeds = result["request"]["training_seeds"] if seed == "MEAN_OF_FROZEN_FITS" else [seed]
        paths = sorted({row["path_id"] for row in rows if row["case"] == case})
        differences = [sum(Fraction(lookup[case, path, "Q", s]["utility"] - lookup[case, path, "EMPIRICAL_DP", s]["utility"])
                           for s in seeds) / len(seeds) for path in paths]
        mean = sum(differences) / len(differences)
        variance = sum((x - mean) ** 2 for x in differences) / (len(differences) - 1)
        half = 1.96 * math.sqrt(float(variance) / len(differences))
        assert abs(float(mean) - compared["mean_difference"]) < 1e-12
        assert compared["independent_path_units"] == len(paths)
        assert max(abs(a - b) for a, b in zip(compared["descriptive_95pct_interval"], [float(mean) - half, float(mean) + half])) < 1e-12
    for summary in result["summaries"]:
        group = [row for row in rows if (row["case"], row["policy"], row["training_seed"]) ==
                 (summary["case"], summary["policy"], summary["training_seed"])]
        assert summary["unique_paths"] == len(group)
        for key, value in summary["means"].items():
            assert abs(float(sum(Fraction(row[key]) for row in group) / len(group)) - value) < 1e-12
        tail = sorted(row["utility"] for row in group)[:max(1, math.ceil(len(group) / 20))]
        assert abs(sum(tail) / len(tail) - summary["worst_five_percent_mean_utility"]) < 1e-12


def review_rl(directory):
    compressed = (directory / "registered-result.json.gz").read_bytes()
    raw = gzip.decompress(compressed)
    receipt = json.loads((directory / "registered-run-receipt.json").read_text())
    assert len(compressed) == receipt["compressed_bytes"] and len(raw) == receipt["uncompressed_bytes"]
    assert hashlib.sha256(compressed).hexdigest() == receipt["compressed_sha256"]
    assert hashlib.sha256(raw).hexdigest() == receipt["uncompressed_sha256"]
    result = json.loads(raw)
    protocol = json.loads((directory / "protocol.json").read_text())
    assert result["request_sha256"] == digest(result["request"])
    assert result["funded_authority"] is False and result["status"] == "RESEARCH_ONLY_NO_PROMOTION"
    policies, count = verify_training(result, protocol["environment"])
    paths = {path["path_id"]: path for path in result["evaluation_paths"]}
    assert len(paths) == len(result["evaluation_paths"]) == 640
    environments = {case: IndependentEnvironment(protocol["environment"], case) for case in protocol["cases"]}
    oracle_values = {}
    for oracle in result["privileged_oracles"]:
        env = environments[oracle["case"]]
        value = env.value(env.initial())
        assert value == Fraction(oracle["initial_exact_value"])
        assert digest([[state, action] for state, action in sorted(env.oracle_actions.items())]) == oracle["policy_sha256"]
        oracle_values[oracle["case"]] = str(value)
    for path in paths.values():
        assert digest({"markets": path["markets"], "fill_digits": path["fill_digits"]}) == path["path_sha256"]
    census = Counter()
    for row in result["episode_policy_records"]:
        env = environments[row["case"]]
        policy = env.oracle_actions if row["policy"] == "TRUE_MODEL_DP" else policies.get((row["policy"], row["training_seed"]))
        expected = env.replay(paths[row["path_id"]], row["policy"], policy)
        for key, value in expected.items():
            if key != "trace" or key in row:
                assert row[key] == value, (row["path_id"], row["policy"], row["training_seed"], key)
        census[row["case"], row["path_id"]] += 1
    assert len(result["trial_census"]) == 9
    assert len(result["episode_policy_records"]) == 8960 and set(census.values()) == {14}
    assert result["unique_evaluation_path_units"] == 640 and result["episode_policy_record_count"] == 8960
    verify_comparisons(result)
    return {"status": "PASS", "registered_fits": 9, "observed_training_transitions": count,
            "independent_generated_path_units": 640, "replayed_policy_path_records": 8960,
            "exact_true_model_values": oracle_values, "paired_comparisons_checked": len(result["paired_comparisons"]),
            "summaries_checked": len(result["summaries"]), "new_training_runs": 0,
            "raw_result_sha256": receipt["uncompressed_sha256"], "funded_authority": False}


def review_recovery(directory):
    receipt = json.loads((directory / "drill/receipt.json").read_text())
    path = directory / "drill/export/investigation.sqlite3"
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        assert db.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        blobs = dict(db.execute("SELECT sha256,content FROM artifacts"))
        events = list(db.execute("SELECT seq,sha256,request_id,body FROM events ORDER BY seq"))
    previous, seen = None, set()
    commands = []
    for index, (sequence, identity, request, body) in enumerate(events):
        record = json.loads(body)
        assert sequence == index == record["sequence"]
        assert record["previous_sha256"] == previous
        assert encoded(record, ascii=False).decode() == body
        assert hashlib.sha256(body.encode()).hexdigest() == identity
        if index:
            for artifact in record["request"]["artifacts"]:
                assert hashlib.sha256(blobs[artifact["sha256"]]).hexdigest() == artifact["sha256"]
                seen.add(artifact["sha256"])
            commands.extend(item["outcome"] for item in record["request"]["commands"])
        previous = identity
    assert previous == "2f4a6b3c81d6f4849cd11801f1fc050750fa1fb2e48c210b57477341d8ac5695", "external head anchor mismatch"
    assert seen == set(blobs) and commands == ["STARTED", "FAILED"]
    return {"status": "PASS", "records": len(events), "snapshot_count": len(blobs), "head_sha256": previous,
            "command_outcomes": commands, "application_imported": False,
            "original_receipt_keys": sorted(receipt), "remote_durability_verified": False}


def main():
    if not __debug__:
        raise RuntimeError("independent review checks require Python assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("choose a fresh evidence path; previous results are immutable")
    workers = Path(__file__).resolve().parents[1]
    result = {"reviewer": "windows_ownership/independent_review", "application_imported": False,
              "rl": review_rl(workers / "rl-challenger"), "recovery": review_recovery(workers / "recovery-evaluation")}
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
