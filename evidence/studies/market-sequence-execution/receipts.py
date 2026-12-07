"""Verify that the holdout runs use the frozen development artifacts."""

import hashlib
import json
from datetime import UTC, datetime

import numpy as np


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def frozen_manifest(work, kind, model_files, source_files, metadata):
    artifacts = {p.name: digest(p) for p in model_files}
    sources = {p.name: digest(p) for p in source_files}
    path = work / f"{kind}-frozen.json"
    path.write_text(
        json.dumps(
            {
                **metadata,
                "frozen_at": datetime.now(UTC).isoformat(),
                "artifacts": artifacts,
                "sources": sources,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def check_manifest(work, kind, source_dir):
    receipt = json.loads((work / f"{kind}-frozen.json").read_text(encoding="utf-8"))
    for directory, hashes in (
        (work, receipt["artifacts"]),
        (source_dir, receipt["sources"]),
    ):
        for filename, recorded in hashes.items():
            if digest(directory / filename) != recorded:
                raise ValueError(f"Frozen file changed: {filename}")
    return receipt


def interval(differences):
    if len(differences) < 3:
        return None
    indices = np.random.default_rng(20261207).integers(
        0, len(differences), size=(10000, len(differences))
    )
    return np.quantile(differences[indices].sum(axis=1), [0.025, 0.975]).tolist()
