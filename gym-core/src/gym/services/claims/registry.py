"""Index immutable versions and resolve evidence through the existing journal."""

from dataclasses import dataclass

from ...domain.model import parse_ts
from ..research_observations import EvidenceUnavailable, require_usable
from .contracts import ClaimRegistry, GraphRef, RecordValidity, instant


def _unique(rows, key, label):
    result = {}
    for row in rows:
        identity = getattr(row, key)
        if identity in result:
            raise ValueError(f"duplicate {label} identity or version")
        result[identity] = row
    return result


@dataclass(frozen=True, slots=True)
class RegistryIndex:
    products: dict
    claims: dict
    nodes: dict
    edges: dict
    evidence: dict
    graph_records: dict
    outgoing: dict


def index_registry(registry: ClaimRegistry) -> RegistryIndex:
    if type(registry) is not ClaimRegistry:
        raise ValueError("typed claim registry required")
    products = _unique(registry.products, "ref", "product")
    claims = _unique(registry.claims, "ref", "claim")
    nodes = _unique(registry.nodes, "ref", "dependency")
    edges = _unique(registry.edges, "edge_id", "edge")
    evidence = _unique(registry.evidence, "evidence_id", "evidence binding")
    graph = {GraphRef("CLAIM", key): row for key, row in claims.items()}
    graph.update((GraphRef("DEPENDENCY", key), row) for key, row in nodes.items())
    outgoing = {key: [] for key in graph}
    for edge in edges.values():
        if edge.source not in graph:
            raise ValueError("dependency edge has an unknown source version")
        outgoing[edge.source].append(edge)
    return RegistryIndex(products, claims, nodes, edges, evidence, graph, outgoing)


def resolve_evidence(index, resolver, *, as_of, consumed_at):
    """A supplied document label cannot make an unavailable journal row usable."""
    as_of, consumed_at = instant(as_of), instant(consumed_at)
    if resolver is not None and not callable(resolver):
        raise ValueError("read-only evidence resolver must be callable")
    result = {}
    for key, binding in index.evidence.items():
        reason = "EVIDENCE_JOURNAL_UNAVAILABLE"
        if resolver is not None:
            resolved = resolver(binding.reference(), as_of, consumed_at=consumed_at, usage="DERIVE")
            reason = _binding_reason(binding, resolved, as_of, consumed_at)
        result[key] = reason
    return result


def _binding_reason(binding, resolved, as_of, consumed_at):
    if type(resolved) is not dict or resolved.get("status") != "AVAILABLE_DECLARED":
        return "EVIDENCE_UNAVAILABLE"
    row = resolved.get("observation")
    if type(row) is not dict or any(row.get(k) != v for k, v in binding.reference().items()):
        return "EVIDENCE_CONTEXT_MISMATCH"
    ids = row.get("corroborating_ids", [row.get("observation_id")])
    if type(ids) is not list or binding.observation_id not in ids:
        return "EVIDENCE_VERSION_CHANGED"
    evidence = row.get("evidence")
    document = evidence.get("document") if type(evidence) is dict else None
    if type(document) is not dict or document.get("sha256") != binding.document_sha256:
        return "EVIDENCE_DOCUMENT_MISMATCH"
    try:
        if row.get("received_at") is None or max(parse_ts(row["known_at"]), parse_ts(row["received_at"])) > as_of:
            return "EVIDENCE_NOT_RECEIVED_AT_CUTOFF"
        require_usable(row, at=consumed_at, usage="DERIVE")
    except EvidenceUnavailable as error:
        return error.reason
    except (KeyError, TypeError, ValueError):
        return "MALFORMED_EVIDENCE_RESOLUTION"
    return None


def validity_issues(validity: RecordValidity, evidence, *, as_of, consumed_at):
    as_of, consumed_at = instant(as_of), instant(consumed_at)
    reasons = set()
    if validity.known_at > as_of:
        reasons.add("RECORD_NOT_KNOWN_AT_CUTOFF")
    if validity.effective_from > as_of:
        reasons.add("RECORD_NOT_YET_EFFECTIVE")
    if validity.effective_until is not None and consumed_at >= validity.effective_until:
        reasons.add("RECORD_EXPIRED_AT_CONSUMPTION")
    if validity.review_by is None:
        reasons.add("REVIEW_DEADLINE_UNKNOWN")
    elif consumed_at >= validity.review_by:
        reasons.add("RECORD_REVIEW_STALE")
    if validity.evidence_id is None or validity.evidence_id not in evidence:
        reasons.add("EVIDENCE_BINDING_MISSING")
    elif evidence[validity.evidence_id] is not None:
        reasons.add(evidence[validity.evidence_id])
    return reasons


def version_issues(row, records, *, as_of, consumed_at):
    """No newest-version heuristic can resolve concurrently effective records."""
    reasons = set()
    for at in (instant(as_of), instant(consumed_at)):
        active = [candidate for candidate in records.values() if candidate.ref.id == row.ref.id
                  and candidate.validity.known_at <= at and candidate.validity.effective_from <= at
                  and (candidate.validity.effective_until is None or at < candidate.validity.effective_until)]
        if any(candidate.ref != row.ref for candidate in active):
            reasons.add("OTHER_VERSION_EFFECTIVE")
    return reasons


def graph_projection(index, evidence, *, as_of, consumed_at):
    """Unproven nonmateriality remains material; unknown targets stay explicit."""
    adjacency, problems = {}, {}
    for key, row in index.graph_records.items():
        reasons = validity_issues(row.validity, evidence, as_of=as_of, consumed_at=consumed_at)
        history = index.claims if key.kind == "CLAIM" else index.nodes
        reasons |= version_issues(row, history, as_of=as_of, consumed_at=consumed_at)
        if row.dependency_coverage == "UNKNOWN":
            reasons.add("DEPENDENCY_COVERAGE_UNKNOWN")
        declared, observed = set(row.dependency_ids), {edge.edge_id for edge in index.outgoing[key]}
        if declared != observed:
            reasons.add("DEPENDENCY_INVENTORY_MISMATCH")
        targets, edge_reasons = _project_edges(index.outgoing[key], index.nodes, evidence, as_of, consumed_at)
        adjacency[key] = targets
        problems[key] = reasons | edge_reasons
    return adjacency, problems


def _project_edges(edges, nodes, evidence, as_of, consumed_at):
    targets, reasons = set(), set()
    for edge in edges:
        invalid = validity_issues(edge.validity, evidence, as_of=as_of, consumed_at=consumed_at)
        if edge.materiality == "DECLARED_NONMATERIAL" and not invalid:
            continue
        reasons |= invalid
        if edge.materiality != "MATERIAL":
            reasons.add("DEPENDENCY_MATERIALITY_UNRESOLVED")
        if edge.target is None or edge.target not in nodes:
            reasons.add("MATERIAL_DEPENDENCY_TARGET_UNKNOWN")
        else:
            targets.add(GraphRef("DEPENDENCY", edge.target))
    return tuple(sorted(targets)), reasons


def trace_dependencies(root, adjacency):
    """Iterative DFS reaches each node once and reports directed cycle edges."""
    visited, active, cycles = {root}, {root}, set()
    stack = [(root, iter(adjacency.get(root, ())))]
    while stack:
        current, children = stack[-1]
        target = next(children, None)
        if target is None:
            active.remove(current)
            stack.pop()
        elif target in active:
            cycles.add((current, target))
        elif target not in visited:
            visited.add(target)
            active.add(target)
            stack.append((target, iter(adjacency.get(target, ()))))
    return visited, cycles
