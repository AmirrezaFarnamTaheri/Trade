"""Imports point inward; the domain never depends on I/O libraries."""
import ast
import json
import re
import subprocess
import sys
import tomllib
from hashlib import sha256
from importlib.util import resolve_name
from pathlib import Path

import pytest

from gym.services.governance.checkpoint_2027_02_08 import PROTOCOL_PATH, verify_protocol

SOURCE = Path(__file__).resolve().parents[1] / "src" / "gym"
REPO = SOURCE.parents[2]
_FROZEN_LEDGER_SHA256 = "484dfb116d626f50101f1705d559ba1352c180ab953ec1737b3e6173156682c3"


def test_frozen_reference_and_checkpoint_sources():
    verify_protocol((REPO / PROTOCOL_PATH).read_bytes())
    assert sha256((SOURCE / "domain/paper_ledger.py").read_bytes()).hexdigest() == _FROZEN_LEDGER_SHA256


def test_runtime_distribution_has_four_direct_dependencies():
    project = tomllib.loads((SOURCE.parents[1] / "pyproject.toml").read_text("utf-8"))
    expected = {"aiohttp", "cryptography", "zstandard", "tzdata"}
    assert {re.match(r"^[\w-]+", dep)[0] for dep in project["project"]["dependencies"]} == expected
    assert set(project["project"]["optional-dependencies"]) == {"market-history"}
    assert {re.match(r"^[\w-]+", dep)[0] for dep in project["dependency-groups"]["verification"]} == {
        "cvxpy", "hypothesis", "skfolio",
    }


_SQL_WRITERS = {
    "trial_attempts": {"services/trial_ledger.py", "services/paper_sweep.py"},
    "ledger_transactions": {
        "adapters/persistence/store_lifecycle_audits.py",
        "adapters/persistence/store_replay.py",
    },
    "ledger_postings": {"adapters/persistence/store_order_audits.py"},
    "ledger_lot_events": {"adapters/persistence/store_order_audits.py"},
    "observed_venue_events": {"adapters/persistence/store_order_audits.py"},
    "reconciliation_breaks": {"adapters/persistence/store_order_audits.py"},
}
_SQL_MUTATION = re.compile(
    r"\b(?:(?:insert\s+(?:or\s+\w+\s+)?|replace\s+)into|update|delete\s+from)\s+"
    r"[\"\x60\[]?(\w+)", re.IGNORECASE,
)


def test_static_sql_financial_and_governance_write_ownership():
    violations = []
    for path in SOURCE.rglob("*.py"):
        name = path.relative_to(SOURCE).as_posix()
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                for match in _SQL_MUTATION.finditer(node.value):
                    owners = _SQL_WRITERS.get(match[1].lower())
                    if owners is not None and name not in owners:
                        violations.append(f"{name}:{node.lineno} mutates {match[1]}")
    assert not violations, "\n".join(violations)


def test_local_ownership_does_not_load_the_collector_network_stack():
    code = (
        "import json,sys; sys.path=json.loads(sys.argv[1]); "
        "import gym.services.process_owner; "
        "assert 'gym.services.collector' not in sys.modules; "
        "assert 'aiohttp' not in sys.modules"
    )
    subprocess.run(
        [getattr(sys, "_base_executable", sys.executable), "-I", "-c", code, json.dumps(sys.path)],
        check=True, capture_output=True, text=True,
    )


@pytest.mark.parametrize(("layer", "forbidden"), [
    ("domain", {"gym.adapters", "gym.services", "gym.api", "aiohttp", "sqlite3", "zstandard",
                "socket", "asyncio", "os", "pathlib", "subprocess"}),
    ("adapters", {"gym.services", "gym.api"}),
    ("services", {"gym.api"}),
])
def test_imports_follow_dependency_direction(layer, forbidden):
    violations: list[str] = []
    for path in sorted((SOURCE / layer).rglob("*.py")):
        package = ".".join(path.parent.relative_to(SOURCE.parent).parts)
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            if isinstance(node, ast.Import):
                imports = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                module = resolve_name("." * node.level + (node.module or ""), package)
                imports = [module + "." + alias.name for alias in node.names]
            else:
                continue
            for imported in imports:
                if any(imported == banned or imported.startswith(banned + ".") for banned in forbidden):
                    violations.append(f"{path.relative_to(SOURCE)} imports {imported}")
    assert not violations, "Forbidden layer imports found:\n" + "\n".join(violations)


def test_gym_modules_have_no_import_cycles():
    """All gym.* modules form a DAG, including deferred function-local imports."""
    modules = {}
    for path in sorted(SOURCE.rglob("*.py")):
        parts = list(path.relative_to(SOURCE.parent).with_suffix("").parts)
        is_pkg = parts[-1] == "__init__"
        if is_pkg:
            parts = parts[:-1]
        name = ".".join(parts)
        modules[name] = (path, name if is_pkg else ".".join(parts[:-1]))

    adjacency = {name: set() for name in modules}
    for name, (path, package) in modules.items():
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            candidates = []
            if isinstance(node, ast.Import):
                candidates = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = resolve_name("." * node.level + (node.module or ""), package) if node.level else (node.module or "")
                candidates = [base, *(f"{base}.{alias.name}" for alias in node.names)]
            for candidate in candidates:
                target = candidate
                while target and target not in modules:
                    target = target.rsplit(".", 1)[0] if "." in target else ""
                if target and target != name:
                    adjacency[name].add(target)

    index, low, stack, on_stack, sccs = {}, {}, [], set(), []

    def strongconnect(node):
        index[node] = low[node] = len(index)
        stack.append(node)
        on_stack.add(node)
        for nxt in sorted(adjacency[node]):
            if nxt not in index:
                strongconnect(nxt)
                low[node] = min(low[node], low[nxt])
            elif nxt in on_stack:
                low[node] = min(low[node], index[nxt])
        if low[node] == index[node]:
            comp = []
            while True:
                w = stack.pop()
                on_stack.remove(w)
                comp.append(w)
                if w == node:
                    break
            if len(comp) > 1:
                sccs.append(sorted(comp))

    for name in sorted(modules):
        if name not in index:
            strongconnect(name)
    assert not sccs, "Import cycles found:\n" + "\n".join(" -> ".join(c) for c in sccs)


_ALLOWED_TOP_SCRIPTS = frozenset({
    "audit_shared_portfolio.py",
    "benchmark_market_storage.py",
    "benchmark_reports.py",
    "binance_archive.py",
    "check.py",
    "check_operational_health.py",
    "complexity_ratchet.py",
    "curate_storage.py",
    "cutover_market_parquet.py",
    "evidence_index.py",
    "external_conformance.py",
    "horizon_study.py",
    "instant_gate_check.py",
    "long_history_study.py",
    "market_campaign.py",
    "mutation_gate.py",
    "ordered_market_cutover.py",
    "record_multi_venue_quotes.py",
    "refresh_hourly_candles.py",
    "restore_portability_probe.py",
    "run_h2a_shadow.py",
    "run_lean_collector.py",
    "stage_compact_market.py",
    "ui_copy_extract.py",
    "verify_legacy_book_chain.py",
    "verify_market_parquet.py",
    "verify_runtime_wheel.py",
    "whole_market_panel.py",
    "whole_market_rank_study.py",
})


def test_scripts_manifest_prevents_one_off_script_sprawl():
    scripts_dir = SOURCE.parents[1] / "scripts"
    actual = {p.name for p in scripts_dir.glob("*.py")}
    unexpected = sorted(actual - _ALLOWED_TOP_SCRIPTS)
    assert not unexpected, f"Undocumented top-level scripts (move studies to scripts/studies/): {unexpected}"


def test_desk_packages_stay_below_file_sprawl_ceiling():
    for desk in ("data", "research", "portfolio", "execution", "risk", "ops"):
        desk_dir = SOURCE / desk
        if not desk_dir.exists():
            continue
        for sub in [desk_dir, *(p for p in desk_dir.rglob("*") if p.is_dir())]:
            py_files = list(sub.glob("*.py"))
            assert len(py_files) <= 15, f"{sub.relative_to(SOURCE)} has {len(py_files)} .py files (max 15)"
