"""Immutable bounded plans referencing already frozen autonomous registrations."""

import json

from ..domain.decision_contracts import digest_ref, identifier
from ..domain.decision_workflow import integer
from ..domain.market_models import fields
from ..domain.model import parse_observation_time
from ..domain.strategy import digest
from .autonomous_paper import inspect_autonomous_paper_preparation
from .experiment_registry import ExperimentRegistry

SCHEMA = "tradinggym-autonomous-runner/1"
FAMILY = "AUTONOMOUS_PAPER_RUNNER_V1"


def validate_plan(request, store):
    value = json.loads(json.dumps(request, allow_nan=False))
    fields(value, "schema runner_id jobs max_jobs wall_seconds worker_seconds")
    if value["schema"] != SCHEMA or store not in ("demo", "live"):
        raise ValueError("unsupported autonomous runner schema/store")
    if len(json.dumps(value).encode()) > 65536:
        raise ValueError("autonomous runner plan exceeds 64 KiB")
    identifier(value["runner_id"], "runner ID")
    integer(value["max_jobs"], "invocation job budget", 1, 16)
    integer(value["wall_seconds"], "invocation wall budget", 1, 3600)
    integer(value["worker_seconds"], "worker wall budget", 1, 600)
    if type(value["jobs"]) is not list or not 1 <= len(value["jobs"]) <= 16:
        raise ValueError("a runner plan requires one through sixteen frozen jobs")
    jobs, registrations = set(), set()
    for row in value["jobs"]:
        fields(row, "job_id registration_id request_sha256 source_sha256 not_before")
        identifier(row["job_id"], "job ID")
        for key in ("registration_id", "request_sha256", "source_sha256"):
            digest_ref(row[key], key)
        parse_observation_time(row["not_before"])
        if row["job_id"] in jobs or row["registration_id"] in registrations:
            raise ValueError("runner jobs and frozen registrations must be distinct")
        jobs.add(row["job_id"])
        registrations.add(row["registration_id"])
    return value


def register_plan(root, request, store):
    request_hash = digest({"request": request, "store": store})
    with ExperimentRegistry(root, store=store) as registry:
        registry.conn.execute("BEGIN IMMEDIATE")
        try:
            rows = registry.conn.execute("SELECT id,body FROM events WHERE json_extract(body,'$.family')=? "
                "AND json_extract(body,'$.record_type')='PLAN' AND json_extract(body,'$.runner_id')=? "
                "AND json_extract(body,'$.store')=? LIMIT 2", (FAMILY, request["runner_id"], store)).fetchall()
            if len(rows) > 1:
                raise ValueError("duplicate autonomous runner plan identity")
            if rows:
                plan = registry.read_record(*rows[0])
                if plan["request_sha256"] != request_hash or plan["request"] != request:
                    raise ValueError("runner identity is bound to a different plan")
            else:
                plan = registry.append("EXPERIMENT", None, {"family": FAMILY, "record_type": "PLAN",
                    "runner_id": request["runner_id"], "request": request, "request_sha256": request_hash,
                    "funded_authority": False})
            registry.conn.commit()
            return plan
        except BaseException:
            registry.conn.rollback()
            raise


def preflight(root, request, store):
    states = {}
    for job in request["jobs"]:
        state = inspect_autonomous_paper_preparation(root, job["registration_id"], store=store)
        if any(state[key] != job[key] for key in ("registration_id", "request_sha256", "source_sha256")):
            raise ValueError("runner job does not match its frozen request/source pins")
        states[job["job_id"]] = state
    return states


def record_invocation(root, plan, kind, value, store, *, parent=None):
    with ExperimentRegistry(root, store=store) as registry:
        return registry.append("RESEARCH_NOTES", parent or plan["id"], {
            "family": FAMILY, "record_type": kind, "plan_id": plan["id"], **value})
