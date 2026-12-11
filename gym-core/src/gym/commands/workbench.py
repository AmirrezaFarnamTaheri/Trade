"""Bounded local R&D commands: evidence, scenarios and recoverable checkpoints."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ..domain.market_models import fields
from ..domain.model import parse_ts
from .common import _strict_offline_json


def add_workbench_arguments(sub):
    workbench = sub.add_parser("workbench", help="local research, paper workflows and recoverable investigations")
    actions = workbench.add_subparsers(dest="workbench_action", required=True)
    _add_local_portfolio_arguments(actions)
    _add_persistent_paper_arguments(actions)
    for action in ("task-value", "liquidity", "thesis-fixture", "rl-study", "decision-context", "capability-scope",
                   "claim-exposure", "statements", "claim-journals"):
        parser = actions.add_parser(action)
        parser.add_argument("input", type=Path, help="bounded strict JSON input")
        if action == "statements":
            parser.add_argument("--document", type=Path, help="explicit bounded UTF-8 XBRL file; cannot accompany inline xml")
        if action == "claim-journals":
            parser.add_argument("--financial-journal", type=Path, required=True)
            parser.add_argument("--evidence-journal", type=Path, required=True)
            parser.add_argument("--bindings", type=Path, required=True, help="strict JSON object with a bindings array")
            parser.add_argument("--store", choices=("demo", "live"), default="live")
    for action in ("checkpoint-start", "checkpoint", "evidence-import", "thesis", "model-provenance", "thesis-lifecycle",
                   "thesis-monitor", "thesis-monitor-watch", "paper-workflow"):
        parser = actions.add_parser(action)
        parser.add_argument("root", type=Path)
        parser.add_argument("input", type=Path)
        if action in ("evidence-import", "thesis", "model-provenance", "thesis-lifecycle", "thesis-monitor",
                      "thesis-monitor-watch", "paper-workflow"):
            parser.add_argument("--store", choices=("demo", "live"), default="demo")
        if action in ("thesis-lifecycle", "thesis-monitor", "thesis-monitor-watch", "paper-workflow"):
            parser.add_argument("--evidence-root", type=Path, required=action == "paper-workflow",
                                help="existing evidence root for native consumption checks")
        if action == "thesis-monitor-watch":
            parser.add_argument("--delivery-root", type=Path, required=True, help="explicit directory for immutable local reports")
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


def _add_local_portfolio_arguments(actions):
    adapt = actions.add_parser("adapt-local-data", help="derive pinned venue scenarios from explicit local data")
    adapt.add_argument("input", type=Path, help="strict JSON with pinned dataset and study inputs")
    adapt.add_argument("--output-root", type=Path, required=True, help="new immutable research artifact directory")
    for action in ("autonomous-paper", "autonomous-prepare"):
        autonomous = actions.add_parser(action, help="run or freeze causal multi-asset strategy and treasury research")
        autonomous.add_argument("root", type=Path, help="local immutable research registry")
        autonomous.add_argument("input", type=Path, help="strict frozen strategy, account and treasury request")
        source = autonomous.add_mutually_exclusive_group(required=True)
        source.add_argument("--market-root", type=Path, help="existing native market database directory")
        source.add_argument("--adapted-manifest", type=Path, help="verified local-data adaptation manifest")
        autonomous.add_argument("--adapted-manifest-sha256", help="out-of-band SHA-256 pin for the adapted manifest")
        autonomous.add_argument("--store", choices=("demo", "live"), default="demo")
    runner = actions.add_parser("autonomous-runner", help="resume a bounded plan of frozen research requests")
    runner.add_argument("root", type=Path)
    runner.add_argument("input", type=Path, help="strict plan with prepared registration/request/source pins")
    runner.add_argument("--delivery-root", type=Path, required=True)
    runner.add_argument("--store", choices=("demo", "live"), default="demo")


def _autonomous_command(args):
    if args.workbench_action == "autonomous-runner":
        import asyncio

        from ..services.autonomous_runner import run_autonomous_runner

        return asyncio.run(run_autonomous_runner(args.root, _input(args),
                          delivery_root=args.delivery_root, store=args.store))
    from ..services.autonomous_paper import (
        autonomous_paper_research,
        prepare_autonomous_paper_research,
    )

    operation = prepare_autonomous_paper_research if args.workbench_action == "autonomous-prepare" else autonomous_paper_research
    return operation(args.root, _input(args), market_root=args.market_root, adapted_manifest=args.adapted_manifest,
                     adapted_manifest_sha256=args.adapted_manifest_sha256, store=args.store)


def _add_persistent_paper_arguments(actions):
    for action in ("paper-account-init", "paper-account-decision", "paper-account-bridge", "paper-treasury-reassess"):
        parser = actions.add_parser(action, help="initialize, continue or reassess an explicit canonical PAPER account")
        parser.add_argument("root", type=Path)
        parser.add_argument("input", type=Path)
        parser.add_argument("--store", choices=("demo", "live"), default="demo")
        if action in ("paper-account-decision", "paper-account-bridge"):
            parser.add_argument("--evidence-root", type=Path, required=True)
        if action == "paper-account-bridge":
            parser.add_argument("--autonomous-root", type=Path, required=True,
                                help="existing frozen autonomous registration and result store")
    inspect = actions.add_parser("paper-account", help="verify the latest canonical PAPER account revision")
    inspect.add_argument("root", type=Path)
    inspect.add_argument("account_id")
    inspect.add_argument("--store", choices=("demo", "live"), default="demo")


def _persistent_paper_command(args):
    if args.workbench_action == "paper-treasury-reassess":
        from ..services.paper_treasury_reassessment import reassess_paper_treasury

        return reassess_paper_treasury(args.root, _input(args), store=args.store)
    if args.workbench_action == "paper-account-bridge":
        from ..services.autonomous_paper_bridge import autonomous_paper_account_bridge

        return autonomous_paper_account_bridge(args.root, _input(args), autonomous_root=args.autonomous_root,
                                               evidence_root=args.evidence_root, store=args.store)
    from ..services.persistent_paper import (
        initialize_paper_account,
        persistent_paper_decision,
        read_paper_account,
    )

    if args.workbench_action == "paper-account":
        return read_paper_account(args.root, args.account_id, store=args.store)
    if args.workbench_action == "paper-account-init":
        return initialize_paper_account(args.root, _input(args), store=args.store)
    return persistent_paper_decision(args.root, _input(args), evidence_root=args.evidence_root, store=args.store)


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


def _statements(args):
    from ..adapters.financial_xml import MAX_BYTES
    from ..services.financial_statements import review_financial_statements

    request = _input(args)
    if args.document is not None:
        if "xml" in request:
            raise ValueError("choose either inline xml or --document, never both")
        source = args.document
        if source.is_symlink() or not source.is_file():
            raise ValueError("statement document must be an unsymlinked regular UTF-8 file")
        with source.open("rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
        if not 1 <= len(raw) <= MAX_BYTES:
            raise ValueError("statement document exceeds the bounded XML byte limit or is empty")
        request = {**request, "xml": raw.decode("utf-8")}
    return review_financial_statements(request)


def _claim_journals(args):
    from ..services.claims.io import evaluate_claim_journals_body

    bindings = _strict_offline_json(str(args.bindings), max_bytes=1024 * 1024)
    fields(bindings, "bindings")
    return evaluate_claim_journals_body(_input(args), financial_path=args.financial_journal,
                                        evidence_path=args.evidence_journal, bindings=bindings["bindings"], store=args.store)


def _scenario(action, request):
    from ..domain.decision_contracts import assess_decision_context
    from ..domain.task_value import evaluate_task_value
    from ..services.claims.io import evaluate_claim_exposure_body
    from ..services.governance.capability_scope import assess_capability_scope
    from ..services.rl_challenger import evaluate_rl_study
    from ..services.treasury.liquidity_io import evaluate_liquidity_body

    handlers = {"task-value": evaluate_task_value, "liquidity": evaluate_liquidity_body,
                "rl-study": evaluate_rl_study, "decision-context": assess_decision_context,
                "capability-scope": assess_capability_scope, "claim-exposure": evaluate_claim_exposure_body}
    return handlers[action](request)


def workbench_cmd(args):
    action = args.workbench_action
    if action.startswith("checkpoint"):
        result = _checkpoint(args)
    elif action in ("evidence-import", "thesis"):
        result = _evidence(args)
    elif action == "thesis-fixture":
        result = _thesis_fixture(_input(args))
    elif action == "statements":
        result = _statements(args)
    elif action == "claim-journals":
        result = _claim_journals(args)
    elif action == "model-provenance":
        from ..services.model_provenance import model_provenance_action

        result = model_provenance_action(args.root, _input(args), store=args.store)
    elif action == "thesis-lifecycle":
        from ..services.thesis_lifecycle import thesis_lifecycle_action

        result = thesis_lifecycle_action(args.root, _input(args), store=args.store, evidence_root=args.evidence_root)
    elif action == "thesis-monitor":
        from ..services.thesis_lifecycle import thesis_monitor_tick

        result = thesis_monitor_tick(args.root, _input(args), store=args.store, evidence_root=args.evidence_root)
    elif action == "thesis-monitor-watch":
        from ..services.thesis_monitor_watch import run_thesis_monitor

        result = run_thesis_monitor(args.root, _input(args), store=args.store,
                                    evidence_root=args.evidence_root, delivery_root=args.delivery_root)
    elif action == "paper-workflow":
        from ..services.decision_workflow import paper_decision_workflow

        result = paper_decision_workflow(args.root, _input(args), store=args.store, evidence_root=args.evidence_root)
    elif action == "adapt-local-data":
        from ..services.local_data_adaptation import adapt_local_data

        result = adapt_local_data(_input(args), output_root=args.output_root)
    elif action in ("autonomous-paper", "autonomous-prepare", "autonomous-runner"):
        result = _autonomous_command(args)
    elif action in ("paper-account", "paper-account-init", "paper-account-decision", "paper-account-bridge",
                    "paper-treasury-reassess"):
        result = _persistent_paper_command(args)
    else:
        result = _scenario(action, _input(args))
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False, default=str))
    return result["exit_code"] if action in ("thesis-monitor-watch", "autonomous-runner") else 0
