"""Conservative gross-claim and dependency reachability analysis, without netting.

Dependency buckets overlap. Their amounts are never added to holdings or to one
another. A stress selects a union of economic holding identities, not a sum of
paths, and does not estimate default probabilities or adjudicated recoveries.
"""

from dataclasses import asdict
from datetime import timedelta

from .contracts import (
    GraphRef,
    Holding,
    StressScenario,
    VersionRef,
    exact,
    instant,
    typed_tuple,
)
from .registry import (
    graph_projection,
    index_registry,
    resolve_evidence,
    trace_dependencies,
    validity_issues,
    version_issues,
)


def assess_claim_exposure(
    registry, holdings, scenarios, *, as_of, consumed_at, max_balance_age_seconds, evidence_resolver=None,
):
    as_of, consumed_at = instant(as_of), instant(consumed_at)
    if as_of > consumed_at:
        raise ValueError("claim cutoff must not follow consumption")
    exact(max_balance_age_seconds, "maximum balance age", positive=True)
    if max_balance_age_seconds > 31536000:
        raise ValueError("maximum balance age exceeds one year")
    typed_tuple(holdings, Holding)
    typed_tuple(scenarios, StressScenario, 256)
    index = index_registry(registry)
    _validate_positions(registry, holdings, scenarios, index)
    evidence = resolve_evidence(index, evidence_resolver, as_of=as_of, consumed_at=consumed_at)
    timing = {"as_of": as_of, "consumed_at": consumed_at}
    adjacency, graph_issues = graph_projection(index, evidence, **timing)
    analyses = [_holding(row, registry, index, evidence, adjacency, graph_issues, timing, max_balance_age_seconds)
                for row in sorted(holdings, key=lambda value: value.holding_id)]
    return _report(registry, holdings, scenarios, analyses, index, evidence, timing)


def _validate_positions(registry, holdings, scenarios, index):
    identities, economic_ids, scales = set(), set(), {}
    for row in sorted(holdings, key=lambda value: value.holding_id):
        if row.holding_id in identities or row.economic_id in economic_ids:
            raise ValueError("duplicate or overlapping economic holding identity")
        identities.add(row.holding_id)
        economic_ids.add(row.economic_id)
        if row.scope != registry.scope or row.owner_id != registry.owner_id:
            raise ValueError("holding owner and account must match the exact registry context; no equivalence inferred")
        for scale in (row.quantity_scale, None if row.valuation is None else row.valuation.scale):
            if scale is not None and scales.setdefault(scale.asset, scale) != scale:
                raise ValueError("conflicting asset scales; explicit denomination conversion required")
    names = [row.scenario_id for row in scenarios]
    if len(names) != len(set(names)):
        raise ValueError("duplicate stress scenario identity")
    if any(key not in index.nodes for row in scenarios for key in row.failed_nodes):
        raise ValueError("stress scenario names an unregistered dependency version")


def _balance_issues(row, evidence, timing, max_age):
    reasons = set()
    if row.owner_id is None:
        reasons.add("OWNER_UNKNOWN")
    if row.balance_source != "VERIFIED_SIMULATION_JOURNAL":
        reasons.add("BALANCE_UNVERIFIED")
    if not row.reconciliation_clear:
        reasons.add("RECONCILIATION_NOT_CLEAR")
    observed_at = instant(row.observed_at)
    if observed_at > instant(timing["as_of"]):
        reasons.add("BALANCE_NOT_KNOWN_AT_CUTOFF")
    if instant(timing["consumed_at"]) - observed_at > timedelta(seconds=max_age):
        reasons.add("BALANCE_STALE_AT_CONSUMPTION")
    if row.ownership_evidence_id is None or row.ownership_evidence_id not in evidence:
        reasons.add("OWNERSHIP_EVIDENCE_MISSING")
    elif evidence[row.ownership_evidence_id] is not None:
        reasons.add("OWNERSHIP_EVIDENCE_UNAVAILABLE")
    if row.valuation is None:
        reasons.add("VALUATION_UNKNOWN")
    else:
        reasons |= {"VALUATION_" + reason for reason in validity_issues(row.valuation.validity, evidence, **timing)}
    return reasons


def _claim_issues(claim, row, registry, index, evidence, adjacency, timing):
    reasons = set()
    if claim.beneficiary_id is None or claim.beneficiary_id != registry.owner_id:
        reasons.add("BENEFICIARY_OWNERSHIP_UNRESOLVED")
    for name in ("segregation", "lien", "rehypothecation", "seniority", "redemption", "enforceability", "route_eligibility"):
        if getattr(claim.terms, name) == "UNKNOWN":
            reasons.add("CLAIM_TERM_UNKNOWN:" + name)
    if claim.terms.enforceability == "DECLARED_UNSUPPORTED":
        reasons.add("ENFORCEABILITY_DECLARED_UNSUPPORTED")
    if claim.terms.route_eligibility != "DECLARED_ELIGIBLE":
        reasons.add("ROUTE_ELIGIBILITY_UNRESOLVED_OR_DENIED")
    reasons |= _party_issues(claim, index, adjacency)
    reasons |= _product_issues(claim, row, registry, index, evidence, timing)
    if row.valuation is not None and row.valuation.scale != claim.claim_scale:
        reasons.add("CLAIM_VALUATION_DENOMINATION_MISMATCH")
    return reasons


def _party_issues(claim, index, adjacency):
    reasons = set()
    direct = adjacency.get(GraphRef("CLAIM", claim.ref), ())
    for name in ("issuer", "custodian"):
        party = getattr(claim, name)
        if party.status == "UNKNOWN":
            reasons.add(name.upper() + "_UNKNOWN")
        elif party.status == "IDENTIFIED":
            target = index.nodes.get(party.node)
            if target is None or target.kind != name.upper():
                reasons.add(name.upper() + "_IDENTITY_UNRESOLVED")
            if GraphRef("DEPENDENCY", party.node) not in direct:
                reasons.add(name.upper() + "_MATERIAL_EDGE_MISSING")
    return reasons


def _product_issues(claim, row, registry, index, evidence, timing):
    product = index.products.get(claim.product)
    if product is None:
        return {"PRODUCT_VERSION_MISSING"}
    reasons = validity_issues(product.validity, evidence, **timing)
    reasons |= version_issues(product, index.products, **timing)
    if product.instrument.venue != registry.scope.venue_id:
        reasons.add("INSTRUMENT_ACCOUNT_VENUE_MISMATCH")
    if product.quantity_scale != row.quantity_scale:
        reasons.add("HOLDING_PRODUCT_DENOMINATION_MISMATCH")
    if not product.instrument.custody_eligible:
        reasons.add("INSTRUMENT_CUSTODY_NOT_ELIGIBLE")
    return {"PRODUCT_" + reason for reason in reasons}


def _holding(row, registry, index, evidence, adjacency, graph_issues, timing, max_age):
    issues = _balance_issues(row, evidence, timing, max_age)
    claim = index.claims.get(row.claim)
    reached, cycles, unknown_dependency = set(), set(), True
    if claim is None:
        issues.add("CLAIM_VERSION_UNKNOWN")
    else:
        root = GraphRef("CLAIM", claim.ref)
        reached, cycles = trace_dependencies(root, adjacency)
        dependency_issues = set().union(*(graph_issues[key] for key in reached))
        claim_issues = _claim_issues(claim, row, registry, index, evidence, adjacency, timing)
        issues |= dependency_issues
        issues |= claim_issues
        unknown_dependency = bool(dependency_issues or cycles or claim_issues)
        if cycles:
            issues.add("DEPENDENCY_CYCLE")
    return {"holding_id": row.holding_id, "economic_id": row.economic_id,
            "claim": None if row.claim is None else asdict(row.claim),
            "quantity_scale": asdict(row.quantity_scale), "quantity_quanta": row.quantity_quanta,
            "marked_scale": None if row.valuation is None else asdict(row.valuation.scale),
            "declared_marked_gross_quanta": None if row.valuation is None else row.valuation.gross_quanta(row.quantity_quanta),
            "issues": sorted(issues), "dependency_coverage_unqualified": unknown_dependency,
            "reachable_dependencies": [asdict(key.ref) for key in sorted(reached) if key.kind == "DEPENDENCY"],
            "cycle_edges": [{"source": asdict(source), "target": asdict(target)} for source, target in sorted(cycles)],
            "snapshot_ref": row.snapshot_ref, "balance_source": row.balance_source}


def _amounts(holdings, selected_ids):
    """Group unique economic holdings by exact monetary scale; never apply FX."""
    amounts, unvalued = {}, []
    for row in sorted(holdings, key=lambda value: value.holding_id):
        if row.holding_id not in selected_ids:
            continue
        if row.valuation is None:
            unvalued.append(row.holding_id)
            continue
        scale = row.valuation.scale
        bucket = amounts.setdefault(scale, {"scale": asdict(scale), "declared_marked_gross_quanta": 0, "holding_ids": []})
        bucket["declared_marked_gross_quanta"] += row.valuation.gross_quanta(row.quantity_quanta)
        bucket["holding_ids"].append(row.holding_id)
    return {"by_currency": [amounts[key] for key in sorted(amounts, key=lambda value: value.asset)],
            "unvalued_holding_ids": sorted(unvalued)}


def _report(registry, holdings, scenarios, analyses, index, evidence, timing):
    reachable = {key: set() for key in index.nodes}
    unknown = {row["holding_id"] for row in analyses if row["dependency_coverage_unqualified"]}
    for row in analyses:
        for node in row["reachable_dependencies"]:
            key = VersionRef(**node)
            reachable[key].add(row["holding_id"])
    dependency_rows = [{"dependency": asdict(key), **_amounts(holdings, ids)}
                       for key, ids in sorted(reachable.items()) if ids]
    stresses = [_stress(row, reachable, unknown, holdings) for row in sorted(scenarios, key=lambda value: value.scenario_id)]
    blockers = set().union(*(set(row["issues"]) for row in analyses))
    if not holdings:
        blockers.add("NO_HOLDINGS_TO_ASSESS")
    if registry.owner_id is None:
        blockers.add("OWNER_UNKNOWN")
    return {"registry_id": registry.registry_id, "registry_revision": registry.revision,
            "owner_id": registry.owner_id, "scope": asdict(registry.scope),
            "as_of": timing["as_of"].isoformat(), "consumed_at": timing["consumed_at"].isoformat(),
            "status": "BLOCKED" if blockers else "DOCUMENTED_INPUTS_ONLY", "blocking_reasons": sorted(blockers),
            "new_exposure_blocked": True, "funded_authority": False, "order_submitted": False,
            "legal_approval": None, "ownership_adjudication": None, "source_authenticity_verified": False,
            "authorization_gate": "INDEPENDENT_OWNER_LEGAL_AND_ROUTE_QUALIFICATION_REQUIRED",
            "holdings": analyses, "gross_claims": _amounts(holdings, {row.holding_id for row in holdings}),
            "dependency_exposures": dependency_rows, "stress_scenarios": stresses,
            "unknown_dependency_holding_ids": sorted(unknown),
            "evidence_resolution": [{"evidence_id": key, "status": "AVAILABLE_DECLARED" if reason is None else "UNAVAILABLE",
                                     "reason": reason} for key, reason in sorted(evidence.items())],
            "limitations": ["Dependency buckets overlap and must not be added as independent assets.",
                            "Stress is reachability under declared marks, not a loss forecast or enforceable recovery.",
                            "Unvalued holdings remain unknown; distinct currencies are not converted or netted.",
                            "Documentary availability and a reconciled simulation balance cannot grant ownership or route authority."]}


def _stress(scenario, reachable, unknown, holdings):
    affected = set().union(*(reachable[key] for key in scenario.failed_nodes))
    possible = affected | unknown if scenario.failed_nodes else set()
    return {"scenario_id": scenario.scenario_id, "failed_nodes": [asdict(key) for key in scenario.failed_nodes],
            "declared_affected": _amounts(holdings, affected), "possible_affected": _amounts(holdings, possible),
            "declared_affected_holding_ids": sorted(affected), "possible_affected_holding_ids": sorted(possible),
            "qualification": "UNQUALIFIED_UNKNOWN_DEPENDENCIES" if possible - affected else "DECLARED_GRAPH_ONLY"}
