"""Inventory ignored data without publishing private file names or values."""

import csv
import hashlib
import subprocess
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs/data-catalog"


def stamp(t):
    return datetime.fromtimestamp(t, UTC).isoformat(timespec="seconds")


def inspect_entry(name):
    path = ROOT / name
    try:
        st = path.stat()
        if path.is_symlink():
            return name, None, ""
        digest = ""
        if path.parts[len(ROOT.parts)+1] in ("research","research-archives","binance-public","yahoo"):
            with path.open("rb") as src:
                digest = hashlib.file_digest(src,"sha256").hexdigest()
        return name, st, digest
    except FileNotFoundError:
        return name, None, ""


def run():
    OUT.mkdir(exist_ok=True)
    names = (
        subprocess.check_output(
            ["git", "ls-files", "-o", "-i", "--exclude-standard", "-z", "--", "data/"],
            cwd=ROOT,
        )
        .decode()
        .split("\0")
    )
    groups = defaultdict(list)
    missing = 0
    temp = OUT / "research-files.tmp"
    with ThreadPoolExecutor(12) as pool, temp.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["path", "bytes", "modified_utc", "sha256"])
        for name, st, digest in pool.map(inspect_entry, sorted(filter(None, names))):
            path = ROOT / name
            if st is None:
                missing += 1
                continue
            parts = Path(name).parts
            public = parts[1] in (
                "binance-public",
                "research",
                "research-archives",
                "yahoo",
            ) and not any(
                k in name.lower()
                for k in (
                    "secret",
                    "token=",
                    "credential",
                    "private",
                    "account",
                    "wallet",
                    "session",
                    "auth",
                    "password",
                )
            )
            group = (
                "/".join(parts[: min(3, len(parts) - 1)])
                if public
                else "data/" + parts[1].split("-evidence-")[0]
            )
            if parts[1] == "live" and parts[2] in ("market-history", "raw"):
                group += "/" + parts[2]
            ext = path.suffix.lower()
            if not ext[1:].isalnum() or len(ext) > 10:
                ext = "other"
            groups[group, ext, public].append((st.st_size, st.st_mtime))
            if public:
                w.writerow([name, st.st_size, stamp(st.st_mtime), digest])
    temp.replace(OUT / "research-files.csv")
    with (OUT / "datasets.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            [
                "dataset",
                "extension",
                "detail",
                "files",
                "bytes",
                "min_bytes",
                "max_bytes",
                "oldest_modified_utc",
                "newest_modified_utc",
            ]
        )
        for (group, ext, public), items in sorted(groups.items()):
            sizes, times = zip(*items, strict=True)
            w.writerow(
                [
                    group,
                    ext,
                    "file" if public else "aggregate",
                    len(items),
                    sum(sizes),
                    min(sizes),
                    max(sizes),
                    stamp(min(times)),
                    stamp(max(times)),
                ]
            )
    print("inventory", sum(map(len, groups.values())), "disappeared", missing)


if __name__ == "__main__":
    run()
