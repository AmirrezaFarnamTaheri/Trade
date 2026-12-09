"""Adversarial information clocks, pairing, immutable trials and exact loss oracles."""

import sqlite3
from copy import deepcopy
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from gym.domain.model_provenance import (
    binding_key,
    information_blockers,
    validate_model,
    validate_protocol,
)
from gym.services import experiment_registry
from gym.services import model_provenance as service
from gym.services.experiment_registry import ExperimentRegistry


def stamp(day, *, year=2026, month=1):
    return datetime(year, month, day, tzinfo=UTC).isoformat()


def model(name="candidate"):
    return {"model_key": name, "version_tag": "v1", "provider": "synthetic-provider", "provider_version": "2025-01",
            "checkpoint_sha256": ("a" if name == "baseline" else "b") * 64,
            "released_at": stamp(1, year=2025), "pretraining_cutoff": stamp(1, year=2024),
            "adaptation_status": "NONE_DECLARED", "adaptation_cutoff": None,
            "provenance_status": "DECLARED_DOCUMENTED", "provenance_refs": ["fixture:declared-training-not-authenticated"]}


def unit(index=1):
    return {"unit_id": f"case-{index}", "independent_unit_id": f"issuer-{index}", "item_sha256": f"{index:064x}",
            "item_evidence_ref": "fixture:synthetic-decision", "event_at": stamp(28, year=2025, month=12),
            "published_at": stamp(29, year=2025, month=12), "received_at": stamp(30, year=2025, month=12),
            "decision_at": stamp(5), "outcome_at": stamp(6), "retrieval_available_at": None,
            "variants": {name: f"{index * 10 + offset:064x}" for offset, name in enumerate(("ORIGINAL", "ANONYMIZED", "COUNTERFACTUAL"), 1)}}


class Harness:
    def __init__(self, root, monkeypatch):
        self.root, self.count = root, 0
        self.now = datetime(2026, 1, 1, tzinfo=UTC)
        monkeypatch.setattr(service, "now_utc", lambda: self.now)
        monkeypatch.setattr(experiment_registry, "now_utc", lambda: self.now)

    def call(self, action, *, request_id=None, store="demo", **body):
        self.count += 1
        request = {"schema": service.SCHEMA, "action": action, **body}
        if action != "census":
            request["request_id"] = request_id or f"operation-{self.count}"
        self.last = request
        result = service.model_provenance_action(self.root, request, store=store)
        return result.get("event", result)

    def setup(self, claim="PROSPECTIVE", candidate=None, units=None, budget=3):
        self.baseline = self.call("register_model", model=model("baseline"))
        self.candidate = self.call("register_model", model=candidate or model())
        self.definition = {"hypothesis": "synthetic knowledge-clock and paired-loss witness", "claim": claim,
                           "baseline_model_id": self.baseline["id"], "candidate_model_id": self.candidate["id"],
                           "retrieval_policy": {"policy_id": "none", "policy_sha256": "0" * 64, "mode": "NONE", "snapshot_sha256": None},
                           "units": units or [unit()], "attempt_budget": budget}
        self.protocol = self.call("register_protocol", definition=self.definition)
        self.attempt = self.call("begin_attempt", protocol_id=self.protocol["id"], trial_label="fixed-first-attempt")
        return self

    def prediction(self, m, u, variant):
        return {"model_version_id": m["id"], "unit_id": u["unit_id"], "variant": variant,
                "input_sha256": u["variants"][variant],
                "probability": "0.5" if m == self.baseline else "0.1" if variant == "COUNTERFACTUAL" else "0.9",
                "forecast_created_at": self.now.isoformat(), "served_checkpoint_sha256": m["model"]["checkpoint_sha256"],
                "served_provider_version": m["model"]["provider_version"],
                "retrieval_snapshot_sha256": self.definition["retrieval_policy"]["snapshot_sha256"],
                "evidence_ref": "fixture:supplied-prediction-no-model-call"}

    def forecasts(self, mutate=None):
        for u in self.definition["units"]:
            for m in (self.baseline, self.candidate):
                for variant in u["variants"]:
                    p = self.prediction(m, u, variant)
                    if mutate:
                        mutate(p)
                    self.call("forecast", attempt_id=self.attempt["id"], forecast=p)

    def outcomes(self):
        self.now = datetime(2026, 1, 7, tzinfo=UTC)
        for u in self.definition["units"]:
            self.call("outcome", attempt_id=self.attempt["id"], outcome={"unit_id": u["unit_id"], "original_outcome": 1,
                      "outcome_observed_at": self.now.isoformat(), "evidence_ref": "fixture:later-held-out-binary-target"})

    def evaluate(self):
        return self.call("evaluate", attempt_id=self.attempt["id"])


@pytest.fixture
def h(tmp_path, monkeypatch):
    return Harness(tmp_path, monkeypatch)


def test_prospective_native_freezes_and_exact_paired_brier_oracle(h):
    h.setup(units=[unit(1), unit(2)])
    h.now = datetime(2026, 1, 2, tzinfo=UTC)
    h.forecasts()
    h.outcomes()
    result = h.evaluate()["report"]
    assert result["eligible_for_independent_temporal_review"] is True
    assert not result["clean_historical_skill_established"] and not result["prospective_performance_established"]
    assert not result["provider_provenance_authenticated"] and not result["funded_authority"]
    assert result["forecast_records"] == 12 and result["outcome_records"] == 2
    diagnostics = result["diagnostics"]
    assert diagnostics["declared_independent_units"] == 2
    for row in diagnostics["baseline_comparisons"]:
        assert Decimal(row["baseline_brier"]) == Decimal("0.25")
        assert Decimal(row["candidate_brier"]) == Decimal("0.01")
        assert Decimal(row["candidate_minus_baseline_loss"]) == Decimal("-0.24")
    assert diagnostics["contamination_status"] == "NOT_DETERMINED"
    assert not diagnostics["cleanliness_proven_by_probe"]
    assert all(Decimal(r["mean_loss_change"]) == 0 for r in diagnostics["sensitivity"])


@pytest.mark.parametrize("change,reason", [
    ({"pretraining_cutoff": None, "provenance_status": "UNKNOWN", "provenance_refs": []}, "PRETRAINING_INFORMATION_UNRESOLVED"),
    ({"pretraining_cutoff": stamp(4), "released_at": stamp(4)}, "PRETRAINING_AFTER_DECISION"),
    ({"adaptation_status": "UNKNOWN"}, "ADAPTATION_INFORMATION_UNRESOLVED"),
    ({"adaptation_status": "DECLARED_DOCUMENTED", "adaptation_cutoff": stamp(4), "released_at": stamp(4)}, "ADAPTATION_AFTER_DECISION_OR_UNRESOLVED"),
    ({"checkpoint_sha256": None}, "UNPINNED_MODEL_IDENTITY"),
])
def test_historical_information_gate_rejects_unknown_and_post_decision_information(change, reason):
    m, u = {**model(), **change}, unit()
    u["decision_at"] = stamp(3)
    validate_model(m)
    reasons = information_blockers(m, u, {"mode": "NONE"}, historical=True)
    assert reason in reasons


def test_documented_historical_contract_still_cannot_certify_clean_skill(h):
    h.setup(claim="CLEAN_HISTORICAL")
    h.forecasts()
    h.outcomes()
    report = h.evaluate()["report"]
    assert report["eligible_for_independent_temporal_review"]
    assert not report["clean_historical_skill_established"] and not report["provider_provenance_authenticated"]


@pytest.mark.parametrize("field", ["event_at", "published_at", "received_at"])
def test_unknown_item_clocks_block_claim(h, field):
    u = unit()
    u[field] = None
    h.setup(units=[u])
    h.forecasts()
    h.outcomes()
    reasons = {r["reason"] for r in h.evaluate()["report"]["blockers"]}
    assert "ITEM_CLOCK_UNKNOWN" in reasons


def test_historical_reconstruction_and_prospective_receipt_are_distinct(h):
    h.setup()
    h.now = datetime(2026, 1, 6, tzinfo=UTC)
    h.forecasts()
    h.outcomes()
    report = h.evaluate()["report"]
    assert not report["eligible_for_independent_temporal_review"]
    assert "FORECAST_RECEIVED_AFTER_DECISION_OR_OUTCOME" in {r["reason"] for r in report["blockers"]}


def test_forecasts_created_before_protocol_freeze_remain_negative_evidence(h):
    h.setup()
    h.forecasts(lambda p: p.update(forecast_created_at=stamp(31, year=2025, month=12)))
    h.outcomes()
    result = h.evaluate()["report"]
    assert "MODEL_PROTOCOL_FORECAST_FREEZE_ORDER_INVALID" in {r["reason"] for r in result["blockers"]}
    assert result["diagnostics"] is not None


@pytest.mark.parametrize("changed", [None, "c" * 64])
def test_actual_served_identity_unknown_or_changed_blocks_clean_eligibility(h, changed):
    h.setup()
    h.forecasts(lambda p: p.update(served_checkpoint_sha256=changed))
    h.outcomes()
    report = h.evaluate()["report"]
    assert "SERVED_MODEL_IDENTITY_UNKNOWN_OR_MISMATCHED" in {r["reason"] for r in report["blockers"]}
    assert not report["eligible_for_independent_temporal_review"]


def test_provider_update_survives_new_metadata_version_with_same_binding(h):
    h.setup()
    h.call("record_update", model_version_id=h.candidate["id"], reason="UNDOCUMENTED_PROVIDER_CHANGE", evidence_ref="fixture:provider-change")
    amended = h.call("register_model", model={**model(), "model_key": "renamed-candidate", "version_tag": "v2"})
    assert amended["binding_key"] == binding_key(model()) == h.candidate["binding_key"]
    h.candidate = amended
    h.definition["candidate_model_id"] = amended["id"]
    h.protocol = h.call("register_protocol", definition=h.definition)
    h.attempt = h.call("begin_attempt", protocol_id=h.protocol["id"], trial_label="renamed-binding-attempt")
    h.forecasts()
    h.outcomes()
    report = h.evaluate()["report"]
    assert "MODEL_BINDING_UPDATED_OR_WITHDRAWN" in {r["reason"] for r in report["blockers"]}
    census = h.call("census", protocol_id=h.protocol["id"])
    assert len(census["current_model_updates"]) == 1


def test_forecast_slots_and_operations_cannot_select_away_old_predictions(h):
    h.setup()
    p = h.prediction(h.candidate, unit(), "ORIGINAL")
    first = h.call("forecast", request_id="fixed-slot", attempt_id=h.attempt["id"], forecast=p)
    request = deepcopy(h.last)
    retry = service.model_provenance_action(h.root, request)
    assert retry["idempotent"] and retry["event"]["id"] == first["id"]
    request["forecast"]["probability"] = "0.1"
    with pytest.raises(ValueError, match="different immutable request"):
        service.model_provenance_action(h.root, request)
    with pytest.raises(ValueError, match="forecast slot is immutable"):
        h.call("forecast", attempt_id=h.attempt["id"], forecast=request["forecast"])


def test_complete_forecast_freeze_precedes_any_outcome_and_then_rejects_more_forecasts(h):
    h.setup()
    h.now = datetime(2026, 1, 7, tzinfo=UTC)
    with pytest.raises(ValueError, match="complete paired forecast matrix"):
        h.outcomes()
    h.forecasts()
    h.outcomes()
    with pytest.raises(ValueError, match="all forecasts are frozen"):
        h.call("forecast", attempt_id=h.attempt["id"], forecast=h.prediction(h.candidate, unit(), "ORIGINAL"))


def test_early_or_duplicate_outcomes_are_refused(h):
    h.setup()
    h.forecasts()
    payload = {"unit_id": "case-1", "original_outcome": 1, "outcome_observed_at": stamp(2), "evidence_ref": "fixture:too-early"}
    with pytest.raises(ValueError, match="outcome observation"):
        h.call("outcome", attempt_id=h.attempt["id"], outcome=payload)
    h.outcomes()
    with pytest.raises(ValueError, match="outcome unit is immutable"):
        h.outcomes()


def test_incomplete_and_aborted_attempts_remain_in_native_census_and_budget(h):
    h.setup(budget=2)
    incomplete = h.evaluate()
    assert incomplete["state"] == "INCOMPLETE" and incomplete["report"]["diagnostics"] is None
    with pytest.raises(ValueError, match="terminal"):
        h.evaluate()
    next_attempt = h.call("begin_attempt", protocol_id=h.protocol["id"], trial_label="explicit-second-attempt")
    h.call("abort", attempt_id=next_attempt["id"], reason="preserve interrupted or failed probe")
    with pytest.raises(ValueError, match="budget exhausted"):
        h.call("begin_attempt", protocol_id=h.protocol["id"], trial_label="hidden-third")
    census = h.call("census", protocol_id=h.protocol["id"])
    assert census["selected_attempt"] is None and census["unfinished_attempt_ids"] == []
    assert [r["state"] for r in census["results"]] == ["INCOMPLETE", "ABORTED"]
    assert census["registry_census"]["terminal_states"] == {"ABORTED": 1, "INCOMPLETE": 1}
    assert census["registry_census"]["registered_attempts"] == 2


def test_relabelled_protocol_does_not_hide_reused_independent_units(h):
    h.setup()
    with pytest.raises(ValueError, match="identical protocol"):
        h.call("register_protocol", definition=h.definition)
    alternative = {**h.definition, "hypothesis": "renamed research question"}
    other = h.call("register_protocol", definition=alternative)
    h.forecasts()
    h.outcomes()
    report = h.evaluate()["report"]
    assert report["overlapping_registered_protocols"] == [other["id"]]
    assert "UNITS_REUSED_ACROSS_REGISTERED_PROTOCOLS" in {r["reason"] for r in report["blockers"]}


def test_probe_effect_can_have_either_sign_and_no_effect_is_not_cleanliness(h):
    h.setup()
    def predictions(p):
        if p["model_version_id"] == h.candidate["id"]:
            p["probability"] = {"ORIGINAL": "0.5", "ANONYMIZED": "0.9", "COUNTERFACTUAL": "0.9"}[p["variant"]]
    h.forecasts(predictions)
    h.outcomes()
    result = h.evaluate()["report"]["diagnostics"]
    changes = {r["variant"]: Decimal(r["mean_loss_change"]) for r in result["sensitivity"] if r["model_version_id"] == h.candidate["id"]}
    assert changes == {"ANONYMIZED": Decimal("-0.24"), "COUNTERFACTUAL": Decimal("0.56")}
    assert result["contamination_status"] == "NOT_DETERMINED" and not result["cleanliness_proven_by_probe"]


@pytest.mark.parametrize("field", ["model_version_id", "input_sha256", "retrieval_snapshot_sha256"])
def test_unpaired_model_input_or_retrieval_identity_is_refused(h, field):
    h.setup()
    p = h.prediction(h.candidate, unit(), "ORIGINAL")
    p[field] = "f" * 64
    with pytest.raises(ValueError, match="match|differs"):
        h.call("forecast", attempt_id=h.attempt["id"], forecast=p)


@pytest.mark.parametrize("mutation", [
    lambda d: d.update(units=[unit(), unit()]),
    lambda d: d.update(units=[unit(), {**unit(2), "independent_unit_id": "issuer-1"}]),
    lambda d: d.update(units=[unit(), {**unit(2), "item_sha256": unit()["item_sha256"]}]),
    lambda d: d["units"][0].update(variants={"ORIGINAL": "1" * 64}),
    lambda d: d.update(candidate_model_id=d["baseline_model_id"]),
    lambda d: d.update(attempt_budget=True),
])
def test_duplicate_missing_pairs_and_invalid_trial_budget_fail_contract(h, mutation):
    h.setup()
    definition = deepcopy(h.definition)
    mutation(definition)
    with pytest.raises(ValueError):
        validate_protocol(definition)


@pytest.mark.parametrize("payload", [{"schema": service.SCHEMA, "action": []},
    {"schema": service.SCHEMA, "action": "unknown"}, {"schema": service.SCHEMA, "action": "evaluate", "request_id": "x", "attempt_id": "1" * 64, "authority": True}])
def test_strict_adapter_refuses_unknown_fields_and_invalid_actions(tmp_path, payload):
    with pytest.raises(ValueError):
        service.model_provenance_action(tmp_path, payload)


def test_native_receipt_and_store_cannot_be_forged_and_model_versions_are_immutable(h):
    first = h.call("register_model", request_id="model-once", model=model())
    with pytest.raises(ValueError, match="immutable"):
        h.call("register_model", model={**model(), "provenance_status": "UNKNOWN"})
    with pytest.raises(ValueError, match="digest/store"):
        h.call("record_update", store="live", model_version_id=first["id"], reason="WITHDRAWN", evidence_ref="fixture:cross-store")
    with ExperimentRegistry(h.root, store="demo") as registry:
        with pytest.raises(sqlite3.IntegrityError, match="immutable event"):
            registry.conn.execute("UPDATE events SET body='{}' WHERE id=?", (first["id"],))
    future = {**model(), "version_tag": "future", "released_at": stamp(2)}
    with pytest.raises(ValueError, match="future observed"):
        h.call("register_model", model=future)


def test_declared_item_receipt_after_prediction_blocks_temporal_eligibility(h):
    u = unit()
    u["received_at"] = stamp(3)
    h.setup(units=[u])
    h.forecasts()
    h.outcomes()
    report = h.evaluate()["report"]
    assert "ITEM_OR_RETRIEVAL_NOT_AVAILABLE_AT_FORECAST" in {r["reason"] for r in report["blockers"]}
    assert not report["eligible_for_independent_temporal_review"]


@pytest.mark.parametrize("availability,reason", [
    (None, "RETRIEVAL_AVAILABILITY_UNKNOWN_OR_POST_DECISION"),
    (stamp(6), "RETRIEVAL_AVAILABILITY_UNKNOWN_OR_POST_DECISION"),
    (stamp(3), "ITEM_OR_RETRIEVAL_NOT_AVAILABLE_AT_FORECAST"),
])
def test_frozen_retrieval_manifest_does_not_override_unknown_or_later_knowledge(h, availability, reason):
    h.setup()
    h.definition["retrieval_policy"] = {"policy_id": "frozen", "policy_sha256": "e" * 64,
                                         "mode": "FROZEN_MANIFEST", "snapshot_sha256": "f" * 64}
    h.definition["units"][0]["retrieval_available_at"] = availability
    h.protocol = h.call("register_protocol", definition=h.definition)
    h.attempt = h.call("begin_attempt", protocol_id=h.protocol["id"], trial_label="retrieval-attempt")
    h.forecasts()
    h.outcomes()
    report = h.evaluate()["report"]
    assert reason in {r["reason"] for r in report["blockers"]}
    assert not report["eligible_for_independent_temporal_review"]


def test_forecast_created_before_attempt_cannot_hide_pre_registration_search(h):
    h.setup()
    h.now = datetime(2026, 1, 3, tzinfo=UTC)
    h.attempt = h.call("begin_attempt", protocol_id=h.protocol["id"], trial_label="registered-late")
    h.forecasts(lambda p: p.update(forecast_created_at=stamp(2)))
    h.outcomes()
    report = h.evaluate()["report"]
    assert "MODEL_PROTOCOL_FORECAST_FREEZE_ORDER_INVALID" in {r["reason"] for r in report["blockers"]}


def test_prospective_protocol_cannot_be_registered_after_decision(h):
    h.setup()
    h.now = datetime(2026, 1, 7, tzinfo=UTC)
    with pytest.raises(ValueError, match="before every future decision"):
        h.call("register_protocol", definition={**h.definition, "hypothesis": "late attempted freeze"})


def test_relabelled_item_identity_does_not_create_fresh_independent_cohort(h):
    h.setup()
    altered = deepcopy(h.definition)
    altered["units"][0].update(unit_id="renamed-unit", independent_unit_id="renamed-issuer")
    other = h.call("register_protocol", definition=altered)
    census = h.call("census", protocol_id=h.protocol["id"])
    assert census["overlapping_registered_protocols"] == [other["id"]]


def test_model_census_keeps_native_snapshot_when_new_records_arrive(h, monkeypatch):
    h.setup()
    native_progress = ExperimentRegistry.progress
    def append_after_snapshot(registry, request):
        result = native_progress(registry, request)
        h.call("record_update", model_version_id=h.candidate["id"], reason="WITHDRAWN", evidence_ref="fixture:after-native-snapshot")
        return result
    monkeypatch.setattr(ExperimentRegistry, "progress", append_after_snapshot)
    census = h.call("census", protocol_id=h.protocol["id"])
    assert census["through"] == census["registry_census"]["through"]
    assert census["current_model_updates"] == []
    monkeypatch.setattr(ExperimentRegistry, "progress", native_progress)
    assert len(h.call("census", protocol_id=h.protocol["id"])["current_model_updates"]) == 1


@pytest.mark.parametrize("probability", [True, 0.5, "NaN", "-0.1", "1.1"])
def test_invalid_probability_cannot_enter_a_forecast_slot(h, probability):
    h.setup()
    p = h.prediction(h.candidate, unit(), "ORIGINAL")
    p["probability"] = probability
    with pytest.raises(ValueError):
        h.call("forecast", attempt_id=h.attempt["id"], forecast=p)


def test_outcomes_share_one_complete_forecast_set_and_retry_does_not_add_a_result(h):
    h.setup(units=[unit(1), unit(2)])
    h.forecasts()
    h.outcomes()
    result = h.evaluate()
    repeated = service.model_provenance_action(h.root, h.last)
    assert repeated["idempotent"] and repeated["event"]["id"] == result["id"]
    with ExperimentRegistry(h.root, store="demo") as registry:
        attempt = registry.read(h.attempt["id"])
        outcomes = [r for r in attempt["events"] if r["record_type"] == "MODEL_OUTCOME"]
    assert len(outcomes) == 2
    assert len({r["forecast_set_sha256"] for r in outcomes}) == 1
    census = h.call("census", protocol_id=h.protocol["id"])
    assert len(census["results"]) == 1 and census["registry_census"]["repeated_result_attempts"] == 0


def test_independent_review_same_served_binding_cannot_be_its_own_baseline(h):
    alias = {**model("baseline"), "model_key": "renamed-candidate", "version_tag": "alias"}
    with pytest.raises(ValueError, match="same served-model binding"):
        h.setup(candidate=alias)


def test_independent_review_repeated_variant_inputs_are_not_independent_units(h):
    first, repeated = unit(1), unit(2)
    repeated["variants"] = deepcopy(first["variants"])
    with pytest.raises(ValueError, match="variant input"):
        h.setup(units=[first, repeated])


def test_independent_review_relabelled_input_variants_remain_overlapping(h):
    h.setup()
    renamed = deepcopy(h.definition)
    renamed["units"][0].update(unit_id="renamed-case", independent_unit_id="renamed-issuer", item_sha256="9" * 64)
    other = h.call("register_protocol", definition=renamed)
    census = h.call("census", protocol_id=h.protocol["id"])
    assert census["overlapping_registered_protocols"] == [other["id"]]


def test_independent_review_outcomes_freeze_all_attempts_of_same_protocol(h):
    h.setup(claim="CLEAN_HISTORICAL")
    h.forecasts()
    h.outcomes()
    h.evaluate()
    h.attempt = h.call("begin_attempt", protocol_id=h.protocol["id"], trial_label="after-outcome-attempt")
    with pytest.raises(ValueError, match="protocol.*outcome|outcome.*protocol"):
        h.call("forecast", attempt_id=h.attempt["id"], forecast=h.prediction(h.candidate, unit(), "ORIGINAL"))
    census = h.call("census", protocol_id=h.protocol["id"])
    assert census["unfinished_attempt_ids"] == [h.attempt["id"]]
    assert len(census["attempts"]) == 2


def test_independent_review_census_does_not_create_missing_store(tmp_path):
    root = tmp_path / "not-created"
    with pytest.raises(ValueError, match="existing.*journal"):
        service.model_provenance_action(root, {"schema": service.SCHEMA, "action": "census", "protocol_id": "a" * 64})
    assert not root.exists()


def test_independent_review_exact_forecast_retry_survives_protocol_outcome_freeze(h):
    h.setup()
    h.forecasts()
    original_request = deepcopy(h.last)
    first = service.model_provenance_action(h.root, original_request)
    h.outcomes()
    h.evaluate()
    retried = service.model_provenance_action(h.root, original_request)
    assert retried["idempotent"] and retried["event"]["id"] == first["event"]["id"]
    census = h.call("census", protocol_id=h.protocol["id"])
    assert len(census["results"]) == 1 and len(census["attempts"]) == 1


@pytest.mark.parametrize("legacy_case,reason", [
    ("same_binding", "BASELINE_CANDIDATE_BINDINGS_NOT_DISTINCT"),
    ("repeated_inputs", "VARIANT_INPUTS_REUSED_ACROSS_UNITS"),
])
def test_independent_review_legacy_protocols_stay_visible_but_cannot_be_eligible(h, legacy_case, reason):
    h.setup()
    definition = deepcopy(h.definition)
    if legacy_case == "same_binding":
        h.candidate = h.call("register_model", model={**model("baseline"), "model_key": "legacy-alias"})
        definition["candidate_model_id"] = h.candidate["id"]
    else:
        second = unit(2)
        second["variants"] = deepcopy(definition["units"][0]["variants"])
        definition["units"].append(second)
    # Reproduce a valid pre-fix persisted event without mutating or deleting it.
    legacy = {key: value for key, value in h.protocol.items() if key not in ("id", "kind", "parent", "store", "recorded_at")}
    legacy.update(definition=definition, operation_id="legacy-registration", request_sha256="8" * 64)
    with ExperimentRegistry(h.root, store="demo") as registry:
        h.protocol = registry.append("EXPERIMENT", None, legacy)
    h.definition = definition
    h.attempt = h.call("begin_attempt", protocol_id=h.protocol["id"], trial_label="legacy-review")
    h.forecasts()
    h.outcomes()
    report = h.evaluate()["report"]
    assert reason in {row["reason"] for row in report["blockers"]}
    assert not report["eligible_for_independent_temporal_review"]
    assert not report["diagnostics"]["independent_unit_identity_verified"]
    if legacy_case == "repeated_inputs":
        assert report["diagnostics"]["variant_inputs_reused_across_units"]
        assert report["diagnostics"]["distinct_variant_inputs"] == 3
    assert h.call("census", protocol_id=h.protocol["id"])["results"][0]["state"] == "COMPLETED"


def test_independent_review_content_relabelled_between_item_and_variant_stays_overlapping(h):
    h.setup()
    other = deepcopy(h.definition)
    other["units"] = [unit(2)]
    other["units"][0]["item_sha256"] = unit()["variants"]["ANONYMIZED"]
    registered = h.call("register_protocol", definition=other)
    assert h.call("census", protocol_id=h.protocol["id"])["overlapping_registered_protocols"] == [registered["id"]]


@pytest.mark.parametrize("legacy_kind", ["empty", "foreign_schema"])
def test_independent_review_census_never_initializes_or_migrates_existing_legacy_file(tmp_path, legacy_kind):
    journal = tmp_path / "experiments.sqlite3"
    journal.touch()
    if legacy_kind == "foreign_schema":
        connection = sqlite3.connect(journal)
        connection.execute("CREATE TABLE unrelated(value TEXT)")
        connection.execute("PRAGMA user_version=1")
        connection.commit()
        connection.close()
    original = journal.read_bytes()
    with pytest.raises(ValueError):
        service.model_provenance_action(tmp_path, {"schema": service.SCHEMA, "action": "census", "protocol_id": "a" * 64})
    assert journal.read_bytes() == original


def test_independent_review_census_does_not_change_valid_database_journal_mode(h):
    h.setup()
    journal = h.root / "experiments.sqlite3"
    connection = sqlite3.connect(journal)
    assert connection.execute("PRAGMA journal_mode=DELETE").fetchone()[0] == "delete"
    connection.close()
    original = journal.read_bytes()
    census = h.call("census", protocol_id=h.protocol["id"])
    assert len(census["attempts"]) == 1
    assert journal.read_bytes() == original


def test_independent_review_census_sees_committed_live_wal_and_reader_cannot_write(h):
    h.setup()
    with ExperimentRegistry(h.root, store="demo"):
        update = h.call("record_update", model_version_id=h.candidate["id"], reason="WITHDRAWN", evidence_ref="fixture:live-wal")
        assert (h.root / "experiments.sqlite3-wal").stat().st_size > 0
        census = h.call("census", protocol_id=h.protocol["id"])
        assert [row["id"] for row in census["current_model_updates"]] == [update["id"]]
        with service._ReadOnlyModelRegistry(h.root, store="demo") as reader:
            with pytest.raises(sqlite3.OperationalError, match="readonly|read-only"):
                reader.conn.execute("PRAGMA user_version=2")
            assert reader.conn.execute("PRAGMA user_version").fetchone()[0] == 1
