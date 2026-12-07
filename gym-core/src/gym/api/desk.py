"""Authenticated read-only routes for the 8-section Workspace Desk, Twins & Incident Bundles."""

from __future__ import annotations

import asyncio
import json

from aiohttp import web

from ..domain.model import iso, now_utc
from ..services.trading.desk_projections import (
    build_desk_overview,
    build_execution_projection,
    build_live_operations_projection,
    build_operations_projection,
    build_strategies_projection,
    run_counterfactual_twins,
    sanitize_incident_bundle,
)


def _paper_operations(runs) -> dict:
    record = {}
    if runs is not None and runs.parent.name in {"live", "demo"}:
        cohort = "paper-pilot-demo" if runs.parent.name == "demo" else "paper-pilot"
        try:
            record = json.loads((runs.parent.parent / cohort / "latest.json").read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            pass
    projection = build_live_operations_projection(generation=record.get("generation"),
                                                  statement=record.get("statement"),
                                                  fees=record.get("fees"),
                                                  facts_obtained_at=iso(now_utc()))
    return {**projection, "slot": record.get("slot"), "job_status": record.get("status", record.get("state"))}


def install(app: web.Application, api) -> None:
    async def overview(_request: web.Request) -> web.Response:
        body = await asyncio.to_thread(build_desk_overview, api.col, api.rules, api.account_observation)
        return web.json_response(body)

    async def strategies(_request: web.Request) -> web.Response:
        return web.json_response(build_strategies_projection())

    async def execution(_request: web.Request) -> web.Response:
        body = await asyncio.to_thread(build_execution_projection, api.col)
        return web.json_response(body)

    async def operations(_request: web.Request) -> web.Response:
        body = await asyncio.to_thread(build_operations_projection, api.col, api.rules)
        body["paper_pilot"] = await asyncio.to_thread(_paper_operations, api.runs)
        return web.json_response(body)

    async def twins(request: web.Request) -> web.Response:
        try:
            payload = await request.json()
            result = await asyncio.to_thread(run_counterfactual_twins, payload)
        except (ValueError, TypeError) as exc:
            return web.json_response({"error": str(exc)}, status=400)
        return web.json_response(result)

    async def incident_bundle(request: web.Request) -> web.Response:
        try:
            payload = await request.json()
            bundle = sanitize_incident_bundle(payload)
        except (ValueError, TypeError) as exc:
            return web.json_response({"error": str(exc)}, status=400)
        return web.json_response(bundle)

    app.add_routes([
        web.get("/api/desk/overview", overview),
        web.get("/api/desk/strategies", strategies),
        web.get("/api/desk/execution", execution),
        web.get("/api/desk/operations", operations),
        web.post("/api/desk/twins", twins),
        web.post("/api/desk/incident-bundle", incident_bundle),
    ])
