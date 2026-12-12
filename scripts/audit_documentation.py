"""Offline documentation inventory, local-link audit and retained-source verification.

This checks ordinary inline/reference Markdown links outside fenced code, heading
and source-line anchors, and standalone inline-code repository paths. It does not
fetch URLs, execute examples, infer deployment, or validate the claims in a report.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
from collections import Counter
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
TRACEABILITY = "docs/research/2026-12-09-roadmap-implementation/workers/qualification-traceability/source-manifest.json"
HISTORICAL = "docs/historical-source-index.json"
RESOLUTIONS = "docs/research/reference-resolutions.json"
NAVIGATION = {"README.md", "docs/README.md", "docs/research/README.md", "docs/current-ownership.md",
              "docs/paper-accounts.md", "docs/maintenance-and-retention.md", "docs/architecture/README.md",
              "docs/adr/README.md", "docs/research/reference-resolutions.md",
              "docs/research/2026-12-10-review-completion/README.md", "evidence/README.md",
              "evidence/studies/SUMMARY.md", "gym-core/docs/README.md"}
FROZEN = {"docs/2027-02-08-checkpoint-protocol.md", "gym-core/docs/trial-log.md"}
ARTIFACT_ROOTS = ("docs/", "evidence/", "gym-core/docs/", "executor/docs/", "contracts/")
INLINE_LINK = re.compile(r"!?\[[^\]\n]*\]\((<[^>\n]+>|[^\s)]+)(?:\s+\"[^\"\n]*\")?\)")
REFERENCE = re.compile(r"(?m)^\s{0,3}\[([^]\n]+)\]:\s*(<[^>\n]+>|\S+)")
REFERENCE_USE = re.compile(r"!?\[([^]\n]*)\]\[([^]\n]*)\]")
CODE_PATH = re.compile(r"(?<!`)`([^`\n]+)`(?!`)")
SOURCE_SUFFIXES = {".py", ".rs", ".ps1", ".sh", ".js", ".ts", ".html", ".css", ".json", ".toml",
                   ".yaml", ".yml", ".md", ".csv", ".psv", ".txt", ".sqlite3", ".db"}


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=False,
                          env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"})


def tracked_paths():
    result = git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if result.returncode:
        raise ValueError("documentation audit requires an available Git checkout")
    return sorted(set(result.stdout.decode().strip("\0").split("\0")))


def classification(path):
    if path in NAVIGATION:
        return "CURRENT_NAVIGATION", "MAINTAIN_CURRENT_LINKS_AND_SOURCE_OWNERS"
    if path in FROZEN or path.startswith(("contracts/", "docs/adr/")):
        return "RETAINED_CONTRACT_OR_DECISION", "PRESERVE_ORIGINAL_CONTRACT_AND_EVIDENCE"
    if path.startswith(("docs/research/", "docs/architecture/", "evidence/")):
        return "DATED_EVIDENCE", "PRESERVE_BYTES_AND_ADD_CURRENT_NAVIGATION_SIDECAR"
    if path in {"docs/profitable-system-plan.md", "docs/whole-market-research-plan.md"}:
        return "DATED_PLAN", "RETAIN_DATED_PLAN_WITH_CURRENT_OWNER_LINKS"
    return "CURRENT_REFERENCE", "MAINTAIN_AND_CHECK_AGAINST_SOURCE"


def outside_fences(text):
    result, fence = [], None
    for line in text.splitlines(keepends=True):
        match = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        if match and fence is None:
            fence = match[1]
        elif match and fence is not None and match[1][0] == fence[0] and len(match[1]) >= len(fence):
            fence = None
            result.append("\n" if line.endswith("\n") else "")
            continue
        result.append("\n" if fence and line.endswith("\n") else "" if fence else line)
    return "".join(result)


def anchors(text):
    found, counts = set(re.findall(r'<a\s+(?:id|name)=["\']([^"\']+)["\']', text)), Counter()
    for line in outside_fences(text).splitlines():
        match = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", line)
        if not match:
            continue
        heading = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", match[1])
        heading = re.sub(r"<[^>]+>", "", heading)
        slug = re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
        found.add(slug if not counts[slug] else f"{slug}-{counts[slug]}")
        counts[slug] += 1
    return found


def links(text):
    body = outside_fences(text)
    prose = CODE_PATH.sub(lambda match: " " * len(match[0]), body)
    definitions = {match[1].casefold(): match[2].strip("<>") for match in REFERENCE.finditer(prose)}
    result = [(match.start(), match[1].strip("<>"), "MARKDOWN_LINK") for match in INLINE_LINK.finditer(prose)]
    for match in REFERENCE_USE.finditer(prose):
        key = (match[2] or match[1]).casefold()
        if key in definitions:
            result.append((match.start(), definitions[key], "MARKDOWN_REFERENCE"))
    for match in CODE_PATH.finditer(body):
        target = match[1]
        path = re.sub(r"(?::\d+(?:-\d+)?)?(?:#.*)?$", "", target)
        if "/" in path and Path(path).suffix in SOURCE_SUFFIXES and not re.search(r"\s", target):
            result.append((match.start(), target, "INLINE_SOURCE_PATH"))
    return [(body.count("\n", 0, start) + 1, target, kind) for start, target, kind in sorted(set(result))]


def historical_mappings():
    rows = json.loads((ROOT / HISTORICAL).read_text())["rows"]
    if (ROOT / RESOLUTIONS).is_file():
        rows.extend(json.loads((ROOT / RESOLUTIONS).read_text())["rows"])
    return {(row["original_document"], row["original_target"]): row for row in rows}


@lru_cache
def historical_blob(commit, path):
    result = git("show", f"{commit}:{path}")
    return None if result.returncode else result.stdout


def mapping_verification(row):
    if not row.get("source_sha256"):
        return "DECLARED_RUNTIME_ARTIFACT_ABSENCE" if row["status"].startswith("RUNTIME_") else "RECORDED_MAPPING_ONLY"
    if row.get("reviewed_commit"):
        raw = historical_blob(row["reviewed_commit"], row["normalized_source_path"])
        if raw is None:
            return "HISTORICAL_PIN_UNAVAILABLE_OFFLINE"
    else:
        path = (ROOT / row["normalized_source_path"]).resolve()
        if not path.is_relative_to(ROOT) or not path.is_file():
            return "HISTORICAL_MAPPING_TARGET_MISSING"
        raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != row["source_sha256"]:
        return "HISTORICAL_MAPPING_BYTES_DIFFER"
    line = re.fullmatch(r"L(\d+)(?:-L?(\d+))?", urlsplit(row["original_target"]).fragment)
    if line and not 1 <= int(line[1]) <= int(line[2] or line[1]) <= len(raw.splitlines()):
        return "HISTORICAL_MAPPING_ANCHOR_OUT_OF_RANGE"
    return "RETAINED_HISTORICAL_MAPPING"


def local_reference(document, target, kind):
    if target.startswith("reference-label:"):
        return "UNDEFINED_REFERENCE_LABEL", None
    parts = urlsplit(target)
    if parts.scheme or parts.netloc:
        return "EXTERNAL_NOT_FETCHED", None
    path = unquote(parts.path)
    if kind == "INLINE_SOURCE_PATH":
        path = re.sub(r":\d+(?:-\d+)?$", "", path)
        if (path.startswith(("data/", "gym-core/data/", "/", "C:", "D:", ".pi/", "Vault/", "%LOCALAPPDATA%/"))
                or any(char in path for char in "*<>${}")):
            return "RUNTIME_OR_TEMPLATE_PATH", None
    candidate = (ROOT / document).parent / path if path else ROOT / document
    candidates = [candidate]
    if kind == "INLINE_SOURCE_PATH":
        candidates.extend((ROOT / path, ROOT / "gym-core" / path))
        if path.startswith(("domain/", "adapters/", "services/", "commands/", "api/", "ui/", "contracts/")):
            candidates.append(ROOT / "gym-core/src/gym" / path)
        elif path.startswith("gym/"):
            candidates.append(ROOT / "gym-core/src" / path)
        elif path.startswith("actions/"):
            candidates.append(ROOT / "gym-core/src/gym/services" / path)
    candidate = next((item for item in candidates if item.exists()), candidate).resolve()
    if not candidate.is_relative_to(ROOT):
        return "OUTSIDE_REPOSITORY", None
    normalized = str(candidate.relative_to(ROOT))
    if not candidate.exists():
        return "MISSING_LOCAL_TARGET", normalized
    if not parts.fragment or candidate.is_dir() or kind == "INLINE_SOURCE_PATH":
        return "LOCAL_TARGET_EXISTS", normalized
    fragment = unquote(parts.fragment)
    line = re.fullmatch(r"L(\d+)(?:-L?(\d+))?", fragment)
    if line:
        start, end = int(line[1]), int(line[2] or line[1])
        valid = 1 <= start <= end <= len(candidate.read_bytes().splitlines())
        return ("SOURCE_LINE_ANCHOR_EXISTS" if valid else "SOURCE_LINE_ANCHOR_OUT_OF_RANGE"), normalized
    if candidate.suffix.lower() == ".md":
        status = "HEADING_ANCHOR_EXISTS" if fragment in anchors(candidate.read_text()) else "MISSING_HEADING_ANCHOR"
        return status, normalized
    return "LOCAL_TARGET_FRAGMENT_NOT_CHECKED", normalized


def pin_audit():
    manifest = json.loads((ROOT / TRACEABILITY).read_text())
    commit = manifest["source_retrieval_commit"]
    rows = []
    for item in manifest["files"]:
        result = git("show", f"{commit}:{item['path']}")
        status = "PINNED_OBJECT_UNAVAILABLE_OFFLINE"
        if not result.returncode:
            status = ("PINNED_BYTES_MATCH" if len(result.stdout) == item["bytes"]
                      and hashlib.sha256(result.stdout).hexdigest() == item["sha256"] else "PINNED_BYTES_DIFFER")
        rows.append({"path": item["path"], "commit": commit, "status": status, "expected_sha256": item["sha256"]})
    return rows


def audit(output, verify_pins):
    mappings, references, inventory = historical_mappings(), [], []
    output = output.resolve()
    for relative in tracked_paths():
        path = ROOT / relative
        if not path.is_file() or path.resolve() == output:
            continue
        category, disposition = classification(relative)
        if relative.startswith(ARTIFACT_ROOTS) or path.suffix == ".md":
            inventory.append({"path": relative, "category": category, "disposition": disposition,
                              "bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        if path.suffix.lower() != ".md":
            continue
        for line, target, kind in links(path.read_text()):
            status, normalized = local_reference(relative, target, kind)
            row = {"document": relative, "line": line, "target": target, "kind": kind,
                   "category": category, "status": status, "normalized_path": normalized}
            if status in {"MISSING_LOCAL_TARGET", "SOURCE_LINE_ANCHOR_OUT_OF_RANGE"} and (relative, target) in mappings:
                mapping = mappings[relative, target]
                row.update(status=mapping_verification(mapping), historical_url=mapping["verified_url"],
                           mapping_status=mapping["status"], reviewed_commit=mapping["reviewed_commit"])
            references.append(row)
    problems = {"MISSING_LOCAL_TARGET", "MISSING_HEADING_ANCHOR", "SOURCE_LINE_ANCHOR_OUT_OF_RANGE",
                "OUTSIDE_REPOSITORY", "UNDEFINED_REFERENCE_LABEL"}
    current_errors = [row for row in references if row["status"] in problems
                      and row["category"] in {"CURRENT_NAVIGATION", "CURRENT_REFERENCE"}
                      and row["kind"] != "INLINE_SOURCE_PATH"]
    pins = pin_audit() if verify_pins else []
    mapping_errors = [row for row in references if row["status"] in {
        "HISTORICAL_MAPPING_TARGET_MISSING", "HISTORICAL_MAPPING_BYTES_DIFFER", "HISTORICAL_MAPPING_ANCHOR_OUT_OF_RANGE"}]
    return {"schema": "tradinggym-documentation-audit/1", "source_commit": git("rev-parse", "HEAD").stdout.decode().strip(),
            "output_excluded_from_its_own_inventory": True, "network_accessed": False,
            "scope": "TRACKED_AND_NONIGNORED_MARKDOWN_WITH_DOCUMENTATION_ARTIFACT_INVENTORY",
            "parser_limits": "Ordinary inline/reference Markdown links, ATX headings and standalone inline-code paths; fenced examples are ignored. External URLs are not fetched. Inline paths are advisory.",
            "counts": {"files": len(inventory), "markdown_files": sum(row["path"].endswith(".md") for row in inventory),
                       "references": len(references), "current_link_errors": len(current_errors), "mapping_errors": len(mapping_errors),
                       "reference_statuses": dict(sorted(Counter(row["status"] for row in references).items())),
                       "file_categories": dict(sorted(Counter(row["category"] for row in inventory).items())),
                       "pin_statuses": dict(sorted(Counter(row["status"] for row in pins).items()))},
            "current_link_errors": current_errors, "mapping_errors": mapping_errors,
            "files": inventory, "references": references, "pinned_sources": pins}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="JSON inventory and per-reference dispositions")
    parser.add_argument("--verify-pins", action="store_true", help="verify all frozen traceability sources from local Git objects")
    parser.add_argument("--strict", action="store_true", help="exit nonzero on broken current Markdown links or mismatched available pinned bytes")
    args = parser.parse_args()
    result = audit(args.output, args.verify_pins)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result["counts"], sort_keys=True))
    return int(args.strict and (result["current_link_errors"] or result["mapping_errors"]
               or any(row["status"] == "PINNED_BYTES_DIFFER" for row in result["pinned_sources"])))


if __name__ == "__main__":
    raise SystemExit(main())
