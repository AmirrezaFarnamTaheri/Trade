"""The isolated worker resumes only an already frozen autonomous registration."""

import asyncio

from gym.services.autonomous_paper import (
    prepare_autonomous_paper_research,
    saved_autonomous_paper_result,
)
from gym.services.research_jobs import QUEUE_ACTIONS
from gym.services.research_process import AUTONOMOUS_RESUME, HEAVY_ACTIONS, calculate
from tests.test_autonomous_paper import native_fixture, request


def test_internal_worker_returns_small_verified_receipt_without_broadening_public_actions(tmp_path):
    source, root = tmp_path / "source", tmp_path / "runs"
    native_fixture(source).c.close()
    registration = prepare_autonomous_paper_research(root, request(), market_root=source)
    value = {"registration_id": registration["registration_id"]}
    assert AUTONOMOUS_RESUME not in HEAVY_ACTIONS | QUEUE_ACTIONS
    receipt = asyncio.run(calculate(root, AUTONOMOUS_RESUME, value, store="demo", background=True))
    saved = saved_autonomous_paper_result(root, registration["registration_id"])
    assert receipt == {key: saved[key] for key in ("record_id", "registration_id", "request_id", "report_sha256")}
    assert saved["report"]["accounts"][0]["generated_intents"]
    assert asyncio.run(calculate(root, AUTONOMOUS_RESUME, value, store="demo", background=True)) == receipt
