"""Declared model-information contracts and paired diagnostics, never a clean-skill certificate."""

import re
from decimal import Decimal

from .market_models import decimal, fields, instant
from .research_arithmetic import research_decimal_context
from .strategy import digest

CLAIMS = ("EXPLORATORY", "CLEAN_HISTORICAL", "PROSPECTIVE")
VARIANTS = ("ORIGINAL", "ANONYMIZED", "COUNTERFACTUAL")


def text(value, name, maximum=400):
    if type(value) is not str or not value.strip() or len(value) > maximum or "\0" in value:
        raise ValueError(f"invalid {name}")


def identifier(value):
    if type(value) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,95}", value):
        raise ValueError("invalid bounded identifier")


def sha(value, *, nullable=False):
    if nullable and value is None:
        return
    if type(value) is not str or not re.fullmatch(r"[a-f0-9]{64}", value):
        raise ValueError("require a lowercase SHA-256 identity")


def timestamp(value, *, nullable=False):
    return None if nullable and value is None else instant(value)


def validate_model(model):
    fields(model, "model_key version_tag provider provider_version checkpoint_sha256 released_at "
           "pretraining_cutoff adaptation_status adaptation_cutoff provenance_status provenance_refs")
    for key in ("model_key", "version_tag", "provider"):
        identifier(model[key])
    if model["provider_version"] is not None:
        identifier(model["provider_version"])
    sha(model["checkpoint_sha256"], nullable=True)
    for key in ("released_at", "pretraining_cutoff", "adaptation_cutoff"):
        timestamp(model[key], nullable=True)
    if model["adaptation_status"] not in ("UNKNOWN", "NONE_DECLARED", "DECLARED_DOCUMENTED"):
        raise ValueError("invalid adaptation provenance status")
    if model["provenance_status"] not in ("UNKNOWN", "DECLARED_DOCUMENTED"):
        raise ValueError("invalid training provenance status")
    refs = model["provenance_refs"]
    if type(refs) is not list or len(refs) > 8:
        raise ValueError("require at most eight unique provenance references")
    for ref in refs:
        text(ref, "provenance reference")
    if len(set(refs)) != len(refs):
        raise ValueError("provenance references must be unique")
    if model["provenance_status"] == "DECLARED_DOCUMENTED" and (not refs or model["pretraining_cutoff"] is None):
        raise ValueError("documented pretraining requires a cutoff and evidence references")
    if model["adaptation_status"] == "DECLARED_DOCUMENTED" and (not refs or model["adaptation_cutoff"] is None):
        raise ValueError("documented adaptation requires a cutoff and evidence references")
    if model["adaptation_status"] == "NONE_DECLARED" and model["adaptation_cutoff"] is not None:
        raise ValueError("no-adaptation declaration cannot carry an adaptation cutoff")
    released = timestamp(model["released_at"], nullable=True)
    for key in ("pretraining_cutoff", "adaptation_cutoff"):
        cutoff = timestamp(model[key], nullable=True)
        if released is not None and cutoff is not None and cutoff > released:
            raise ValueError("training/adaptation cutoff cannot follow the declared model release")


def binding_key(model):
    # Cosmetic local names must not clear an observed change to the same served artifact.
    return digest({key: model[key] for key in ("provider", "provider_version", "checkpoint_sha256")})


def validate_retrieval(policy):
    fields(policy, "policy_id policy_sha256 mode snapshot_sha256")
    identifier(policy["policy_id"])
    sha(policy["policy_sha256"])
    if policy["mode"] not in ("NONE", "FROZEN_MANIFEST"):
        raise ValueError("retrieval must be disabled or use a frozen manifest")
    sha(policy["snapshot_sha256"], nullable=policy["mode"] == "NONE")
    if policy["mode"] == "NONE" and policy["snapshot_sha256"] is not None:
        raise ValueError("disabled retrieval cannot declare a snapshot")


def validate_unit(unit, retrieval):
    fields(unit, "unit_id independent_unit_id item_sha256 item_evidence_ref event_at published_at received_at "
           "decision_at outcome_at retrieval_available_at variants")
    identifier(unit["unit_id"])
    identifier(unit["independent_unit_id"])
    sha(unit["item_sha256"])
    text(unit["item_evidence_ref"], "item evidence reference")
    for key in ("event_at", "published_at", "received_at", "retrieval_available_at"):
        timestamp(unit[key], nullable=True)
    if not timestamp(unit["decision_at"]) < timestamp(unit["outcome_at"]):
        raise ValueError("each decision must precede its target outcome")
    if retrieval["mode"] == "NONE" and unit["retrieval_available_at"] is not None:
        raise ValueError("disabled retrieval has no availability clock")
    variants = unit["variants"]
    if (type(variants) is not dict or "ORIGINAL" not in variants or not 2 <= len(variants) <= 3
            or set(variants) - set(VARIANTS)):
        raise ValueError("each unit requires ORIGINAL and at least one bounded sensitivity variant")
    for value in variants.values():
        sha(value)
    if len(set(variants.values())) != len(variants):
        raise ValueError("sensitivity variants must declare distinct input identities")


def validate_protocol(protocol):
    fields(protocol, "hypothesis claim baseline_model_id candidate_model_id retrieval_policy units attempt_budget")
    text(protocol["hypothesis"], "hypothesis")
    if protocol["claim"] not in CLAIMS:
        raise ValueError("invalid requested evidence claim")
    for key in ("baseline_model_id", "candidate_model_id"):
        sha(protocol[key])
    if protocol["baseline_model_id"] == protocol["candidate_model_id"]:
        raise ValueError("a separate baseline and candidate model version are required")
    if type(protocol["attempt_budget"]) is not int or not 1 <= protocol["attempt_budget"] <= 16:
        raise ValueError("attempt budget must be 1..16")
    validate_retrieval(protocol["retrieval_policy"])
    units = protocol["units"]
    if type(units) is not list or not 1 <= len(units) <= 32:
        raise ValueError("require 1..32 paired units")
    for unit in units:
        validate_unit(unit, protocol["retrieval_policy"])
    for key in ("unit_id", "independent_unit_id", "item_sha256"):
        if len({unit[key] for unit in units}) != len(units):
            raise ValueError("duplicate unit or independent-unit identity")
    if len({tuple(sorted(unit["variants"])) for unit in units}) != 1:
        raise ValueError("every unit must have the same paired variants")
    if reused_variant_inputs(protocol):
        raise ValueError("variant input identities must be distinct across declared independent units")


def reused_variant_inputs(protocol):
    values = [value for unit in protocol["units"] for value in unit["variants"].values()]
    return len(values) != len(set(values))


def cohort_identities(protocol):
    """Include rendered inputs as well as caller-assigned cohort/item labels."""
    identities = set()
    for unit in protocol["units"]:
        identities.add(("independent_unit_id", unit["independent_unit_id"]))
        identities.add(("content_sha256", unit["item_sha256"]))
        identities.update(("content_sha256", value) for value in unit["variants"].values())
    return identities


def validate_forecast(value):
    fields(value, "model_version_id unit_id variant input_sha256 probability forecast_created_at "
           "served_checkpoint_sha256 served_provider_version retrieval_snapshot_sha256 evidence_ref")
    sha(value["model_version_id"])
    identifier(value["unit_id"])
    if value["variant"] not in VARIANTS:
        raise ValueError("unsupported sensitivity variant")
    for key in ("input_sha256", "served_checkpoint_sha256", "retrieval_snapshot_sha256"):
        sha(value[key], nullable=key != "input_sha256")
    if value["served_provider_version"] is not None:
        identifier(value["served_provider_version"])
    if decimal(value["probability"], "probability") > 1:
        raise ValueError("probability must be at most one")
    timestamp(value["forecast_created_at"])
    text(value["evidence_ref"], "forecast evidence reference")


def information_blockers(model, unit, retrieval, *, historical):
    """Check declarations, without authenticating documents or certifying knowledge."""
    reasons, decision = [], timestamp(unit["decision_at"])
    if model["checkpoint_sha256"] is None or model["provider_version"] is None:
        reasons.append("UNPINNED_MODEL_IDENTITY")
    released = timestamp(model["released_at"], nullable=True)
    if released is None or released > decision:
        reasons.append("MODEL_RELEASE_UNKNOWN_OR_POST_DECISION")
    if historical:
        reasons.extend(_historical_model_blockers(model, decision))
    times = [timestamp(unit[key], nullable=True) for key in ("event_at", "published_at", "received_at")]
    if any(at is None for at in times):
        reasons.append("ITEM_CLOCK_UNKNOWN")
    elif not times[0] <= times[1] <= times[2] <= decision:
        reasons.append("ITEM_CLOCK_ORDER_OR_POST_DECISION_INFORMATION")
    available = timestamp(unit["retrieval_available_at"], nullable=True)
    if retrieval["mode"] == "FROZEN_MANIFEST" and (available is None or available > decision):
        reasons.append("RETRIEVAL_AVAILABILITY_UNKNOWN_OR_POST_DECISION")
    return reasons


def _historical_model_blockers(model, decision):
    reasons = []
    cutoff = timestamp(model["pretraining_cutoff"], nullable=True)
    if model["provenance_status"] != "DECLARED_DOCUMENTED" or cutoff is None:
        reasons.append("PRETRAINING_INFORMATION_UNRESOLVED")
    elif cutoff > decision:
        reasons.append("PRETRAINING_AFTER_DECISION")
    adaptation = timestamp(model["adaptation_cutoff"], nullable=True)
    if model["adaptation_status"] == "UNKNOWN":
        reasons.append("ADAPTATION_INFORMATION_UNRESOLVED")
    elif model["adaptation_status"] == "DECLARED_DOCUMENTED" and (adaptation is None or adaptation > decision):
        reasons.append("ADAPTATION_AFTER_DECISION_OR_UNRESOLVED")
    return reasons


def paired_diagnostics(protocol, forecasts, outcomes):
    """Exact binary losses; repeating means round half-even at 160 digits.

    No probe can prove parametric cleanliness.
    """
    models = (protocol["baseline_model_id"], protocol["candidate_model_id"])
    predictions = {(r["unit_id"], r["model_version_id"], r["variant"]): decimal(r["probability"]) for r in forecasts}
    targets = {r["unit_id"]: r["original_outcome"] for r in outcomes}
    variants = sorted(protocol["units"][0]["variants"])
    comparisons, sensitivities = [], []
    with research_decimal_context(160):
        losses = {}
        for unit in protocol["units"]:
            key = unit["unit_id"]
            for variant in variants:
                target = 1 - targets[key] if variant == "COUNTERFACTUAL" else targets[key]
                for model in models:
                    losses[key, model, variant] = (predictions[key, model, variant] - target) ** 2
        count = Decimal(len(protocol["units"]))
        for variant in variants:
            means = [sum(losses[u["unit_id"], m, variant] for u in protocol["units"]) / count for m in models]
            comparisons.append({"variant": variant, "paired_units": int(count), "baseline_brier": str(means[0]),
                                "candidate_brier": str(means[1]), "candidate_minus_baseline_loss": str(means[1] - means[0])})
        for model in models:
            for variant in variants:
                if variant != "ORIGINAL":
                    differences = [losses[u["unit_id"], model, variant] - losses[u["unit_id"], model, "ORIGINAL"] for u in protocol["units"]]
                    sensitivities.append({"model_version_id": model, "variant": variant,
                                          "paired_units": int(count), "mean_loss_change": str(sum(differences) / count)})
    return {"baseline_comparisons": comparisons, "sensitivity": sensitivities,
            "declared_independent_units": len(protocol["units"]), "contamination_status": "NOT_DETERMINED",
            "distinct_variant_inputs": len({value for unit in protocol["units"] for value in unit["variants"].values()}),
            "variant_inputs_reused_across_units": reused_variant_inputs(protocol),
            "independent_unit_identity_verified": False,
            "cleanliness_proven_by_probe": False,
            "counterfactual_target_rule": "1 minus the original binary outcome; a declared synthetic intervention, not another observed world",
            "interpretation": "Loss changes can have either sign. Anonymization/counterfactual sensitivity is descriptive; "
                              "absence of sensitivity cannot prove clean pretraining, and sensitivity does not identify its cause."}
