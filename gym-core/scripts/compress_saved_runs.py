"""Replace native saved runs with byte-identical Zstandard files and index their summaries."""

import argparse
import ctypes
import hashlib
import json
import os
import re
import sqlite3
import stat
import tempfile
from contextlib import closing
from pathlib import Path

import zstandard as zstd

from gym.adapters.run_store import RUN_INDEX, read_run_bytes, run_index_row

RUN = re.compile(r"[0-9a-f]{16}\.json(?:\.zst)?")


def _is_local(path):
    status = path.lstat()
    return not path.is_symlink() and not (
        getattr(status, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _allocated(path):
    if os.name != "nt":
        return path.stat().st_blocks * 512
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    size = kernel.GetCompressedFileSizeW
    size.argtypes = (ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_ulong))
    size.restype = ctypes.c_ulong
    high = ctypes.c_ulong()
    ctypes.set_last_error(0)
    low = size(str(path), ctypes.byref(high))
    if low == 0xffffffff and ctypes.get_last_error():
        raise ctypes.WinError(ctypes.get_last_error())
    return ((low + (high.value << 32) + 4095) // 4096) * 4096


def _convert(plain, packed, compressor, key):
    stamp = plain.stat()
    original = plain.read_bytes()
    record = json.loads(original)
    if not isinstance(record, dict) or record.get("run_id") != key:
        raise ValueError(f"run id differs from its filename: {plain}")
    before = _allocated(plain)
    expected = hashlib.sha256(original).digest()
    if not packed.exists():
        with tempfile.NamedTemporaryFile(dir=plain.parent, prefix=".run-compress-", delete=False) as handle:
            temporary = Path(handle.name)
            try:
                handle.write(compressor.compress(original))
                handle.flush()
                os.fsync(handle.fileno())
            except BaseException:
                handle.close()
                temporary.unlink(missing_ok=True)
                raise
        try:
            os.utime(temporary, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
            try:
                os.link(temporary, packed)
            except FileExistsError:
                pass
        finally:
            temporary.unlink(missing_ok=True)
    if not _is_local(packed) or hashlib.sha256(read_run_bytes(packed)).digest() != expected:
        raise ValueError(f"saved run replacement differs: {plain}")
    after = _allocated(packed)
    current = plain.stat()
    if (current.st_mtime_ns, current.st_size, current.st_ino) != (stamp.st_mtime_ns, stamp.st_size, stamp.st_ino):
        raise ValueError(f"saved run changed during conversion: {plain}")
    plain.unlink()
    return before, after, record


def migrate(root):
    root = root.absolute()
    if not root.is_dir() or not _is_local(root):
        raise ValueError("the run store must be a local directory")
    compressor = zstd.ZstdCompressor(level=7)
    totals = {"converted": 0, "bytes_before": 0, "bytes_after": 0, "index_bytes": 0, "skipped": 0}
    for folder, dirs, names in os.walk(root):
        path = Path(folder)
        dirs[:] = [name for name in dirs if _is_local(path / name)]
        ids = sorted({name[:16] for name in names if RUN.fullmatch(name)})
        if not ids:
            continue
        index = path / RUN_INDEX
        if index.exists() and not _is_local(index):
            raise ValueError(f"unexpected run index location: {index}")
        with closing(sqlite3.connect(index, timeout=30)) as cache:
            cache.execute("CREATE TABLE IF NOT EXISTS runs(name TEXT PRIMARY KEY,mtime_ns INTEGER,summary BLOB) WITHOUT ROWID")
            batch = []
            for count, key in enumerate(ids, 1):
                plain, packed = path / (key + ".json"), path / (key + ".json.zst")
                try:
                    if plain.exists():
                        if not _is_local(plain):
                            raise ValueError(f"unexpected redirected run: {plain}")
                        before, after, record = _convert(plain, packed, compressor, key)
                        totals["converted"] += 1
                        totals["bytes_before"] += before
                        totals["bytes_after"] += after
                    else:
                        if not _is_local(packed):
                            raise ValueError(f"unexpected redirected run: {packed}")
                        record = json.loads(read_run_bytes(packed))
                    if not isinstance(record, dict) or record.get("run_id") != key:
                        raise ValueError(f"run id differs from its filename: {packed}")
                    if (row := run_index_row(packed, record)) is not None:
                        batch.append(row)
                except (ValueError, PermissionError, zstd.ZstdError) as err:
                    totals["skipped"] += 1
                    print(f"Skipped {plain}: {err}", flush=True)
                if len(batch) >= 128:
                    with cache:
                        cache.executemany("INSERT OR REPLACE INTO runs VALUES(?,?,?)", batch)
                    batch.clear()
                if count % 2048 == 0:
                    print(path.name, count, totals, flush=True)
            with cache:
                cache.executemany("INSERT OR REPLACE INTO runs VALUES(?,?,?)", batch)
        totals["index_bytes"] += _allocated(index)
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    args = parser.parse_args()
    print(json.dumps(migrate(args.runs)), flush=True)


if __name__ == "__main__":
    main()
