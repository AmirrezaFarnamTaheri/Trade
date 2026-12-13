"""Immutable, bounded local input acquisition with retained producer clocks."""

import os
import re
from hashlib import sha256
from itertools import islice

from ..adapters.wallex_account_read import ReadUncertain, parse_account_json
from ..domain.paper_controller import MAX_INPUT_BYTES, validate_input
from .local_data_files import canonical, publish_bundle, read_pinned, safe_path


def publish_controller_input(inbox_root, value):
    """Publish an explicit producer envelope; never create observation timestamps."""
    value = validate_input(value)
    root = safe_path(inbox_root, directory=True, create=True)
    path, pin = publish_bundle(root, value)
    target = root / f"{value['sequence']:06d}-{pin}.json"
    existing = list(islice(root.glob(f"{value['sequence']:06d}-*.json"), 2))
    if existing and existing != [target]:
        raise ValueError("producer sequence already has a different immutable input")
    try:
        os.link(path, target)
    except FileExistsError:
        read_pinned(target, pin, MAX_INPUT_BYTES)
    # The canonical bundle and index link are durable before this receipt returns.
    from .local_data_files import _sync_directory
    _sync_directory(root)
    return {"sequence": value["sequence"], "input_sha256": pin, "path": str(target),
            "source_authenticity_verified": False}


def acquire_controller_input(inbox_root, sequence):
    root = safe_path(inbox_root, directory=True)
    paths = []
    for path in root.glob(f"{sequence:06d}-*.json"):
        paths.append(path)
        if len(paths) > 1:
            raise ValueError("ambiguous producer sequence: multiple immutable inputs")
    if not paths:
        return None
    path = paths[0]
    match = re.fullmatch(r"[0-9]{6}-([0-9a-f]{64})\.json", path.name)
    if match is None:
        raise ValueError("producer input filename must bind its SHA-256")
    _, raw = read_pinned(path, match[1], MAX_INPUT_BYTES)
    try:
        value = validate_input(parse_account_json(raw))
    except ReadUncertain as error:
        raise ValueError("controller input is not strict readable JSON") from error
    if value["sequence"] != sequence or canonical(value) != raw:
        raise ValueError("producer sequence and canonical input bytes must agree")
    return {"input": value, "input_sha256": sha256(raw).hexdigest(), "input_path": str(path)}
