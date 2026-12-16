"""Run one prospective daily tick of the frozen dual-venue H2A shadow paper engine."""
from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

from gym.execution.h2a_shadow import run_shadow_tick  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = REPO_ROOT / "data" / "live" / "h2a_shadow.sqlite3"
DEFAULT_REPORT = REPO_ROOT / "evidence" / "h2a-shadow-status.md"
DEFAULT_LOG = REPO_ROOT / "data" / "live" / "h2a_shadow.log"


def _append_log(log_path: Path | None, line: str) -> None:
    if log_path is None:
        return
    log_path.parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(f"{ts} {line}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    try:
        res = run_shadow_tick(args.db, args.report, dry_run=args.dry_run)
        nav_str = ", ".join(f"{k}=${v:,.2f}" for k, v in sorted(res.arm_navs.items()))
        msg = (
            f"bar={res.bar_date_utc} already_recorded={res.already_recorded} dry_run={res.dry_run} "
            f"btc=${res.btc_close:,.2f} ma50=${res.btc_ma50:,.2f} above_ma={res.btc_above_ma50} "
            f"xaut=${res.gld_close:,.2f} [{nav_str}] -> {res.report_path}"
        )
        print(msg)
        _append_log(args.log, "OK " + msg)
        return 0
    except Exception as exc:
        _append_log(args.log, f"ERR {type(exc).__name__}: {exc}")
        raise


if __name__ == "__main__":
    raise SystemExit(main())
