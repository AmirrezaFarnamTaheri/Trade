"""Maintenance command implementations; invocation stays in gym.cli."""
from __future__ import annotations

import json
import sqlite3
import sys
from contextlib import closing
from datetime import UTC
from pathlib import Path

from ..domain.model import iso, now_utc, parse_ts, strict_loads
from .common import (
    open_db,
    store_root,
)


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


def market_paper_terms_cmd(args) -> int:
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
        at = now_utc()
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


def account_workflows_cmd(args) -> int:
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
            start_at=now_utc(),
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
        previous, deadline = None, time.monotonic()
        interval = DEADLINE_TICK_NS / 1_000_000_000
        try:
            while True:
                at = now_utc()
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
    from ..services.trading.account_twin import AccountDigitalTwin
    from ..services.trading.protective_replay import replay_protection

    scope = LedgerScope(FinancialEnvironment(args.environment), args.venue, args.account)
    request = None
    replay = getattr(args, "protective_replay", None)
    request_path = replay or args.valuation
    if request_path is not None:
        limit = 1024 * 1024 if replay is not None else 128 * 1024
        with request_path.open("rb") as source:
            request = source.read(limit + 1)
        if len(request) > limit:
            raise ValueError(f"account scenario exceeds {limit // 1024} KiB")
        request = strict_loads(request, "account scenario")
        if not isinstance(request, dict):
            raise ValueError("account scenario must be an object")
    try:
        report = (replay_protection(args.journal, scope, request) if replay is not None
                  else AccountDigitalTwin(args.journal, scope).project(request))
    except sqlite3.Error as error:
        raise ValueError("unable to read a valid simulated financial journal") from error
    print(json.dumps(report, sort_keys=True))
    return 0 if report["status"] == "VERIFIED" else 3


def _research_passphrase(args, prompt):
    import getpass
    if getattr(args, "stored_passphrase", False):
        from ..adapters.secret_store import load_backup_passphrase
        return load_backup_passphrase()
    if not sys.stdin.isatty():
        raise ValueError("needs an interactive console or --stored-passphrase")
    return getpass.getpass(prompt)


def backup_research_cmd(args) -> int:
    """Encrypted research-store snapshot plus new raw segments; never prints the passphrase."""
    from ..services.research_backup import backup_research
    phrase = _research_passphrase(args, "Research backup passphrase: ")
    try:
        report = backup_research(store_root(args), Path(args.destination), passphrase=phrase, keep=args.keep,
                                 allow_same_device=args.allow_same_device)
    finally:
        del phrase
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["segments_refused"] else 0


def research_restore_drill_cmd(args) -> int:
    from ..services.research_backup import drill
    phrase = _research_passphrase(args, "Research backup passphrase: ")
    try:
        report = drill(Path(args.destination), passphrase=phrase, segment_sample=args.segments,
                       expected_manifest_sha256=args.expect_manifest_sha256, snapshot_id=args.snapshot)
    finally:
        del phrase
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def restore_research_cmd(args) -> int:
    from ..services.research_backup import restore_research
    phrase = _research_passphrase(args, "Research backup passphrase: ")
    try:
        report = restore_research(Path(args.destination), Path(args.to), passphrase=phrase,
                                  expected_manifest_sha256=args.expect_manifest_sha256, snapshot_id=args.snapshot)
    finally:
        del phrase
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def release_cmd(args) -> int:
    """Executor update signing: keygen and sign prompt for the key passphrase; verify needs none."""
    import getpass

    from ..services import release_signing
    if args.cmd == "release-verify":
        signature = Path(args.signature) if args.signature else Path(args.manifest + ".sig")
        ok = release_signing.verify(Path(args.manifest), signature, Path(args.public_key))
        print("VALID" if ok else "INVALID")
        return 0 if ok else 1
    if not sys.stdin.isatty():
        raise ValueError(f"{args.cmd} requires an interactive console for the signing-key passphrase")
    phrase = getpass.getpass("Signing-key passphrase: ")
    try:
        if args.cmd == "release-keygen":
            if getpass.getpass("Repeat passphrase: ") != phrase:
                raise ValueError("passphrases differ")
            public = release_signing.keygen(Path(args.private), Path(args.public), phrase)
            print(json.dumps({"public_key": args.public, **public}, indent=2))
        else:
            print(release_signing.sign(Path(args.manifest), Path(args.key), phrase))
    finally:
        del phrase
    return 0


def drift_cmd(args) -> int:
    """Population-stability drift for one market; read-only."""
    from datetime import timedelta

    from ..adapters.store import MarketDB
    from ..services.data_portal import DataPortal
    from ..services.drift import drift

    symbol = args.symbol.upper()
    db = MarketDB(store_root(args) / "market.db", readonly=True)
    try:
        if args.to:
            end = parse_ts(args.to)
        else:
            newest = db.c.execute("SELECT max(ts_avail) FROM book_top WHERE instrument_id=?", (f"wallex:{symbol}",)).fetchone()[0]
            if newest is None:
                raise ValueError(f"no {symbol} quotes stored")
            end = parse_ts(newest) + timedelta(seconds=1)
        middle = end - timedelta(hours=args.recent_hours)
        report = drift(DataPortal(db), symbol, (middle - timedelta(days=args.reference_days), middle), (middle, end))
    finally:
        db.c.close()
    print(json.dumps(report, indent=2))
    return 0


def recover_segments_cmd(args) -> int:
    """Register crash tails in the manifest; files are never modified. Dry run unless --apply."""
    from ..adapters.store import MarketDB, recover_segments

    root = store_root(args)
    db = MarketDB(root / "market.db")
    try:
        rows = recover_segments(db, root / "raw", now_utc(), apply=args.apply)
    finally:
        db.c.close()
    print(json.dumps({"applied": args.apply, "segments": rows}, indent=2))
    return 0


def arm_policy_cmd(args) -> int:
    """Owner policy options live in contracts/arm-policy/; `set` copies one, validated, into the data root."""
    import hashlib

    from ..services.arm_preflight import POLICY, validate_policy
    options = Path(__file__).resolve().parents[4] / "contracts" / "arm-policy"
    names = sorted(p.stem for p in options.glob("*.json"))
    if args.action == "list":
        for name in names:
            policy = json.loads((options / f"{name}.json").read_text("utf-8"))
            print(f"{name:<11} loss cap {policy['loss_cap_quote']} {policy['quote_asset']}, orders up to "
                  f"{policy['max_order_quote']}, {policy['max_orders_per_day']}/day, kill at {policy['kill']['max_loss_quote']}, "
                  f"expires in {policy['expires_days']} days")
        current = store_root(args) / POLICY
        print(f"\nactive: {current if current.is_file() else 'none'}")
        return 0
    if args.option not in names:
        raise ValueError(f"choose one of: {', '.join(names)}")
    raw = (options / f"{args.option}.json").read_bytes()
    problems = validate_policy(json.loads(raw))
    if problems:
        raise ValueError("; ".join(problems))
    if args.action == "show":
        print(raw.decode("utf-8"))
        return 0
    target = store_root(args) / POLICY
    target.write_bytes(raw)
    print(f"installed {args.option} as {target} (sha256 {hashlib.sha256(raw).hexdigest()[:16]}). "
          "This records your limits only: nothing is armed, and arm-preflight still lists every other gate.")
    return 0


def arm_preflight_cmd(args) -> int:
    """Checklist only; exit 0 when READY, 1 when BLOCKED. Never arms."""
    from ..services.arm_preflight import preflight
    report = preflight(store_root(args), now_utc())
    for item in report["items"]:
        print(f"{'ok ' if item['ok'] else 'NO '} {item['item']:<26} {item['detail']}")
    print()
    print(f"{report['state']}: {report['note']}")
    return 0 if report["state"] == "READY" else 1


def doctor_cmd(args) -> int:
    """Run every local verifier read-only; exit 1 when any check fails."""
    from ..services.doctor import diagnose

    report = diagnose(store_root(args), now_utc(), full=args.full, archives=[Path(p) for p in args.archive],
                      quick=args.quick)
    if args.notify or args.webhook:
        from ..services.alerts import notify
        report["notification"] = notify(report, store_root(args), webhook_url=args.webhook, use_toast=args.notify)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for c in report["checks"]:
            print(f"{c['status']:<4}  {c['check']:<18} {c['detail']}")
        print()
        print(f"{report['status']}: {report['root']}")
    return 1 if report["status"] == "FAIL" else 0


def compact_cmd(args) -> int:
    from ..adapters.store import compact_quotes

    db = open_db(args)
    try:
        before = parse_ts(args.before)
        removed = compact_quotes(db, before, args.bucket, now_utc())
        if args.vacuum:
            db.c.execute("VACUUM")
    finally:
        db.c.close()
    print(f"removed {removed} quote rows before {args.before} (kept the last per market and {args.bucket})")
    return 0


def backup_once_cmd(args) -> int:
    """Manual offline encrypted backup to a pre-existing independent volume.

    No passphrase in arguments, environment variables or command history.
    This is NOT scheduled remote backup, does not provision venue credentials,
    and cannot establish that another machine holds an archive.
    """
    import getpass

    from ..services.backup_rotation import backup_once

    if getattr(args, "stored_passphrase", False):
        from ..adapters.secret_store import load_backup_passphrase
        phrase = load_backup_passphrase()
    elif not sys.stdin.isatty():
        raise ValueError("backup-once requires an interactive protected console or --stored-passphrase")
    else:
        phrase = getpass.getpass("Offline ledger recovery passphrase (not a venue API key): ")
    try:
        report = backup_once(args.ledger, args.destination,
                             passphrase=phrase, keep=args.keep)
    finally:
        del phrase
    _backup_receipt(args, "BACKUP", report)
    # Never output a recovery passphrase, access token, or private API key.
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def restore_backup_cmd(args) -> int:
    """Restore an encrypted offline backup into a new ledger file (isolated restore).

    Passphrase only from an interactive console. Never overwrites; restored ledger
    is DISARMED evidence until the Executor reconciles it.
    """
    import getpass

    from ..services.encrypted_backup import restore_backup

    if not sys.stdin.isatty():
        raise ValueError("restore-backup requires an interactive protected console")
    phrase = getpass.getpass("Offline ledger recovery passphrase: ")
    try:
        report = restore_backup(args.bundle, args.destination, passphrase=phrase)
    finally:
        del phrase
    import platform
    from datetime import datetime
    report |= {"restored_at": iso(datetime.now(UTC)), "host": platform.node(), "mode_after": "DISARMED"}
    _backup_receipt(args, "RESTORE", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def restore_drill_cmd(args) -> int:
    """Prove the newest bundle restores: decrypt and verify into a temporary ledger, then remove it."""
    import getpass
    import tempfile

    from ..services.encrypted_backup import restore_backup

    bundles = sorted(Path(args.folder).glob("*.tgbak"), key=lambda p: p.stat().st_mtime)
    if not bundles:
        raise ValueError(f"no .tgbak bundles in {args.folder}")
    if args.stored_passphrase:
        from ..adapters.secret_store import load_backup_passphrase
        phrase = load_backup_passphrase()
    elif not sys.stdin.isatty():
        raise ValueError("restore-drill requires an interactive console or --stored-passphrase")
    else:
        phrase = getpass.getpass("Offline ledger recovery passphrase: ")
    with tempfile.TemporaryDirectory(prefix="gym-restore-drill-") as scratch:
        try:
            report = restore_backup(bundles[-1], Path(scratch) / "ledger.db", passphrase=phrase)
        finally:
            del phrase
        from ..services.ledger_anchors import verify
        report["anchors_checked"] = verify(Path(args.folder), Path(scratch) / "ledger.db")["anchors"]
    report |= {"bundle": str(bundles[-1]), "drill": True, "restored_copy": "deleted"}
    _backup_receipt(args, "RESTORE", report)  # a drill is a verified restore; the copy is gone
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return 0


def _backup_receipt(args, kind, report):
    from ..services.backup_status import record
    try:
        record(store_root(args), kind, report)
        report["status_recorded"] = True
    except (ValueError, OSError, sqlite3.Error, KeyError, AttributeError):
        # A display receipt failure cannot undo the completed encrypted backup/restore.
        report["status_recorded"] = False
        report["status_error"] = "Operation completed; local display receipt unavailable. Do not repeat the operation automatically."


def update_check_cmd(args) -> int:
    """Admission check before an Executor update; exit 2 with the reason when unsafe."""
    from ..services.restore_gate import RestoreUnsafe, inspect_ledger
    from ..services.update_gate import assess_update

    try:
        ledger = inspect_ledger(args.ledger)
    except RestoreUnsafe as e:
        ledger = {"error": str(e)}
    report = assess_update(open_positions=args.open_positions, unknown_orders=args.unknown_orders,
                           alternative_protection=args.alternative_protection,
                           accepted_outage=args.accepted_outage,
                           ledger_integrity_ok="error" not in ledger)
    print(json.dumps(report | {"ledger": ledger}, ensure_ascii=False, indent=2))
    return 0


def verify_backup_manifest_cmd(args) -> int:
    """Verify ciphertext against an *independently pinned* public key.

    The public key is NOT fetched from the backup, manifest or network.
    This operation does not restore a ledger or establish off-machine custody.
    """
    from ..services import backup_manifest

    def read_regular(path_str: str, limit: int, label: str, exact: int | None = None) -> bytes:
        source = Path(path_str)
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"{label} must be a regular unsymlinked file")
        if not 1 <= source.stat().st_size <= limit:
            raise ValueError(f"{label} exceeds size limit")
        # These bounded inputs are signatures and public metadata, never
        # private signing keys or recovery passphrases.
        raw = source.read_bytes()
        if len(raw) > limit or (exact is not None and len(raw) != exact):
            raise ValueError(f"{label} has an invalid length")
        return raw

    manifest = read_regular(args.manifest, 4096, "manifest")
    signature = read_regular(args.signature, 64, "signature", 64)
    public_key = read_regular(args.pinned_public_key, 32, "pinned public key", 32)
    report = backup_manifest.verify_signed_backup(
        Path(args.bundle), manifest_bytes=manifest, signature=signature,
        trusted_public_key=public_key,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def timeline_cmd(args) -> int:
    """Newest-first operator activity; read-only."""
    import json

    from ..services.operator_timeline import timeline
    report = timeline(store_root(args), limit=args.limit, sources=set(args.source) if args.source else None)
    if args.json:
        print(json.dumps(report, indent=2))
        return 0
    for event in report["events"]:
        print(f"{event['at'][:19]}  {event['source']:<20} {event['kind']:<22} {event['summary']}")
    print("sources:", ", ".join(f"{k}={v}" for k, v in report["sources"].items()))
    return 0


def actions_cmd(args) -> int:
    """The research action table: CLI and browser availability."""
    import json

    from ..services.research_actions import action_catalog
    catalog = action_catalog()
    if args.json:
        print(json.dumps(catalog, indent=2))
        return 0
    for row in catalog:
        print(f"{row['action']:<28} {'cli+browser' if row['browser'] else 'cli only':<12} {row['browser_note'] or ''}")
    return 0


def paper_sweep_cmd(args) -> int:
    """Bulk paper sweep with compact rows; any row reproduces in full with `gymctl paper`."""
    from decimal import Decimal

    from ..domain.market_models import decimal
    from ..services.paper_sweep import RESOLUTIONS, sweep

    start, end = parse_ts(args.start), parse_ts(args.end)
    root = store_root(args)
    out = Path(args.out) if args.out else root / "sweeps" / f"{iso(start)[:16].replace(':', '')}_{iso(end)[:16].replace(':', '')}.sqlite3"
    if args.report:
        return _sweep_report(out)
    split = lambda text: tuple(x.strip() for x in text.split(",") if x.strip()) if text else None
    summary = sweep(root, out, start, end, symbols=split(args.symbols), resolutions=split(args.res) or RESOLUTIONS,
                    strategies=split(args.strategies), workers=args.workers, fee=Decimal(args.fee),
                    participation=None if args.participation == "legacy" else decimal(args.participation, "participation", positive=True),
                    progress=lambda line: print(line, flush=True))
    print(f"{summary['runs']} runs ({summary['ok']} completed) over {summary['markets']} markets in "
          f"{summary['seconds'] / 60:.1f} min -> {summary['output']}")
    return _sweep_report(out)


def _print_league(conn, top: int = 12) -> None:
    from ..services.paper_sweep import league
    rows = [{"symbol": s, "resolution": r, "strategy": g, "net": n, "hold": h, "trades": t or 0}
            for s, r, g, n, h, t in conn.execute(
                "SELECT symbol, resolution, strategy, CAST(net_usdt_eq AS REAL), CAST(hold_net_usdt_eq AS REAL), "
                "fills FROM runs WHERE status='OK' AND net_usdt_eq IS NOT NULL AND hold_net_usdt_eq IS NOT NULL")]
    cells = league(rows)
    print(f"\nleague: markets where trading beat both holding the coin and zero USDT-equivalent return; {len(cells)} cells, "
          "q = Benjamini-Hochberg over all cells; markets co-move, so q ranks rather than proves")
    for c in cells[:top]:
        median = "n/a" if c["median_excess"] is None else f"{c['median_excess']:+9.2f}"
        print(f"  {c['strategy']:<22} {c['resolution']:<6} won {c['wins']:>3} lost {c['losses']:>3} tie {c['ties']:>3} "
              f"idle {c['abstained']:>3}  median excess {median}  p {c['p']:.3f}  q {c['q']:.3f}")


def _sweep_report(out: Path) -> int:
    conn = sqlite3.connect(f"file:{out.as_posix()}?mode=ro", uri=True)
    try:
        total, ok = conn.execute("SELECT count(*), sum(status='OK') FROM runs").fetchone()
        print(f"\n{out}: {total} runs, {ok} completed")
        settings = conn.execute("SELECT value FROM sweep WHERE key='meta'").fetchone()
        if settings:
            participation = json.loads(settings[0]).get("max_participation")
            print(f"  displayed-size participation: {participation or 'uncapped (legacy)'}")
        for status, n in conn.execute("SELECT status, count(*) FROM runs GROUP BY status"):
            print(f"  {status:<9} {n}")
        query = ("SELECT symbol, resolution, strategy, CAST(net_usdt_eq AS REAL) AS eq, CAST(hold_net_usdt_eq AS REAL), "
                 "fills, closed_trades, max_drawdown_pct FROM runs WHERE status='OK' AND net_usdt_eq IS NOT NULL ")
        positive = conn.execute("SELECT count(*) FROM runs WHERE status='OK' AND CAST(net_usdt_eq AS REAL) > 0").fetchone()[0]
        beat = conn.execute("SELECT count(*) FROM runs WHERE status='OK' AND CAST(net_usdt_eq AS REAL) > "
                            "CAST(hold_net_usdt_eq AS REAL)").fetchone()[0]
        print(f"  positive net (USDT-eq): {positive}; beat hold-the-base: {beat}")
        for title, order in (("best", "DESC"), ("worst", "ASC")):
            print(f"\n{title} 10 by USDT-equivalent net:")
            for row in conn.execute(query + f"ORDER BY eq {order} LIMIT 10"):
                hold = "n/a" if row[4] is None else f"{row[4]:.2f}"
                trades = "n/a" if row[6] is None else str(row[6])
                drawdown = "n/a" if row[7] is None else f"{row[7]:.2f}%"
                print(f"  {row[0]:<12} {row[1]:<7} {row[2]:<22} net {row[3]:>9.2f}  hold {hold:>9}  "
                      f"fills {row[5]:>4}  trades {trades:>3}  maxDD {drawdown:>7}")
        _print_league(conn)
        print("\nPAPER ONLY. Every configuration is a recorded trial; a best row out of thousands is expected luck.")
    finally:
        conn.close()
    return 0

