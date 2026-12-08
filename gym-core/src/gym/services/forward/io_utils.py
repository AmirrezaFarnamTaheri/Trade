"""Shared atomic file, JSONL, and SQLite snapshot IO utilities for experiment and journal runners."""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import platform
from pathlib import Path

from ...adapters.snapshot_io import read_jsonl_records as read_jsonl_records
from ...adapters.snapshot_io import readonly_snapshot as readonly_snapshot
from .._journal_lock import append_jsonl, journal_lock


def semantic_engine_manifest() -> dict:
    """Conservatively bind every package module, entry script, lock, and runtime.

    This deliberately includes a superset of the forward call graph. An unrelated
    Python edit can require a new cohort; a silently omitted transitive import
    cannot retain the old identity. No market data or mutable journal is hashed.
    """
    root = Path(__file__).resolve().parents[2]
    project = root.parents[1]
    paths = set(root.rglob("*.py")) | set((project / "scripts").rglob("*.py"))
    paths.update(project / name for name in ("pyproject.toml", "uv.lock") if (project / name).is_file())
    files = {p.relative_to(project).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in sorted(paths) if "__pycache__" not in p.parts}
    dependencies = {}
    for name in ("numpy", "scikit-learn", "scipy", "aiohttp", "cryptography", "zstandard", "tzdata", "exec-kernel"):
        try:
            dependencies[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            dependencies[name] = None
    return {"schema": "forward-engine-manifest/2", "coverage": "ALL_PACKAGE_PYTHON_AND_ENTRY_SCRIPTS",
            "files": files, "python": platform.python_version(), "implementation": platform.python_implementation(),
            "platform": platform.platform(), "dependencies": dependencies}


def semantic_engine_digest(manifest: dict | None = None) -> str:
    payload = semantic_engine_manifest() if manifest is None else manifest
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def write_text_atomic(path: Path, text: str) -> None:
    """Atomically write UTF-8 text via temp file + fsync + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
    with tmp.open("w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def write_json_atomic(path: Path, payload: dict) -> None:
    """Atomically write pretty-printed JSON so readers never see partial writes."""
    write_text_atomic(path, json.dumps(payload, indent=2, sort_keys=True) + "\n")




def append_jsonl_locked(journal_path: Path, record: dict, *, timeout_s: float = 15.0) -> bool:
    """Append one JSONL record under an OS-released lock with atomic slot_key deduplication.

    Returns True if appended, False if an identical slot_key already existed in the journal.
    """
    with journal_lock(journal_path, timeout=timeout_s):
        slot_key = record.get("slot_key")
        if slot_key is not None and journal_path.is_file():
            existing, _ = read_jsonl_records(journal_path)
            if any(r.get("slot_key") == slot_key for r in existing):
                return False
        if journal_path.is_file() and journal_path.stat().st_size > 0:
            with journal_path.open("rb+") as fh:
                fh.seek(-1, os.SEEK_END)
                if fh.read(1) != b"\n":
                    fh.seek(0, os.SEEK_END)
                    fh.write(b"\n")
                    fh.flush()
                    os.fsync(fh.fileno())
        append_jsonl(journal_path, json.dumps(record, sort_keys=True))
        return True
