"""Decide which saved research runs are genuinely unreferenced: a streaming, read-only pass.

The run store (`data/live/runs`) is a flat pile of `<16-hex>.json` payloads. Most 16-hex tokens
inside a payload are config hashes, data digests and output digests, NOT references to other runs.
So a token is treated as a run reference only when

  1. it matches an id in the run-id universe (the distinct 16-hex file stems under `--runs-dir`), and
  2. it is not the citing file's own id.

External roots (`--roots-file`, e.g. `evidence/`) seed a transitive closure over those edges, and

    unreferenced = in-degree 0 from roots AND from other in-universe run ids.

Token occurrences that muddle that reading are reported separately as `ambiguous_tokens`: a run id
found in a digest-shaped field (a potential false edge) and an identifier-shaped token that
resolves to no run at all (e.g. `comparison_id`).

Files are streamed one at a time, so peak memory is the id universe plus the measured edge set,
never the 22 GB store. Nothing is deleted, moved or rewritten: this is a dry run that only reports.

    python scripts/run_store_reachability.py --limit 2000 --roots-file D:/GitHub/Trade/evidence
    python scripts/run_store_reachability.py --roots-file evidence --out reachability.json
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict, deque
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path

from zstandard import ZstdError

from gym.adapters.run_store import read_run_bytes

DEFAULT_RUNS_DIR = Path(r"D:\GitHub\Trade\data\live\runs")
SAMPLE_CAP = 25

RUN_ID = re.compile(r"[0-9a-f]{16}\Z")
TOKEN = re.compile(r"(?<![0-9a-fA-F])[0-9a-f]{16}(?![0-9a-fA-F])")

# Field names that hold content hashes rather than references: a run id seen here is suspicious.
DIGEST_KEY = ("digest", "hash", "checksum", "sha1", "sha256", "fingerprint", "etag", "snapshot",
              "features", "seed", "nonce")
# Field names that look like they point at something by identifier, run or otherwise.
IDENTIFIER_KEY = ("run", "runs", "reference", "references", "ref")
IDENTIFIER_SUFFIX = ("_id", "_ids", "_run", "_runs", "_ref", "_reference")

Citations = list[tuple[str, tuple[str, ...]]]


def list_run_files(runs_dir: Path, limit: int | None = None) -> list[Path]:
    """Every `*.json` under `runs_dir` (subdirectories included), sorted for determinism."""
    paths = (p for glob in ("*.json", "*.json.zst") for p in runs_dir.rglob(glob) if p.is_file())
    files = sorted(paths, key=lambda p: p.as_posix())
    return files if limit is None else files[:limit]


def run_universe(files: Iterable[Path]) -> tuple[set[str], list[str]]:
    """The run-id universe is the set of 16-hex file stems; duplicate stems are reported."""
    stems = Counter(path.name.split(".", 1)[0] for path in files
                    if path.name in (path.name[:16] + ".json", path.name[:16] + ".json.zst")
                    and RUN_ID.match(path.name[:16]))
    return set(stems), sorted(stem for stem, seen in stems.items() if seen > 1)


def token_kind(key: str) -> str:
    """Classify a 16-hex token by the field name it sat under: `digest`, `identifier` or `other`."""
    name = key.lower()
    if any(part in name for part in DIGEST_KEY):
        return "digest"
    if name == "id" or name in IDENTIFIER_KEY or name.endswith(IDENTIFIER_SUFFIX):
        return "identifier"
    return "other"


def iter_tokens(payload: object) -> Iterator[tuple[str, str]]:
    """Yield `(token, enclosing field name)` for every 16-hex token in a parsed payload.

    Only strings longer than 15 characters are scanned (nothing shorter can hold a 16-hex token),
    and the walk is iterative so a deep payload cannot exhaust the recursion limit.
    """
    stack: list[tuple[object, str]] = [(payload, "")]
    while stack:
        node, key = stack.pop()
        if isinstance(node, str):
            if len(node) > 15:
                for token in TOKEN.findall(node):
                    yield token, key
        elif isinstance(node, dict):
            stack.extend((value, name) for name, value in node.items())
        elif isinstance(node, list):
            stack.extend((value, key) for value in node)


def iter_root_files(sources: Sequence[Path]) -> Iterator[Path]:
    """Expand `--roots-file` sources: files as given, directories recursively in sorted order."""
    for source in sources:
        if source.is_dir():
            yield from sorted((p for p in source.rglob("*") if p.is_file()),
                              key=lambda p: p.as_posix())
        else:
            yield source


def collect_roots(sources: Sequence[Path], universe: set[str]) -> dict:
    """Scan the root sources for 16-hex tokens; the in-universe ones become closure seeds."""
    tokens: Counter[str] = Counter()
    files = 0
    unreadable: list[str] = []
    for path in iter_root_files(sources):
        if not path.is_file():
            raise SystemExit(f"--roots-file not found: {path}")
        files += 1
        try:
            tokens.update(TOKEN.findall(path.read_text("utf-8", errors="replace")))
        except OSError:
            unreadable.append(path.as_posix())
    seeds = sorted(token for token in tokens if token in universe)
    return {
        "files_scanned": files,
        "tokens_seen": sum(tokens.values()),
        "distinct_tokens": len(tokens),
        "in_universe": len(seeds),
        "seeds": seeds,
        "seeds_sample": seeds[:SAMPLE_CAP],
        "sources": [path.as_posix() for path in sources],
        "unreadable": {"count": len(unreadable), "sample": sorted(unreadable)[:SAMPLE_CAP]},
    }


def scan_runs(files: Sequence[Path], runs_dir: Path, universe: set[str]) -> dict:
    """One streaming pass: run-to-run edges, unparseable files and ambiguous tokens."""
    citations: Citations = []
    unparseable: list[str] = []
    ambiguous: dict[str, set[str]] = defaultdict(set)
    total_runs = 0
    for path in files:
        self_id = path.name.split(".", 1)[0] if path.name.endswith(".json.zst") else path.stem
        try:
            payload = json.loads(read_run_bytes(path))
        except (OSError, ValueError, UnicodeDecodeError, ZstdError):
            unparseable.append(path.relative_to(runs_dir).as_posix())
            continue
        if not isinstance(payload, dict):
            unparseable.append(path.relative_to(runs_dir).as_posix())
            continue
        total_runs += 1
        cited: set[str] = set()
        for token, key in iter_tokens(payload):
            kind = token_kind(key)
            if token in universe:
                if token != self_id:
                    cited.add(token)
                if kind == "digest":
                    ambiguous[token].add("run_id_in_digest_field")
            elif kind == "identifier":
                ambiguous[token].add("identifier_not_run_id")
        if cited:
            citations.append((self_id, tuple(sorted(cited))))
    return {"citations": citations, "unparseable": unparseable, "ambiguous": ambiguous,
            "total_runs": total_runs}


def reachable_from(seeds: Iterable[str], citations: Sequence[tuple[str, tuple[str, ...]]]) -> set[str]:
    """Transitive closure over the citing-run -> cited-run edges, starting at the root seeds."""
    adjacency = dict(citations)
    seen: set[str] = set()
    queue = deque(seeds)
    while queue:
        node = queue.popleft()
        if node in seen:
            continue
        seen.add(node)
        queue.extend(target for target in adjacency.get(node, ()) if target not in seen)
    return seen


def analyse(runs_dir: Path, roots_sources: Sequence[Path] = (), limit: int | None = None) -> dict:
    """Build the dry-run reachability report for `runs_dir`. Reads files, changes nothing."""
    if not runs_dir.is_dir():
        raise SystemExit(f"--runs-dir is not a directory: {runs_dir}")
    files = list_run_files(runs_dir, limit)
    universe, duplicate_stems = run_universe(files)
    roots = collect_roots(roots_sources, universe)
    scan = scan_runs(files, runs_dir, universe)
    citations = scan["citations"]

    in_degree: Counter[str] = Counter()
    for _, targets in citations:
        in_degree.update(targets)
    referenced = sorted(in_degree)
    reachable = reachable_from(roots["seeds"], citations)
    # A file we could not parse is reported on its own: its stem is in the universe but we cannot
    # claim anything about what it cites, so it is not labelled unreferenced.
    unparsed = {Path(name).name.removesuffix(".zst").removesuffix(".json") for name in scan["unparseable"]}
    unreferenced = sorted(universe - reachable - set(in_degree) - unparsed)
    ambiguous = scan["ambiguous"]
    return {
        "schema": "run-store-reachability/1",
        "dry_run": True,
        "runs_dir": runs_dir.as_posix(),
        "limit": limit,
        "total_files": len(files),
        "total_runs": scan["total_runs"],
        "id_universe": len(universe),
        "duplicate_stems": {"count": len(duplicate_stems), "sample": duplicate_stems[:SAMPLE_CAP]},
        "unparseable": {"count": len(scan["unparseable"]),
                        "sample": sorted(scan["unparseable"])[:SAMPLE_CAP]},
        "roots": roots,
        "roots_count": roots["in_universe"],
        "edges": {
            "citing_runs": len(citations),
            "count": sum(len(targets) for _, targets in citations),
            "cited_ids_sample": referenced[:SAMPLE_CAP],
        },
        "ids_reachable_from_roots": {"count": len(reachable),
                                     "sample": sorted(reachable)[:SAMPLE_CAP]},
        "referenced_by_other_runs": {
            "count": len(referenced),
            "sample": referenced[:SAMPLE_CAP],
            "max_in_degree": max(in_degree.values()) if in_degree else 0,
        },
        "unreferenced": {"count": len(unreferenced), "sample": unreferenced[:SAMPLE_CAP]},
        "ambiguous_tokens": {
            "count": len(ambiguous),
            "sample": [{"token": token, "reasons": sorted(ambiguous[token])}
                       for token in sorted(ambiguous)[:SAMPLE_CAP]],
        },
    }


def summarise(report: dict) -> str:
    """One-screen human summary; the JSON report carries the full detail."""
    roots = report["roots"]
    return "\n".join([
        "run store reachability (dry run, read-only; nothing deleted)",
        f"  files={report['total_files']} runs={report['total_runs']} "
        f"universe={report['id_universe']} duplicate_stems={report['duplicate_stems']['count']} "
        f"unparseable={report['unparseable']['count']}",
        f"  roots: files={roots['files_scanned']} tokens={roots['tokens_seen']} "
        f"in_universe={report['roots_count']}",
        f"  edges run->run: {report['edges']['count']} cited ids from "
        f"{report['edges']['citing_runs']} citing runs",
        f"  reachable from roots={report['ids_reachable_from_roots']['count']} "
        f"referenced by other runs={report['referenced_by_other_runs']['count']} "
        f"unreferenced={report['unreferenced']['count']}",
        f"  ambiguous_tokens={report['ambiguous_tokens']['count']}",
    ])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS_DIR,
                        help="run store directory (read only)")
    parser.add_argument("--roots-file", type=Path, action="append", default=[],
                        help="file or directory whose 16-hex tokens count as external roots "
                             "(repeatable)")
    parser.add_argument("--limit", type=int, default=None,
                        help="scan only the first N run files, for a fast smoke run")
    parser.add_argument("--out", type=Path, default=None, help="write the JSON report here")
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit < 0:
        parser.error("--limit must be zero or positive")
    report = analyse(args.runs_dir, args.roots_file, args.limit)
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    print(summarise(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
