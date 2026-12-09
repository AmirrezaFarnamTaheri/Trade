import copy
import random
from dataclasses import replace
from datetime import timedelta
from fractions import Fraction

import pytest

from gym.services.claims.contracts import GraphRef, VersionRef
from gym.services.claims.io import evaluate_claim_exposure_body
from gym.services.claims.registry import trace_dependencies
from gym.services.research_protocol import ResearchProtocol
from tests.claim_support import AT, add_document, request


@pytest.fixture
def documented(tmp_path):
    clock = {"at": AT}
    with ResearchProtocol(tmp_path, clock=lambda: clock["at"]) as protocol:
        body = request()
        add_document(protocol, body)
        yield body, protocol, clock


def evaluate(documented):
    body, protocol, _ = documented
    return evaluate_claim_exposure_body(body, evidence_resolver=protocol.resolve_observation)


def issues(result, index=0):
    return result["holdings"][index]["issues"]


def amounts(result):
    return {row["scale"]["asset"]: row["declared_marked_gross_quanta"] for row in result["by_currency"]}


def test_fictional_registry_presence_never_grants_authority():
    result = evaluate_claim_exposure_body(request())
    assert result["status"] == "BLOCKED"
    assert result["new_exposure_blocked"] and not result["funded_authority"] and not result["order_submitted"]
    assert result["legal_approval"] is None and result["ownership_adjudication"] is None
    assert "EVIDENCE_JOURNAL_UNAVAILABLE" in issues(result)
    assert amounts(result["gross_claims"]) == {"USD": 30000, "USDT": 500}


def test_common_dependencies_and_diamond_paths_use_unique_holding_unions(documented):
    result = evaluate(documented)
    by_id = {row["scenario_id"]: row for row in result["stress_scenarios"]}
    issuer = by_id["fixture-common-issuer"]
    assert issuer["declared_affected_holding_ids"] == ["fixture-holding-a", "fixture-holding-b"]
    assert amounts(issuer["declared_affected"]) == {"USD": 30000}
    assert issuer["possible_affected"] == issuer["declared_affected"]
    diamond = by_id["fixture-overlapping-bridge-oracle"]
    assert amounts(diamond["declared_affected"]) == {"USD": 30000, "USDT": 500}
    assert len(diamond["declared_affected_holding_ids"]) == 3
    assert by_id["fixture-no-failure"]["declared_affected"]["by_currency"] == []
    assert result["unknown_dependency_holding_ids"] == []


def test_directed_cycle_is_reported_and_never_multiplies_assets(documented):
    body, _, _ = documented
    registry = body["registry"]
    oracle = next(node for node in registry["nodes"] if node["kind"] == "ORACLE")
    oracle["dependency_ids"] = ["fixture-cycle"]
    registry["edges"].append({"edge_id": "fixture-cycle", "source": {"kind": "DEPENDENCY", "ref": oracle["ref"]},
                              "target": {"id": "fixture-bridge", "version": 1}, "materiality": "MATERIAL",
                              "validity": copy.deepcopy(oracle["validity"])})
    result = evaluate(documented)
    assert all("DEPENDENCY_CYCLE" in row["issues"] for row in result["holdings"])
    assert all(row["cycle_edges"] for row in result["holdings"])
    assert amounts(result["gross_claims"]) == {"USD": 30000, "USDT": 500}


def test_graph_reachability_matches_independent_boolean_closure_oracle():
    rng = random.Random(20261209)
    for _ in range(128):
        size = rng.randrange(1, 13)
        nodes = [GraphRef("DEPENDENCY", VersionRef(f"n{i}", 1)) for i in range(size)]
        edges = [[rng.random() < 0.18 for _ in range(size)] for _ in range(size)]
        reach = copy.deepcopy(edges)
        for pivot in range(size):
            for left in range(size):
                for right in range(size):
                    reach[left][right] |= reach[left][pivot] and reach[pivot][right]
        graph = {nodes[i]: tuple(nodes[j] for j in range(size) if edges[i][j]) for i in range(size)}
        for start in range(size):
            visited, cycles = trace_dependencies(nodes[start], graph)
            expected = {nodes[start]} | {nodes[j] for j in range(size) if reach[start][j]}
            assert visited == expected
            assert bool(cycles) == any(reach[j][j] for j in range(size) if nodes[j] in expected)


@pytest.mark.parametrize("value", [True, False, 1.5, "100", -1, 0, None])
def test_holding_quantities_reject_coercion_and_nonpositive_values(value):
    body = request()
    body["holdings"][0]["quantity_quanta"] = value
    with pytest.raises(ValueError, match="exact positive integer"):
        evaluate_claim_exposure_body(body)


@pytest.mark.parametrize("field,value", [("numerator", True), ("numerator", 0), ("numerator", 1.2),
                                         ("denominator", 0), ("denominator", -1), ("denominator", "2")])
def test_valuation_rational_requires_exact_positive_integers(field, value):
    body = request()
    body["holdings"][0]["valuation"][field] = value
    with pytest.raises(ValueError, match="exact positive integer"):
        evaluate_claim_exposure_body(body)


def test_large_exact_quanta_and_ceiling_match_fraction_oracle(documented):
    body, _, _ = documented
    quantity = 2**100 + 17
    body["holdings"][0]["quantity_quanta"] = quantity
    body["holdings"][0]["valuation"].update(numerator=37, denominator=11)
    value = Fraction(quantity * 37, 11)
    expected = -(-value.numerator // value.denominator)
    result = evaluate(documented)
    assert result["holdings"][0]["declared_marked_gross_quanta"] == expected
    assert amounts(result["gross_claims"])["USD"] == expected + 20000


@pytest.mark.parametrize("field", ["holding_id", "economic_id"])
def test_overlapping_holdings_rejected_even_with_different_record_labels(field):
    body = request()
    body["holdings"][1][field] = body["holdings"][0][field]
    with pytest.raises(ValueError, match="overlapping"):
        evaluate_claim_exposure_body(body)


@pytest.mark.parametrize("collection", ["products", "claims", "nodes", "edges", "evidence"])
def test_duplicate_registry_identities_rejected(collection):
    body = request()
    body["registry"][collection].append(copy.deepcopy(body["registry"][collection][0]))
    with pytest.raises(ValueError, match="duplicate"):
        evaluate_claim_exposure_body(body)


@pytest.mark.parametrize("change", ["owner", "account", "venue", "environment"])
def test_distinct_owner_or_account_context_never_uses_implicit_equivalence(change):
    body = request()
    row = body["holdings"][0]
    if change == "owner":
        row["owner_id"] = "other-owner"
    else:
        field = {"account": "account_id", "venue": "venue_id", "environment": "environment"}[change]
        row["scope"][field] = "shadow" if change == "environment" else "another"
    with pytest.raises(ValueError, match="exact registry context"):
        evaluate_claim_exposure_body(body)


@pytest.mark.parametrize("owner", [None, "nominee-with-unproved-equivalence"])
def test_unknown_or_different_beneficiary_blocks_claim(documented, owner):
    documented[0]["registry"]["claims"][0]["beneficiary_id"] = owner
    result = evaluate(documented)
    assert "BENEFICIARY_OWNERSHIP_UNRESOLVED" in issues(result)
    assert result["holdings"][0]["dependency_coverage_unqualified"]


@pytest.mark.parametrize("term", ["segregation", "lien", "rehypothecation", "seniority", "redemption", "enforceability", "route_eligibility"])
def test_unknown_material_terms_are_explicit_blockers(documented, term):
    documented[0]["registry"]["claims"][0]["terms"][term] = "UNKNOWN"
    assert "CLAIM_TERM_UNKNOWN:" + term in issues(evaluate(documented))


def test_claimed_approval_and_balance_reconciliation_cannot_enter_through_json():
    body = request()
    body["holdings"][0]["balance_source"] = "VERIFIED_SIMULATION_JOURNAL"
    with pytest.raises(ValueError, match="strict schema"):
        evaluate_claim_exposure_body(body)
    body = request()
    body["registry"]["claims"][0]["terms"]["route_eligibility"] = "APPROVED"
    with pytest.raises(ValueError, match="implicitly approved"):
        evaluate_claim_exposure_body(body)


@pytest.mark.parametrize("collection", ["claims", "products", "nodes"])
def test_effective_version_conflicts_are_not_resolved_by_highest_version(documented, collection):
    rows = documented[0]["registry"][collection]
    newer = copy.deepcopy(rows[0])
    newer["ref"]["version"] = 2
    if collection in ("claims", "nodes"):
        newer["dependency_ids"] = []
    rows.append(newer)
    result = evaluate(documented)
    assert any("OTHER_VERSION_EFFECTIVE" in issue for row in result["holdings"] for issue in row["issues"])


def test_changed_product_terms_at_consumption_invalidate_old_historical_version(documented):
    body, _, clock = documented
    later = AT + timedelta(hours=1)
    clock["at"] = later
    body["consumed_at"] = later.isoformat()
    body["max_balance_age_seconds"] = 7200
    newer = copy.deepcopy(body["registry"]["products"][0])
    newer["ref"]["version"] = 2
    newer["validity"].update(known_at=later.isoformat(), effective_from=later.isoformat())
    body["registry"]["products"].append(newer)
    assert "PRODUCT_OTHER_VERSION_EFFECTIVE" in issues(evaluate(documented))


@pytest.mark.parametrize("mutation", ["missing-edge", "unknown-target", "missing-node", "coverage", "stale-review", "unknown-review", "missing-evidence"])
def test_unknown_material_dependencies_expand_possible_stress_conservatively(documented, mutation):
    registry = documented[0]["registry"]
    edge = registry["edges"][0]
    if mutation == "missing-edge":
        registry["edges"].pop(0)
    elif mutation == "unknown-target":
        edge["target"] = None
    elif mutation == "missing-node":
        edge["target"]["version"] = 999
    elif mutation == "coverage":
        registry["claims"][0]["dependency_coverage"] = "UNKNOWN"
    elif mutation == "stale-review":
        edge["validity"].update(effective_from=(AT - timedelta(days=1)).isoformat(), review_by=AT.isoformat())
    elif mutation == "unknown-review":
        edge["validity"]["review_by"] = None
    else:
        edge["validity"]["evidence_id"] = None
    result = evaluate(documented)
    assert result["holdings"][0]["dependency_coverage_unqualified"]
    assert "fixture-holding-a" in result["unknown_dependency_holding_ids"]
    assert result["new_exposure_blocked"]


def test_unproven_nonmateriality_cannot_hide_an_opaque_dependency(documented):
    body, _, _ = documented
    edge = body["registry"]["edges"][2]
    edge["materiality"] = "DECLARED_NONMATERIAL"
    edge["validity"]["evidence_id"] = None
    result = evaluate(documented)
    assert {"id": "fixture-bridge", "version": 1} in result["holdings"][0]["reachable_dependencies"]
    assert "DEPENDENCY_MATERIALITY_UNRESOLVED" in issues(result)


def test_documented_nonmaterial_edge_does_not_change_required_party_edges(documented):
    body, _, _ = documented
    body["registry"]["edges"][2]["materiality"] = "DECLARED_NONMATERIAL"
    result = evaluate(documented)
    assert {"id": "fixture-bridge", "version": 1} not in result["holdings"][0]["reachable_dependencies"]
    assert not result["holdings"][0]["dependency_coverage_unqualified"]
    body["registry"]["edges"][0]["materiality"] = "DECLARED_NONMATERIAL"
    assert "ISSUER_MATERIAL_EDGE_MISSING" in issues(evaluate(documented))


def test_missing_valuation_is_unknown_not_zero_and_other_currency_stays_separate(documented):
    body, _, _ = documented
    body["holdings"][0]["valuation"] = None
    result = evaluate(documented)
    assert result["holdings"][0]["declared_marked_gross_quanta"] is None
    assert result["gross_claims"]["unvalued_holding_ids"] == ["fixture-holding-a"]
    assert amounts(result["gross_claims"]) == {"USD": 20000, "USDT": 500}


def test_incompatible_currency_scale_is_rejected_and_currency_mismatch_is_blocked(documented):
    body, _, _ = documented
    body["holdings"][0]["valuation"]["scale"]["atomic_exponent"] = 3
    with pytest.raises(ValueError, match="conflicting asset scales"):
        evaluate(documented)
    body["holdings"][0]["valuation"]["scale"] = {"asset": "EUR", "atomic_exponent": 2}
    result = evaluate(documented)
    assert "CLAIM_VALUATION_DENOMINATION_MISMATCH" in issues(result)
    assert amounts(result["gross_claims"]) == {"EUR": 10000, "USD": 20000, "USDT": 500}


def test_permuted_input_order_preserves_exposures_and_stress_results(documented):
    body, _, _ = documented
    original = evaluate(documented)
    body["holdings"].reverse()
    body["registry"]["nodes"].reverse()
    body["registry"]["edges"].reverse()
    current = evaluate(documented)
    for name in ("holdings", "gross_claims", "dependency_exposures", "stress_scenarios"):
        assert current[name] == original[name]


def test_graph_reference_contract_does_not_accept_unknown_kind_or_boolean_version():
    with pytest.raises(ValueError):
        replace(VersionRef("a", 1), version=True)
    with pytest.raises(ValueError):
        GraphRef("APPROVED", VersionRef("a", 1))


def test_long_chain_uses_iterative_traversal_without_recursion_or_extra_holdings():
    nodes = [GraphRef("DEPENDENCY", VersionRef(f"chain-{i}", 1)) for i in range(1500)]
    graph = {node: tuple(nodes[i + 1:i + 2]) for i, node in enumerate(nodes)}
    reached, cycles = trace_dependencies(nodes[0], graph)
    assert reached == set(nodes) and not cycles


@pytest.mark.parametrize("mutation,reason", [("missing-claim", "CLAIM_VERSION_UNKNOWN"),
                                            ("missing-product", "PRODUCT_VERSION_MISSING"),
                                            ("wrong-product-scale", "PRODUCT_HOLDING_PRODUCT_DENOMINATION_MISMATCH"),
                                            ("wrong-instrument-venue", "PRODUCT_INSTRUMENT_ACCOUNT_VENUE_MISMATCH"),
                                            ("custody-ineligible", "PRODUCT_INSTRUMENT_CUSTODY_NOT_ELIGIBLE")])
def test_unsupported_product_to_holder_mapping_preserves_unqualified_exposure(documented, mutation, reason):
    body, _, _ = documented
    if mutation == "missing-claim":
        body["holdings"][0]["claim"] = None
    elif mutation == "missing-product":
        body["registry"]["claims"][0]["product"]["version"] = 99
    else:
        product = body["registry"]["products"][0]
        if mutation == "wrong-product-scale":
            product["quantity_scale"]["asset"] = "DIFFERENT"
        elif mutation == "wrong-instrument-venue":
            product["instrument"]["venue"] = "different-venue"
        else:
            product["instrument"]["custody_eligible"] = False
    result = evaluate(documented)
    assert reason in issues(result)
    assert result["holdings"][0]["dependency_coverage_unqualified"]
    assert amounts(result["gross_claims"])["USD"] == 30000


def test_balance_freshness_has_exact_consumption_boundary_and_future_receipt_block(documented):
    body, _, clock = documented
    clock["at"] = AT + timedelta(hours=1)
    body["consumed_at"] = clock["at"].isoformat()
    assert "BALANCE_STALE_AT_CONSUMPTION" not in issues(evaluate(documented))
    clock["at"] += timedelta(microseconds=1)
    body["consumed_at"] = clock["at"].isoformat()
    assert "BALANCE_STALE_AT_CONSUMPTION" in issues(evaluate(documented))
    body["holdings"][0]["observed_at"] = (AT + timedelta(seconds=1)).isoformat()
    assert "BALANCE_NOT_KNOWN_AT_CUTOFF" in issues(evaluate(documented))


def test_empty_portfolio_and_invalid_stress_ids_cannot_claim_clearance(documented):
    body, _, _ = documented
    body["holdings"] = []
    result = evaluate(documented)
    assert result["status"] == "BLOCKED" and result["new_exposure_blocked"]
    body["stress_scenarios"][0]["failed_nodes"][0]["version"] = 99
    with pytest.raises(ValueError, match="unregistered dependency"):
        evaluate(documented)


def test_legal_route_denial_is_preserved_even_when_documents_are_available(documented):
    body, _, _ = documented
    body["registry"]["claims"][0]["terms"].update(enforceability="DECLARED_UNSUPPORTED", route_eligibility="DECLARED_INELIGIBLE")
    result = evaluate(documented)
    assert "ENFORCEABILITY_DECLARED_UNSUPPORTED" in issues(result)
    assert "ROUTE_ELIGIBILITY_UNRESOLVED_OR_DENIED" in issues(result)
    assert result["new_exposure_blocked"] and result["legal_approval"] is None
