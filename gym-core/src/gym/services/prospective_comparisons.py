"""Frozen prospective paper comparisons: a one-attempt local evidence ledger.

Not independent custody. This does not authorize funded execution or certify an edge.
"""
import json
import re
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction
from itertools import pairwise

from ..adapters.run_store import load_verified_run, save_run
from ..domain.bars import BarSpec
from ..domain.market_models import decimal, fields, rate
from ..domain.model import iso, parse_ts
from ..domain.registry import create_strategy
from ..domain.sim import CostModel
from ..domain.strategy import digest
from .paper import paper
from .prospective_holdout import HOLDOUT_POLICY, consume_holdout
from .prospective_inference import freeze_inference_plan, governed_inference
from .reports import run_valuation
from .research_protocol import _engine_digest
from .research_receipts import (
    ReceiptState,
    begin_registration,
    finalize_registration,
    pending_receipts,
    reconcile_receipts,
)
from .trial_ledger import TrialLedger

REQUIRED = "symbol candidates selection_end test_from test_to resolution cash fee_rate"
SAMPLE_POLICY = {
    "decision_times": "REQUIRE_IDENTICAL_NONEMPTY_PRIMARY_BAR_SAMPLE",
    "valuation": "REQUIRE_CURRENT_MATCHED_TERMINAL_MARK",
    "nonexecution": "RETAIN_NONFILLS_AND_ZERO_TRADE_ATTEMPTS",
}
REGIME_POLICY = "ALL_EVALUATION_BARS"


def comparison_attempt_id(record, index):
    # A retried registration after a cross-journal interruption must reuse its attempt identifiers.
    registration = (digest((record["store"], record["configuration"])) if "trial_budget" in record["configuration"]
                    else record["id"])
    return f"{registration}.{index}"


def register_comparison(registry, request, *, now):
    """Freeze a unique future matched-paper window before observations occur."""
    from ._journal_lock import journal_lock

    with journal_lock(registry.root / "trial-registration"):
        return _register_comparison_locked(registry, request, now)


def _freeze_candidates(candidates):
    if type(candidates) is not list or not 2 <= len(candidates) <= 4:
        raise ValueError("prospective comparison requires 2..4 fixed candidates")
    frozen = []
    for candidate in candidates:
        fields(candidate, "strategy params")
        strategy = create_strategy(candidate["strategy"], candidate["params"])
        frozen.append({"strategy": candidate["strategy"], "params": strategy.params,
                       "config_hash": strategy.config_hash})
    if len({row["config_hash"] for row in frozen}) != len(frozen):
        raise ValueError("duplicate prospective strategy configuration")
    return frozen


def _take_inference_plan(request, has_trial_budget):
    if type(request) is not dict or "inference_plan" not in request:
        return request, None
    if not has_trial_budget:
        raise ValueError("inference requires a preregistered trial budget")
    plan = freeze_inference_plan(request["inference_plan"])
    return {key: value for key, value in request.items() if key != "inference_plan"}, plan


def _register_comparison_locked(registry, request, now):
    intent = request.get("study_intent") if type(request) is dict else None
    maximum_trials = request.get("trial_budget") if type(request) is dict else None
    has_trial_budget = type(request) is dict and "trial_budget" in request
    if has_trial_budget:
        request = {key: value for key, value in request.items() if key != "trial_budget"}
    request, inference_plan = _take_inference_plan(request, has_trial_budget)
    if type(request) is dict and "study_intent" in request:
        request = {key: value for key, value in request.items() if key != "study_intent"}
        fields(intent, "hypothesis benchmark minimum_net_uplift_bps")
        hypothesis = intent["hypothesis"]
        if not isinstance(hypothesis, str) or not 1 <= len(hypothesis.strip()) <= 480 or any(ord(c) < 32 for c in hypothesis):
            raise ValueError("study hypothesis must be a single line of 1..480 characters")
        if intent["benchmark"] != "HOLD_QUOTE_CASH":
            raise ValueError("prospective comparisons use the matched hold-quote-cash benchmark")
        uplift = decimal(intent["minimum_net_uplift_bps"], "minimum_net_uplift_bps", positive=True)
        if uplift > 10000:
            raise ValueError("minimum net uplift must be at most 10000 bps")
        intent = {"hypothesis": hypothesis.strip(), "benchmark": "HOLD_QUOTE_CASH",
                  "minimum_net_uplift_bps": str(uplift), "evidence_use": "LOCAL_MODELED_PAPER"}
    fields(request, REQUIRED)
    if type(request["symbol"]) is not str or not re.fullmatch(r"[A-Z0-9]{2,24}", request["symbol"]):
        raise ValueError("invalid comparison symbol")
    frozen = _freeze_candidates(request["candidates"])
    if has_trial_budget and (type(maximum_trials) is not int or not len(frozen) <= maximum_trials <= 64):
        raise ValueError("trial budget must cover all candidates and allow at most 64 attempts")
    selected, start, end = (parse_ts(request[k]) for k in ("selection_end", "test_from", "test_to"))
    spec = BarSpec(request["resolution"])
    if (request["resolution"] == "session" or not selected <= now < start < end or
            start - selected < spec.step or end - start > timedelta(days=31)):
        raise ValueError("future comparison needs a disjoint complete fixed-bar window and purge")
    from .storage_runway import ensure_runway
    ensure_runway(registry.root, end, now)  # The archive must last through the window
    cash, fee = decimal(request["cash"], "cash", positive=True), rate(request["fee_rate"], "fee_rate")
    if (end - start) // spec.step > 1440:
        raise ValueError("prospective window exceeds 1440 fixed-bar decisions")
    body = {"symbol": request["symbol"], "candidates": frozen, "selection_end": iso(selected),
            "test_from": iso(start), "test_to": iso(end), "resolution": request["resolution"],
            "cash": str(cash), "fee_rate": str(fee), "engine_digest": _engine_digest(),
            "sample_policy": SAMPLE_POLICY,
            "configuration_hash": digest({"candidates": frozen, "symbol": request["symbol"],
                                           "start": iso(start), "end": iso(end)})}
    if intent is not None:
        body["study_intent"] = intent
    if has_trial_budget:
        body.update(trial_budget=maximum_trials, regime_policy=REGIME_POLICY, holdout_policy=HOLDOUT_POLICY)
    if inference_plan is not None:
        body["inference_plan"] = inference_plan
    # The experiment registry and the trial ledger are separate databases. A crash between their
    # commits would leave counted attempts with no registration, so the receipt opens before either
    # write and is finalized after both; that makes the window recoverable instead of invisible.
    registration_id = digest(body)
    begin_registration(registry.root, registration_id, at=now, kind="comparison")
    # Serialize registrations so a second local window cannot reuse the same
    # held-out observations behind a different event identity.
    registry.conn.execute("BEGIN IMMEDIATE")
    try:
        record = None
        for prior_id, encoded in registry.conn.execute(
                "SELECT id,body FROM events WHERE kind='PROSPECTIVE_COMPARE'"):
            prior = json.loads(encoded)
            c = prior.get("configuration", {})
            if (prior.get("store") == registry.store and c.get("symbol") == body["symbol"]
                    and c.get("test_from", "") < body["test_to"]
                    and c.get("test_to", "") > body["test_from"]):
                if c == body:
                    record = {"id": prior_id, **prior}
                else:
                    raise ValueError("prospective comparison overlaps an already frozen window")
        if record is None:
            from .trial_governance import check_registration_budget

            check_registration_budget(registry.root, registry.store, now, registration_id)
            record = registry.append("PROSPECTIVE_COMPARE", None, {"configuration": body})
        # Count before commit; a failed ledger append cannot freeze an uncounted window.
        with TrialLedger(registry.root) as ledger:
            if has_trial_budget:
                ledger.preregister(symbol=body["symbol"], start=start, end=end, hypothesis="prospective",
                                   missing_rules_hash=digest(body["sample_policy"]),
                                   regime_rules_hash=digest(body["regime_policy"]), max_trials=maximum_trials)
            ledger.record_group(
                symbol=body["symbol"], start=start, end=end, hypothesis="prospective",
                attempts=tuple(("prospective", candidate["config_hash"], comparison_attempt_id(record, index))
                               for index, candidate in enumerate(frozen)),
            )
        registry.conn.commit()
    except BaseException:
        registry.conn.rollback()
        raise

    finalize_registration(registry.root, registration_id, attempts=len(frozen), at=now)
    return {**record, "authority": "PAPER_ONLY", "funded_authority": False,
            "independent_custody": False, "held_out": False,
            "limitations": ["Future window and configuration are frozen in a local append-only journal.",
                            "The same filesystem user can alter the ledger, data or clock; not independent certification."]}

def reconcile_comparison_receipts(registry, *, registration_id=None):
    """Converge comparison receipts left pending by a crash between the registry and trial ledger.

    A retry reuses the same attempt identifiers, so converging a pending receipt never inflates the
    counted attempts. A receipt whose registry commit never landed is reported rather than repaired:
    the trial ledger is append-only, so its attempts cannot be withdrawn.
    """
    from ._journal_lock import journal_lock

    def _record(identifier):
        for event_id, encoded in registry.conn.execute(
                "SELECT id,body FROM events WHERE kind='PROSPECTIVE_COMPARE'"):
            prior = json.loads(encoded)
            configuration = prior.get("configuration") or {}
            if prior.get("store") == registry.store and digest(configuration) == identifier:
                return {"id": event_id, **prior}
        return None

    def _attempt_ids(record):
        return tuple(comparison_attempt_id(record, index)
                     for index in range(len(record["configuration"]["candidates"])))

    def _has_registration(identifier):
        return _record(identifier) is not None

    def _has_attempt(identifier):
        record = _record(identifier)
        if record is None:
            raise ValueError("cannot inspect attempts for an unknown comparison")
        with TrialLedger(registry.root) as ledger:
            return all(ledger.conn.execute("SELECT 1 FROM trial_attempts WHERE attempt_id=?",
                                           (attempt_id,)).fetchone() is not None
                       for attempt_id in _attempt_ids(record))

    def _record_attempt(identifier):
        record = _record(identifier)
        if record is None:
            raise ValueError("cannot re-record attempts for an unknown comparison")
        configuration = record["configuration"]
        attempts = tuple(("prospective", candidate["config_hash"], attempt_id)
                         for candidate, attempt_id in zip(configuration["candidates"],
                                                          _attempt_ids(record), strict=True))
        with TrialLedger(registry.root) as ledger:
            if "trial_budget" in configuration:
                ledger.preregister(symbol=configuration["symbol"], start=parse_ts(configuration["test_from"]),
                                   end=parse_ts(configuration["test_to"]), hypothesis="prospective",
                                   missing_rules_hash=digest(configuration["sample_policy"]),
                                   regime_rules_hash=digest(configuration["regime_policy"]),
                                   max_trials=configuration["trial_budget"])
            ledger.record_group(symbol=configuration["symbol"], start=parse_ts(configuration["test_from"]),
                                end=parse_ts(configuration["test_to"]), hypothesis="prospective",
                                attempts=attempts)

    identifiers = ([registration_id] if registration_id is not None
                   else [receipt.evaluation_id for receipt in pending_receipts(registry.root, kind="comparison")])
    with journal_lock(registry.root / "trial-registration"):
        receipts = []
        for identifier in identifiers:
            record = _record(identifier)
            receipts.extend(reconcile_receipts(
                registry.root, has_registration=_has_registration, has_attempt=_has_attempt,
                record_attempt=_record_attempt, kind="comparison", evaluation_id=identifier,
                attempts=len(record["configuration"]["candidates"]) if record is not None else 1,
            ))
    return tuple(receipt.to_json() for receipt in receipts)

def _decision_sample(outcome):
    return tuple((row["t"], row["bar_known"]["start"], row["bar_known"]["end"]) for row in outcome["decisions"])


def evaluate_comparison(registry, key, db, *, now):
    """Consume a frozen registration exactly once, then run its paper candidates."""
    record = registry.read(key)
    if record["kind"] != "PROSPECTIVE_COMPARE":
        raise ValueError("not a prospective comparison")
    config = record["configuration"]
    # A restart converges this comparison's receipt before any decision. An unresolved receipt means
    # the counted attempts and the registration disagree, so the evaluation must not proceed.
    receipts = reconcile_comparison_receipts(registry, registration_id=digest(config))
    if receipts and receipts[0]["state"] != ReceiptState.FINALIZED.value:
        raise ValueError(f"registration receipt is unresolved: {receipts[0]['reason']}")
    if now < parse_ts(config["test_to"]):
        raise ValueError("future window has not completed")
    if any(event["kind"] == "PROSPECTIVE_ATTEMPT" for event in record["events"]):
        raise ValueError("prospective comparison already consumed")
    if _engine_digest() != config["engine_digest"]:
        raise ValueError("engine changed since frozen registration")
    if "sample_policy" in config and config["sample_policy"] != SAMPLE_POLICY:
        raise ValueError("frozen common-sample policy no longer matches the evaluator")
    for candidate in config["candidates"]:
        if create_strategy(candidate["strategy"], candidate["params"]).config_hash != candidate["config_hash"]:
            raise ValueError("strategy changed since frozen registration")
    # Commit attempt before reading any future observations; failed attempts remain consumed.
    registry.conn.execute("BEGIN IMMEDIATE")
    try:
        claimed = registry.conn.execute(
            "SELECT 1 FROM events WHERE kind='PROSPECTIVE_ATTEMPT' AND parent=? LIMIT 1", (key,)
        ).fetchone()
        if claimed:
            raise ValueError("prospective comparison already consumed")
        attempt = registry.append("PROSPECTIVE_ATTEMPT", key, {"status": "CONSUMED",
                                  "frozen_configuration_digest": digest(config)})
        registry.conn.commit()
    except BaseException:
        registry.conn.rollback()
        raise
    holdout_window = None
    try:
        if config.get("holdout_policy") == HOLDOUT_POLICY:
            holdout_window = consume_holdout(registry, record, attempt, now)
        if db is None or db.c.in_transaction:
            raise ValueError("independent market read snapshot required")
        results, samples = [], []
        db.c.execute("BEGIN")
        try:
            for candidate in config["candidates"]:
                strategy = create_strategy(candidate["strategy"], candidate["params"])
                run = paper(db, config["symbol"], parse_ts(config["test_from"]), parse_ts(config["test_to"]),
                            resolution=config["resolution"], cash=decimal(config["cash"], "cash", positive=True),
                            cost=CostModel(fee_rate=rate(config["fee_rate"])), store=registry.store,
                            strategy_id=candidate["strategy"], params=candidate["params"],
                            subscriptions=getattr(strategy, "required_resolutions", ()),
                            reference_symbol=getattr(strategy, "reference_symbol", None))
                save_run(run, registry.root / "runs")
                outcome = run["result"]
                end = outcome["end"]
                sample = _decision_sample(outcome)
                samples.append(sample)
                valuation = run_valuation(run)
                net_available = valuation["status"] == "CURRENT"
                results.append({"run_id": run["run_id"], "outputs_digest": run["outputs_digest"],
                                "run_sha256": digest(run),
                                "config_hash": candidate["config_hash"],
                                "fills": outcome["fills"], "observations": outcome["observations"],
                                "qualified": outcome["qualified"],
                                "decision_sample_count": len(sample), "decision_sample_sha256": digest(sample),
                                "net": end["net"] if net_available else None,
                                "net_available": net_available, "valuation": valuation,
                                "no_trade": outcome["fills"] == 0,
                                "last_mark_at": valuation["as_of"]})
                if intent := config.get("study_intent"):
                    observed = (Decimal(end["net"]) / Decimal(config["cash"]) * 10000) if net_available else None
                    results[-1]["net_uplift_over_cash_bps"] = str(observed) if observed is not None else None
                    results[-1]["modeled_target_met"] = (observed >= Decimal(intent["minimum_net_uplift_bps"])
                                                         if observed is not None else None)
        finally:
            db.c.rollback()
        first_times = tuple(row[0] for row in samples[0])
        common_sample = (bool(first_times) and first_times == tuple(sorted(set(first_times)))
                         and all(sample == samples[0] for sample in samples))
        marks = {row["last_mark_at"] for row in results}
        same_mark = len(marks) == 1 and None not in marks
        comparable = common_sample and same_mark and all(row["net_available"] for row in results)
        if not comparable:
            for row in results:
                if "modeled_target_met" in row:
                    row["modeled_target_met"] = None
        report = {"schema": "prospective-comparison/1", "attempt_id": attempt["id"],
                  "configuration": config, "rows": results, "cash_baseline_net": "0",
                  "data_gaps": [r["run_id"] for r in results if not r["net_available"]],
                  "no_trade_count": sum(r["no_trade"] for r in results),
                  "comparable": comparable,
                  "common_sample": {
                      "status": "MATCHED" if common_sample else "UNMATCHED_OR_EMPTY",
                      "decision_count": len(samples[0]) if common_sample else None,
                      "sha256": results[0]["decision_sample_sha256"] if common_sample else None,
                      "terminal_mark_matches": same_mark,
                  },
                  "authority": "PAPER_ONLY", "funded_authority": False, "order_submitted": False,
                  "independent_custody": False, "established_edge": False,
                  "limitations": ["Matched windows, nominal quote cash and fees, but only modeled outcomes.",
                                  "Quote coverage, stale terminal marks and zero-trade attempts remain explicit.",
                                  "Comparison is locally preregistered, not independently sealed or statistically validated."]}
        if holdout_window is not None:
            report["holdout_window"] = holdout_window
        report["report_id"] = digest(report)[:16]
        return registry.append("PROSPECTIVE_RESULT", key, {"report": report})
    except Exception as error:
        failure = {"attempt_id": attempt["id"], "error_type": type(error).__name__}
        if holdout_window is not None:
            failure["holdout_window"] = holdout_window
        registry.append("PROSPECTIVE_FAILURE", key, failure)
        raise


def verified_comparison_runs(registry, record, report):
    config = record["configuration"]
    if report["configuration"] != config or len(report["rows"]) != len(config["candidates"]):
        raise ValueError("result does not cover the frozen comparison")
    for candidate, row in zip(config["candidates"], report["rows"], strict=True):
        run = load_verified_run(registry.root / "runs", row["run_id"], store=registry.store)
        if (run["outputs_digest"] != row["outputs_digest"] or row["config_hash"] != candidate["config_hash"]
                or ("run_sha256" in row and row["run_sha256"] != digest(run))):
            raise ValueError("run evidence disagrees with its frozen comparison")
        yield run


def comparison_trial_scope(config):
    return {"symbol": config["symbol"], "start": config["test_from"], "end": config["test_to"],
            "hypothesis": "prospective"}


def comparison_returns(registry, record, report):
    if not report["comparable"]:
        raise ValueError("multiplicity requires a completed comparison with a matched sample")
    returns = {}
    times = None
    for index, run in enumerate(verified_comparison_runs(registry, record, report)):
        outcome = run["result"]
        sample = _decision_sample(outcome)
        if digest(sample) != report["common_sample"]["sha256"]:
            raise ValueError("run sample disagrees with its frozen comparison")
        curve = outcome["curve"]
        times = tuple(stamp for stamp, _, _ in sample)
        if tuple(stamp for stamp, _ in curve) != times:
            raise ValueError("multiplicity requires equity marks on every matched decision")
        equity = [Fraction(decimal(value, "equity mark", positive=True)) for _, value in curve]
        returns[comparison_attempt_id(record, index)] = [right / left - 1 for left, right in pairwise(equity)]
    return times, returns


def assess_comparison_multiplicity(registry, key):
    record = registry.read(key)
    if record["kind"] != "PROSPECTIVE_COMPARE" or "trial_budget" not in record["configuration"]:
        raise ValueError("comparison has no preregistered trial budget")
    results = [event["report"] for event in record["events"] if event["kind"] == "PROSPECTIVE_RESULT"]
    if len(results) != 1:
        raise ValueError("multiplicity requires one completed comparison with a matched sample")
    report = results[0]
    times, returns = comparison_returns(registry, record, report)
    with TrialLedger(registry.root) as ledger:
        receipt = ledger.multiplicity(
            **comparison_trial_scope(record["configuration"]), timestamps=times[1:], returns_by_attempt=returns,
        )
    result = {"schema": "prospective-multiplicity/1", "comparison_id": key, "report_id": report["report_id"],
              "assessment": receipt, "funded_authority": False}
    if "inference_plan" in record["configuration"]:
        result["inference"] = governed_inference(record["configuration"], times, returns, receipt)
    return result
