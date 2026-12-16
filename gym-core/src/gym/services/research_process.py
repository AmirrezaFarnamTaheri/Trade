"""Bounded local paper calculations in a disposable process; no arbitrary commands."""
import asyncio
import json
import math
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

from ..adapters.run_store import load_verified_run, run_path
from ..adapters.sqlite_access import open_readonly_sqlite
from ..adapters.wallex_account_read import ReadUncertain, parse_account_json
from ..domain.market_models import fields
from ..domain.model import iso, now_utc, parse_ts
from .research_worker_limits import (
    MULTICURRENCY_WORKER_SECONDS,
    join_windows_job,
    limit_posix_worker,
    windows_job,
)

HEAVY_ACTIONS = frozenset((
    "paper-workspace", "l2-replay-inputs", "l2-depth-replay", "l2-queue-replay",
    "premium-research", "lead-lag-research", "twap-preview", "stop-preview",
    "credit-packages", "credit-replay", "execution-choice-preview",
    "adaptive-twap-preview", "postfill-check", "shadow-drift-screen",
    "prospective-evaluate", "prospective-assess-multiplicity", "experiment-scorecard", "fractional-sizing",
    "prospective-release-draft", "verify-prospective-release",
    "campaign-status", "tick", "job-catch-up", "experiment-run",
    "walk-forward", "execution-calibration", "robustness", "strategy-audit",
    "return-bootstrap", "replay-checkpoint", "replay-resume", "final-run",
    "comparison", "validation", "margin-markets", "margin-preview",
    "margin-replay", "margin-pairs-replay", "combine-oos",
    "strategy-retirement-screen", "portfolio-replay", "reference-decision-audit",
    "execution-model-calibrate",
))

DEADLINE_SECONDS = 120
MAX_DEADLINE_SECONDS = 600
# 500 markets and 200,000 observations replayed in 79.8 s; about 0.4 ms per observation.
SECONDS_PER_OBSERVATION = 0.0004
DEADLINE_HEADROOM = 2.5
DEADLINE_WARN = 0.75  # a run above this share of its deadline is one data-growth step from failing
MAX_OUTPUT = 2 * 1024 * 1024
MAX_STDERR = 8192
AUTONOMOUS_RESUME = "internal-autonomous-paper-resume"
CONTROLLER_CYCLE = "internal-paper-controller-cycle"
NATIVE_PRODUCER = "internal-paper-native-producer"
_WORKER_ACTIONS = HEAVY_ACTIONS | {AUTONOMOUS_RESUME, CONTROLLER_CYCLE, NATIVE_PRODUCER}


def _sanitize_stderr_tail(raw: bytes) -> str:
    text = raw[-MAX_STDERR:].decode("utf-8", errors="replace").strip()
    collapsed = " ".join(text.split())
    return collapsed[-400:] if len(collapsed) > 400 else collapsed


async def _read_bounded_stderr(stream) -> bytes:
    buf = bytearray()
    if stream is None:
        return b""
    while chunk := await stream.read(4096):
        buf.extend(chunk)
        if len(buf) > MAX_STDERR:
            del buf[:-MAX_STDERR]
    return bytes(buf)


class ResearchProcessFailure(RuntimeError):
    def __init__(self, reason, *, terminated, status=503, exit_code=None, stderr_tail=""):
        """Capture whether a failed supervised calculation may have committed."""
        self.status = status
        self.exit_code = exit_code
        self.stderr_tail = stderr_tail
        self.report = {"error": reason, "process_terminated": terminated,
                       "result_delivered": False, "operation_may_have_committed": True,
                       "automatic_retry_allowed": False}
        if exit_code is not None:
            self.report["exit_code"] = exit_code
        super().__init__(reason)


def work_estimate(root, value) -> int | None:
    """Stored quotes a request will replay (capped), from its symbols and window; None when it names neither."""
    if not isinstance(value, dict):
        return None
    symbols = value.get("symbols") or ([value["symbol"]] if isinstance(value.get("symbol"), str) else None)
    start, end = value.get("from"), value.get("to")
    venue = value.get("venue", "wallex")
    if not (isinstance(symbols, list) and 0 < len(symbols) <= 2000 and all(isinstance(s, str) for s in symbols)
            and isinstance(start, str) and isinstance(end, str) and isinstance(venue, str) and len(venue) <= 32):
        return None
    path = Path(root) / "market.db"
    if not path.is_file():
        return None
    try:
        conn = open_readonly_sqlite(path)
        try:
            marks = ",".join("?" for _ in symbols)
            return conn.execute(f"SELECT count(*) FROM (SELECT 1 FROM book_top WHERE instrument_id IN ({marks}) "
                                "AND ts_avail>=? AND ts_avail<? LIMIT 5000000)",
                                (*(f"{venue}:{s}" for s in symbols), start, end)).fetchone()[0]
        finally:
            conn.close()
    except sqlite3.Error:
        return None


def deadline_for(observations: int | None) -> float:
    """The deadline scales with the work, with headroom, between the old constant and a stated maximum."""
    if not observations:
        return DEADLINE_SECONDS
    return float(min(MAX_DEADLINE_SECONDS,
                     max(DEADLINE_SECONDS, observations * SECONDS_PER_OBSERVATION * DEADLINE_HEADROOM)))


def _tick_deadline(root, at):
    path = Path(root) / "research.sqlite3"
    if not path.is_file():
        return MAX_DEADLINE_SECONDS
    cutoff = iso(parse_ts(at) if at is not None else now_utc())
    try:
        with closing(open_readonly_sqlite(path)) as db:
            mixed = db.execute("SELECT 1 FROM jobs WHERE enabled=1 AND next_at<=? "
                               "AND json_type(body,'$.cash_by_currency')='object' LIMIT 1", (cutoff,)).fetchone()
    except sqlite3.Error:
        return MAX_DEADLINE_SECONDS
    return MULTICURRENCY_WORKER_SECONDS if mixed else MAX_DEADLINE_SECONDS


def _long_portfolio_request(root, action, value, store):
    if type(value) is not dict:
        return False
    if action == "portfolio-replay":
        return type(value.get("cash_by_currency")) is dict
    root = Path(root)
    try:
        if action == "replay-checkpoint":
            run_id = value.get("run_id")
            if run_path(root / "runs", run_id).exists():
                return False
        elif action == "replay-resume" and type(value.get("checkpoint_id")) is str and len(value["checkpoint_id"]) == 64:
            with closing(open_readonly_sqlite(root / "experiments.sqlite3", timeout=5)) as db:
                row = db.execute("SELECT json_extract(body,'$.run_id') FROM events WHERE id=? "
                                 "AND kind='PORTFOLIO_CHECKPOINT' AND json_extract(body,'$.store')=?",
                                 (value["checkpoint_id"], store)).fetchone()
            if not row:
                return False
            run_id = row[0]
        else:
            return False
        run = load_verified_run(root / "runs" / "portfolios", run_id, store=store)
        return type(run["inputs"].get("cash_by_currency")) is dict
    except (ValueError, OSError, sqlite3.Error, TypeError):
        # Let the worker report the actual validation failure under the ordinary bound.
        return False


def _checked_result(raw):
    """Return the worker result or raise the failure its reply describes."""
    try:
        reply = parse_account_json(raw)
    except ReadUncertain:
        raise ResearchProcessFailure("invalid paper worker response; inspect saved state", terminated=True) from None
    if type(reply) is not dict or set(reply) not in ({"result"}, {"error", "kind"}):
        raise ResearchProcessFailure("invalid paper worker response; inspect saved state", terminated=True)
    if "error" in reply:
        if reply["kind"] not in ("VALIDATION", "DELIVERY", "STORE") or type(reply["error"]) is not str or len(reply["error"]) > 1000:
            raise ResearchProcessFailure("invalid paper worker response; inspect saved state", terminated=True)
        if reply["kind"] == "VALIDATION":
            raise ResearchProcessFailure(reply["error"], terminated=True, status=400)
        raise ResearchProcessFailure("paper result exceeds delivery bound; inspect saved state" if reply["kind"] == "DELIVERY"
                                     else "paper store unavailable; inspect saved state", terminated=True,
                                     status=413 if reply["kind"] == "DELIVERY" else 503)
    return reply["result"]


async def calculate(root, action, value=None, *, store="live", at=None, timeout_seconds=None, background=False):
    """Execute an allowlisted bounded research request in an isolated child."""
    if action not in _WORKER_ACTIONS or store not in ("live", "demo"):
        raise ValueError("unsupported supervised paper calculation")
    mixed_portfolio = (action in ("portfolio-replay", "replay-checkpoint", "replay-resume")
                       and await asyncio.to_thread(_long_portfolio_request, root, action, value, store))
    maximum = (await asyncio.to_thread(_tick_deadline, root, at) if action == "tick"
               else MULTICURRENCY_WORKER_SECONDS if mixed_portfolio else MAX_DEADLINE_SECONDS)
    if timeout_seconds is None:
        # Whole-universe portfolios may omit symbols, so the symbol-based estimate can't size their deadline.
        timeout_seconds = (maximum if action == "tick" or mixed_portfolio
                           else deadline_for(await asyncio.to_thread(work_estimate, root, value)))
    if at is not None and action != "tick":
        raise ValueError("only scheduled ticks accept an explicit clock")
    if type(timeout_seconds) not in (int, float) or not math.isfinite(timeout_seconds) or not 0 < timeout_seconds <= maximum:
        raise ValueError("invalid calculation deadline")
    payload = json.dumps({"root": str(Path(root).resolve()), "action": action, "value": value,
                          "store": store, "at": at}, allow_nan=False).encode()
    if len(payload) > 70 * 1024:
        raise ValueError("supervised research input exceeds limit")
    process, terminated, temporary, job = None, False, None, None
    started = time.monotonic()
    try:
        temporary = tempfile.TemporaryDirectory(prefix="tradinggym-research-")
        environment = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "WINDIR", "SYSTEMDRIVE")}
        environment.update(TEMP=temporary.name, TMP=temporary.name)
        if os.environ.get("GYM_RUST_KERNEL") == "1":
            environment["GYM_RUST_KERNEL"] = "1"
        worker_args = ()
        if background:
            if os.name == "nt":
                candidate = windows_job()
                worker_args = ("--background-job", candidate.__enter__())
                job = candidate
            else:
                worker_args = ("--background",)
        async with asyncio.timeout(timeout_seconds):
            process = await asyncio.create_subprocess_exec(
                sys.executable, "-I", "-B", "-m", "gym.services.research_process",
                *worker_args,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                env=environment,
                **({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}))
            process.stdin.write(payload)
            await process.stdin.drain()
            process.stdin.close()
            stderr_task = asyncio.create_task(_read_bounded_stderr(process.stderr))
            raw = bytearray()
            try:
                while chunk := await process.stdout.read(16384):
                    if len(raw) + len(chunk) > MAX_OUTPUT + 4096:
                        raise ResearchProcessFailure("paper result exceeds delivery bound; inspect saved state", terminated=False, status=413)
                    raw.extend(chunk)
                stderr_raw = await stderr_task
            except BaseException:
                stderr_task.cancel()
                raise
            code = await process.wait()
            terminated = True
            stderr_tail = _sanitize_stderr_tail(stderr_raw)
            if code != 0:
                from .event_log import log
                log.warning("research_worker_nonzero_exit", extra={"fields": {"action": action, "exit_code": code, "stderr_tail": stderr_tail}})
                raise ResearchProcessFailure(
                    "paper worker exited without a verified result; inspect saved state",
                    terminated=True, exit_code=code, stderr_tail=stderr_tail,
                )
            result = _checked_result(raw)
            _timing(action, started, timeout_seconds, "completed")
            return result
    except TimeoutError:
        _timing(action, started, timeout_seconds, "deadline_exceeded")
        raise ResearchProcessFailure("paper calculation deadline exceeded; inspect saved state before retry", terminated=True, status=504) from None
    except OSError:
        raise ResearchProcessFailure("paper worker unavailable", terminated=process is None) from None
    finally:
        if job is not None:
            job.__exit__(None, None, None)
        if process is not None and not terminated:
            if process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
            # Wait for the exact child to exit before releasing the caller's lock.
            await asyncio.wait_for(process.wait(), 5)
        if temporary is not None:
            temporary.cleanup()


def _timing(action, started, deadline, outcome):
    """Deadline use per worker run in the event log, so a limit that is getting close shows before it fails."""
    from .event_log import event, log
    seconds = time.monotonic() - started
    share = seconds / deadline
    event("research_worker", action=action, outcome=outcome, seconds=round(seconds, 2),
          deadline_seconds=deadline, deadline_used=round(share, 3))
    if share > DEADLINE_WARN:
        log.warning("research_worker_near_deadline", extra={"fields": {"action": action, "deadline_used": round(share, 3)}})


def main():
    """Validate worker input and return a bounded single JSON result or error."""
    match sys.argv[1:]:
        case ["--background-job", name] if os.name == "nt":
            join_windows_job(name)
        case ["--background"] if os.name == "posix":
            limit_posix_worker()
        case []:
            pass
        case _:
            raise ValueError("invalid research worker launch options")
    _serve_request()


def _serve_request():
    from .research_actions import research_action
    try:
        raw = sys.stdin.buffer.read(70 * 1024 + 1)
        if len(raw) > 70 * 1024:
            raise ValueError("paper input exceeds bound")
        request = parse_account_json(raw)
        fields(request, "root action value store at")
        if request["action"] not in _WORKER_ACTIONS or request["store"] not in ("live", "demo"):
            raise ValueError("unsupported supervised paper calculation")
        if request["action"] == AUTONOMOUS_RESUME:
            result = _autonomous_resume(request)
        elif request["action"] == CONTROLLER_CYCLE:
            from .paper_controller_cycle import execute_controller_cycle
            fields(request["value"], "cycle_id")
            result = execute_controller_cycle(request["root"], request["value"]["cycle_id"], store=request["store"])
        elif request["action"] == NATIVE_PRODUCER:
            from .paper_controller_source import execute_native_producer_step
            fields(request["value"], "plan_id sequence")
            result = execute_native_producer_step(request["root"], request["value"]["plan_id"],
                request["value"]["sequence"], store=request["store"])
        elif request["action"] in ("comparison", "validation"):
            from .research import saved_comparison
            result = saved_comparison(Path(request["root"]), request["value"], store=request["store"],
                                      validation=request["action"] == "validation")
        else:
            result = research_action(Path(request["root"]), request["action"], request["value"], store=request["store"], at=request["at"])
        reply = {"result": result}
    except ValueError as error:
        reply = {"error": str(error)[:1000], "kind": "VALIDATION"}
    except (OSError, sqlite3.Error):
        reply = {"error": "research store unavailable", "kind": "STORE"}
    encoded = json.dumps(reply, default=str, allow_nan=False).encode()
    if len(encoded) > MAX_OUTPUT:
        # The mutation may already be committed; never report rollback or retry it.
        encoded = b'{"error":"paper result exceeds delivery bound; inspect saved state","kind":"DELIVERY"}'
    sys.stdout.buffer.write(encoded)


def _autonomous_resume(request):
    from .autonomous_paper import resume_autonomous_paper_research

    fields(request["value"], "registration_id")
    result = resume_autonomous_paper_research(request["root"], request["value"]["registration_id"],
                                             store=request["store"])
    # The complete report stays in the native journal. Do not widen the shared
    # worker's 2 MiB response limit for a report that can be up to 16 MiB.
    return {key: result[key] for key in ("record_id", "registration_id", "request_id", "report_sha256")}


if __name__ == "__main__":
    main()
