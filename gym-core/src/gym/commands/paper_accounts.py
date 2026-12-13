"""One CLI owner for canonical PAPER accounts, recurring control and supervision."""

import os
import re
from pathlib import Path

from .common import _strict_offline_json

WRITES = ("paper-account-transfer", "paper-history-migrate", "portfolio-horizon-review", "paper-portfolio-enroll", "paper-fx-batch", "paper-clearing")
READS = ("paper-history-storage", "portfolio-horizon-read", "paper-portfolio-assess", "paper-fx-plan", "paper-clearing-plan", "paper-portfolio-status", "paper-portfolio-discover")
COMPLETION_ACTIONS = WRITES + READS
NOTIFICATION_ACTIONS = ("portfolio-notification-queue", "portfolio-notification-read", "portfolio-notification-dispatch",
                        "portfolio-notification-reconcile", "portfolio-notification-acknowledge")


PERSISTENT_ACTIONS = ("paper-account", "paper-account-init", "paper-account-decision", "paper-account-bridge",
                      "paper-treasury-reassess", "paper-treasury-action", "paper-financial-action", "paper-order-action", "portfolio-evidence-review")
CONTROLLER_ACTIONS = ("paper-controller", "paper-controller-read", "paper-controller-publish", "paper-controller-produce",
                      "paper-producer-read", "paper-controller-native")
ACTIONS = PERSISTENT_ACTIONS + CONTROLLER_ACTIONS + COMPLETION_ACTIONS + NOTIFICATION_ACTIONS


def add_arguments(actions):
    _add_persistent_paper_arguments(actions)
    _add_controller_arguments(actions)
    _add_completion_arguments(actions)
    _add_notification_arguments(actions)


def command(args):
    if args.workbench_action in NOTIFICATION_ACTIONS:
        return _notification_command(args)
    if args.workbench_action in COMPLETION_ACTIONS:
        return _completion_command(args)
    if args.workbench_action in CONTROLLER_ACTIONS:
        return _controller_command(args)
    return _persistent_paper_command(args)


def _input(args):
    return _strict_offline_json(str(args.input), max_bytes=1024 * 1024)


def _add_persistent_paper_arguments(actions):
    for action in (name for name in PERSISTENT_ACTIONS if name != "paper-account"):
        parser = actions.add_parser(action, help="initialize, continue or reassess an explicit canonical PAPER account")
        parser.add_argument("root", type=Path)
        parser.add_argument("input", type=Path)
        parser.add_argument("--store", choices=("demo", "live"), default="demo")
        if action in ("paper-account-decision", "paper-account-bridge", "portfolio-evidence-review"):
            parser.add_argument("--evidence-root", type=Path, required=True)
        if action == "paper-order-action":
            parser.add_argument("--evidence-root", type=Path, help="required for a new native order admission")
        if action in ("paper-order-action", "paper-financial-action", "paper-treasury-action"):
            parser.add_argument("--peer-root", action="append", type=Path, default=[],
                                help="additional journal for an explicit portfolio guard; repeat in membership index order")
        if action == "paper-account-bridge":
            parser.add_argument("--autonomous-root", type=Path, required=True,
                                help="existing frozen autonomous registration and result store")
    inspect = actions.add_parser("paper-account", help="verify the latest canonical PAPER account revision")
    inspect.add_argument("root", type=Path)
    inspect.add_argument("account_id")
    inspect.add_argument("--store", choices=("demo", "live"), default="demo")


def _persistent_paper_command(args):
    if args.workbench_action == "paper-order-action":
        from ..services.paper_order_actions import apply_paper_order_action

        return apply_paper_order_action(args.root, _input(args), evidence_root=args.evidence_root, store=args.store,
                                        peer_roots=args.peer_root)
    if args.workbench_action == "paper-financial-action":
        from ..services.paper_financial_actions import apply_paper_financial_action

        return apply_paper_financial_action(args.root, _input(args), store=args.store, peer_roots=args.peer_root)
    if args.workbench_action == "paper-treasury-action":
        from ..services.paper_treasury_actions import apply_paper_treasury_action

        return apply_paper_treasury_action(args.root, _input(args), store=args.store, peer_roots=args.peer_root)
    if args.workbench_action == "portfolio-evidence-review":
        from ..services.portfolio_evidence_review import assess_portfolio_evidence

        return assess_portfolio_evidence(args.root, _input(args), evidence_root=args.evidence_root, store=args.store)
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


def _add_controller_arguments(actions):
    for action in CONTROLLER_ACTIONS:
        parser = actions.add_parser(action, help="run, inspect or supply a bounded recurring PAPER controller")
        parser.add_argument("root", type=Path, help="account root, or the producer inbox for publish")
        if action in ("paper-controller-read", "paper-producer-read"):
            parser.add_argument("controller_id" if action == "paper-controller-read" else "producer_id")
        else:
            parser.add_argument("input", type=Path)
        if action != "paper-controller-publish":
            parser.add_argument("--store", choices=("demo", "live"), default="demo")
        if action in ("paper-controller", "paper-controller-native"):
            for name in ("inbox-root", "evidence-root", "delivery-root"):
                parser.add_argument("--" + name, type=Path, required=True)
        if action == "paper-controller-native":
            parser.add_argument("--producer", type=Path, required=True, help="immutable native producer seed request")
            parser.add_argument("--market-root", type=Path, required=True)
            parser.add_argument("--max-source-attempts", type=int, default=16)
        if action == "paper-controller-produce":
            for name in ("market-root", "evidence-root", "inbox-root"):
                parser.add_argument("--" + name, type=Path, required=True)


def _controller_command(args):
    if args.workbench_action == "paper-producer-read":
        from ..services.paper_market_producer import read_paper_market_producer

        return read_paper_market_producer(args.root, args.producer_id, store=args.store)
    if args.workbench_action == "paper-controller-produce":
        from ..services.paper_market_producer import produce_paper_controller_input

        return produce_paper_controller_input(args.root, _input(args), market_root=args.market_root,
            evidence_root=args.evidence_root, inbox_root=args.inbox_root, store=args.store)
    if args.workbench_action == "paper-controller-publish":
        from ..services.paper_controller_inputs import publish_controller_input

        return publish_controller_input(args.root, _input(args))
    if args.workbench_action == "paper-controller-read":
        from ..services.paper_controller_records import read_paper_controller

        return read_paper_controller(args.root, args.controller_id, store=args.store)
    import asyncio

    if args.workbench_action == "paper-controller-native":
        from ..services.paper_controller import run_native_paper_controller

        producer = _strict_offline_json(str(args.producer), max_bytes=65536)
        return asyncio.run(run_native_paper_controller(args.root, _input(args), producer,
            market_root=args.market_root, evidence_root=args.evidence_root, inbox_root=args.inbox_root,
            delivery_root=args.delivery_root, max_source_attempts=args.max_source_attempts, store=args.store))
    from ..services.paper_controller import run_paper_controller

    return asyncio.run(run_paper_controller(args.root, _input(args), inbox_root=args.inbox_root,
        evidence_root=args.evidence_root, delivery_root=args.delivery_root, store=args.store))


def _add_completion_arguments(actions):
    for action in COMPLETION_ACTIONS:
        parser = actions.add_parser(action, help="operate or inspect explicit canonical PAPER research")
        parser.add_argument("root", type=Path)
        if action in WRITES or action in ("paper-portfolio-assess", "paper-fx-plan", "paper-clearing-plan", "paper-portfolio-status", "paper-portfolio-discover"):
            parser.add_argument("input", type=Path, help="strict declared operation JSON")
        else:
            parser.add_argument("account_id" if action == "paper-history-storage" else "record_id")
        parser.add_argument("--store", choices=("demo", "live"), default="demo")
        if action == "paper-account-transfer":
            parser.add_argument("--destination-root", type=Path, help="second local journal for cross-journal settlement")
        if action == "paper-clearing":
            parser.add_argument("--trusted-venue-key", type=Path, help="32 raw Ed25519 public key bytes, pinned on initiation")
            parser.add_argument("--expected-clearing-head", help="independently retained latest group receipt SHA-256")
            parser.add_argument("--statement-endpoint", help="configured HTTPS signed statement feed; READ only")
        if action in ("paper-portfolio-assess", "paper-portfolio-enroll", "paper-account-transfer", "paper-fx-batch", "paper-fx-plan", "paper-clearing-plan", "paper-clearing", "paper-portfolio-status", "paper-portfolio-discover"):
            parser.add_argument("--peer-root", action="append", type=Path, default=[],
                                help="explicit additional local journal; repeat in membership index order")


def _completion_command(args):
    action = args.workbench_action
    if action in ("paper-portfolio-status", "paper-portfolio-discover"):
        from ..services.paper_portfolio_enrollment import (
            discover_paper_portfolio,
            inspect_enrolled_portfolio,
        )

        handler = inspect_enrolled_portfolio if action == "paper-portfolio-status" else discover_paper_portfolio
        return handler(args.root, _input(args), peer_roots=args.peer_root, store=args.store)
    if action == "paper-clearing":
        from ..services.paper_clearing import apply_paper_clearing

        request = _input(args)
        if args.statement_endpoint is not None:
            if args.trusted_venue_key is not None:
                raise ValueError("statement retrieval uses the previously pinned venue key")
            import asyncio

            import aiohttp

            from ..services.paper_clearing import read_reconciliation_candidate

            async def fetch():
                async with aiohttp.ClientSession(trust_env=False) as session:
                    return await read_reconciliation_candidate(args.root, request, session=session,
                        endpoint=args.statement_endpoint, peer_roots=args.peer_root, store=args.store,
                        expected_group_head=args.expected_clearing_head)

            return asyncio.run(fetch())
        key = None
        if args.trusted_venue_key is not None:
            with args.trusted_venue_key.open("rb") as source:
                key = source.read(33)
        return apply_paper_clearing(args.root, request, peer_roots=args.peer_root, store=args.store,
                                    trusted_venue_public_key=key, expected_group_head=args.expected_clearing_head)
    if action == "paper-clearing-plan":
        from ..services.paper_workspace import preview_paper_clearing

        return preview_paper_clearing(args.root, _input(args), peer_roots=args.peer_root, store=args.store)
    if action in ("paper-fx-batch", "paper-fx-plan"):
        from ..services.paper_fx_batch import apply_paper_fx_batch, plan_paper_fx_batch

        handler = apply_paper_fx_batch if action == "paper-fx-batch" else plan_paper_fx_batch
        return handler(args.root, _input(args), peer_roots=args.peer_root, store=args.store)
    if action == "paper-portfolio-enroll":
        from ..services.paper_portfolio_enrollment import enroll_paper_portfolio

        return enroll_paper_portfolio(args.root, _input(args), peer_roots=args.peer_root, store=args.store)
    if action == "paper-portfolio-assess":
        from ..services.paper_workspace import assess_paper_portfolio

        return assess_paper_portfolio(args.root, _input(args), peer_roots=args.peer_root, store=args.store)
    if action in ("paper-history-migrate", "paper-history-storage"):
        from ..services.paper_history_storage import (
            inspect_paper_history_storage,
            migrate_paper_history,
        )

        if action == "paper-history-storage":
            return inspect_paper_history_storage(args.root, args.account_id, store=args.store)
        return migrate_paper_history(args.root, _input(args), store=args.store)
    if action == "paper-account-transfer":
        from ..services.paper_account_transfers import apply_paper_account_transfer

        return apply_paper_account_transfer(args.root, _input(args), store=args.store,
                                           destination_root=args.destination_root, peer_roots=args.peer_root)
    from ..services.portfolio_horizon_review import (
        assess_portfolio_horizons,
        read_portfolio_horizon_review,
    )

    if action == "portfolio-horizon-read":
        return read_portfolio_horizon_review(args.root, args.record_id, store=args.store)
    return assess_portfolio_horizons(args.root, _input(args), store=args.store)


def _add_notification_arguments(actions):
    for action in NOTIFICATION_ACTIONS:
        parser = actions.add_parser(action, help="queue, inspect or explicitly deliver a dated review notification")
        parser.add_argument("root", type=Path)
        if action == "portfolio-notification-read":
            parser.add_argument("notification_id")
        else:
            parser.add_argument("input", type=Path, help="strict declared notification operation JSON")
        parser.add_argument("--store", choices=("demo", "live"), default="demo")
        if action == "portfolio-notification-dispatch":
            parser.add_argument("--endpoint-env", help="name of the environment variable containing the pinned HTTPS URL")
            parser.add_argument("--bearer-env", help="name of an optional environment variable containing the bearer token")


def _environment_value(name):
    if name is None:
        return None
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", name):
        raise ValueError("notification credential option requires an environment variable name")
    value = os.environ.get(name)
    if not value:
        raise ValueError("notification environment variable is missing or empty")
    return value


def _notification_command(args):
    from ..services import portfolio_notifications as notifications

    action = args.workbench_action
    if action == "portfolio-notification-read":
        return notifications.read_portfolio_notification(args.root, args.notification_id, store=args.store)
    request = _strict_offline_json(str(args.input), max_bytes=16384)
    if action == "portfolio-notification-dispatch":
        return notifications.dispatch_portfolio_notification(args.root, request, store=args.store,
            endpoint=_environment_value(args.endpoint_env), bearer_token=_environment_value(args.bearer_env))
    operations = {"portfolio-notification-queue": notifications.enqueue_portfolio_notification,
                  "portfolio-notification-reconcile": notifications.reconcile_portfolio_notification,
                  "portfolio-notification-acknowledge": notifications.acknowledge_portfolio_notification}
    return operations[action](args.root, request, store=args.store)
