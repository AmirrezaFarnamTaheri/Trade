"""Inventory the actual CLI/router and observable compatibility consumers.

Run with the locked gym-core environment. No server starts, no collector runs,
and the temporary API store is discarded. External/dynamic consumers remain
explicitly unknown; this inventory does not authorize compatibility retirement.
"""

import argparse
import ast
import asyncio
import hashlib
import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
PACKAGE = REPO / "gym-core/src/gym"
COMPATIBILITY = (
    "gym.domain.paper_ledger",
    "gym.domain.blend_strategies",
    "gym.domain.forecasts.proposals",
    "gym.services.paper_native_controller",
    "gym.services.persistent_paper",
    "gym.services.paper_history_storage",
    "gym.services.paper_order_records",
    "gym.services.paper_account_history",
    "gym.services.trading.paper_ticket_ledger",
    "gym.services.research_actions",
    "gym.services.trading.reproducibility",
    "gym.services.forward.io_utils",
)
CALLER_SUFFIXES = {".py", ".ps1", ".cmd", ".bat", ".sh", ".yml", ".yaml", ".toml", ".md", ".txt",
                   ".ipynb", ".js", ".cjs", ".mjs", ".ts", ".json"}


class ParserCaptured(Exception):
    pass


def cli_inventory():
    from gym.cli import main

    captured = []

    def capture(parser, *_args, **_kwargs):
        captured.append(parser)
        raise ParserCaptured

    with patch.object(argparse.ArgumentParser, "parse_args", capture):
        try:
            main([])
        except ParserCaptured:
            pass
    if len(captured) != 1:
        raise RuntimeError("could not capture the actual CLI parser")
    return _parser_rows(captured[0], ())


def _parser_rows(parser, command):
    options, children = [], []
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, child in action.choices.items():
                children.extend(_parser_rows(child, (*command, name)))
        else:
            choices = action.choices
            options.append({"destination": action.dest, "flags": action.option_strings,
                "required": action.required, "nargs": action.nargs,
                "choices": list(choices) if choices is not None else None})
    return [{"command": ["gymctl", *command], "options": options}, *children]


async def http_inventory():
    from gym.adapters.store import MarketDB, SegmentWriter
    from gym.api.server import make_app
    from gym.services.collector import Collector
    from gym.services.rules import RuleService

    with TemporaryDirectory(prefix="tradinggym-interface-inventory-") as temporary:
        root = Path(temporary)
        db = MarketDB(root / "market.db")
        try:
            collector = Collector(db, SegmentWriter(root / "raw", db), [], demo=True)
            app = make_app(collector, RuleService(db), "inventory-no-server-started", root / "runs")
            return sorted([{"method": route.method, "resource": route.resource.canonical,
                            "handler_module": route.handler.__module__, "handler": route.handler.__qualname__}
                           for route in app.router.routes()], key=lambda row: (row["resource"], row["method"]))
        finally:
            db.c.close()


def _module(path):
    parts = path.relative_to(PACKAGE.parent).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _absolute_import(node, path):
    if node.level == 0:
        return node.module or ""
    package = _module(path).split(".")
    if path.name != "__init__.py":
        package.pop()
    prefix = package[:len(package) - node.level + 1]
    return ".".join((*prefix, *((node.module or "").split(".") if node.module else ())))


def source_inventory():
    tracked = subprocess.check_output(["git", "-C", str(REPO), "ls-files", "-z"])
    paths = [REPO / name for name in tracked.decode().split("\0") if name]
    consumers, dynamic, sources = [], [], []
    for path in paths:
        if path.suffix != ".py" or not path.is_file() or "src/gym" not in path.as_posix():
            continue
        raw = path.read_bytes()
        tree = ast.parse(raw, filename=str(path))
        relative = path.relative_to(REPO).as_posix()
        sources.append({"path": relative, "sha256": hashlib.sha256(raw).hexdigest()})
        for node in ast.walk(tree):
            _static_consumers(node, path, relative, consumers)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "import_module":
                value = node.args[0] if node.args else None
                dynamic.append({"path": relative, "line": node.lineno,
                                "literal_target": value.value if isinstance(value, ast.Constant)
                                and isinstance(value.value, str) else None})
    return sources, consumers, dynamic


def _static_consumers(node, path, relative, consumers):
    if isinstance(node, ast.Import):
        matches = [(alias.name, alias.asname or alias.name) for alias in node.names]
    elif isinstance(node, ast.ImportFrom):
        base = _absolute_import(node, path)
        matches = [(base, alias.asname or alias.name) for alias in node.names]
        matches += [(base + "." + alias.name, alias.asname or alias.name) for alias in node.names]
    else:
        return
    for target, binding in matches:
        if target in COMPATIBILITY:
            consumers.append({"path": relative, "line": node.lineno, "module": target, "binding": binding})


def compatibility_exports():
    rows = []
    for module in COMPATIBILITY:
        path = PACKAGE.parent / (module.replace(".", "/") + ".py")
        tree = ast.parse(path.read_bytes(), filename=str(path))
        symbols = []
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not node.name.startswith("_"):
                symbols.append({"name": node.name, "kind": type(node).__name__})
            elif isinstance(node, ast.ImportFrom):
                symbols.extend({"name": alias.asname or alias.name, "kind": "ImportBinding"}
                               for alias in node.names if not (alias.asname or alias.name).startswith("_"))
        rows.append({"module": module, "path": path.relative_to(REPO).as_posix(), "top_level_symbols": symbols,
                     "retirement": "RETAIN_EXTERNAL_AND_DYNAMIC_CONSUMERS_UNQUALIFIED"})
    return rows


def repository_references():
    """Record observable literal launch/interface references without inferring execution."""
    tracked = subprocess.check_output(["git", "-C", str(REPO), "ls-files", "-z"])
    tokens = (*COMPATIBILITY, "gymctl", "gym.cli", "/api/research/action")
    pattern = re.compile("|".join(re.escape(token) for token in tokens))
    references, omitted, inspected = [], [], 0
    for name in sorted(name for name in tracked.decode().split("\0") if name):
        path = REPO / name
        if path.suffix not in CALLER_SUFFIXES or not path.is_file():
            continue
        size = path.stat().st_size
        if size > 4 * 1024 * 1024:
            omitted.append({"path": name, "bytes": size, "reason": "EXCEEDS_FOUR_MIB_TEXT_SCAN_LIMIT"})
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            omitted.append({"path": name, "bytes": size, "reason": "NOT_UTF8_TEXT"})
            continue
        inspected += 1
        for number, line in enumerate(content.splitlines(), 1):
            found = sorted(set(pattern.findall(line)))
            if found:
                references.append({"path": name, "line": number, "references": found,
                                   "surface": _reference_surface(name, path.suffix)})
    return {"scope": "TRACKED_TEXT_LITERAL_REFERENCES_ONLY_NOT_EXECUTION_OR_EXTERNAL_DISCOVERY",
            "inspected_files": inspected, "references": references, "omitted_files": omitted,
            "literal_targets": list(tokens), "external_windows_tasks_notebooks_and_clients": "NOT_OBSERVED"}


def _reference_surface(name, suffix):
    if name.startswith(("docs/", "evidence/")) or suffix in {".md", ".txt"}:
        return "DOCUMENTATION_OR_RETAINED_EVIDENCE"
    if suffix == ".ipynb":
        return "NOTEBOOK"
    if "tests/" in name:
        return "TEST"
    if name.startswith(".github/") or suffix in {".ps1", ".cmd", ".bat", ".sh"}:
        return "WORKFLOW_OR_LAUNCHER"
    return "SOURCE_OR_CONFIGURATION"


def inventory():
    from gym.services.actions.catalog import action_catalog

    sources, consumers, dynamic = source_inventory()
    report = {"schema": "tradinggym-public-interface-inventory/1", "cli": cli_inventory(),
              "http": asyncio.run(http_inventory()), "research_actions": action_catalog(),
              "compatibility_modules": compatibility_exports(), "static_package_consumers": consumers,
              "literal_and_unresolved_dynamic_imports": dynamic, "source_files": sources,
              "repository_literal_references": repository_references(),
              "scope": "ACTUAL_NATIVE_CLI_AND_DEMO_ROUTER_WITH_TRACKED_PACKAGE_PYTHON_IMPORTS",
              "external_consumers": "NOT_OBSERVED", "dynamic_consumer_completeness": "NOT_ESTABLISHED",
              "server_started": False, "retirement_authorized": False}
    encoded = json.dumps(sources, sort_keys=True, separators=(",", ":")).encode()
    report["source_manifest_sha256"] = hashlib.sha256(encoded).hexdigest()
    report["counts"] = {key: len(report[key]) for key in ("cli", "http", "research_actions", "source_files",
                                                        "static_package_consumers")}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    result = inventory()
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(arguments.output), "counts": result["counts"],
                      "source_manifest_sha256": result["source_manifest_sha256"]}))
