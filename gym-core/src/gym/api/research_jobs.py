"""Authenticated loopback endpoints for durable paper job submissions."""

import asyncio
import re
import sqlite3
from pathlib import Path

from aiohttp import web

from ..domain.market_models import fields
from ..domain.model import strict_loads
from ..services.research_jobs import (
    QUEUE_ACTIONS,
    JobCapacityError,
    JobConflictError,
    ResearchJobSupervisor,
)


async def _job_body(request):
    raw = await request.read()
    if len(raw) > 65536:
        raise ValueError("research request exceeds 64 KiB")
    body = strict_loads(raw, "research job JSON")
    fields(body, "action value")
    if not isinstance(body["action"], str):
        raise ValueError("invalid research action")
    return body


async def _job_listing(root, supervisor):
    try:
        jobs = []
        if root is not None and (Path(root) / "research-jobs.sqlite3").is_file():
            worker = await supervisor()
            jobs = await asyncio.to_thread(worker.repo.recent)
        return web.json_response({"actions": sorted(QUEUE_ACTIONS) if root else [], "jobs": jobs})
    except (OSError, sqlite3.Error, ValueError):
        return web.json_response({"error": "research job supervisor unavailable"}, status=503)


def install(app, root, *, store):
    service = None
    lock = asyncio.Lock()

    async def supervisor():
        nonlocal service
        if root is None:
            raise ValueError("research store is not configured")
        async with lock:
            if service is None:
                candidate = ResearchJobSupervisor(Path(root), store)
                await candidate.start()
                service = candidate
            return service

    async def lifespan(_app):
        if root is not None and (Path(root) / "research-jobs.sqlite3").is_file():
            try:
                await supervisor()
            except (OSError, sqlite3.Error, ValueError):
                # The collector stays available if this separate database cannot be opened.
                pass
        try:
            yield
        finally:
            if service is not None:
                await service.stop()

    async def submit(request, body):
        try:
            owner = await supervisor()
        except (OSError, sqlite3.Error, ValueError):
            return web.json_response({"error": "research job supervisor unavailable"}, status=503)
        try:
            result = await asyncio.to_thread(owner.repo.submit, body["action"], body["value"],
                                             request.headers.get("Idempotency-Key"))
        except JobConflictError as error:
            return web.json_response({"error": str(error)}, status=409)
        except JobCapacityError as error:
            return web.json_response({"error": str(error)}, status=429)
        except (OSError, sqlite3.Error):
            return web.json_response({"error": "research job storage unavailable"}, status=503)
        return web.json_response(result, status=202, headers={"Location": "/api/research/jobs/" + result["id"]})

    async def create(request):
        return await submit(request, await _job_body(request))

    async def listing(_request):
        return await _job_listing(root, supervisor)

    async def item(request):
        job_id = request.match_info["job_id"]
        if not re.fullmatch(r"[0-9a-f]{32}", job_id):
            raise web.HTTPNotFound()
        try:
            owner = await supervisor()
            if request.method == "DELETE":
                result = await owner.cancel(job_id)
            else:
                result = await asyncio.to_thread(owner.repo.get, job_id)
        except (OSError, sqlite3.Error, ValueError):
            return web.json_response({"error": "research job supervisor unavailable"}, status=503)
        if result is None:
            raise web.HTTPNotFound()
        return web.json_response(result)

    app.cleanup_ctx.append(lifespan)
    app.router.add_post("/api/research/jobs", create)
    app.router.add_get("/api/research/jobs", listing)
    app.router.add_get("/api/research/jobs/{job_id}", item)
    app.router.add_delete("/api/research/jobs/{job_id}", item)
    return submit
