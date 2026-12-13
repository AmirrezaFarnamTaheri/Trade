"""Account workflow, dataset pinning, and raw-archive move CLI commands."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from ..domain.model import iso, now_utc, strict_loads
from .common import open_db, store_root


def raw_move_cmd(args) -> int:
    """Move whole, finished raw/YYYYMMDD day folders to another volume; never today's or a partial move."""
    from ..adapters.store import MarketDB, move_raw_days

    root, target = store_root(args), Path(args.to)
    path = root / "market.db"
    register_archive = getattr(args, "register_archive", False)
    if path.is_file():
        db = MarketDB(path, readonly=not register_archive)
        with closing(db.c):
            if register_archive:
                db.register_archive_root(target)
            days = move_raw_days(root / "raw", target, args.before, db=db)
    elif register_archive:
        raise ValueError("market database required to register an archive")
    else:
        days = move_raw_days(root / "raw", target, args.before)
    print(f"moved {len(days)} day folder(s) to {args.to}")
    return 0


def verify_segments_cmd(args) -> int:
    from ..adapters.store import verify_segments

    db = open_db(args)
    try:
        report = verify_segments(db, [store_root(args) / "raw", *(Path(p) for p in args.archive)])
    finally:
        db.c.close()
    print(json.dumps(report, indent=2))
    return 1 if report["mismatched"] else 0


def pin_l2_dataset_cmd(args) -> int:
    from ..adapters.store import MarketDB
    from ..domain.market_models import instant
    from ..services.l2_replay_inputs import (
        audit_l2_inputs,
        registered_archive_roots,
        validate_dataset_id,
    )

    validate_dataset_id(args.dataset_id)
    root = store_root(args)
    path = root / "market.db"
    if not path.is_file():
        raise ValueError("pinning requires an existing market store")
    db = MarketDB(path, readonly=True)
    with closing(db.c):
        if db.schema_version < 8:
            raise ValueError("pinning requires market schema v8")
        db.c.execute("BEGIN")
        roots = tuple(registered_archive_roots(db, root))
        report = audit_l2_inputs(db, roots, args.symbol, instant(args.start), instant(args.end), args.fidelity,
                                 venue=args.venue)
        if report["verified"]:
            window = report["symbol"], report["start"], report["end_exclusive"], args.venue
            expected_window = db.l2_descriptor(*window)
    if report["verified"]:
        db = MarketDB(path)
        with closing(db.c):
            report["dataset_window"] = db.pin_segments(args.dataset_id, report["manifest"], window=window,
                                                       expected_window=expected_window)
    print(json.dumps(dict(report, dataset_id=args.dataset_id, pinned=report["verified"]), sort_keys=True))
    return 0 if report["verified"] else 3


def account_reconcile_cmd(args) -> int:
    from dataclasses import asdict

    from ..adapters.persistence.financial_store import FinancialStore
    from ..domain.accounting.double_entry_ledger import (
        FinancialEnvironment,
        LedgerScope,
    )

    if bool(args.resolution) != bool(args.trusted_public_key):
        raise ValueError("applying a resolution requires the signed JSON and a separately trusted operator key")
    scope = LedgerScope(FinancialEnvironment(args.environment), args.venue, args.account)
    journal = args.journal
    if journal.is_symlink() or not journal.is_file():
        raise ValueError("reconciliation requires an existing simulated journal")
    snapshot = FinancialStore.scope_snapshot(journal, scope)
    report = {"scope": [args.environment, args.venue, args.account], "funded_authority": False}
    if args.resolution is None:
        report.update(status="VERIFIED_OPEN_BREAKS", breaks=[asdict(row) for row in snapshot.pending_reconciliations])
    else:
        with args.resolution.open("rb") as source:
            envelope = source.read(8193)
        if len(envelope) > 8192:
            raise ValueError("signed reconciliation envelope exceeds 8 KiB")
        with args.trusted_public_key.open("rb") as source:
            public_key = source.read(33)
        receipt = FinancialStore(journal).resolve_reconciliation(
            scope, strict_loads(envelope, "reconciliation resolution"), public_key,
        )
        report.update(status="RESOLUTION_RECORDED", receipt=asdict(receipt))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def account_settlement_buy_cmd(args) -> int:
    from dataclasses import asdict

    from ..adapters.persistence.financial_store import FinancialStore
    from ..domain.accounting.double_entry_ledger import (
        FinancialEnvironment,
        LedgerScope,
    )
    from ..services.trading.settlement_buy import SettlementBuyWorkflow
    from ..services.trading.settlement_buy_requests import (
        decode_market_event,
        decode_queued_buy,
    )
    from ..services.trading.workflow_oms import WorkflowOMS

    journal = args.journal
    if journal.is_symlink() or not journal.is_file():
        raise ValueError("settlement replanning requires an existing simulated journal")
    scope = LedgerScope(FinancialEnvironment(args.environment), args.venue, args.account)
    snapshot = FinancialStore.scope_snapshot(journal, scope)
    path = args.queue or args.book
    with path.open("rb") as source:
        payload = source.read(16_385)
    if len(payload) > 16_384:
        raise ValueError("settlement buy request exceeds 16 KiB")
    request = strict_loads(payload, "settlement buy request")
    workflow = SettlementBuyWorkflow(WorkflowOMS(FinancialStore(journal), scope))
    report = {"schema": "settlement-buy-action/1", "funded_authority": False}
    if args.queue is not None:
        at, plan = decode_queued_buy(request)
        receipt = workflow.queue(plan, snapshot.scope_seq, at=at)
        report.update(status="QUEUED", plan_sha256=plan.sha256, receipt=asdict(receipt))
    else:
        at, instrument, book, template = decode_market_event(scope, request)
        actions = workflow.on_book(instrument, book, template, at=at)
        report.update(status="BOOK_PROCESSED", input_authority="SUPPLIED_BOOK_AND_RULES",
                      actions=[asdict(action) for action in actions])
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def market_paper_terms_cmd(args, *, clock=now_utc) -> int:
    from ..adapters.market_vintages import record_instrument_reality
    from ..adapters.store import MarketDB
    from ..domain.instruments.quanta import AssetScaleSpec
    from ..domain.instruments.reality import InstrumentRealityBundle, PublicSpotPolicy

    def scale(label):
        asset, sep, places = label.partition(":")
        if not sep or not places.isascii() or not places.isdecimal() or len(places) > 2 or int(places) > 18:
            raise ValueError("asset scale must be ASSET:PLACES")
        return AssetScaleSpec(asset, int(places))

    path = args.market_db
    if path.is_symlink() or not path.is_file():
        raise ValueError("paper terms require an existing regular market database")
    if not args.symbol.isascii() or not args.symbol.isalnum() or len(args.symbol) > 32:
        raise ValueError("require a Wallex market symbol")
    if len(args.account_tier) > 80 or len(args.denomination_epoch) > 80:
        raise ValueError("account tier and denomination epoch must be at most 80 characters")
    base, quote = scale(args.base), scale(args.quote)
    if args.symbol.upper() != base.asset + quote.asset:
        raise ValueError("the market symbol must match the declared base and quote")
    with closing(MarketDB(path, publication_writer=True).c) as conn:
        at = clock()
        instrument = f"wallex:{args.symbol.upper()}"
        bundle = InstrumentRealityBundle(
            instrument, args.account_tier, args.market_status, args.denomination_epoch, base, quote,
            at, None, at, "local:paper-term-declaration",
            public_spot_policy=PublicSpotPolicy(args.fee_level, args.fee_mode),
        )
        receipt = record_instrument_reality(conn, bundle)
    print(json.dumps({"instrument_id": instrument, "account_tier": args.account_tier,
                      "known_from": iso(at), "declaration_sha256": receipt, "funded_authority": False}))
    return 0


def account_workflows_cmd(args, *, clock=now_utc) -> int:
    import time

    from ..adapters.persistence.financial_store import FinancialStore
    from ..domain.accounting.double_entry_ledger import (
        FinancialEnvironment,
        LedgerScope,
    )
    from ..domain.strategy import digest
    from ..services._journal_lock import journal_lock
    from ..services.trading.market_workflows import (
        MarketWorkflowRunner,
        committed_arbitrage_unwinder,
        committed_maker_replanner,
    )
    from ..services.trading.scheduler import DEADLINE_TICK_NS
    from ..services.trading.workflow_oms import WorkflowOMS

    for path in (args.journal, args.market_db):
        if path.is_symlink() or not path.is_file():
            raise ValueError("market workflows require existing regular journal and market files")
    if args.journal.samefile(args.market_db):
        raise ValueError("market source and financial journal must be separate")
    scope = LedgerScope(FinancialEnvironment(args.environment), args.venue, args.account)
    leases = {}
    for value in args.exit_lease:
        lot, separator, lease = value.partition("=")
        if not separator or not lot or len(lot) > 128 or not lease or lot in leases:
            raise ValueError("each protective mapping must identify a distinct LOT=LEASE")
        leases[lot] = lease
    scope_id = digest([args.environment, args.venue, args.account])[:24]
    journal = args.journal.resolve()
    with journal_lock(journal.with_suffix(journal.suffix + f".workflows-{scope_id}"), timeout=0):
        if FinancialStore.scope_snapshot(journal, scope).scope_seq == 0:
            raise ValueError("market workflows require a populated simulated account")
        oms = WorkflowOMS(FinancialStore(journal), scope)
        runner = MarketWorkflowRunner(
            oms,
            args.market_db,
            args.account_tier,
            start_at=clock(),
            max_book_age_ms=args.max_book_age_ms,
            exit_leases=leases,
            maker_replanner=committed_maker_replanner(
                oms,
                args.market_db,
                max_book_age_ms=args.max_book_age_ms,
                maker_lease_id=getattr(args, "maker_lease", None),
            ),
            arbitrage_unwinder=committed_arbitrage_unwinder(
                oms,
                args.market_db,
                args.account_tier,
                max_book_age_ms=args.max_book_age_ms,
            ),
        )
        with runner:
            previous, deadline = None, time.monotonic()
            interval = DEADLINE_TICK_NS / 1_000_000_000
            try:
                while True:
                    at = clock()
                    report = runner.poll(at)
                    key = digest([report[field] for field in ("status", "barriers", "buys", "deferred", "sources", "makers", "arbitrage")])
                    if key != previous:
                        previous = key
                        report.update(schema="committed-market-workflows/1", at=iso(at),
                                      publication=iso(report["publication"]), funded_authority=False)
                        print(json.dumps(report, ensure_ascii=False), flush=True)
                    if not args.follow:
                        return 0
                    deadline = max(time.monotonic(), deadline + interval)
                    time.sleep(max(0.0, deadline - time.monotonic()))
            except KeyboardInterrupt:
                return 0


def account_twin_cmd(args) -> int:
    from ..domain.accounting.double_entry_ledger import (
        FinancialEnvironment,
        LedgerScope,
    )
    from ..services.trading.account_twin import (
        AccountDigitalTwin,
        portfolio_risk_report,
        portfolio_valuation_report,
    )
    from ..services.trading.protective_replay import replay_protection

    scope = LedgerScope(FinancialEnvironment(args.environment), args.venue, args.account)
    request = None
    replay = getattr(args, "protective_replay", None)
    portfolio = getattr(args, "portfolio_risk", None)
    request_path = replay or portfolio or args.valuation
    if request_path is not None:
        limit = 1024 * 1024 if replay is not None else 128 * 1024
        with request_path.open("rb") as source:
            request = source.read(limit + 1)
        if len(request) > limit:
            raise ValueError(f"account scenario exceeds {limit // 1024} KiB")
        request = strict_loads(request, "account scenario")
        if not isinstance(request, dict):
            raise ValueError("account scenario must be an object")
    portfolio_valuation = (replay is None and portfolio is None and request is not None
                           and request.get("schema") == "portfolio-valuation/1")
    try:
        if portfolio_valuation:
            report = portfolio_valuation_report(args.journal, scope, request)
        elif portfolio is not None:
            report = portfolio_risk_report(args.journal, scope, request)
        else:
            report = (replay_protection(args.journal, scope, request) if replay is not None
                      else AccountDigitalTwin(args.journal, scope).project(request))
    except sqlite3.Error as error:
        raise ValueError("unable to read a valid simulated financial journal") from error
    print(json.dumps(report, sort_keys=True))
    if portfolio_valuation and report["valuation"]["status"] != "VALUED":
        return 3
    return 0 if report["status"] == "VERIFIED" and (portfolio is None or report["allowed"]) else 3
