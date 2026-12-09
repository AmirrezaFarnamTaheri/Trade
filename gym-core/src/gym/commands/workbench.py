"""Bounded local R&D commands: evidence, scenarios and recoverable checkpoints."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ..domain.market_models import fields
from ..domain.model import parse_ts
from .common import _strict_offline_json


def add_workbench_arguments(sub):
    workbench = sub.add_parser("workbench", help="local read-only research and recoverable investigation tools")
    actions = workbench.add_subparsers(dest="workbench_action", required=True)
    for action in ("task-value", "liquidity", "thesis-fixture", "rl-study", "decision-context", "capability-scope"):
        parser = actions.add_parser(action)
        parser.add_argument("input", type=Path, help="bounded strict JSON input")
    for action in ("checkpoint-start", "checkpoint", "evidence-import", "thesis"):
        parser = actions.add_parser(action)
        parser.add_argument("root", type=Path)
        parser.add_argument("input", type=Path)
        if action in ("evidence-import", "thesis"):
            parser.add_argument("--store", choices=("demo", "live"), default="demo")
        if action == "checkpoint":
            parser.add_argument("--artifact-root", type=Path, required=True)
    resume = actions.add_parser("checkpoint-resume")
    resume.add_argument("root", type=Path)
    resume.add_argument("--expected-baseline-sha")
    resume.add_argument("--expected-head-sha256")
    export = actions.add_parser("checkpoint-export")
    export.add_argument("root", type=Path)
    export.add_argument("destination", type=Path)
    export.add_argument("--expected-head-sha256")
    restore = actions.add_parser("checkpoint-restore")
    restore.add_argument("root", type=Path)
    restore.add_argument("sha256")
    restore.add_argument("destination", type=Path)


def _input(args):
    return _strict_offline_json(str(args.input), max_bytes=1024 * 1024)


def _checkpoint(args):
    from ..services import investigation_checkpoint as records

    if args.workbench_action == "checkpoint-start":
        return records.start(args.root, _input(args))
    if args.workbench_action == "checkpoint":
        return records.checkpoint(args.root, _input(args), artifact_root=args.artifact_root)
    if args.workbench_action == "checkpoint-resume":
        return records.resume(args.root, expected_baseline_sha=args.expected_baseline_sha,
                              expected_head_sha256=args.expected_head_sha256)
    if args.workbench_action == "checkpoint-export":
        return records.export(args.root, args.destination, expected_head_sha256=args.expected_head_sha256)
    return records.restore_artifact(args.root, args.sha256, args.destination)


def _evidence(args):
    from ..services.investment_thesis import evaluate_thesis
    from ..services.research_protocol import ResearchProtocol

    if args.workbench_action == "evidence-import":
        args.root.mkdir(parents=True, exist_ok=True)
    elif not (args.root / "research_protocol.sqlite3").is_file():
        raise ValueError("thesis review requires an existing evidence journal")
    with ResearchProtocol(args.root, store=args.store) as protocol:
        return (protocol.ingest_observations(_input(args)) if args.workbench_action == "evidence-import"
                else evaluate_thesis(protocol, _input(args)))


def _thesis_fixture(request):
    from ..services.investment_thesis import evaluate_thesis
    from ..services.research_protocol import ResearchProtocol

    fields(request, "schema fixture_clock store observations request expected")
    if (request["schema"] != "synthetic-thesis-case/1" or request["store"] != "demo"
            or type(request["request"]) is not dict or request["request"].get("synthetic") is not True):
        raise ValueError("historical fixture clocks are restricted to an isolated synthetic demo")
    clock = parse_ts(request["fixture_clock"])
    with TemporaryDirectory(prefix="tradinggym-thesis-demo-") as temporary:
        with ResearchProtocol(temporary, store="demo", clock=lambda: clock) as protocol:
            protocol.ingest_observations({"observations": request["observations"]})
            result = evaluate_thesis(protocol, request["request"])
    # Expected outcomes are assertions for an independent reviewer, never inputs
    # to the valuation or a way to override its result.
    return {**result, "fixture_clock": request["fixture_clock"], "isolated_demo": True}


def workbench_cmd(args):
    action = args.workbench_action
    if action.startswith("checkpoint"):
        result = _checkpoint(args)
    elif action in ("evidence-import", "thesis"):
        result = _evidence(args)
    elif action == "thesis-fixture":
        result = _thesis_fixture(_input(args))
    elif action == "task-value":
        from ..domain.task_value import evaluate_task_value

        result = evaluate_task_value(_input(args))
    elif action == "rl-study":
        from ..services.rl_challenger import evaluate_rl_study

        result = evaluate_rl_study(_input(args))
    elif action == "decision-context":
        from ..domain.decision_contracts import assess_decision_context

        result = assess_decision_context(_input(args))
    elif action == "capability-scope":
        from ..services.governance.capability_scope import assess_capability_scope

        result = assess_capability_scope(_input(args))
    else:
        from ..services.treasury.liquidity_io import evaluate_liquidity_body

        result = evaluate_liquidity_body(_input(args))
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False, default=str))
    return 0
