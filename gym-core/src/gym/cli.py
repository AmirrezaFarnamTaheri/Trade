"""Lean TradingGYM CLI entrypoint for five-desk operations."""
from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from gym.data.lean_collector import DEFAULT_SYMBOLS, collect_snapshot
from gym.execution.h2a_shadow import run_shadow_tick
from gym.ops.doctor import run_doctor


def _default_repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _build_parser() -> argparse.ArgumentParser:
    root = _default_repo_root()
    default_data = root / "data"
    parser = argparse.ArgumentParser(prog="gymctl", description="TradingGYM five-desk CLI")
    parser.add_argument("--data", type=Path, default=default_data)
    sub = parser.add_subparsers(dest="command", required=True)

    p_collect = sub.add_parser("collect", help="Run one low-footprint L5 + candle snapshot")
    p_collect.add_argument("--db", type=Path, default=None)
    p_collect.add_argument("--dry-run", action="store_true")
    p_collect.add_argument("--symbols", nargs="*", default=list(DEFAULT_SYMBOLS))

    p_shadow = sub.add_parser("shadow", help="Run one daily H2A shadow paper tick")
    p_shadow.add_argument("--db", type=Path, default=None)
    p_shadow.add_argument("--report", type=Path, default=root / "evidence" / "h2a-shadow-status.md")
    p_shadow.add_argument("--dry-run", action="store_true")

    p_doctor = sub.add_parser("doctor", help="Check storage, market DB, quote feed, and shadow state")
    p_doctor.add_argument("--archive", type=Path, default=Path(r"F:\TradeArchive"))
    p_doctor.add_argument("--quick-check", action="store_true")

    p_curate = sub.add_parser("curate", help="Audit raw segment parity against market.db")
    p_curate.add_argument("action", choices=["audit", "status"])
    p_curate.add_argument("--raw", type=Path, default=None)
    p_curate.add_argument("--archive-raw", type=Path, default=Path(r"F:\TradeArchive\raw"))

    p_backup = sub.add_parser("backup", help="Create an encrypted database backup")
    p_backup.add_argument("--source", type=Path, required=True)
    p_backup.add_argument("--dest", type=Path, required=True)
    p_backup.add_argument("--passphrase", required=True)

    p_restore = sub.add_parser("restore-drill", help="Inspect backup ledger integrity")
    p_restore.add_argument("--source", type=Path, required=True)

    p_paper = sub.add_parser("paper", help="Show H2A shadow arm summary")
    p_paper.add_argument("--db", type=Path, default=None)
    return parser


def _live_dir(data_dir: Path) -> Path:
    return data_dir / "live" if (data_dir / "live").exists() else data_dir


def _run_paper_status(db_path: Path) -> dict:
    if not db_path.exists():
        return {"exists": False, "db": str(db_path), "arms": []}
    with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)) as con:
        rows = con.execute(
            "SELECT arm_id, MAX(bar_date_utc), COUNT(*) FROM shadow_decisions GROUP BY arm_id ORDER BY arm_id",
        ).fetchall()
    return {"exists": True, "db": str(db_path), "arms": [{"arm": r[0], "latest": r[1], "bars": r[2]} for r in rows]}


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    live = _live_dir(args.data)

    if args.command == "collect":
        db = args.db or (live / "lean_market.sqlite3")
        print(json.dumps(collect_snapshot(db, tuple(args.symbols), dry_run=args.dry_run)))
        return 0
    if args.command == "shadow":
        db = args.db or (live / "h2a_shadow.sqlite3")
        res = run_shadow_tick(db, args.report, dry_run=args.dry_run)
        print(json.dumps({"bar_date": res.bar_date, "already_recorded": res.already_recorded, "arm_navs": res.arm_navs}))
        return 0
    if args.command == "doctor":
        print(json.dumps(run_doctor(args.data, args.archive, quick_check=args.quick_check)))
        return 0
    if args.command == "curate":
        from gym.adapters.segments import verify_segments
        from gym.adapters.store import MarketDB

        raw_dir = args.raw or (live / "raw")
        dirs = [d for d in (raw_dir, args.archive_raw) if d.exists()]
        db = MarketDB(live / "market.db", readonly=True, history=False)
        try:
            summary = verify_segments(db, dirs)
        finally:
            db.c.close()
        print(json.dumps(summary))
        return 0
    if args.command == "backup":
        from gym.services.encrypted_backup import create_backup

        result = create_backup(args.source, args.dest, args.passphrase)
        print(json.dumps(result, default=str))
        return 0
    if args.command == "restore-drill":
        from gym.services.restore_gate import inspect_ledger

        print(json.dumps(inspect_ledger(args.source), default=str))
        return 0
    if args.command == "paper":
        print(json.dumps(_run_paper_status(args.db or (live / "h2a_shadow.sqlite3"))))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
