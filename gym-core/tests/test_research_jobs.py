import asyncio

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from gym.api import guard
from gym.api.research import install
from gym.services.research_jobs import (
    JobCapacityError,
    JobConflictError,
    ResearchJobStore,
)


def test_research_queue_recovery_keeps_uncertain_claims_and_fifo(tmp_path):
    jobs = ResearchJobStore(tmp_path)
    one = jobs.submit("campaign-status", {"limit": 1}, "one")
    assert jobs.submit("campaign-status", {"limit": 1}, "one") == one
    with pytest.raises(JobConflictError):
        jobs.submit("campaign-status", {"limit": 2}, "one")
    assert jobs.claim()[0] == one["id"]
    two = jobs.submit("campaign-status", {"limit": 2})
    three = jobs.submit("campaign-status", {"limit": 3})
    restarted = ResearchJobStore(tmp_path)
    restarted.recover()
    orphan = restarted.get(one["id"])
    assert orphan["state"] == "INTERRUPTED" and orphan["outcome"]["operation_may_have_committed"]
    assert not orphan["outcome"]["automatic_retry_allowed"]
    assert restarted.cancel(two["id"])["state"] == "CANCELLED"
    assert restarted.claim()[0] == three["id"]


def test_research_queue_enforces_bound_without_evicting_existing_work(tmp_path):
    jobs = ResearchJobStore(tmp_path)
    ids = {jobs.submit("campaign-status", {"limit": i})["id"] for i in range(16)}
    with pytest.raises(JobCapacityError):
        jobs.submit("campaign-status", {"limit": 17})
    assert all(jobs.get(job_id)["state"] == "QUEUED" for job_id in ids)


def test_async_research_route_does_not_block_health_and_cancels_running_work(tmp_path, monkeypatch):
    async def scenario():
        running = asyncio.Event()
        finish_job = asyncio.Event()
        count = 0

        async def worker(root, action, value, *, store, background):
            assert background and store == "demo"
            nonlocal count
            count += 1
            if count == 2:
                running.set()
            await finish_job.wait()
            return {"value": value, "funded_authority": False}

        monkeypatch.setattr("gym.services.research_jobs.calculate", worker)
        app = web.Application(middlewares=[guard("test-token")])
        install(app, tmp_path, store="demo")

        async def health(_request):
            return web.json_response({"ok": True})

        app.router.add_get("/api/health", health)
        base = {"X-Gym-Token": "test-token"}
        async with TestClient(TestServer(app)) as client:
            body = {"action": "campaign-status", "value": {"limit": 1}}
            forbidden = await client.post("/api/research/jobs", json=body)
            assert forbidden.status == 403
            first = await client.post("/api/research/action", json=body,
                                      headers={**base, "Prefer": "respond-async", "Idempotency-Key": "one"})
            second = await client.post("/api/research/jobs", json=body, headers=base)
            assert first.status == second.status == 202
            first_url, second_url = first.headers["Location"], second.headers["Location"]
            await asyncio.wait_for(running.wait(), timeout=3)
            reply = await asyncio.wait_for(client.get("/api/health"), timeout=1)
            assert reply.status == 200 and await reply.json() == {"ok": True}
            cancelled = await client.delete(first_url, headers=base)
            assert (await cancelled.json())["cancel_requested"]
            async with asyncio.timeout(3):
                while True:
                    row = await (await client.get(first_url, headers=base)).json()
                    if row["state"] == "CANCELLED":
                        break
                    await asyncio.sleep(.01)
            assert row["outcome"]["operation_may_have_committed"]
            finish_job.set()
            async with asyncio.timeout(3):
                while True:
                    row = await (await client.get(second_url, headers=base)).json()
                    if row["state"] == "COMPLETED":
                        break
                    await asyncio.sleep(.01)
            assert row["outcome"]["value"] == {"limit": 1}

    asyncio.run(scenario())


def test_worker_with_os_limits_delivers_a_real_result(tmp_path):
    from gym.services.research_process import calculate

    result = asyncio.run(calculate(tmp_path, "campaign-status", {"limit": 1}, store="demo", background=True))
    assert isinstance(result, dict) and "error" not in result


def test_windows_worker_job_terminates_the_interpreter_behind_the_launcher():
    import ctypes
    import os
    import subprocess
    import sys

    from gym.services.research_worker_limits import windows_job

    if os.name != "nt":
        pytest.skip("Windows Job Objects are only available on Windows")

    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = wintypes.DWORD, wintypes.BOOL, wintypes.DWORD
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = wintypes.HANDLE, wintypes.DWORD
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.restype = wintypes.BOOL

    async def scenario():
        process = None
        actual_worker = None
        try:
            with windows_job() as name:
                process = await asyncio.create_subprocess_exec(
                    sys.executable, "-I", "-c",
                    "import os,sys,time;"
                    "from gym.services.research_worker_limits import join_windows_job;"
                    "join_windows_job(sys.argv[1]);print(os.getpid(),flush=True);time.sleep(120)",
                    name, stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW,
                )
                # Interpreter startup and imports can be slow during the full suite.
                actual_pid = int(await asyncio.wait_for(process.stdout.readline(), 20))
                actual_worker = kernel.OpenProcess(0x00100000, False, actual_pid)  # SYNCHRONIZE
                assert actual_worker and process.returncode is None
                assert kernel.WaitForSingleObject(actual_worker, 0) == 0x102  # WAIT_TIMEOUT
            assert await asyncio.to_thread(kernel.WaitForSingleObject, actual_worker, 5000) == 0
            assert await asyncio.wait_for(process.wait(), 5) != 0
        finally:
            if actual_worker:
                kernel.CloseHandle(actual_worker)
            if process is not None and process.returncode is None:
                process.kill()
                await process.wait()

    asyncio.run(scenario())
