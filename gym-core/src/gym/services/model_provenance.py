"""Immutable model/forecast provenance in the existing experiment registry.

This service records supplied evidence. It never invokes a model, loads weights,
reads protected evaluations, selects a winning trial, or authenticates a provider.
"""

import json
import sqlite3
from pathlib import Path

from ..domain.market_models import fields
from ..domain.model import now_utc
from ..domain.model_provenance import (
    binding_key,
    cohort_identities,
    identifier,
    information_blockers,
    paired_diagnostics,
    reused_variant_inputs,
    text,
    timestamp,
    validate_forecast,
    validate_model,
    validate_protocol,
)
from ..domain.strategy import digest
from .experiment_registry import ExperimentRegistry

SCHEMA = "tradinggym-model-provenance/1"
_FAMILY = "MODEL_KNOWLEDGE_EVALUATION_V1"
_FIELDS = {
    "register_model": "model",
    "record_update": "model_version_id reason evidence_ref",
    "register_protocol": "definition",
    "begin_attempt": "protocol_id trial_label",
    "forecast": "attempt_id forecast",
    "outcome": "attempt_id outcome",
    "evaluate": "attempt_id",
    "abort": "attempt_id reason",
    "census": "protocol_id",
}


class _ReadOnlyModelRegistry(ExperimentRegistry):
    """Use existing census/read methods without initialization or journal changes.

    Ordinary read-only SQLite preserves live WAL visibility. Immutable mode is
    unsuitable here because a live writer may still have committed WAL frames.
    """
    def __init__(self, root, *, store):
        self.root, self.store = Path(root), store
        if store not in ("demo", "live"):
            raise ValueError("invalid experiment store")
        path = self.root / "experiments.sqlite3"
        if path.is_symlink() or not path.is_file():
            raise ValueError("census requires an existing non-link model evidence journal")
        self.conn = sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=5, isolation_level=None)
        try:
            self.conn.execute("PRAGMA query_only=ON")
            version = self.conn.execute("PRAGMA user_version").fetchone()[0]
            tables = {row[0] for row in self.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            triggers = {row[0] for row in self.conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
            if version != 1 or tables != {"events"} or triggers != {"frozen_event", "retain_event"}:
                raise ValueError("census requires an initialized current-schema experiment journal")
            if self.conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("experiment integrity check failed")
        except BaseException:
            self.conn.close()
            raise


class _ModelEvidence:
    def __init__(self, registry, request):
        self.registry, self.request = registry, request
        self.snapshot_through = None

    def records(self, record_type=None, parent=None):
        rows = self.registry.conn.execute(
            """SELECT id,body FROM events WHERE json_extract(body,'$.store')=?
            AND json_extract(body,'$.family')=? AND (? IS NULL OR json_extract(body,'$.record_type')=?)
            AND (? IS NULL OR parent=?) AND (? IS NULL OR seq<=?) ORDER BY seq LIMIT 10001""",
            (self.registry.store, _FAMILY, record_type, record_type, parent, parent, self.snapshot_through, self.snapshot_through),
        ).fetchall()
        if len(rows) > 10000:
            raise ValueError("model evidence review exceeds bounded registry scope")
        return [self.registry.read_record(key, body) for key, body in rows]

    def entry(self, key, record_type):
        row = self.registry.read(key)
        if self.snapshot_through is not None:
            seq = self.registry.conn.execute("SELECT seq FROM events WHERE id=?", (key,)).fetchone()[0]
            if seq > self.snapshot_through:
                raise ValueError("model record is beyond the frozen census snapshot")
        if row.get("family") != _FAMILY or row.get("record_type") != record_type:
            raise ValueError("record does not belong to the requested model evidence contract")
        return {key: value for key, value in row.items() if key != "events"}

    def append(self, record_type, kind, parent, body):
        return self.registry.append(kind, parent, {"family": _FAMILY, "record_type": record_type,
                                    "operation_id": self.request["request_id"],
                                    "request_sha256": digest(self.request), **body})

    def register_model(self):
        model = self.request["model"]
        validate_model(model)
        for key in ("released_at", "pretraining_cutoff", "adaptation_cutoff"):
            at = timestamp(model[key], nullable=True)
            if at is not None and at > now_utc():
                raise ValueError("model provenance cannot assert a future observed release or cutoff")
        versions = self.records("MODEL_VERSION")
        if any((r["model"]["model_key"], r["model"]["version_tag"]) == (model["model_key"], model["version_tag"]) for r in versions):
            raise ValueError("model version tag is immutable; retry the original request or register a new version tag")
        return self.append("MODEL_VERSION", "EVIDENCE_PACKET", None,
                           {"model": model, "binding_key": binding_key(model), "provider_provenance_authenticated": False})

    def record_update(self):
        model = self.entry(self.request["model_version_id"], "MODEL_VERSION")
        reason = self.request["reason"]
        if reason not in ("UNDOCUMENTED_PROVIDER_CHANGE", "PIN_MISMATCH", "WITHDRAWN"):
            raise ValueError("unsupported model update observation")
        text(self.request["evidence_ref"], "provider update evidence reference")
        return self.append("MODEL_UPDATE", "EVIDENCE_PACKET", model["id"],
                           {"binding_key": model["binding_key"], "reason": reason, "evidence_ref": self.request["evidence_ref"]})

    def register_protocol(self):
        definition = self.request["definition"]
        validate_protocol(definition)
        models = [self.entry(definition[key], "MODEL_VERSION") for key in ("baseline_model_id", "candidate_model_id")]
        if models[0]["binding_key"] == models[1]["binding_key"]:
            raise ValueError("baseline and candidate cannot use the same served-model binding")
        if any(digest(r["definition"]) == digest(definition) for r in self.records("MODEL_PROTOCOL")):
            raise ValueError("identical protocol already registered; use its existing attempt census")
        if definition["claim"] == "PROSPECTIVE" and any(timestamp(u["decision_at"]) <= now_utc() for u in definition["units"]):
            raise ValueError("prospective protocol must freeze before every future decision")
        return self.append("MODEL_PROTOCOL", "EXPERIMENT", None,
                           {"definition": definition, "selection_is_exploratory": True, "protected_cohort_access": False})

    def begin_attempt(self):
        protocol = self.entry(self.request["protocol_id"], "MODEL_PROTOCOL")
        identifier(self.request["trial_label"])
        attempts = self.records("MODEL_ATTEMPT", protocol["id"])
        if len(attempts) >= protocol["definition"]["attempt_budget"]:
            raise ValueError("frozen model-evaluation attempt budget exhausted")
        if any(r["trial_label"] == self.request["trial_label"] for r in attempts):
            raise ValueError("trial label already registered; retry its original operation identity")
        return self.append("MODEL_ATTEMPT", "ATTEMPT", protocol["id"],
                           {"state": "RESULT_PENDING", "trial_label": self.request["trial_label"]})

    def attempt(self):
        attempt = self.entry(self.request["attempt_id"], "MODEL_ATTEMPT")
        results = self.registry.conn.execute("""SELECT id,body FROM events WHERE kind='RESULT'
            AND parent=? AND json_extract(body,'$.attempt_id')=? AND json_extract(body,'$.store')=?""",
            (attempt["parent"], attempt["id"], self.registry.store)).fetchall()
        if results:
            raise ValueError("model attempt is terminal; retained outcomes cannot be selected away or replaced")
        return attempt, self.entry(attempt["parent"], "MODEL_PROTOCOL")

    @staticmethod
    def unit(protocol, key):
        units = {u["unit_id"]: u for u in protocol["definition"]["units"]}
        if key not in units:
            raise ValueError("unit is outside the frozen paired protocol")
        return units[key]

    def forecast(self):
        value = self.request["forecast"]
        validate_forecast(value)
        attempt, protocol = self.attempt()
        definition, unit = protocol["definition"], self.unit(protocol, value["unit_id"])
        if value["model_version_id"] not in (definition["baseline_model_id"], definition["candidate_model_id"]):
            raise ValueError("forecast model does not match the frozen model versions")
        if unit["variants"].get(value["variant"]) != value["input_sha256"]:
            raise ValueError("forecast variant/input identity does not match the frozen unit")
        if value["retrieval_snapshot_sha256"] != definition["retrieval_policy"]["snapshot_sha256"]:
            raise ValueError("forecast retrieval snapshot differs from the frozen policy")
        if timestamp(value["forecast_created_at"]) > now_utc():
            raise ValueError("forecast creation time cannot be in the future")
        attempts = self.records("MODEL_ATTEMPT", protocol["id"])
        if any(self.records("MODEL_OUTCOME", row["id"]) for row in attempts):
            raise ValueError("all forecasts are frozen: this protocol already contains an outcome")
        slot = (value["unit_id"], value["model_version_id"], value["variant"])
        if any(tuple(r["forecast"][k] for k in ("unit_id", "model_version_id", "variant")) == slot
               for r in self.records("MODEL_FORECAST", attempt["id"])):
            raise ValueError("forecast slot is immutable; a retry cannot select a different prediction")
        return self.append("MODEL_FORECAST", "EVIDENCE_PACKET", attempt["id"], {"forecast": value})

    @staticmethod
    def expected_forecasts(protocol):
        return sum(len(u["variants"]) * 2 for u in protocol["definition"]["units"])

    def outcome(self):
        value = self.request["outcome"]
        fields(value, "unit_id original_outcome outcome_observed_at evidence_ref")
        identifier(value["unit_id"])
        if type(value["original_outcome"]) is not int or value["original_outcome"] not in (0, 1):
            raise ValueError("outcome must be an exact binary integer")
        text(value["evidence_ref"], "outcome evidence reference")
        attempt, protocol = self.attempt()
        unit = self.unit(protocol, value["unit_id"])
        if not timestamp(unit["outcome_at"]) <= timestamp(value["outcome_observed_at"]) <= now_utc():
            raise ValueError("outcome observation must follow its target event and cannot be in the future")
        forecasts = self.records("MODEL_FORECAST", attempt["id"])
        if len(forecasts) != self.expected_forecasts(protocol):
            raise ValueError("freeze the complete paired forecast matrix before recording any outcome")
        if any(r["outcome"]["unit_id"] == value["unit_id"] for r in self.records("MODEL_OUTCOME", attempt["id"])):
            raise ValueError("outcome unit is immutable")
        return self.append("MODEL_OUTCOME", "EVIDENCE_PACKET", attempt["id"],
                           {"outcome": value, "forecast_set_sha256": digest(sorted(r["id"] for r in forecasts)),
                            "forecasts_frozen_through": max(r["recorded_at"] for r in forecasts)})

    def overlap(self, protocol):
        units = cohort_identities(protocol["definition"])
        return [r["id"] for r in self.records("MODEL_PROTOCOL") if r["id"] != protocol["id"]
                and units.intersection(cohort_identities(r["definition"]))]

    def blockers(self, protocol, forecasts):
        definition, reasons = protocol["definition"], []
        updates = {r["binding_key"] for r in self.records("MODEL_UPDATE")}
        bindings = [self.entry(definition[key], "MODEL_VERSION")["binding_key"] for key in ("baseline_model_id", "candidate_model_id")]
        if len(set(bindings)) != 2:
            reasons.append({"reason": "BASELINE_CANDIDATE_BINDINGS_NOT_DISTINCT"})
        if reused_variant_inputs(definition):
            reasons.append({"reason": "VARIANT_INPUTS_REUSED_ACROSS_UNITS"})
        for key in ("baseline_model_id", "candidate_model_id"):
            version = self.entry(definition[key], "MODEL_VERSION")
            if version["binding_key"] in updates:
                reasons.append({"model_version_id": version["id"], "reason": "MODEL_BINDING_UPDATED_OR_WITHDRAWN"})
            for unit in definition["units"]:
                for reason in information_blockers(version["model"], unit, definition["retrieval_policy"],
                                                   historical=definition["claim"] == "CLEAN_HISTORICAL"):
                    reasons.append({"model_version_id": version["id"], "unit_id": unit["unit_id"], "reason": reason})
        for record in forecasts:
            reasons.extend(self.forecast_blockers(protocol, record))
        if self.overlap(protocol):
            reasons.append({"reason": "UNITS_REUSED_ACROSS_REGISTERED_PROTOCOLS"})
        if definition["claim"] == "EXPLORATORY":
            reasons.append({"reason": "EXPLORATORY_PROTOCOL_NOT_A_CLEAN_CLAIM"})
        return reasons

    def forecast_blockers(self, protocol, record):
        value, definition = record["forecast"], protocol["definition"]
        version = self.entry(value["model_version_id"], "MODEL_VERSION")
        model, unit = version["model"], self.unit(protocol, value["unit_id"])
        reasons = []
        if (value["served_checkpoint_sha256"] != model["checkpoint_sha256"] or value["served_provider_version"] != model["provider_version"]
                or value["served_checkpoint_sha256"] is None or value["served_provider_version"] is None):
            reasons.append("SERVED_MODEL_IDENTITY_UNKNOWN_OR_MISMATCHED")
        created, received = timestamp(value["forecast_created_at"]), timestamp(record["recorded_at"])
        attempt = self.entry(record["parent"], "MODEL_ATTEMPT")
        if not timestamp(version["recorded_at"]) <= timestamp(protocol["recorded_at"]) <= timestamp(attempt["recorded_at"]) <= created <= received:
            reasons.append("MODEL_PROTOCOL_FORECAST_FREEZE_ORDER_INVALID")
        for key in ("received_at", "retrieval_available_at"):
            available = timestamp(unit[key], nullable=True)
            if available is not None and available > created:
                reasons.append("ITEM_OR_RETRIEVAL_NOT_AVAILABLE_AT_FORECAST")
        if definition["claim"] == "PROSPECTIVE" and not received <= timestamp(unit["decision_at"]) < timestamp(unit["outcome_at"]):
            reasons.append("FORECAST_RECEIVED_AFTER_DECISION_OR_OUTCOME")
        return [{"model_version_id": value["model_version_id"], "unit_id": value["unit_id"], "variant": value["variant"], "reason": r} for r in reasons]

    def evaluate(self):
        attempt, protocol = self.attempt()
        forecasts, outcomes = self.records("MODEL_FORECAST", attempt["id"]), self.records("MODEL_OUTCOME", attempt["id"])
        complete = len(forecasts) == self.expected_forecasts(protocol) and len(outcomes) == len(protocol["definition"]["units"])
        reasons = self.blockers(protocol, forecasts)
        if not complete:
            reasons.append({"reason": "INCOMPLETE_PAIRED_FORECAST_OR_OUTCOME_MATRIX"})
        report = {"requested_claim": protocol["definition"]["claim"], "paired_matrix_complete": complete,
                  "forecast_records": len(forecasts), "outcome_records": len(outcomes),
                  "eligible_for_independent_temporal_review": complete and not reasons, "blockers": reasons,
                  "clean_historical_skill_established": False, "prospective_performance_established": False,
                  "provider_provenance_authenticated": False, "independent_custody": False, "funded_authority": False,
                  "overlapping_registered_protocols": self.overlap(protocol), "diagnostics": None,
                  "qualification": "Eligibility checks declared clocks and local freeze order only. Historical reconstruction is retrospective; "
                                   "actual provider/model information, inference evidence and independent evaluation remain unverified. "
                                   "Probe outcomes neither certify clean knowledge nor establish causal leakage or general predictive skill."}
        if complete:
            report["diagnostics"] = paired_diagnostics(protocol["definition"], [r["forecast"] for r in forecasts], [r["outcome"] for r in outcomes])
        return self.append("MODEL_RESULT", "RESULT", protocol["id"],
                           {"attempt_id": attempt["id"], "state": "COMPLETED" if complete else "INCOMPLETE", "run_id": None, "report": report})

    def abort(self):
        attempt, protocol = self.attempt()
        text(self.request["reason"], "abort reason")
        return self.append("MODEL_RESULT", "RESULT", protocol["id"],
                           {"attempt_id": attempt["id"], "state": "ABORTED", "run_id": None, "reason": self.request["reason"]})

    def census(self):
        native = self.registry.progress({"limit": 100})
        self.snapshot_through = native["through"]
        protocol = self.entry(self.request["protocol_id"], "MODEL_PROTOCOL")
        attempts = self.records("MODEL_ATTEMPT", protocol["id"])
        results = self.records("MODEL_RESULT", protocol["id"])
        return {"protocol_id": protocol["id"], "through": self.snapshot_through, "as_of": native["as_of"],
                "attempt_budget": protocol["definition"]["attempt_budget"],
                "attempts": attempts, "results": results, "selected_attempt": None,
                "unfinished_attempt_ids": [r["id"] for r in attempts if not any(v["attempt_id"] == r["id"] for v in results)],
                "overlapping_registered_protocols": self.overlap(protocol), "current_model_updates": self.records("MODEL_UPDATE"),
                "process_liveness": "UNKNOWN", "registry_census": native}


def model_provenance_action(root, request, *, store="demo"):
    """Strict bounded local adapter; root and store are explicit caller choices."""
    if (type(request) is not dict or request.get("schema") != SCHEMA
            or type(request.get("action")) is not str or request["action"] not in _FIELDS):
        raise ValueError("unsupported model provenance request")
    action = request["action"]
    fields(request, "schema action " + ("" if action == "census" else "request_id ") + _FIELDS[action])
    try:
        encoded = json.dumps(request, allow_nan=False)
    except (ValueError, TypeError) as error:
        raise ValueError("model provenance requires finite JSON values") from error
    if len(encoded.encode()) > 1024 * 1024:
        raise ValueError("model provenance input exceeds 1 MiB")
    if action != "census":
        identifier(request["request_id"])
    registry_type = _ReadOnlyModelRegistry if action == "census" else ExperimentRegistry
    with registry_type(root, store=store) as registry:
        evidence = _ModelEvidence(registry, request)
        if action == "census":
            result = evidence.census()
            return {"schema": SCHEMA, "action": action, **result, "funded_authority": False}
        return _mutate(evidence, action)


def _mutate(evidence, action):
    registry, request = evidence.registry, evidence.request
    registry.conn.execute("BEGIN IMMEDIATE")
    try:
        prior = registry.conn.execute("""SELECT id,body FROM events WHERE json_extract(body,'$.family')=?
            AND json_extract(body,'$.store')=? AND json_extract(body,'$.operation_id')=?""",
            (_FAMILY, registry.store, request["request_id"])).fetchall()
        if prior:
            if len(prior) != 1:
                raise ValueError("ambiguous operation identity")
            result = registry.read_record(*prior[0])
            if result["request_sha256"] != digest(request):
                raise ValueError("operation identity already belongs to a different immutable request")
        else:
            result = getattr(evidence, action)()
        registry.conn.commit()
        return {"schema": SCHEMA, "action": action, "event": result, "idempotent": bool(prior), "funded_authority": False}
    except BaseException:
        registry.conn.rollback()
        raise
