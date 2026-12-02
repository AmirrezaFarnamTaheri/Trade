"""Keep archived service entry points out of the internal import graph."""

import ast
from graphlib import TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "src" / "gym"
ARCHIVED = {
    "gym.services." + name for name in (
        "executor_contract", "paper_ticket_ledger", "portfolio_engine", "portfolio_replay_ledger",
        "promoted_portfolio", "shadow_portfolio_journal", "ticket_bridge",
    )
}
QUARANTINED_LEGACY = {
    "gym.domain.paper_ledger",
    "gym.services.allocation",
    "gym.services.breadth_journal",
    "gym.services.legacy",
    "gym.services.live_paper",
    "gym.services.mix_journal",
    "gym.services.paper",
}
CANONICAL_V51_PREFIXES = (
    "gym.domain.accounting.",
    "gym.domain.execution.",
    "gym.domain.forecasts.",
    "gym.domain.instruments.",
    "gym.domain.portfolio.",
    "gym.domain.strategies.",
    "gym.services.governance.",
    "gym.services.treasury.",
    "gym.services.trading.",
    "gym.adapters.persistence.",
    "gym.api.desk",
    "gym.api.research_jobs",
)


def _imports(nodes, package):
    for node in nodes:
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = resolve_name("." * node.level + (node.module or ""), package)
            yield module
            yield from (f"{module}.{alias.name}" for alias in node.names)


def test_runtime_has_no_internal_shim_imports_or_eager_top_level_cycles():
    graph, violations = {}, []
    for path in SOURCE.rglob("*.py"):
        parent = ".".join(path.parent.relative_to(SOURCE.parent).parts)
        module = parent if path.stem == "__init__" else f"{parent}.{path.stem}"
        tree = ast.parse(path.read_bytes())
        for dependency in _imports(ast.walk(tree), parent):
            if any(dependency == shim or dependency.startswith(shim + ".") for shim in ARCHIVED):
                violations.append(f"{module} imports archived {dependency}")
            if module.startswith(CANONICAL_V51_PREFIXES) and module not in (
                "gym.services.trading.portfolio_engine",
                "gym.services.trading.reference_audit",
                "gym.services.trading.reference_v2",
                "gym.services.trading.shadow_portfolio_journal",
            ):
                if any(dependency == legacy or dependency.startswith(legacy + ".") for legacy in QUARANTINED_LEGACY):
                    violations.append(f"{module} imports quarantined legacy {dependency}")
        graph[module] = set(_imports(tree.body, parent))
    assert not violations, "\n".join(violations)

    local = {module: imports.intersection(graph) for module, imports in graph.items()}
    assert len(tuple(TopologicalSorter(local).static_order())) == len(graph)

    # Confirm deleted compatibility shims and retired experiments package do not reappear
    for module in ARCHIVED:
        rel = module.removeprefix("gym.").replace(".", "/") + ".py"
        assert not (SOURCE / rel).exists(), f"Archived shim exists on disk: {rel}"
    assert not (SOURCE / "services" / "experiments").exists()
