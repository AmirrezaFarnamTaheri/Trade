"""Inventory tracked ownership, duplicate bytes and Python import relationships.

This is a diagnostic, not a dead-code remover. Deferred import cycles, absent
static callers and identical historical evidence require semantic disposition.
"""

import argparse
import ast
import hashlib
import json
import subprocess
from collections import defaultdict
from importlib.util import resolve_name
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SOURCE = REPO / "gym-core/src"
ACTIVE_ROOTS = ("gym-core/src/", "gym-core/scripts/", "executor/", "scripts/", ".github/", "contracts/")
ACTIVE_FILES = {"tasks.ps1"}
CODE_SUFFIXES = {".py", ".rs", ".js", ".cjs", ".mjs", ".ps1", ".sh"}


def git(*arguments):
    return subprocess.check_output(["git", "-C", str(REPO), *arguments]).decode().strip()


def _module(path):
    parts = path.relative_to(SOURCE).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _module_execution_nodes(node):
    """Visit imports in module/class execution, not deferred function bodies.

    Conditional and optional imports are conservatively possible edges. The
    conventional typing-only guard is never executed at runtime.
    """
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        return
    yield node
    if isinstance(node, ast.If) and (
        isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING"
        or isinstance(node.test, ast.Attribute) and node.test.attr == "TYPE_CHECKING"
        and isinstance(node.test.value, ast.Name) and node.test.value.id == "typing"
    ):
        for child in node.orelse:
            yield from _module_execution_nodes(child)
        return
    for child in ast.iter_child_nodes(node):
        yield from _module_execution_nodes(child)


def _dependencies(tree, package, *, eager=False):
    result = set()
    for node in _module_execution_nodes(tree) if eager else ast.walk(tree):
        if isinstance(node, ast.Import):
            result.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = resolve_name("." * node.level + (node.module or ""), package)
            result.add(base)
            result.update(base + "." + alias.name for alias in node.names)
    return result


def import_clusters(graph):
    """Tarjan components; no network or optional graph package required."""
    indices, low, stack, active, result = {}, {}, [], set(), []

    def visit(vertex):
        indices[vertex] = low[vertex] = len(indices)
        stack.append(vertex)
        active.add(vertex)
        for child in sorted(graph[vertex].intersection(graph)):
            if child not in indices:
                visit(child)
                low[vertex] = min(low[vertex], low[child])
            elif child in active:
                low[vertex] = min(low[vertex], indices[child])
        if low[vertex] != indices[vertex]:
            return
        component = []
        while True:
            child = stack.pop()
            active.remove(child)
            component.append(child)
            if child == vertex:
                break
        if len(component) > 1:
            result.append(sorted(component))

    for vertex in sorted(graph):
        if vertex not in indices:
            visit(vertex)
    return sorted(result, key=lambda row: (-len(row), row))


def inventory():
    files, active_sources, large, errors = [], [], [], []
    duplicate_bytes, duplicate_functions, short_functions = defaultdict(list), defaultdict(list), defaultdict(list)
    graph, eager = {}, {}
    for name in git("ls-files", "-z").split("\0"):
        if not name:
            continue
        path = REPO / name
        if not path.is_file():
            errors.append({"path": name, "error": "TRACKED_FILE_MISSING"})
            continue
        raw = path.read_bytes()
        identity = hashlib.sha256(raw).hexdigest()
        files.append({"path": name, "bytes": len(raw), "sha256": identity})
        if path.suffix in CODE_SUFFIXES | {".md"} and len(raw) > 150:
            duplicate_bytes[identity].append(name)
        if (name.startswith(ACTIVE_ROOTS) or name in ACTIVE_FILES) and path.suffix in CODE_SUFFIXES:
            active_sources.append({"path": name, "sha256": identity})
            large.append({"path": name, "lines": len(raw.splitlines())})
        if not name.startswith("gym-core/src/gym/") or path.suffix != ".py":
            continue
        try:
            tree = ast.parse(raw, filename=name)
            module = _module(path)
            package = module if path.name == "__init__.py" else module.rsplit(".", 1)[0]
            graph[module] = _dependencies(tree, package)
            eager[module] = _dependencies(tree, package, eager=True)
            _function_candidates(tree, name, duplicate_functions, short_functions)
        except (SyntaxError, ValueError) as error:
            errors.append({"path": name, "error": str(error)})
    manifest = json.dumps(active_sources, sort_keys=True, separators=(",", ":")).encode()
    return {"schema": "tradinggym-repository-structure/1", "head": git("rev-parse", "HEAD"),
            "tracked_tree": git("rev-parse", "HEAD^{tree}"), "working_tree_clean": not bool(git("status", "--porcelain")),
            "tracked_files": len(files), "active_source_files": len(active_sources), "python_modules": len(graph),
            "active_source_manifest_sha256": hashlib.sha256(manifest).hexdigest(), "active_sources": active_sources,
            "largest_active_files": sorted(large, key=lambda row: (-row["lines"], row["path"]))[:35],
            "exact_duplicate_groups": [paths for paths in duplicate_bytes.values() if len(paths) > 1],
            "duplicate_function_body_candidates": [rows for rows in duplicate_functions.values() if len(rows) > 1],
            "short_cross_module_function_candidates": [rows for rows in short_functions.values()
                                                       if len({row["path"] for row in rows}) > 1],
            "deferred_inclusive_import_clusters": import_clusters(graph), "eager_import_clusters": import_clusters(eager),
            "errors": errors, "file_inventory": files,
            "limits": ["TRACKED_FILES_ONLY", "STATIC_IMPORTS_ONLY", "MODULE_AND_CLASS_EXECUTION_INCLUDES_CONDITIONAL_IMPORTS", "DEFERRED_IMPORT_CYCLES_ARE_NOT_EAGER_IMPORT_FAILURES",
                       "DUPLICATES_AND_MISSING_STATIC_CALLERS_DO_NOT_PROVE_SAFE_DELETION",
                       "FROZEN_EVIDENCE_AND_EXTERNAL_CONSUMERS_REQUIRE_SEPARATE_DISPOSITION"]}


def _function_candidates(tree, name, groups, short_groups=None):
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = node.body
        if isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
            body = body[1:]
        normalized_body = ast.Module(body=body, type_ignores=[])
        # Short bodies are a separate advisory: exclude trivial accessor/wrapper matches.
        target = groups if node.end_lineno - node.lineno >= 9 else short_groups
        if target is None or (target is short_groups and sum(1 for _ in ast.walk(normalized_body)) < 25):
            continue
        normalized = ast.dump(normalized_body, include_attributes=False)
        target[hashlib.sha256(normalized.encode()).hexdigest()].append(
            {"path": name, "function": node.name, "line": node.lineno, "lines": node.end_lineno - node.lineno + 1})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = inventory()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("head", "working_tree_clean", "tracked_files", "python_modules",
        "active_source_manifest_sha256", "eager_import_clusters", "errors")}))
    raise SystemExit(bool(report["errors"] or report["eager_import_clusters"]))
