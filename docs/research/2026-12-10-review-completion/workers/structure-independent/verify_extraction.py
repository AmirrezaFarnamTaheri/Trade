"""Independently compare moved bodies and execute baseline FIFO definitions."""

import ast
import copy
import hashlib
import inspect
import json
import subprocess
from collections import deque
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

from gym.domain.market_models import decimal, fields, instant
from gym.domain.model import iso, parse_ts
from gym.domain.research_arithmetic import research_decimal_context
from gym.domain.trade_ledger import trade_ledger

ROOT = Path(__file__).resolve().parents[5]
BASE = "c07e28203f785cfad37cd11f42e3f8246b0eb590"
TARGET = "3bb9dd3292c800e3fc35d45a906babd5e4199773"
PREFIX = "gym-core/src/gym/"
GROUPS = [
    ("domain/performance.py", "domain/trade_ledger.py",
     ("trade_ledger", "booked_notionals", "_base_fee", "result_trade_ledger", "_ledger")),
    ("domain/opening_trade_ledger.py", "domain/trade_ledger.py",
     ("_text", "_consume", "_sell", "opening_trade_ledger", "_initial_lots")),
    ("services/autonomous_paper_replay.py", "services/autonomous_paper_results.py",
     ("_conservation", "native_result", "report_result")),
    ("services/evidence.py", "services/trial_catalog.py", ("_verdict", "trials", "_final_probability")),
]


def source(commit, path):
    return subprocess.check_output(["git", "show", f"{commit}:{PREFIX + path}"], cwd=ROOT, text=True)


def definitions(commit, path):
    return {node.name: node for node in ast.parse(source(commit, path)).body if isinstance(node, ast.FunctionDef)}


class OwnerImports(ast.NodeTransformer):
    def __init__(self):
        self.removed = []

    def visit_ImportFrom(self, node):
        names = tuple((name.name, name.asname) for name in node.names)
        if node.level == 1 and (node.module, names) in {
            ("opening_trade_ledger", (("opening_trade_ledger", None),)),
            ("performance", (("_base_fee", None),)),
        }:
            self.removed.append(ast.dump(node))
            return None
        return node


def outcome(function, arguments):
    try:
        return {"result": function(**copy.deepcopy(arguments))}
    except ValueError as error:
        return {"error_type": type(error).__name__, "error": str(error)}


def main():
    moved, baseline_fifo, remaining = [], [], []
    cleaner = OwnerImports()
    for old_path, new_path, names in GROUPS:
        before, after = definitions(BASE, old_path), definitions(TARGET, new_path)
        for name in names:
            original = cleaner.visit(copy.deepcopy(before[name]))
            old_ast, new_ast = ast.dump(original), ast.dump(after[name])
            assert old_ast == new_ast, f"changed computation: {old_path}:{name}"
            moved.append({"name": name, "from": old_path, "to": new_path,
                          "normalized_ast_sha256": hashlib.sha256(old_ast.encode()).hexdigest()})
            if new_path == "domain/trade_ledger.py":
                baseline_fifo.append(original)
        retained = definitions(TARGET, old_path)
        for name in before.keys() - set(names):
            assert ast.dump(before[name]) == ast.dump(retained[name]), f"changed caller: {old_path}:{name}"
            remaining.append(f"{old_path}:{name}")
    assert len(cleaner.removed) == 2
    for path in ("domain/portfolio_diagnostics.py", "services/autonomous_paper_shared.py"):
        before, after = definitions(BASE, path), definitions(TARGET, path)
        assert before.keys() == after.keys()
        for name in before:
            assert ast.dump(before[name]) == ast.dump(after[name]), f"changed consumer: {path}:{name}"
            remaining.append(f"{path}:{name}")
    before = definitions(BASE, "services/trial_governance.py")
    after = definitions(TARGET, "services/trial_governance.py")
    redirected = 0
    for name in before:
        for node in ast.walk(before[name]):
            if isinstance(node, ast.ImportFrom) and node.level == 1 and node.module == "evidence":
                assert [alias.name for alias in node.names] == ["TRIAL_LOG", "trials"]
                node.module = "trial_catalog"
                redirected += 1
        assert ast.dump(before[name]) == ast.dump(after[name]), f"changed governance: {name}"
        remaining.append(f"services/trial_governance.py:{name}")
    assert redirected == 1

    # Evaluate the actual parent definitions rather than trusting the fixture's
    # recorded outputs. Only the two imports proved redundant above are removed.
    namespace = {"deque": deque, "Decimal": Decimal, "localcontext": localcontext, "Fraction": Fraction,
                 "decimal": decimal, "fields": fields, "instant": instant, "iso": iso, "parse_ts": parse_ts,
                 "research_decimal_context": research_decimal_context}
    future = ast.parse("from __future__ import annotations").body[0]
    module = ast.fix_missing_locations(ast.Module(body=[future, *baseline_fifo], type_ignores=[]))
    exec(compile(module, "parent_receipt_functions", "exec"), namespace)  # noqa: S102 -- fixed, AST-verified parent definitions
    baseline = namespace["trade_ledger"]
    assert inspect.signature(baseline) == inspect.signature(trade_ledger)
    fixture = json.loads((ROOT / "gym-core/tests/fixtures/receipt_ledger_owner_parity.json").read_text())
    assert fixture["baseline_commit"] == BASE
    comparisons = []
    for precision in (6, 28, 160):
        for case in fixture["cases"]:
            with localcontext() as context:
                context.prec = precision
                original = outcome(baseline, case["arguments"])
                current = outcome(trade_ledger, case["arguments"])
                assert original == current, f"behavior changed: {precision}:{case['case']}"
                assert original.get("error") == case.get("error") and original.get("result") == case.get("result")
            comparisons.append({"case": case["case"], "precision": precision,
                                "result_sha256": hashlib.sha256(json.dumps(original, sort_keys=True).encode()).hexdigest()})
    result = {"base": BASE, "target": TARGET, "moved_functions": moved,
              "removed_imports": cleaner.removed, "governance_import_redirects": redirected,
              "unchanged_remaining_functions": sorted(remaining), "baseline_behavior_comparisons": comparisons}
    Path(__file__).with_name("independent-proof.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"identical_moved_definitions": len(moved), "unchanged_remaining_functions": len(remaining),
                      "parent_vs_current_behavior_cases": len(comparisons), "removed_owner_imports": len(cleaner.removed)}))


if __name__ == "__main__":
    main()
