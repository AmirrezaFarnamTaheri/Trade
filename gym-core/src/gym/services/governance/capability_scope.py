"""Review declared capability grants without issuing or broadening authority.

This is the P0 design/review surface of ARCH-03. Native arming and the existing
six-dimensional qualification boundary remain the only operational paths. A
JSON declaration cannot authenticate its own issuer, complete revocation view,
resource counters, or independent approval.
"""
from __future__ import annotations

from ...domain.decision_contracts import digest_ref, identifier
from ...domain.market_models import fields, instant

CAPABILITY_ACTIONS = {
    "market_monitoring": ("observe", "alert"),
    "opportunity_discovery": ("screen", "rank"),
    "research_experimentation": ("plan", "run_experiment"),
    "strategy_selection": ("propose_selection", "simulate_selection"),
    "portfolio_construction": ("propose_targets", "simulate_targets"),
    "capital_allocation": ("propose_budget", "reserve_paper_capital"),
    "trade_execution": ("propose_order", "simulate_order", "submit_order", "cancel_order"),
    "position_management": ("propose_exit", "simulate_exit", "manage_position"),
    "risk_monitoring": ("observe_risk", "propose_hold", "protective_action"),
    "model_adaptation": ("propose_update", "fit_candidate", "deploy_model"),
    "operational_diagnosis": ("diagnose", "rehearse", "remediate_host"),
    "reporting_explanation": ("explain", "prepare_report"),
}
LEVELS = (
    "manual_analysis", "automated_intelligence", "autonomous_research", "decision_proposals",
    "paper_simulation", "independent_shadow", "human_authorized_execution",
    "conditional_mandate", "independently_governed_multi_strategy",
)
EFFECT_ACTIONS = frozenset({"submit_order", "cancel_order", "manage_position", "protective_action", "deploy_model", "remediate_host"})
RESOURCE_KEYS = "compute_ms trial_count data_cost_quanta capital_quanta"
SCOPE_KEYS = "owner_id mandate_id environment account_id venue_id instrument_id purpose"
QUALIFICATION_STATES = {
    "research_evidence": {"UNOBSERVED", "EXPLORATORY", "REGISTERED", "INDEPENDENTLY_EVALUATED"},
    "prospective_evidence": {"UNOBSERVED", "NOT_STARTED", "ACCUMULATING", "INSUFFICIENT", "ESTABLISHED"},
    "economic_qualification": {"UNOBSERVED", "NOT_ESTABLISHED", "QUALIFIED", "FAILED"},
    "operational_integration": {"UNOBSERVED", "DESIGNED", "IMPLEMENTED", "VERIFIED"},
    "host_certification": {"UNOBSERVED", "PENDING", "CERTIFIED", "EXPIRED"},
    "owner_authorization": {"UNOBSERVED", "DISARMED", "SEPARATELY_AUTHORIZED", "REVOKED"},
}


def _integer(value):
    if type(value) is not int or not 0 <= value < 2**63:
        raise ValueError("exact bounded nonnegative integer required")
    return value


def _list(values, maximum=128):
    if type(values) is not list or len(values) > maximum:
        raise ValueError("bounded list required")
    return values


def _resources(value):
    fields(value, RESOURCE_KEYS)
    return {name: _integer(amount) for name, amount in value.items()}


def _monetary_units(value):
    # A scale is the number of decimal places: amount = quanta * 10**(-scale).
    # These are declared comparison units, not authenticated balances or FX rates.
    for name in ("cost_currency", "capital_asset"):
        identifier(value[name], name)
    for name in ("cost_scale", "capital_scale"):
        if _integer(value[name]) > 18:
            raise ValueError("monetary scale must be an exact integer in 0..18")


def _scope(value):
    fields(value, SCOPE_KEYS)
    for name, item in value.items():
        identifier(item, name)
    if value["environment"] not in {"research", "paper", "shadow", "live"}:
        raise ValueError("explicit environment required")
    return value


def _capability(value):
    if type(value) is not str or value not in CAPABILITY_ACTIONS:
        raise ValueError("unsupported capability")
    return value


def _evidence(value):
    if not _list(value, 64):
        raise ValueError("evidence references required")
    for item in value:
        digest_ref(item, "evidence")
    if len(set(value)) != len(value):
        raise ValueError("duplicate evidence")


def _qualification(value):
    fields(value, " ".join(QUALIFICATION_STATES))
    for key, state in value.items():
        if type(state) is not str or state not in QUALIFICATION_STATES[key]:
            raise ValueError("unsupported qualification evidence state")


def _grant(value):
    fields(value, "schema grant_id capability level issuer_id principal_id actions scope limits cost_currency cost_scale capital_asset capital_scale "
           "model_sha256 guard_sha256 epoch issued_at not_before expires_at evidence_sha256s qualification")
    if value["schema"] != "capability-grant-proposal/1":
        raise ValueError("unsupported grant proposal schema")
    for name in ("grant_id", "issuer_id", "principal_id"):
        identifier(value[name], name)
    if value["issuer_id"] == value["principal_id"]:
        raise ValueError("a principal cannot issue its own grant proposal")
    capability = _capability(value["capability"])
    if not 1 <= _integer(value["level"]) <= 9:
        raise ValueError("capability level must be 1..9")
    actions = _list(value["actions"], 16)
    if not actions or any(type(a) is not str or a not in CAPABILITY_ACTIONS[capability] for a in actions):
        raise ValueError("explicit capability-specific action verbs required")
    if len(set(actions)) != len(actions):
        raise ValueError("duplicate action")
    _scope(value["scope"])
    _resources(value["limits"])
    _monetary_units(value)
    for name in ("model_sha256", "guard_sha256"):
        digest_ref(value[name], name)
    _integer(value["epoch"])
    if not instant(value["issued_at"]) <= instant(value["not_before"]) < instant(value["expires_at"]):
        raise ValueError("grant interval must follow issuance and be finite")
    _evidence(value["evidence_sha256s"])
    _qualification(value["qualification"])
    return value


def _request(value):
    fields(value, "principal_id capability action scope requested_resources used_resources cost_currency cost_scale capital_asset capital_scale "
           "model_sha256 guard_sha256")
    identifier(value["principal_id"], "principal")
    capability = _capability(value["capability"])
    if type(value["action"]) is not str or value["action"] not in CAPABILITY_ACTIONS[capability]:
        raise ValueError("unsupported action for capability")
    _scope(value["scope"])
    _resources(value["requested_resources"])
    _resources(value["used_resources"])
    _monetary_units(value)
    digest_ref(value["model_sha256"], "model")
    digest_ref(value["guard_sha256"], "guard")
    return value


def _revocations(values, grants):
    by_id, seen = {g["grant_id"]: g for g in grants}, set()
    for value in _list(values):
        fields(value, "revocation_id grant_id issuer_id effective_at reason")
        for name in ("revocation_id", "grant_id", "issuer_id"):
            identifier(value[name], name)
        if value["revocation_id"] in seen or value["grant_id"] not in by_id:
            raise ValueError("duplicate revocation identity or unknown grant")
        seen.add(value["revocation_id"])
        grant = by_id[value["grant_id"]]
        if value["issuer_id"] != grant["issuer_id"] or instant(value["effective_at"]) < instant(grant["issued_at"]):
            raise ValueError("revocation must refer to the declared issuer and follow issuance")
        if type(value["reason"]) is not str or not value["reason"].strip() or len(value["reason"]) > 1024:
            raise ValueError("bounded revocation reason required")
    return values


def _matching_scope(grant, request):
    pairs = ("principal_id", "capability", "scope", "cost_currency", "cost_scale", "capital_asset", "capital_scale", "model_sha256", "guard_sha256")
    return all(grant[name] == request[name] for name in pairs) and request["action"] in grant["actions"]


def _conditions(grant, request, revocations, as_of, epoch):
    failures = []
    if grant["epoch"] != epoch:
        failures.append("STALE_POLICY_EPOCH")
    if not instant(grant["not_before"]) <= as_of < instant(grant["expires_at"]):
        failures.append("NOT_EFFECTIVE_OR_EXPIRED")
    if any(v["grant_id"] == grant["grant_id"] and instant(v["effective_at"]) <= as_of for v in revocations):
        failures.append("REVOKED")
    if any(request["used_resources"][key] + request["requested_resources"][key] > grant["limits"][key]
           for key in grant["limits"]):
        failures.append("RESOURCE_LIMIT")
    if request["scope"]["environment"] != "paper" and request["requested_resources"]["capital_quanta"] > 0:
        failures.append("FINANCIAL_CAPITAL_NOT_AUTHORIZED")
    if request["action"] in EFFECT_ACTIONS:
        failures.append("NATIVE_OR_INDEPENDENT_EFFECT_AUTHORITY_REQUIRED")
    return failures


def assess_capability_scope(body):
    fields(body, "schema as_of policy_epoch grant_proposals revocations request")
    if body["schema"] != "capability-scope-review/1":
        raise ValueError("unsupported capability review schema")
    as_of, epoch = instant(body["as_of"]), _integer(body["policy_epoch"])
    grants = [_grant(g) for g in _list(body["grant_proposals"])]
    if len({g["grant_id"] for g in grants}) != len(grants):
        raise ValueError("duplicate grant identity")
    revocations = _revocations(body["revocations"], grants)
    request = _request(body["request"])
    scoped = [g for g in grants if _matching_scope(g, request)]
    conditions = {g["grant_id"]: _conditions(g, request, revocations, as_of, epoch) for g in scoped}
    unavailable = {"STALE_POLICY_EPOCH", "NOT_EFFECTIVE_OR_EXPIRED", "REVOKED"}
    current = [g for g in scoped if not unavailable.intersection(conditions[g["grant_id"]])]
    failures = _selection_failures(scoped, current, conditions)
    return {"schema": "capability-scope-assessment/1", "status": "DENIED" if failures else "DECLARED_SCOPE_MATCH",
            "failures": failures, "candidate_grant_ids": [g["grant_id"] for g in current], "conditions": conditions,
            "level_vector": [{"capability": g["capability"], "level": g["level"], "label": LEVELS[g["level"] - 1],
                              "grant_id": g["grant_id"]} for g in grants],
            "issuer_authentication": "UNVERIFIED", "revocation_completeness": "UNVERIFIED",
            "resource_counters": "DECLARED_NOT_ATOMIC", "independent_qualification": "UNVERIFIED",
            "effect_permission": False, "funded_authority": False, "order_submitted": False,
            "boundary": "Proposal review only. Existing qualification, native arming, reservations and effect controls remain required."}


def _selection_failures(scoped, current, conditions):
    if not scoped:
        return ["NO_EXACT_DECLARED_SCOPE"]
    # Revoked/expired records stay visible but do not prevent a new explicit
    # proposal. Concurrent applicable scopes never pool budgets or select the
    # most permissive limits, even when only one could cover this request.
    if len(current) > 1:
        return ["AMBIGUOUS_GRANTS"]
    if current:
        return conditions[current[0]["grant_id"]]
    return sorted({failure for values in conditions.values() for failure in values})
