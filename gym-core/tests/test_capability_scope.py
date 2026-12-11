from copy import deepcopy

import pytest

from gym.services.governance.capability_scope import (
    CAPABILITY_ACTIONS,
    EFFECT_ACTIONS,
    QUALIFICATION_STATES,
    assess_capability_scope,
)


def body(capability="research_experimentation", action="run_experiment", level=3):
    scope = {"owner_id": "owner", "mandate_id": "research", "environment": "research", "account_id": "sandbox",
             "venue_id": "none", "instrument_id": "declared-universe", "purpose": "RESEARCH"}
    grant = {"schema": "capability-grant-proposal/1", "grant_id": "g1", "capability": capability, "level": level,
             "issuer_id": "reviewer", "principal_id": "worker", "actions": [action], "scope": scope,
             "limits": {"compute_ms": 100, "trial_count": 5, "data_cost_quanta": 20, "capital_quanta": 0},
             "cost_currency": "USD", "cost_scale": 2, "capital_asset": "USDT", "capital_scale": 6,
             "model_sha256": "a" * 64, "guard_sha256": "b" * 64, "epoch": 4,
             "issued_at": "2026-12-01T00:00:00Z", "not_before": "2026-12-02T00:00:00Z",
             "expires_at": "2026-12-10T00:00:00Z", "evidence_sha256s": ["c" * 64],
             "qualification": {key: "UNOBSERVED" for key in QUALIFICATION_STATES}}
    request = {"principal_id": "worker", "capability": capability, "action": action, "scope": deepcopy(scope),
               "requested_resources": {"compute_ms": 30, "trial_count": 1, "data_cost_quanta": 5, "capital_quanta": 0},
               "used_resources": {"compute_ms": 70, "trial_count": 4, "data_cost_quanta": 15, "capital_quanta": 0},
               "cost_currency": "USD", "cost_scale": 2, "capital_asset": "USDT", "capital_scale": 6,
               "model_sha256": "a" * 64, "guard_sha256": "b" * 64}
    return {"schema": "capability-scope-review/1", "as_of": "2026-12-09T00:00:00Z", "policy_epoch": 4,
            "grant_proposals": [grant], "revocations": [], "request": request}


@pytest.mark.parametrize("capability", CAPABILITY_ACTIONS)
@pytest.mark.parametrize("level", range(1, 10))
def test_twelve_by_nine_vector_is_descriptive_and_never_permission(capability, level):
    action = CAPABILITY_ACTIONS[capability][0]
    r = assess_capability_scope(body(capability, action, level))
    assert r["status"] == "DECLARED_SCOPE_MATCH"
    assert r["level_vector"][0]["level"] == level
    assert r["effect_permission"] is r["funded_authority"] is r["order_submitted"] is False
    assert r["issuer_authentication"] == r["independent_qualification"] == r["revocation_completeness"] == "UNVERIFIED"
    assert r["resource_counters"] == "DECLARED_NOT_ATOMIC"


@pytest.mark.parametrize(("capability", "action"), [(c, a) for c, actions in CAPABILITY_ACTIONS.items() for a in actions])
def test_every_explicit_verb_keeps_effect_boundary(capability, action):
    r = assess_capability_scope(body(capability, action, 9))
    assert (r["status"] == "DENIED") == (action in EFFECT_ACTIONS)
    if action in EFFECT_ACTIONS:
        assert "NATIVE_OR_INDEPENDENT_EFFECT_AUTHORITY_REQUIRED" in r["failures"]
    assert r["effect_permission"] is False


@pytest.mark.parametrize("field", ["principal_id", "cost_currency", "model_sha256", "guard_sha256"])
def test_exact_identity_and_artifact_binding(field):
    b = body()
    b["request"][field] = "d" * 64 if field.endswith("sha256") else "different"
    assert assess_capability_scope(b)["failures"] == ["NO_EXACT_DECLARED_SCOPE"]


@pytest.mark.parametrize("field", ["owner_id", "mandate_id", "environment", "account_id", "venue_id", "instrument_id", "purpose"])
def test_permissions_do_not_transfer_across_scope(field):
    b = body()
    b["request"]["scope"][field] = "paper" if field == "environment" else "different"
    assert assess_capability_scope(b)["failures"] == ["NO_EXACT_DECLARED_SCOPE"]


@pytest.mark.parametrize("field", ["compute_ms", "trial_count", "data_cost_quanta", "capital_quanta"])
def test_used_plus_requested_resources_cannot_exceed_budget(field):
    b = body()
    b["request"]["requested_resources"][field] += 1
    assert "RESOURCE_LIMIT" in assess_capability_scope(b)["failures"]


def test_level_and_qualification_claims_never_replace_explicit_verbs_or_native_approval():
    b = body("trade_execution", "submit_order", 9)
    b["grant_proposals"][0]["qualification"] = dict(research_evidence="INDEPENDENTLY_EVALUATED",
        prospective_evidence="ESTABLISHED", economic_qualification="QUALIFIED", operational_integration="VERIFIED",
        host_certification="CERTIFIED", owner_authorization="SEPARATELY_AUTHORIZED")
    assert assess_capability_scope(b)["status"] == "DENIED"
    b["grant_proposals"][0]["actions"] = ["propose_order"]
    assert assess_capability_scope(b)["failures"] == ["NO_EXACT_DECLARED_SCOPE"]


def test_unknown_missing_grant_never_means_unlimited():
    b = body()
    b["grant_proposals"] = []
    assert assess_capability_scope(b)["failures"] == ["NO_EXACT_DECLARED_SCOPE"]


@pytest.mark.parametrize(("key", "value", "expected"), [
    ("as_of", "2026-12-10T00:00:00Z", "NOT_EFFECTIVE_OR_EXPIRED"),
    ("as_of", "2026-12-01T23:59:59Z", "NOT_EFFECTIVE_OR_EXPIRED"),
    ("policy_epoch", 5, "STALE_POLICY_EPOCH"),
])
def test_expiry_and_policy_epoch(key, value, expected):
    b = body()
    b[key] = value
    assert assess_capability_scope(b)["failures"] == [expected]


def revoke(b, effective="2026-12-09T00:00:00Z"):
    b["revocations"] = [{"revocation_id": "r1", "grant_id": "g1", "issuer_id": "reviewer",
                         "effective_at": effective, "reason": "source quality incident"}]


def test_revocation_is_local_and_reinstatement_requires_new_explicit_proposal():
    b = body()
    other = deepcopy(b["grant_proposals"][0])
    other.update(grant_id="other", capability="market_monitoring", actions=["observe"])
    b["grant_proposals"].append(other)
    revoke(b)
    assert assess_capability_scope(b)["failures"] == ["REVOKED"]
    b["request"].update(capability="market_monitoring", action="observe")
    assert assess_capability_scope(b)["status"] == "DECLARED_SCOPE_MATCH"
    b["request"].update(capability="research_experimentation", action="run_experiment")
    renewed = deepcopy(b["grant_proposals"][0])
    renewed.update(grant_id="renewed", issued_at=b["as_of"], not_before=b["as_of"])
    b["grant_proposals"].append(renewed)
    r = assess_capability_scope(b)
    assert r["candidate_grant_ids"] == ["renewed"]
    assert r["conditions"]["g1"] == ["REVOKED"]
    assert r["effect_permission"] is False


def test_future_revocation_preserved_and_overlaps_never_pool_or_choose_largest_budget():
    b = body()
    revoke(b, "2026-12-09T00:00:01Z")
    assert assess_capability_scope(b)["status"] == "DECLARED_SCOPE_MATCH"
    second = deepcopy(b["grant_proposals"][0])
    second["grant_id"] = "g2"
    second["limits"]["compute_ms"] = 0
    b["grant_proposals"].append(second)
    assert assess_capability_scope(b)["failures"] == ["AMBIGUOUS_GRANTS"]
    b["grant_proposals"][0]["expires_at"] = b["as_of"]
    assert assess_capability_scope(b)["failures"] == ["RESOURCE_LIMIT"]


@pytest.mark.parametrize("defect", ["self-issue", "level-zero", "level-ten", "bool-epoch", "bool-resource", "negative-resource",
    "wrong-action", "duplicate-action", "unknown-capability", "duplicate-evidence", "empty-evidence", "bad-digest",
    "unknown-qualification", "missing-qualification", "wildcard-scope", "unknown-environment", "time-order", "schema",
    "duplicate-grant", "extra-request", "bad-request-action", "oversized-list", "tuple-list", "missing-budget"])
def test_malformed_scope_refused(defect):
    b = body()
    g = b["grant_proposals"][0]
    if defect == "self-issue":
        g["issuer_id"] = g["principal_id"]
    if defect == "level-zero":
        g["level"] = 0
    if defect == "level-ten":
        g["level"] = 10
    if defect == "bool-epoch":
        b["policy_epoch"] = True
    if defect == "bool-resource":
        g["limits"]["compute_ms"] = True
    if defect == "negative-resource":
        g["limits"]["compute_ms"] = -1
    if defect == "wrong-action":
        g["actions"] = ["submit_order"]
    if defect == "duplicate-action":
        g["actions"] *= 2
    if defect == "unknown-capability":
        g["capability"] = "root"
    if defect == "duplicate-evidence":
        g["evidence_sha256s"] *= 2
    if defect == "empty-evidence":
        g["evidence_sha256s"] = []
    if defect == "bad-digest":
        g["guard_sha256"] = "x"
    if defect == "unknown-qualification":
        g["qualification"]["host_certification"] = "TRUST_ME"
    if defect == "missing-qualification":
        g["qualification"].pop("host_certification")
    if defect == "wildcard-scope":
        g["scope"]["account_id"] = "*"
    if defect == "unknown-environment":
        g["scope"]["environment"] = "any"
    if defect == "time-order":
        g["expires_at"] = g["not_before"]
    if defect == "schema":
        b["schema"] = "capability-scope-review/2"
    if defect == "duplicate-grant":
        b["grant_proposals"] *= 2
    if defect == "extra-request":
        b["request"]["arbitrary"] = True
    if defect == "bad-request-action":
        b["request"]["action"] = "submit_order"
    if defect == "oversized-list":
        b["grant_proposals"] *= 129
    if defect == "tuple-list":
        b["grant_proposals"] = tuple(b["grant_proposals"])
    if defect == "missing-budget":
        g["limits"].pop("trial_count")
    with pytest.raises(ValueError):
        assess_capability_scope(b)


@pytest.mark.parametrize("defect", ["duplicate", "unknown-grant", "issuer", "too-early", "empty-reason"])
def test_bad_revocation_never_silently_ignored(defect):
    b = body()
    revoke(b)
    r = b["revocations"][0]
    if defect == "duplicate":
        b["revocations"] *= 2
    if defect == "unknown-grant":
        r["grant_id"] = "missing"
    if defect == "issuer":
        r["issuer_id"] = "worker"
    if defect == "too-early":
        r["effective_at"] = "2026-11-01T00:00:00Z"
    if defect == "empty-reason":
        r["reason"] = ""
    with pytest.raises(ValueError):
        assess_capability_scope(b)


def test_virtual_capital_is_explicit_and_never_real_authority():
    b = body("capital_allocation", "reserve_paper_capital", 5)
    b["request"]["requested_resources"]["capital_quanta"] = 10
    b["grant_proposals"][0]["limits"]["capital_quanta"] = 10
    assert "FINANCIAL_CAPITAL_NOT_AUTHORIZED" in assess_capability_scope(b)["failures"]
    b["request"]["scope"]["environment"] = b["grant_proposals"][0]["scope"]["environment"] = "paper"
    r = assess_capability_scope(b)
    assert r["status"] == "DECLARED_SCOPE_MATCH"
    assert r["effect_permission"] is False


@pytest.mark.parametrize("side", ["grant", "request"])
def test_monetary_resources_require_explicit_precision_and_asset_even_for_zero_budget(side):
    payload = body()
    record = payload["grant_proposals"][0] if side == "grant" else payload["request"]
    for key in ("cost_scale", "capital_asset", "capital_scale"):
        record.pop(key, None)
    with pytest.raises(ValueError):
        assess_capability_scope(payload)


@pytest.mark.parametrize("field,value", [("cost_scale", 0), ("capital_asset", "BTC"), ("capital_scale", 8)])
def test_equal_quanta_with_different_monetary_units_are_not_the_same_scope(field, value):
    payload = body()
    payload["request"][field] = value
    assert assess_capability_scope(payload)["failures"] == ["NO_EXACT_DECLARED_SCOPE"]


@pytest.mark.parametrize("side", ["grant", "request"])
@pytest.mark.parametrize("field,value", [
    ("cost_scale", True), ("cost_scale", -1), ("cost_scale", 19), ("cost_scale", "2"), ("cost_scale", 2.0),
    ("capital_scale", True), ("capital_scale", -1), ("capital_scale", 19), ("capital_scale", None),
    ("capital_asset", ""), ("capital_asset", []), ("capital_asset", "*"),
])
def test_monetary_unit_identity_and_precision_are_strict_bounded_declarations(side, field, value):
    payload = body()
    record = payload["grant_proposals"][0] if side == "grant" else payload["request"]
    record[field] = value
    with pytest.raises(ValueError):
        assess_capability_scope(payload)


def test_paper_capital_comparison_preserves_declared_units_and_no_authority():
    payload = body("capital_allocation", "reserve_paper_capital", 5)
    for record in (payload["grant_proposals"][0], payload["request"]):
        record.update(capital_asset="BTC", capital_scale=8)
        record["scope"]["environment"] = "paper"
    payload["request"]["requested_resources"]["capital_quanta"] = 1
    payload["grant_proposals"][0]["limits"]["capital_quanta"] = 1
    frozen = deepcopy(payload)
    result = assess_capability_scope(payload)
    assert result["status"] == "DECLARED_SCOPE_MATCH"
    assert result["effect_permission"] is result["funded_authority"] is False
    assert payload == frozen
