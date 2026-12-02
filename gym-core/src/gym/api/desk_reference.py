"""Authenticated read-only projections of completed simulated reference jobs."""

import asyncio
import re
import sqlite3

from aiohttp import web

from ..domain.forecasts.decision_frame import (
    DecisionFrame,
    DecisionFrameHeader,
    ScopeKey,
    ScopeVersion,
    StateComponentRef,
)
from ..services.research_jobs import ResearchJobStore
from ..services.trading.reference_incident import reference_incident_bundle


def _verify_frame(row):
    saved = row["decision_frame"]
    values = {key: StateComponentRef(**value) if key.endswith("_ref") else value
              for key, value in saved["header"].items()}
    scopes = {ScopeKey(**item["key"]): ScopeVersion(**item["version"]) for item in saved["scopes"]}
    frame = DecisionFrame(DecisionFrameHeader(**values), scopes)
    if (len(scopes) != len(saved["scopes"]) or frame.frame_id != row["frame_id"]
            or frame.header.environment != "backtest" or frame.header.simulation_fidelity != "BAR_OPEN_INSTANT"):
        raise ValueError("invalid simulated decision frame")
    return frame


def _project(audit, view, frame_id):
    if view == "account":
        account = audit["account_twin"]
        if account["head"] != audit["ledger_head"] or account["funded_authority"] is not False:
            raise ValueError("simulated account head disagrees with replay")
        return {"account": account}
    if view in {"frame", "incident"}:
        rows = [row for row in audit["transitions"] if row["frame_id"] == frame_id]
        if not rows:
            raise web.HTTPNotFound()
        if len(rows) != 1:
            raise ValueError("duplicate decision frame")
        row = rows[0]
        verified = _verify_frame(row)
        if view == "incident":
            return {"bundle": reference_incident_bundle(verified, row)}
        frame = {key: row[key] for key in (
            "at", "frame_id", "decision_frame", "journal_head", "intents", "pnl_waterfall",
        )}
        # Preserve nanosecond precision for browser clients.
        header = frame["decision_frame"]["header"]
        frame["decision_frame"] = {**frame["decision_frame"], "header": {
            **header, "ts_decision_ns": str(header["ts_decision_ns"]),
        }}
        return {"frame": frame}
    return {"ledger_head": audit["ledger_head"], "scope": audit["scope"], "frames": [
        {"frame_id": row["frame_id"], "at": row["at"], "intent_count": len(row["intents"])}
        for row in audit["transitions"]
    ]}


def _read(root, job_id, view, frame_id):
    job = ResearchJobStore.read(root, job_id) if root is not None else None
    if job is None or job["action"] != "reference-decision-audit":
        raise web.HTTPNotFound()
    envelope = {"job_id": job_id, "job_state": job["state"], "funded_authority": False, "read_only": True}
    if job["state"] != "COMPLETED":
        return envelope
    outcome = job["outcome"]
    if outcome["schema"] != "reference-decision-audit/1" or outcome["funded_authority"] is not False:
        raise ValueError("invalid simulated reference outcome")
    audit = outcome["audit"]
    envelope.update(data_status=outcome["status"], store=outcome["store"], as_of=outcome["as_of"])
    if audit is None:
        if view == "incident":
            raise web.HTTPNotFound()
        return envelope
    if audit["cohort"] != "REFERENCE_SPOT_V2_AUDIT" or audit["funded_authority"] is not False:
        raise ValueError("invalid simulated reference cohort")
    projected = _project(audit, view, frame_id)
    if view == "summary" and outcome.get("scenario") is not None:
        projected["scenario"] = outcome["scenario"]
    return projected if view == "incident" else {**envelope, **projected}


def install(app, root):
    async def report(request, view):
        job_id, frame_id = request.match_info["job_id"], request.match_info.get("frame_id")
        if not re.fullmatch(r"[0-9a-f]{32}", job_id) or (frame_id is not None and not re.fullmatch(
            r"[0-9a-f]{64}", frame_id,
        )):
            raise web.HTTPNotFound()
        try:
            result = await asyncio.to_thread(_read, root, job_id, view, frame_id)
        except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, OverflowError):
            return web.json_response({"error": "saved reference audit unavailable"}, status=503)
        return web.json_response(result)

    async def summary(request):
        return await report(request, "summary")

    async def frame(request):
        return await report(request, "frame")

    async def account(request):
        return await report(request, "account")

    async def incident(request):
        return await report(request, "incident")

    app.router.add_get("/api/desk/reference/{job_id}", summary)
    app.router.add_get("/api/desk/reference/{job_id}/frames/{frame_id}", frame)
    app.router.add_get("/api/desk/reference/{job_id}/frames/{frame_id}/incident", incident)
    app.router.add_get("/api/desk/reference/{job_id}/account", account)
