"""Bounded pinned local files and immutable publication for research adaptation."""

import json
import os
import stat
import tempfile
from hashlib import sha256
from pathlib import Path

from ..domain.forecasts.decision_frame import _check_sha256

MAX_SOURCE_BYTES = 64 * 1024 * 1024
MAX_BUNDLE_BYTES = 32 * 1024 * 1024


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def safe_path(value, *, directory=False, create=False):
    if not isinstance(value, (str, Path)) or not str(value) or ".." in Path(value).parts:
        raise ValueError("local data path must not contain parent traversal")
    path = Path(os.path.abspath(value))
    for part in reversed((path, *path.parents)):
        try:
            info = part.lstat()
        except FileNotFoundError:
            if not create:
                raise ValueError("local data path does not exist") from None
            part.mkdir()
            info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError("local data paths cannot contain links or reparse points")
        if (part != path or directory) and not stat.S_ISDIR(info.st_mode):
            raise ValueError("local data parent must be a directory")
    return path


def read_pinned(value, pin, maximum=MAX_SOURCE_BYTES):
    _check_sha256(pin)
    path = safe_path(value)
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or not 1 <= before.st_size <= maximum:
        raise ValueError("local data input must be a bounded nonempty regular file")
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino):
            raise ValueError("local data file changed while opening")
        raw = stream.read(maximum + 1)
        after = os.fstat(stream.fileno())
    if (opened.st_size, opened.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError("local data input changed while reading")
    if not 1 <= len(raw) <= maximum or sha256(raw).hexdigest() != pin:
        raise ValueError("local data input SHA-256 mismatch or byte limit exceeded")
    return path, raw


def _sync_directory(path):
    if os.name == "posix":
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def publish_bundle(root, body):
    raw = canonical(body)
    if len(raw) > MAX_BUNDLE_BYTES:
        raise ValueError("adapted research bundle exceeds 32 MiB")
    root = safe_path(root, directory=True, create=True)
    pin = sha256(raw).hexdigest()
    path = root / (pin + ".json")
    if path.exists() or path.is_symlink():
        if read_pinned(path, pin, MAX_BUNDLE_BYTES)[1] != raw:
            raise ValueError("conflicting immutable research bundle")
        return path, pin
    name = None
    try:
        with tempfile.NamedTemporaryFile(prefix=".adapt-", suffix=".tmp", dir=root, delete=False) as stream:
            name = Path(stream.name)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        safe_path(root, directory=True)
        try:
            os.link(name, path)
        except FileExistsError:
            if read_pinned(path, pin, MAX_BUNDLE_BYTES)[1] != raw:
                raise ValueError("conflicting immutable research bundle") from None
        _sync_directory(root)
    finally:
        if name is not None:
            name.unlink(missing_ok=True)
    return path, pin
