"""Durable queue for bounded, allowlisted local paper research workers."""

import asyncio
import json
import re
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4

from ..adapters.sqlite_migrations import enable_wal, execute_schema
from ..domain.model import iso, now_utc
from .process_owner import ProcessOwner
from .research_process import (
    HEAVY_ACTIONS,
    MAX_OUTPUT,
    ResearchProcessFailure,
    calculate,
)

QUEUE_ACTIONS = HEAVY_ACTIONS - {"tick", "job-catch-up"}
_CAPACITY = 16
_KEY = re.compile(r"[A-Za-z0-9._:-]{1,128}\Z")
_SCHEMA = """
CREATE TABLE research_jobs (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE, request_key TEXT NOT NULL UNIQUE, request_json TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('QUEUED','RUNNING','COMPLETED','FAILED','CANCELLED','INTERRUPTED')),
    cancel_requested INTEGER NOT NULL DEFAULT 0 CHECK(cancel_requested IN (0,1)),
    created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT, outcome_json TEXT
);
CREATE INDEX idx_research_jobs_queue ON research_jobs(state,seq);
PRAGMA user_version=1;
"""


class JobCapacityError(ValueError):
    """The local queue has reached its active-work bound."""


class JobConflictError(ValueError):
    """An idempotency key already names a different job."""


def _json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _report(row):
    result = {key: row[key] for key in ("id", "state", "created_at", "started_at", "finished_at")}
    result.update(action=json.loads(row["request_json"])["action"], cancel_requested=bool(row["cancel_requested"]),
                  funded_authority=False)
    if row["outcome_json"] is not None:
        result["outcome"] = json.loads(row["outcome_json"])
    return result


def _interruption(message, *, started=True):
    return {"error": message, "result_delivered": False, "operation_may_have_committed": started,
            "automatic_retry_allowed": False}


class ResearchJobStore:
    def __init__(self, root: Path):
        self.path = Path(root) / "research-jobs.sqlite3"
        if self.path.is_symlink() or (self.path.exists() and not self.path.is_file()):
            raise ValueError("research jobs require a regular local database")
        with self._write(initialize=True) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0 and not db.execute("SELECT 1 FROM sqlite_schema WHERE type='table'").fetchone():
                execute_schema(db, _SCHEMA)
            elif version != 1:
                raise ValueError("unsupported research jobs schema")

    @contextmanager
    def _write(self, *, initialize=False):
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            if initialize:
                enable_wal(db)
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            yield db

    @staticmethod
    def _get(db, job_id):
        return db.execute("SELECT * FROM research_jobs WHERE id=?", (job_id,)).fetchone()

    def submit(self, action, value, key=None):
        if action not in QUEUE_ACTIONS:
            raise ValueError("action is unavailable in the local worker queue")
        if key is not None and (not isinstance(key, str) or not _KEY.fullmatch(key)):
            raise ValueError("invalid research job idempotency key")
        job_id = uuid4().hex
        body = _json({"action": action, "value": value})
        if len(body.encode("utf-8")) > 65536:
            raise ValueError("queued research input exceeds 64 KiB")
        request_key = "request:" + key if key is not None else "job:" + job_id
        with self._write() as db:
            prior = db.execute("SELECT * FROM research_jobs WHERE request_key=?", (request_key,)).fetchone()
            if prior is not None:
                if prior["request_json"] != body:
                    raise JobConflictError("request key already names a different research job")
                return _report(prior)
            active = db.execute("SELECT count(*) FROM research_jobs WHERE state IN ('QUEUED','RUNNING')").fetchone()[0]
            if active >= _CAPACITY:
                raise JobCapacityError("local research queue is full")
            db.execute("INSERT INTO research_jobs(id,request_key,request_json,state,created_at) VALUES(?,?,?,'QUEUED',?)",
                       (job_id, request_key, body, iso(now_utc())))
            return _report(self._get(db, job_id))

    def get(self, job_id):
        return self.read(self.path.parent, job_id)

    @classmethod
    def read(cls, root, job_id):
        path = Path(root) / "research-jobs.sqlite3"
        if path.is_symlink() or not path.is_file():
            return None
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            row = cls._get(db, job_id)
            return None if row is None else _report(row)

    def recent(self):
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute("SELECT id,state,cancel_requested,created_at,started_at,finished_at,request_json,"
                              "NULL AS outcome_json FROM research_jobs ORDER BY seq DESC LIMIT 20")
            return [_report(row) for row in rows]

    def recover(self):
        """An interrupted process can have committed paper results. Keep its identity."""
        with self._write() as db:
            db.execute("UPDATE research_jobs SET state='INTERRUPTED',finished_at=?,outcome_json=? WHERE state='RUNNING'",
                       (iso(now_utc()), _json(_interruption("worker interrupted before result delivery"))))

    def claim(self):
        with self._write() as db:
            row = db.execute("SELECT id,request_json FROM research_jobs WHERE state='QUEUED' ORDER BY seq LIMIT 1").fetchone()
            if row is None:
                return None
            db.execute("UPDATE research_jobs SET state='RUNNING',started_at=? WHERE id=?",
                       (iso(now_utc()), row["id"]))
            return row["id"], json.loads(row["request_json"])

    def complete(self, job_id, state, outcome):
        payload = _json(outcome)
        if len(payload.encode("utf-8")) > MAX_OUTPUT + 4096:
            state, payload = "FAILED", _json(_interruption("paper result exceeds the delivery limit"))
        with self._write() as db:
            row = self._get(db, job_id)
            if row is None or row["state"] != "RUNNING":
                raise ValueError("job completion requires a running job")
            if row["cancel_requested"]:
                state, payload = "CANCELLED", _json(_interruption("research worker cancellation requested"))
            db.execute("UPDATE research_jobs SET state=?,finished_at=?,outcome_json=? WHERE id=?",
                       (state, iso(now_utc()), payload, job_id))

    def cancel(self, job_id):
        with self._write() as db:
            row = self._get(db, job_id)
            if row is None:
                return None
            if row["state"] == "QUEUED":
                db.execute("UPDATE research_jobs SET state='CANCELLED',cancel_requested=1,finished_at=?,outcome_json=? "
                           "WHERE id=?", (iso(now_utc()), _json(_interruption("queued job cancelled", started=False)), job_id))
            elif row["state"] == "RUNNING":
                db.execute("UPDATE research_jobs SET cancel_requested=1 WHERE id=?", (job_id,))
            return _report(self._get(db, job_id))


class ResearchJobSupervisor:
    """Own claims on one host and use existing supervised subprocess execution."""

    def __init__(self, root, store):
        self.root, self.store_name = root, store
        self.owner = ProcessOwner(root, "research-jobs", store=store)
        self.active = {}
        self.workers = []

    async def start(self):
        await asyncio.to_thread(self.owner.__enter__)
        try:
            self.repo = await asyncio.to_thread(ResearchJobStore, self.root)
            await asyncio.to_thread(self.repo.recover)
            self.workers = [asyncio.create_task(self._loop()) for _ in range(2)]
        except BaseException:
            await asyncio.to_thread(self.owner.__exit__, None, None, None)
            raise

    async def stop(self):
        try:
            for worker in self.workers:
                worker.cancel()
            await asyncio.gather(*self.workers, return_exceptions=True)
            await asyncio.to_thread(self.repo.recover)
        finally:
            await asyncio.to_thread(self.owner.__exit__, None, None, None)

    async def cancel(self, job_id):
        result = await asyncio.to_thread(self.repo.cancel, job_id)
        if result and result["state"] == "RUNNING" and (task := self.active.get(job_id)):
            task.cancel()
        return result

    async def _loop(self):
        while True:
            claim = asyncio.create_task(asyncio.to_thread(self.repo.claim))
            try:
                job = await asyncio.shield(claim)
            except asyncio.CancelledError:
                await claim
                raise
            if job is None:
                await asyncio.sleep(0.20)
                continue
            await self._run(*job)

    async def _run(self, job_id, request):
        task = asyncio.create_task(calculate(
            self.root, request["action"], request["value"], store=self.store_name, background=True,
        ))
        self.active[job_id] = task
        try:
            # Handle a cancel committed during the gap between claim and task registration.
            if (await asyncio.to_thread(self.repo.get, job_id))["cancel_requested"]:
                task.cancel()
            result = await task
        except asyncio.CancelledError:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await asyncio.to_thread(self.repo.complete, job_id, "INTERRUPTED",
                                    _interruption("worker interrupted before result delivery"))
            if asyncio.current_task().cancelling():
                raise
        except ResearchProcessFailure as error:
            await asyncio.to_thread(self.repo.complete, job_id, "FAILED", error.report)
        except Exception:
            await asyncio.to_thread(self.repo.complete, job_id, "FAILED", _interruption("research job failed"))
        else:
            await asyncio.to_thread(self.repo.complete, job_id, "COMPLETED", result)
        finally:
            self.active.pop(job_id, None)
