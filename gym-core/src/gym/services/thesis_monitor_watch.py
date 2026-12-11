"""Serial native monitoring with recoverable, immutable local report delivery.

The experiment journal is the source of truth. Report files are deterministic
projections of its committed evaluations, not a second journal or a review.
"""

import json
import os
import sqlite3
import stat
import tempfile
import time
from contextlib import closing
from pathlib import Path

from ..domain.decision_contracts import digest_ref
from ..domain.market_models import fields
from ..domain.model import iso, parse_ts
from . import thesis_lifecycle as lifecycle
from .process_owner import ProcessOwner
from .thesis_lifecycle_state import integer

SCHEMA = "tradinggym-thesis-monitor-watch/1"
REPORT_SCHEMA = "tradinggym-thesis-evaluation-delivery/1"
MAX_REPORT_BYTES = 2 * 1024 * 1024
MAX_HISTORY_BYTES = 64 * 1024 * 1024


def _request(value, store):
    fields(value, "schema policy_id max_evaluations interval_seconds max_cycles")
    if value["schema"] != SCHEMA or store not in ("demo", "live"):
        raise ValueError("unsupported thesis monitor watch request/store")
    digest_ref(value["policy_id"], "policy_id")
    integer(value["max_evaluations"], 1, 32, "monitor evaluation budget")
    integer(value["interval_seconds"], 1, 3600, "monitor interval")
    if value["max_cycles"] is not None:
        integer(value["max_cycles"], 1, 10000, "monitor cycle budget")
    return {"schema": lifecycle.MONITOR_SCHEMA, "policy_id": value["policy_id"],
            "max_evaluations": value["max_evaluations"]}


def _path(value):
    path = Path(value)
    if ".." in path.parts:
        raise ValueError("monitor paths cannot contain parent traversal")
    path = path.absolute()
    for part in (*reversed(path.parents), path):
        try:
            observed = part.lstat()
        except FileNotFoundError:
            continue
        reparse = getattr(observed, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
        if stat.S_ISLNK(observed.st_mode) or reparse:
            raise ValueError("monitor paths cannot traverse links or junctions")
    return path


def _directory(path, *, create=False):
    path = _path(path)
    if create:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = _path(path)
    if not path.is_dir():
        raise ValueError("monitor requires a regular local directory")
    return path


def _history(root, policy_id, store):
    """Verify native history in one bounded read-only snapshot."""
    path = _path(root / "experiments.sqlite3")
    if not path.is_file():
        raise ValueError("monitor requires an existing regular experiment journal")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        triggers = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
        if (conn.execute("PRAGMA user_version").fetchone() != (1,) or tables != {"events"}
                or triggers != {"frozen_event", "retain_event"}
                or conn.execute("PRAGMA quick_check").fetchone() != ("ok",)):
            raise ValueError("unsupported or damaged experiment journal")
        sizes = conn.execute("""SELECT length(CAST(body AS BLOB)) FROM events
            WHERE json_extract(body,'$.store')=? AND json_extract(body,'$.family')=? LIMIT ?""",
            (store, lifecycle.FAMILY, lifecycle.MAX_RECORDS + 1)).fetchall()
        if (len(sizes) > lifecycle.MAX_RECORDS or sum(size for (size,) in sizes) > MAX_HISTORY_BYTES
                or any(size > MAX_REPORT_BYTES for (size,) in sizes)):
            raise ValueError("monitor history exceeds its bounded delivery read scope")
        records = lifecycle._records(conn, store)
        lifecycle._entry(records, policy_id, "POLICY")
        if records and parse_ts(records[-1]["recorded_at"]) > lifecycle.now_utc():
            raise ValueError("native monitor clock cannot precede saved history")
        return [r for r in records if r["record_type"] == "EVALUATION" and r["policy_id"] == policy_id]


def _report(record):
    event = {key: value for key, value in record.items() if key != "seq"}
    body = {"schema": REPORT_SCHEMA, "event_id": event["id"], "policy_id": event["policy_id"],
            "store": event["store"], "event": event, "delivery": "LOCAL_REPORT_FILE",
            "reviewer_authenticated": False, "funded_authority": False, "order_submitted": False,
            "promotion_authority": False, "eligible_for_research_reference": False}
    encoded = (json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                          allow_nan=False) + "\n").encode("utf-8")
    if len(encoded) > MAX_REPORT_BYTES:
        raise ValueError("native evaluation exceeds the local report byte limit")
    return encoded


def _same_report(path, expected):
    path = _path(path)
    try:
        observed = path.lstat()
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(observed.st_mode) or observed.st_size > MAX_REPORT_BYTES:
        raise ValueError("existing delivery must be a bounded regular report file")
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0))
    with os.fdopen(descriptor, "rb") as handle:
        opened = os.fstat(handle.fileno())
        if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino) != (observed.st_dev, observed.st_ino):
            raise ValueError("delivery file changed while opening")
        actual = handle.read(MAX_REPORT_BYTES + 1)
    if actual != expected:
        raise ValueError("evaluation delivery identity already has different or damaged content")
    return True


def _sync_directory(path):
    # Windows does not expose directory fsync through this standard-library API.
    if os.name == "posix":
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0))
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def _publish(directory, record):
    directory = _directory(directory)
    name = f"{record['store']}-{record['policy_id']}-{record['id']}.json"
    destination, encoded = directory / name, _report(record)
    if _same_report(destination, encoded):
        return False
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", prefix=".thesis-report-", dir=directory, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        _directory(directory)
        try:
            # Exclusive publication cannot replace a concurrent or damaged report.
            os.link(temporary, destination)
        except FileExistsError:
            if not _same_report(destination, encoded):
                raise ValueError("concurrent delivery disappeared before verification") from None
            return False
        _sync_directory(directory)
        return True
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _deliver(root, policy_id, store, directory, result, *, recovering=False):
    for record in _history(root, policy_id, store):
        result["delivery_event_id"] = record["id"]
        written = _publish(directory, record)
        result["reports_written"] += int(written)
        result["report_verifications"] += int(not written)
        result["startup_reports_recovered"] += int(recovering and written)
        result["last_delivered_event_id"] = record["id"]
    result["delivery_event_id"] = None
    result["last_delivery_completed_at"] = iso(lifecycle.now_utc())


def _result(policy_id, store):
    return {"schema": SCHEMA, "policy_id": policy_id, "store": store, "state": "STARTING", "exit_code": 2,
            "started_at": iso(lifecycle.now_utc()), "stopped_at": None, "cycles_completed": 0,
            "committed_evaluation_count": 0, "last_tick": None, "last_tick_completed_at": None,
            "reports_written": 0, "report_verifications": 0, "startup_reports_recovered": 0,
            "last_delivered_event_id": None, "delivery_event_id": None, "last_delivery_completed_at": None,
            "interrupted_tick_may_have_committed": False, "phase": "STARTING",
            "ownership_acquired": False, "process_liveness": "UNKNOWN", "delivery": "LOCAL_REPORT_FILES_ONLY",
            "installed_service": False, "funded_authority": False, "order_submitted": False,
            "promotion_authority": False, "reviewer_authenticated": False, "eligible_for_research_reference": False,
            "observation_scope": "This invocation and the existing OS owner lock only; no external host or human delivery proof."}


def _wait(interval, owner, wait):
    remaining = interval
    while remaining:
        if owner.error is not None:
            raise owner.error
        step = min(5, remaining)
        wait(step)
        remaining -= step


def _cycles(root, request, tick_request, evidence_root, directory, store, wait, result, owner):
    while request["max_cycles"] is None or result["cycles_completed"] < request["max_cycles"]:
        result["phase"] = "TICK_PREFLIGHT"
        if owner.error is not None:
            raise owner.error
        _history(root, request["policy_id"], store)
        if owner.error is not None:
            raise owner.error
        result["phase"] = "TICK"
        result["interrupted_tick_may_have_committed"] = True
        tick = lifecycle.thesis_monitor_tick(root, tick_request, evidence_root=evidence_root, store=store)
        result["last_tick"] = tick
        result["cycles_completed"] += 1
        result["committed_evaluation_count"] += tick["processed_count"]
        result["last_tick_completed_at"] = iso(lifecycle.now_utc())
        result["interrupted_tick_may_have_committed"] = False
        result["phase"] = "DELIVERY"
        _deliver(root, request["policy_id"], store, directory, result)
        result["phase"] = "HEARTBEAT"
        if owner.error is not None:
            raise owner.error
        if tick["journal_capacity_remaining"] == 0 and tick["deferred_count"] > 0:
            result.update(state="CAPACITY_EXHAUSTED", exit_code=4)
            return
        if request["max_cycles"] is None or result["cycles_completed"] < request["max_cycles"]:
            result["phase"] = "WAITING"
            _wait(request["interval_seconds"], owner, wait)
    result.update(state="COMPLETED", exit_code=0)


def run_thesis_monitor(root, request, *, delivery_root, evidence_root=None, store="demo", wait=None):
    """Run bounded cycles, or explicit ``max_cycles: null`` until interrupted.

    Only the existing local owner lock and immutable reports are written outside
    native ticks. Delivery failure never rolls back or hides a committed tick.
    The next invocation replays committed evaluations into the same report IDs.
    ``wait`` is an injectable sleeper for deterministic tests, not a clock.
    """
    tick_request = _request(request, store)
    root = _directory(root)
    _path(root / "processes")
    directory = _path(delivery_root)
    if evidence_root is not None:
        evidence_root = _path(evidence_root)
    _history(root, request["policy_id"], store)
    result = _result(request["policy_id"], store)
    try:
        with ProcessOwner(root, "thesis-monitor-" + request["policy_id"], store=store) as owner:
            result["ownership_acquired"] = True
            result["phase"] = "DELIVERY"
            directory = _directory(directory, create=True)
            _deliver(root, request["policy_id"], store, directory, result, recovering=True)
            _cycles(root, request, tick_request, evidence_root, directory, store, wait or time.sleep, result, owner)
    except KeyboardInterrupt:
        result.update(state="STOPPED", exit_code=130)
    except (OSError, ValueError, sqlite3.Error) as error:
        result.update(state="DELIVERY_FAILED" if result["phase"] == "DELIVERY" else "TICK_FAILED",
                      exit_code=3 if result["phase"] == "DELIVERY" else 2, error=str(error)[:1000])
    result["stopped_at"] = iso(lifecycle.now_utc())
    result["process_liveness"] = "STOPPED" if result["ownership_acquired"] else "UNKNOWN"
    return result
