#!/usr/bin/env python3
"""Stage and restore an anchored frozen publication in a local content store.

No network, source deletion, archive extraction, or independent-custody claim.
Use dedicated directories on a trusted filesystem, with no concurrent untrusted
writers; the external manifest digest must come from the retained evidence owner.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import unicodedata
import zipfile
from pathlib import Path

MANIFEST = "publication-manifest.json"
MAX_RECORDS = 10000
MAX_OBJECT = 128 * 1024 * 1024
MAX_TOTAL = 2 * 1024 * 1024 * 1024
MAX_MANIFEST = 8 * 1024 * 1024
CHUNK = 1024 * 1024
_HASH = re.compile(r"[a-f0-9]{64}\Z")
_RESERVED = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?\Z", re.IGNORECASE)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def hash_value(value):
    require(type(value) is str and _HASH.fullmatch(value), "external SHA-256 anchor or object digest required")
    return value


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate manifest JSON key")
        result[key] = value
    return result


def safe_parts(value):
    require(type(value) is str and 0 < len(value) <= 1024 and not re.search(r'[<>:"\\|?*\x00-\x1f]', value),
            "unsafe evidence path")
    parts = value.split("/")
    require(all(part not in ("", ".", "..") and not part.endswith((".", " "))
                and not _RESERVED.fullmatch(part) for part in parts), "unsafe evidence path component")
    return tuple(parts)



def _portable_path(path, spellings):
    parts = safe_parts(path)
    normalized = tuple(unicodedata.normalize("NFC", part).casefold() for part in parts)
    for index in range(1, len(parts) + 1):
        folded = "/".join(normalized[:index])
        original = "/".join(parts[:index])
        require(spellings.setdefault(folded, original) == original,
                "portable evidence path spelling collision")
    return "/".join(normalized)

def root_path(path, *, create=False):
    root = Path(path).absolute()
    require(not root.is_symlink(), "evidence root symlink is not allowed")
    if create:
        root.mkdir(parents=True, exist_ok=True)
    require(root.is_dir(), "evidence root must be a directory")
    return root.resolve(strict=True)


def separate(left, right):
    a, b = Path(left).resolve(), Path(right).resolve()
    require(a != b and a not in b.parents and b not in a.parents,
            "source, evidence store and restore target must be separate trees")


def checked_path(root, relative, *, create_parents=False):
    parts = safe_parts(relative)
    node = root
    for part in parts[:-1]:
        node /= part
        require(not node.is_symlink(), "evidence path contains a symlink")
        if create_parents:
            node.mkdir(exist_ok=True)
        require(node.is_dir(), "evidence path parent must be a directory")
    node /= parts[-1]
    require(not node.is_symlink(), "evidence path contains a symlink")
    return node


def regular(path):
    require(not path.is_symlink() and path.is_file(), "regular evidence file required; symlink refused")
    return path


def stream_digest(source, expected_size, target=None):
    digest, total = hashlib.sha256(), 0
    while chunk := source.read(CHUNK):
        total += len(chunk)
        require(total <= expected_size, "evidence size exceeds manifest")
        digest.update(chunk)
        if target is not None:
            target.write(chunk)
    require(total == expected_size, "evidence size differs from manifest")
    return digest.hexdigest()


def check_file(path, size, key):
    with regular(path).open("rb") as handle:
        require(stream_digest(handle, size) == key, "evidence digest mismatch: " + path.name)


def object_path(store, key, *, create=False):
    hash_value(key)
    return checked_path(store, f"objects/sha256/{key[:2]}/{key}", create_parents=create)


def _read_manifest(path, anchor):
    hash_value(anchor)
    with regular(path).open("rb") as handle:
        raw = handle.read(MAX_MANIFEST + 1)
    require(0 < len(raw) <= MAX_MANIFEST and hashlib.sha256(raw).hexdigest() == anchor,
            "publication manifest differs from external anchor or size bound")
    try:
        body = json.loads(raw, object_pairs_hook=unique_pairs,
                          parse_constant=lambda value: require(False, "nonfinite manifest value"))
    except (UnicodeError, json.JSONDecodeError) as error:
        raise ValueError("invalid publication manifest JSON") from error
    require(type(body) is dict and body.get("schema") == "all-reports-git-publication/1",
            "unsupported historical publication manifest")
    rows = body.get("records")
    require(type(rows) is list and 0 < len(rows) <= MAX_RECORDS, "manifest record count outside bounds")
    _validate_records(rows)
    return raw, rows


def _validate_records(rows):
    spellings = {}
    names, sizes, total = {_portable_path(MANIFEST, spellings)}, {}, 0
    for row in rows:
        require(type(row) is dict and {"path", "bytes", "sha256"} <= row.keys(), "incomplete manifest record")
        path = _portable_path(row["path"], spellings)
        require(path not in names, "manifest path collision")
        names.add(path)
        size, key = row["bytes"], hash_value(row["sha256"])
        require(type(size) is int and 0 <= size <= MAX_OBJECT, "manifest object size outside bounds")
        require(sizes.setdefault(key, size) == size, "one object digest has conflicting sizes")
        total += size
        require(total <= MAX_TOTAL, "manifest aggregate size outside bounds")
        require(("archive" in row) == ("archive_member" in row), "incomplete archive-member reference")
        if "archive" in row:
            require(len(safe_parts(row["archive"])) == 1, "archive filename must be local")
            safe_parts(row["archive_member"])
    for path in names:
        parts = path.split("/")
        require(not any("/".join(parts[:index]) in names for index in range(1, len(parts))),
                "manifest file/directory path collision")


def _install(source, target, size, key):
    """Verify while copying, publish without overwriting an existing object."""
    if target.exists() or target.is_symlink():
        check_file(target, size, key)
        check_file(source, size, key)
        return
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".staging-", delete=False) as handle:
            temp = Path(handle.name)
            with regular(source).open("rb") as incoming:
                require(stream_digest(incoming, size, handle) == key, "source evidence digest mismatch: " + source.name)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temp, target)
        except FileExistsError:
            pass
        check_file(target, size, key)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def _archive_index(package):
    members = package.infolist()
    require(len(members) <= MAX_RECORDS, "archive member count outside bounds")
    index, names, directories, total = {}, set(), set(), 0
    spellings = {}
    for member in members:
        require(member.orig_filename == member.filename, "archive filename was truncated or normalized")
        name = member.filename[:-1] if member.is_dir() else member.filename
        folded = _portable_path(name, spellings)
        require(folded not in names, "archive path collision or duplicate member")
        names.add(folded)
        if member.is_dir():
            directories.add(folded)
        kind = stat.S_IFMT(member.external_attr >> 16)
        require(kind in (0, stat.S_IFREG, stat.S_IFDIR) and not member.flag_bits & 1,
                "archive contains unsupported special or encrypted member")
        require(0 <= member.file_size <= MAX_OBJECT, "archive member size outside bounds")
        total += member.file_size
        require(total <= MAX_TOTAL, "archive expanded size outside bounds")
        index[member.filename] = member
    for name in names:
        parts = name.split("/")
        for depth in range(1, len(parts)):
            parent = "/".join(parts[:depth])
            # Directory entries are optional; file entries cannot be parents.
            if parent in names:
                require(parent in directories,
                        "archive file/directory path collision")
    return index


def _check_archives(store, rows):
    by_path = {row["path"]: row for row in rows}
    archives = {row["path"]: row for row in rows if row.get("kind") == "canonical_complete_evidence_archive"}
    refs = {path: [] for path in archives}
    for row in rows:
        if "archive" in row:
            path = "archives/" + row["archive"]
            require(path in archives, "archive reference has no anchored complete archive")
            refs[path].append(row)
    for path, refs_for_archive in sorted(refs.items()):
        archive = by_path[path]
        with zipfile.ZipFile(object_path(store, archive["sha256"])) as package:
            index = _archive_index(package)
            for row in refs_for_archive:
                member = index.get(row["archive_member"])
                require(member is not None and not member.is_dir() and member.file_size == row["bytes"],
                        "archive member missing or size differs from manifest")
                with package.open(member) as handle:
                    require(stream_digest(handle, row["bytes"]) == row["sha256"], "archive member digest mismatch")
    return len(archives), sum(map(len, refs.values()))


def verify(store, anchor):
    """Read and verify a local store using only its external manifest anchor."""
    store = root_path(store)
    raw, rows = _read_manifest(object_path(store, anchor), anchor)
    unique = {row["sha256"]: row["bytes"] for row in rows}
    for key, size in sorted(unique.items()):
        check_file(object_path(store, key), size, key)
    archives, references = _check_archives(store, rows)
    return {"schema": "tradinggym-historical-evidence-local-store/1", "manifest_sha256": anchor,
            "manifest_bytes": len(raw), "records_verified": len(rows), "unique_payload_objects": len(unique),
            "source_payload_bytes": sum(row["bytes"] for row in rows), "unique_payload_bytes": sum(unique.values()),
            "complete_archives_verified": archives, "archive_member_references_verified": references,
            "source_pruning_authorized": False, "independent_custody": False,
            "nested_archive_contents_independently_reviewed": False}


def stage(source, store, anchor):
    source = root_path(source)
    separate(source, store)
    manifest = checked_path(source, MANIFEST)
    raw, rows = _read_manifest(manifest, anchor)
    store = root_path(store, create=True)
    for row in rows:
        path = checked_path(source, row["path"])
        _install(path, object_path(store, row["sha256"], create=True), row["bytes"], row["sha256"])
    _install(manifest, object_path(store, anchor, create=True), len(raw), anchor)
    return verify(store, anchor)


def restore(store, anchor, destination):
    store = root_path(store)
    destination = Path(destination).absolute()
    separate(store, destination)
    require(not destination.exists() and not destination.is_symlink(), "restore destination already exists")
    receipt = verify(store, anchor)
    raw, rows = _read_manifest(object_path(store, anchor), anchor)
    parent = root_path(destination.parent)
    staging = Path(tempfile.mkdtemp(dir=parent, prefix=".evidence-restore-"))
    try:
        for row in [*rows, {"path": MANIFEST, "sha256": anchor, "bytes": len(raw)}]:
            target = checked_path(staging, row["path"], create_parents=True)
            _install(object_path(store, row["sha256"]), target, row["bytes"], row["sha256"])
        require(not destination.exists() and not destination.is_symlink(), "restore destination already exists")
        staging.rename(destination)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    copy = commands.add_parser("stage")
    copy.add_argument("source", type=Path)
    copy.add_argument("store", type=Path)
    read = commands.add_parser("verify")
    read.add_argument("store", type=Path)
    recover = commands.add_parser("restore")
    recover.add_argument("store", type=Path)
    recover.add_argument("destination", type=Path)
    for command in (copy, read, recover):
        command.add_argument("--expected-manifest-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        if args.operation == "stage":
            receipt = stage(args.source, args.store, args.expected_manifest_sha256)
        elif args.operation == "verify":
            receipt = verify(args.store, args.expected_manifest_sha256)
        else:
            receipt = restore(args.store, args.expected_manifest_sha256, args.destination)
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError) as error:
        print(f"REFUSED: {error}", file=sys.stderr)
        return 1
    print(json.dumps(receipt, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
