"""Exercise an installed gym-core wheel from a runtime-only virtual environment."""

import importlib.metadata
import importlib.util
import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

_RUNTIME = {"aiohttp", "cryptography", "zstandard", "tzdata"}
_RESEARCH = ("cvxpy", "hypothesis", "numpy", "skfolio", "sklearn")


def _installed_cli(*args):
    return [sys.executable, "-I", "-c", "from gym.cli import main; raise SystemExit(main())", *args]


def _runtime_imports():
    metadata = importlib.metadata.distribution("gym-core")
    direct = {re.match(r"^[\w-]+", package)[0] for package in metadata.requires if "extra ==" not in package}
    if direct != _RUNTIME or any(importlib.util.find_spec(name) is not None for name in _RESEARCH):
        raise RuntimeError("installed environment violates the runtime dependency firewall")
    direct_url = json.loads(metadata.read_text("direct_url.json") or "{}")
    if not direct_url.get("url", "").endswith(".whl"):
        raise RuntimeError("install the built wheel in this environment before running the smoke test")


def _health(link, worker):
    expires = time.monotonic() + 30
    while time.monotonic() < expires:
        if worker.poll() is not None:
            raise RuntimeError(f"installed API stopped during startup with exit {worker.returncode}")
        if link.is_file() and (fragment := urlsplit(link.read_text("utf-8").strip()).fragment):
            token = parse_qs(fragment)["t"][0]
            url = link.read_text("utf-8").strip().split("#", 1)[0] + "api/health"
            try:
                with urlopen(Request(url, headers={"X-Gym-Token": token}), timeout=2) as response:
                    result = json.load(response)
                if response.status == 200 and result.get("demo") is True:
                    return
            except (URLError, TimeoutError):
                pass
        time.sleep(0.1)
    raise RuntimeError("installed loopback demo API did not return a healthy response")


def _doctor(temp, worker):
    expires = time.monotonic() + 30
    while time.monotonic() < expires:
        if worker.poll() is not None:
            raise RuntimeError(f"installed demo stopped before writing a quote: exit {worker.returncode}")
        result = subprocess.run(
            _installed_cli("--data", temp, "doctor", "--demo", "--quick", "--json"),
            cwd=temp, capture_output=True, text=True, encoding="utf-8", timeout=10, check=False,
        )
        doctor = json.loads(result.stdout)
        if result.returncode != 0 or doctor.get("status") not in ("PASS", "WARN") or not doctor.get("checks"):
            raise RuntimeError(f"installed gymctl doctor failed: {doctor.get('status')} (exit {result.returncode})")
        feed = next((item for item in doctor["checks"] if item["check"] == "collector_feed"), {})
        if feed.get("status") == "PASS":
            return doctor
        time.sleep(0.25)
    raise RuntimeError("installed demo did not write a fresh quote before the verification deadline")


def main():
    _runtime_imports()
    with TemporaryDirectory(prefix="gym-installed-wheel-") as temp:
        root = Path(temp)
        link = root / "link"
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        worker = subprocess.Popen(
            _installed_cli("--data", temp, "run", "--demo", "--no-browser", "--port", str(port),
                           "--link-file", str(link)),
            cwd=temp, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            _health(link, worker)
            doctor = _doctor(temp, worker)
        finally:
            if worker.poll() is None:
                if os.name == "nt":
                    # The Windows virtualenv launcher may have spawned the actual interpreter.
                    subprocess.run(["taskkill", "/PID", str(worker.pid), "/T", "/F"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=10)
                else:
                    worker.terminate()
            worker.wait(timeout=10)
    print(f"runtime-only wheel: /api/health HTTP 200, fresh stored quotes, doctor {doctor['status']} (exit 0)")
    for check in doctor["checks"]:
        if check["status"] == "WARN":
            print(f"  {check['check']}: {check['detail']}")


if __name__ == "__main__":
    main()
